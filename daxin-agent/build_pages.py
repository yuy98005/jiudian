#!/usr/bin/env python3
"""代理端页面构建：capture DOM/grab3 raw HTML -> webroot/_pages"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CAP = ROOT / 'daxin-agent/capture'
PAGES = ROOT / 'daxin-agent/webroot/_pages'

def clean_common(html):
    html = re.sub(r'\(S\([a-z0-9]+\)\)', '(S(mock))', html)
    html = re.sub(r'var SID\s*=\s*"[^"]*"', 'var SID = "(S(mock))"', html)
    html = re.sub(r'^\s*document\.domain\s*=[^;]+;\s*$', '', html, flags=re.M)
    html = re.sub(r'<script[^>]*data-requirecontext[^>]*></script>', '', html)
    html = re.sub(r'<script[^>]*data-requiremodule[^>]*></script>', '', html)
    html = re.sub(r'<script[^>]*src=(["\'])https?://[^>]*></script>', '', html)
    html = re.sub(r'(__RequestVerificationToken[^>]*value=")[^"]+', r'\1mocktoken', html)
    # 真实域名清理
    html = re.sub(r'https?://f\d\.hy9635599andapple\.com', '', html)
    html = re.sub(r'https?://2001f\d\.hy9635599andapple\.com', '', html)
    html = re.sub(r'https?://(?:2001)?[a-z]\d\.zjs7769535andapple\.com', '', html)
    # 外链脚本删除后留下的多余空行不影响运行，但会让重建产生无意义 diff
    html = re.sub(r'\n{4}(\s*<script type="text/javascript" src="/Scripts/module\.js)', r'\n\n\n\1', html)
    return html

NAV_BRIDGE = '''
<script type="text/javascript">
// 本地导航桥（原生JS）：name 菜单 → 游戏 iframe hash 路由
document.addEventListener('click', function (e) {
    var a = e.target;
    while (a && a.tagName !== 'A') a = a.parentNode;
    if (!a) return;
    var gameId = a.getAttribute('gameid');
    if (gameId && a.classList.contains('item')) {
        e.preventDefault();
        e.stopPropagation();
        var gf = document.getElementById('ifr_main');
        if (!gf) return;
        gf.classList.remove('hide');
        var gmain = document.getElementById('main');
        if (gmain) gmain.classList.add('hide');
        var items = document.querySelectorAll('#lottery_list a.item');
        for (var gi = 0; gi < items.length; gi++) items[gi].classList.remove('active');
        a.classList.add('active');
        var linkMore = null;
        var cursor = a.parentNode;
        while (cursor && cursor !== document) {
            if (cursor.classList && cursor.classList.contains('link-more')) {
                linkMore = cursor;
                break;
            }
            cursor = cursor.parentNode;
        }
        var moreName = document.getElementById('more_game_name');
        var moreBox = document.querySelector('.link-more');
        if (linkMore) {
            var gameLabel = a.getAttribute('name');
            if (!gameLabel) {
                var gn = a.querySelector('.gamename');
                gameLabel = gn ? (gn.textContent || gn.innerText) : '';
            }
            if (moreName) moreName.innerHTML = gameLabel;
            linkMore.classList.add('active');
        } else {
            if (moreBox) moreBox.classList.remove('active');
            if (moreName) moreName.innerHTML = '更多游戏';
        }
        if (!/GameId=/.test(gf.src || '') || gf.src.indexOf('GameId=' + gameId) < 0) {
            // 对齐真实 shell change_lottery：切游戏只保留模块级 hash（#!monitor 等），
            // 子玩法/参数不带入；monitor/stat 模块附加 subCompanyId。
            // 旧实现把 monitor.1to5 等子玩法 hash 原样带入不存在该模块的游戏类型，
            // 导致 type2/type3 白屏报错。
            var mod = window.__daxinNavModule || '';
            var h = '';
            if (mod) {
                h = '#!' + mod;
                if (/^(monitor|stat)/.test(mod)) h += '?subCompanyId=0';
            }
            gf.src = '/g/App/Index?GameId=' + encodeURIComponent(gameId) + h;
        }
        return;
    }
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
                G.util.setHash('#!' + name);
                return true;
            }
        } catch (err) {}
        return false;
    };
    window.__daxinNavModule = name;
    var ready = false;
    try {
        ready = f.contentWindow && f.contentWindow.location.pathname === '/g/App/Index' &&
            f.contentWindow.G && f.contentWindow.G.util && f.contentWindow.G.util.setHash;
    } catch (err) {}
    if (ready) {
        apply();
    } else {
        // The new frame reads the hash on startup; a load handler would also run on later game switches.
        f.src = '/g/App/Index?GameId=2001&nav=' + encodeURIComponent(name) + '#!' + name;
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


# RIZ-1576, b5282d7a: preserve the reviewed insertion and both patch contexts.
_NAV_END = """                                            <a href="#!followbet.list">跟投</a>
                                        </span>
                    </div>
"""
_INFO_START = """                </td>
                <td>
                    <div class="info">
"""
_PERMISSION_SCRIPT = """                    <script>
                        // 保留服务端按层级裁剪的原始标签，切换游戏时也不能重新显示已拒绝的入口。
                        (function () {
                            var required = {
                                "账户管理": "AccountView",
                                "即时注单": "MonitoringView",
                                "盈亏统计": "ProfitView",
                                "报表": "ReportAward",
                                "开奖结果": "DrawNumView",
                                "系统设置": "SystemSettingView",
                                "管理员": "OperatorView",
                                "管理员组": "OperatorGroupView",
                                "跟投": "FollowBetView"
                            };
                            var items = document.querySelectorAll('#nav > span.item');
                            for (var i = 0; i < items.length; i++) {
                                var item = items[i];
                                var key = required[item.getAttribute('name')];
                                if (key && Global.Privileges[key] === false) {
                                    item.parentNode.removeChild(item);
                                }
                            }
                        })();
                    </script>
