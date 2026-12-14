"""Exercise the member submission prefilter with both shipped jQuery versions offline."""
import re
import socket
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1] / 'daxin-member'
sys.path.insert(0, str(ROOT))
from server import Handler


def verify(browser, pattern, endpoint):
    root = ROOT / 'webroot'
    files = sorted((root / '_pages').glob(pattern))
    assert len(files) == 9
    sources = set()
    for path in files:
        html = Handler.with_submit_key(path.read_bytes()).decode()
        assert html.count('src="/Scripts/submit-key.js"') == 1
        sources.add(re.search(r'src="([^"]+/jquery\.js)[^"]*"></script><script src="/Scripts/submit-key.js"', html)[1])
    assert len(sources) == 1
    page = browser.new_page()
    keys = []

    def respond(route):
        req = route.request
        if req.method == 'GET':
            route.fulfill(content_type='text/html', body='<html></html>')
            return
        keys.append(req.headers.get('idempotency-key'))
        if len(keys) == 1:
            route.abort()
        else:
            route.fulfill(json={'Status': 1})

    page.route('**/*', respond)
    page.goto('http://127.0.0.1/')
    page.add_script_tag(path=str(root / sources.pop().lstrip('/')))
    page.add_script_tag(path=str(root / 'Scripts/submit-key.js'))
    page.evaluate("""async path => {
        const send = url => new Promise(done => $.ajax({type:"POST", url,
            data:{betParams:"fixture"}, dataType:"json", complete:() => done()}));
        await send(path);
        await Promise.all([send(path), send(path)]);
        await send(path);
        await send('/Member/MemberInfo');
    }""", endpoint)
    assert len(keys) == 5 and keys[0] and keys[0] == keys[1] == keys[2]
    assert keys[3] and keys[3] != keys[0] and keys[4] is None
    page.close()


if __name__ == '__main__':
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit('requires a loopback-only namespace')
    with sync_playwright() as pw:
        for engine in (pw.chromium, pw.webkit):
            browser = engine.launch()
            verify(browser, 'games/game*_index.html', '/Bet/DoBet/')
            verify(browser, 'h5/game*.html', '/Bet/DoBet')
            browser.close()
            print(engine.name, 'PC/H5 retry, concurrent, new confirmation and unrelated POST passed')
