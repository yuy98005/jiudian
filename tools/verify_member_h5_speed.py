"""RIZ-1330: verify lazy loading and shutdown of the local H5 speed panel."""
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


def main():
    overrides = ('DAXIN_MEMBER_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE',
                 'DAXIN_STATE_ISOLATION_DIR', 'DAXIN_USE_SHARED_STATE')
    if any(os.environ.get(key) for key in overrides):
        raise RuntimeError('Requires a disposable member sim without overrides')
    # Import only after checking overrides: this module starts the local sim.
    from verify_h5_e2e4 import BASE, click_menu, game_frame, local_sim_harness, login

    if urlsplit(BASE).hostname != '127.0.0.1' or not local_sim_harness.ISOLATION_DIR:
        raise RuntimeError('Expected isolated loopback origin')
    paths, blocked, errors = [], [], []
    document = '/Htmls/net-test.html'
    probe = '/NetTest2/Test'

    def local_only(route):
        url = route.request.url
        path = urlsplit(url).path.rstrip('/')
        if not url.startswith(BASE + '/') or path.lower().endswith(('/bet/dobet', '/member/changepassword')):
            blocked.append(route.request.resource_type)
            return route.abort()
        paths.append(path)
        route.continue_()

    with sync_playwright() as pw, pw.chromium.launch() as browser:
        page = browser.new_page(viewport={'width': 360, 'height': 640}, has_touch=True,
                                is_mobile=True, service_workers='block')
        page.set_default_timeout(8000)
        page.route('**/*', local_only)
        page.on('pageerror', lambda error: errors.append(type(error).__name__))
        login(page)
        frame = game_frame(page)
        before = paths.count(document)
        assert before == 0 and probe not in paths
        with page.expect_response(lambda r: urlsplit(r.url).path == probe and r.status == 200):
            click_menu(frame, page, '网络测速')
        panel = page.locator('iframe[src*="/Htmls/net-test.html"]')
        panel.content_frame.locator('#tbody tr').first.wait_for()
        assert paths.count(document) == 1
        page.locator('.van-popup:visible .van-popup__close-icon').last.click()
        panel.wait_for(state='detached')
        count = paths.count(probe)
        page.wait_for_timeout(1400)  # Longer than the panel's 1s polling interval.
        assert count == paths.count(probe) and not blocked and not errors

    evidence = Path(__file__).resolve().parents[1] / 'capture-evidence/local-verification'
    out = Path(tempfile.mkdtemp(prefix='riz1330-speed-click-', dir=evidence)) / 'result.json'
    out.write_text(json.dumps(dict(before_click=before, after_click=paths.count(document),
                                   local_probes=count, stopped=True, blocked=blocked, errors=errors)))
    print(out)


if __name__ == '__main__':
    main()