"""


def add_menu_permissions(html):
    if html.count(_NAV_END) != 1 or html.count(_INFO_START) != 1:
        raise ValueError("agent menu permission anchor missing or repeated")
    before, _, tail = html.partition(_NAV_END)
    gap, _, after = tail.partition(_INFO_START)
    if gap not in ("", _PERMISSION_SCRIPT) or _INFO_START in before:
        raise ValueError("conflicting or repeated agent menu permission block")
    outside = before + after
    if "Global.Privileges[" in outside or "#nav > span.item" in outside:
        raise ValueError("unexpected agent menu permission logic outside anchor")
    return before + _NAV_END + _PERMISSION_SCRIPT + _INFO_START + after


def shell_extra(html):
    html = re.sub(r'var NAVIGATION_URL\s*=\s*"[^"]*"', 'var NAVIGATION_URL = ""', html)
    # ifr_result（开奖结果 iframe）和 ifr_main（游戏主 iframe）本地化
    html = re.sub(r'src="/\(S\(mock\)\)/App/(?:GetLatest|Status)[^"]*"', 'src="/g/App/Status"', html)
    html = re.sub(r'src="/\(S\(mock\)\)/Company/RedirectToGame/[^"]*"', 'src="/Company/RedirectToGame/?GameId=2001&p=2"', html)
    if '本地导航桥' not in html:
        html = re.sub(r'</body\s*>\s*</html\s*>\s*$', NAV_BRIDGE.lstrip('\n') + '</body></html>', html, flags=re.I)
    return add_menu_permissions(html)

def game_frame_extra(html):
    # 游戏域根路径在本地挂载为 /g/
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
    return html



def frontend_extra(html):
    """入口/测速前端资源隔离到 /e，避免覆盖 shell 后台资源。"""
    html = html.replace('href="/Styles/ai_frontend.css', 'href="/e/Styles/ai_frontend.css')
    html = html.replace('src="/Scripts/TestSpeedAI.js', 'src="/e/Scripts/TestSpeedAI.js')
    html = html.replace('src="/Scripts/App/Libs/jquery.js', 'src="/e/Scripts/App/Libs/jquery.js')
    html = re.sub(r'var token = "[^"]+"', 'var token = "MOCKTESTSPEEDTOKEN0000000000000000000000000000000000000000000000000000000000000000"', html)
    return html


def entry_extra(html):
    html = frontend_extra(html)
    # 保留真实 target="_blank"；本地自动化工具在提交前自行去掉 target，产品页不为工具让路。
    return html


def sync_entry_assets():
    """入口公开静态资源来自共同入口域 capture；页面仍使用代理端自己的 capture。"""
    import shutil
    srcbase = ROOT / 'daxin-member/capture/grab3/static/entry'
    dstbase = ROOT / 'daxin-agent/webroot/e'
    for rel in ['Scripts/TestSpeedAI.js', 'Scripts/App/Libs/jquery.js', 'Styles/ai_frontend.css',
                'Images/AI/front/bg_pc.jpg', 'Images/AI/front/kai-jiang.png', 'Images/AI/front/logo.png',
                'Images/AI/kai-jiang-line.png']:
        src = srcbase / rel
        if not src.exists():
            continue
        if rel.startswith('Images/'):
            dst = ROOT / 'daxin-agent/webroot' / rel
        else:
            dst = dstbase / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        if rel.endswith('.js') and dst.read_bytes().startswith(b'\xef\xbb\xbf'):
            # grab3 落盘带 BOM；真实网络响应字节无 BOM（sha256 aa36eafd...），以网络字节为准。
            dst.write_bytes(dst.read_bytes()[3:])
        print('synced agent entry asset', rel, dst.stat().st_size)

def build(src, dst, extra=None):
    html = src.read_text(encoding='utf-8', errors='replace')
    html = clean_common(html)
    if extra: html = extra(html)
    dst.write_text(html, encoding='utf-8')
    print('built', dst.name, len(html))

def main():
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    from precheck_guard import require_guard
    require_guard()
    PAGES.mkdir(parents=True, exist_ok=True)
    build(CAP / 'frame0-dom.html', PAGES / 'index.html', shell_extra)
    build(CAP / 'frame1-dom.html', PAGES / 'game_status.html')
    game_frame = CAP / 'grab3/raw-html/frame2_App_Index.html'
    if game_frame.exists():
        build(game_frame, PAGES / 'game_index.html', game_frame_extra)
    else:
        build(CAP / 'frame2-dom.html', PAGES / 'game_index.html')
    # 入口三页使用代理端自己的 capture；公共入口静态资源隔离在 /e。
    sync_entry_assets()
    build(CAP / 'page-entry.html', PAGES / 'entry.html', entry_extra)
    build(CAP / 'grab3/raw-html/testspeed.html', PAGES / 'testspeed.html', frontend_extra)
    build(CAP / 'grab3/raw-html/login.html', PAGES / 'login.html')
    if (CAP / 'page-change-custom-account.html').exists():
        build(CAP / 'page-change-custom-account.html', PAGES / 'change_custom_account.html')
    if (CAP / 'page-bind-otp.html').exists():
        build(CAP / 'page-bind-otp.html', PAGES / 'bind_otp.html')

if __name__ == '__main__':
    main()
