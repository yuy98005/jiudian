#!/usr/bin/env python3
"""把镜像快照转换成 mock 前端可用的 shell 页面：
- 资源路径还原为原始路径（/Scripts /Styles /Images；游戏端 /g/；入口端 /e/）
- 去掉 document.domain（同源 mock 不需要，且在 IP 下会抛错）
- 去掉外链统计脚本、session 路径段
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MIRROR = ROOT / 'daxin-static/site/pages'
GAME_FRAME = ROOT / 'daxin-admin/capture/grab3/raw-html/frame2_App_Index.html'
OUT = ROOT / 'daxin-frontend/webroot'
PAGES = OUT / '_pages'

HOST_MAP = [
    (re.compile(r'/assets/c2\.gs2566762andapple\.com/'), '/'),
    (re.compile(r'/assets/2001c2\.gs2566762andapple\.com/'), '/g/'),
    (re.compile(r'/assets/kkf2258\.net/'), '/e/'),
]
HASH_RE = re.compile(r'__q-[0-9a-f]+(?=\.(?:js|css|png|gif|jpg|jpeg|ico|svg|woff2?|ttf|eot|html)\b)', re.I)

def transform(html):
    for rx, prefix in HOST_MAP:
        html = rx.sub(prefix, html)
    html = HASH_RE.sub('', html)
    # 去掉 document.domain 赋值（保留变量定义）
    html = re.sub(r'^\s*document\.domain\s*=\s*arr_domain\.slice\(-2\)\.join\("\."\);\s*$', '', html, flags=re.M)
    # 去掉 session 路径段
    html = html.replace('/(S(session))', '')
    # 去掉外链 script（统计/追踪）
    html = re.sub(r'<script[^>]*src=(["\'])https?://[^>]*></script>', '', html)
    # 删除快照中 requirejs 运行时注入的 script 标签（页面加载后会重新按模块体系注入）
    html = re.sub(r'<script[^>]*data-requirecontext[^>]*></script>', '', html)
    html = re.sub(r'<script[^>]*data-requiremodule[^>]*></script>', '', html)
    # 还原镜像阶段的本地导航 hack 为真实路由
    html = html.replace('action="/pages/02-testspeed.html" method="get"', 'action="/App/TestSpeed" method="post"')
    html = html.replace('href="/pages/03-login.html"', 'href="/Member/Login"')
    html = re.sub(r'<script>document\.addEventListener\("submit"[^<]*</script>', '', html)
    html = html.replace('/pages/frames/frame-01.html', '/g/App/Status')
    html = html.replace('/pages/frames/frame-02.html', '/Company/RedirectToGame/?GameId=2001&p=2')
    # 管理端 shell / 测速页本地化（这些修正原先直接落在 _pages，这里固化，保证重建幂等）
    html = html.replace('_href="https://ckf.kf3756.pro"', '_href="javascript:void(0)"')
    html = html.replace('href="https://www.uk-wl.co.uk"', 'href="javascript:void(0)"')
    html = html.replace('href="https://cy198.net/#/"', 'href="javascript:void(0)"')
    html = html.replace('var clientIP = "34.85.24.102";', 'var clientIP = "0.0.0.0";')
    html = html.replace('<div class="col-1 tr"><span>34.85.24.102</span></div>', '<div class="col-1 tr"><span>0.0.0.0</span></div>')
    html = html.replace('<div class="col-3 tl"><span>gs2566762andapple.com</span></div>', '<div class="col-3 tl"><span>localhost</span></div>')
    html = re.sub(
        r'"2": \[\s*(?:"c[1-8]\.gs2566762andapple\.com",?\s*){8}\]',
        '"2": [\n    location.host,\n    location.host,\n    location.host,\n    location.host,\n    location.host,\n    location.host,\n    location.host,\n    location.host\n  ]',
        html,
    )
    html = re.sub(r'(<a href="/Member/Login" class="url">)https://c[1-8]\.gs2566762andapple\.com', r'\g<1>http://127.0.0.1:18082', html)
    html = html.replace('<a href="https://www.baidu.com" class="url">https://www.baidu.com</a>', '<a href="/" class="url">/</a>')
    html = html.replace('<a href="https://www.hinet.net" class="url">https://www.hinet.net</a>', '<a href="/" class="url">/</a>')
    # 外链脚本删除后留下的多余空行不影响运行，但会让重建产生无意义 diff
    html = re.sub(r'\n{4}(\s*<script type="text/javascript" src="/Scripts/module\.js)', r'\n\n\n\1', html)
    return html

def transform_game_frame(html):
    # 游戏域原始 frame2 -> 本地 /g/ 游戏页
    html = transform(html)
    html = re.sub(r'\(S\([a-z0-9]+\)\)', '(S(mock))', html)
    html = re.sub(r'var SID\s*=\s*"[^"]*"', 'var SID = "(S(mock))"', html)
    html = html.replace('href="/Styles/', 'href="/g/Styles/')
    html = html.replace('src="/Scripts/', 'src="/g/Scripts/')
    fallback = '''<script type="text/javascript">
    if (!window.parent.Global) {
        window.parent.Global = {
            Level: 3, LevelLimit: 10, IsSubAccount: false,
            Privileges: {IsAllowAutoReduceOdds: 0, IsAllowSell: 1},
            ENABLE_GAMES: [{GameId: 2001, GameName: "英国赛车", GameType: 1, BalanceGroup: 1, IsDisplay: true}],
            SEVENSTAR_URLS: {}, TOKEN: "", Account: "mock", Nickname: "mock"
        };
    }
</script>
'''
    marker = '<script type="text/javascript">\n    var Global = {'
    if marker in html and 'window.parent.Global = {' not in html:
        html = html.replace(marker, fallback + marker, 1)
    # Resolve the iframe URL against the same catalog that renders the shell menu.
    html = html.replace(marker, '''<script type="text/javascript">
    var requestedGameId = new URLSearchParams(location.search).get("GameId");
    var currentGame = parent.Global.ENABLE_GAMES.find(function (game) {
        return String(game.GameId) === requestedGameId;
    });
    var Global = {''', 1)
    html = html.replace('        GameId: 2001,\n        GameType: 1,\n        BalanceGroup: 1,',
                        '        GameId: currentGame ? currentGame.GameId : 2001,\n'
                        '        GameType: currentGame ? currentGame.GameType : 1,\n'
                        '        BalanceGroup: currentGame ? currentGame.BalanceGroup : 1,', 1)
    html = re.sub(r'(<script[^>]+src="/g/Scripts/app\.js[^"]*"[^>]*></script>)',
                  r'\1\n            <script src="/g/Scripts/Monitor/klsf-first-view.js"></script>'
                  r'\n            <script src="/g/Scripts/Monitor/ssc-first-view.js"></script>'
                  r'\n            <script src="/g/Scripts/Monitor/k3-first-view.js"></script>',
                  html, count=1)
    return html


NAV_BRIDGE = '''
<script type="text/javascript">
// 本地导航桥（原生JS）：name 菜单 → 游戏 iframe hash 路由
// 个人资讯的历史项回到空 hash 时，恢复原来的父壳内容。
const personalHistoryDocuments = new WeakSet();
function observePersonalHistory(frame, link) {
    const child = frame.contentWindow;
    const childDocument = child.document;
    if (personalHistoryDocuments.has(childDocument)) return;
    personalHistoryDocuments.add(childDocument);
    let returningToPersonal = false;
    child.addEventListener('hashchange', function (event) {
        const from = new URL(event.oldURL).hash;
        const to = new URL(event.newURL).hash;
        if (child.location.hash !== to) return;
        const shellMain = document.getElementById('main');
        if (from === '#!info' && to === '' && !frame.classList.contains('hide')) {
            // 空 hash 没有子模块，卸载资讯实例并清空其 DOM。
            child.G.iclick = false;
            child.G.tmp_hash = null;
            child.Loader.prototype.unbind(child.main);
            child.main.empty();
            frame.classList.add('hide');
            shellMain.classList.remove('hide');
            link.classList.remove('active');
            returningToPersonal = true;
        } else if (returningToPersonal) {
            returningToPersonal = false;
            if (from === '' && to === '#!info') {
                // 资讯由现有子框路由渲染。这里只同步历史前进时的父壳显示。
                shellMain.classList.add('hide');
                frame.classList.remove('hide');
                link.classList.add('active');
            }
        }
    });
}

document.addEventListener('click', function (e) {
    var a = e.target;
    while (a && a.tagName !== 'A') a = a.parentNode;
    if (!a) return;
    var name = a.getAttribute('name');
    var tgt = a.getAttribute('target');
    if (!name || tgt !== 'ifr_main') return;
    e.preventDefault();
    e.stopPropagation();
    var f = document.getElementById('ifr_main');
    if (!f) return;
    var apply = function () {
        try {
            var G = f.contentWindow.G;
            if (G && G.util && G.util.setHash) {
                if (name === 'info') observePersonalHistory(f, a);
                G.util.setHash('#!' + name);
                return true;
            }
        } catch (err) {}
        return false;
    };
    var ready = false;
    try {
        ready = f.contentWindow && f.contentWindow.location.pathname === '/g/App/Index' &&
            f.contentWindow.G && f.contentWindow.G.util && f.contentWindow.G.util.setHash;
    } catch (err) {}
    if (ready) {
        apply();
    } else {
        f.onload = apply;
        var game = document.querySelector('#lottery_list a.item.active[gameid]');
        var gameId = game ? game.getAttribute('gameid') : '2001';
        f.src = '/g/App/Index?GameId=' + encodeURIComponent(gameId) + '&nav=' +
            encodeURIComponent(name) + '#!' + name;
    }
    f.classList.remove('hide');
    var main = document.getElementById('main');
    if (main) main.classList.add('hide');
    var links = document.querySelectorAll('#nav a, .menu a');
    for (var i = 0; i < links.length; i++) links[i].classList.remove('active');
    a.classList.add('active');
}, true);
</script>
'''


def ensure_nav_bridge(html):
    if '本地导航桥' in html:
        return html
    return re.sub(r'</body\s*>\s*</html\s*>\s*$', NAV_BRIDGE.lstrip('\n') + '</body></html>', html, flags=re.I)


def build(src, dst):
    html = src.read_text(encoding='utf-8', errors='replace')
    html = transform(html)
    if dst.name == 'index.html':
        html = html.replace('var SID = "";', 'var SID = "(S(mock))";')
        html = ensure_nav_bridge(html)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(html, encoding='utf-8')
    print('built', dst.relative_to(OUT))

def main():
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    from precheck_guard import require_guard
    require_guard()
    build(MIRROR / '01-entry.html', PAGES / 'entry.html')
    build(MIRROR / '02-testspeed.html', PAGES / 'testspeed.html')
    build(MIRROR / '03-login.html', PAGES / 'login.html')
    build(MIRROR / '04-after-login.html', PAGES / 'index.html')
    build(MIRROR / 'frames/frame-01.html', PAGES / 'game_status.html')
    game_src = GAME_FRAME if GAME_FRAME.exists() else MIRROR / 'frames/frame-02.html'
    html = transform_game_frame(game_src.read_text(encoding='utf-8', errors='replace'))
    (PAGES / 'game_index.html').write_text(html, encoding='utf-8')
    print('built game_index.html from', game_src.name)

if __name__ == '__main__':
    main()
