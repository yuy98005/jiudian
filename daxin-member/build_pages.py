#!/usr/bin/env python3
"""会员端页面构建：capture DOM -> webroot/_pages"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CAP = ROOT / 'daxin-member/capture'
PAGES = ROOT / 'daxin-member/webroot/_pages'

def _find_div_end(html, start):
    """从 <div 起点扫描配对结束位置；用于清除抓取时固化进 DOM 的运行时 overlay。"""
    import re
    depth = 0
    for m in re.finditer(r'<(/?)div(?:\s[^>]*)?>', html[start:], re.I):
        if m.group(1):
            depth -= 1
            if depth == 0:
                return start + m.end()
        else:
            depth += 1
    return -1


def strip_runtime_overlays(html):
    """layui/layer 弹窗是页面初始化后动态插入的，capture DOM 里的副本不能作为静态页保存。"""
    import re
    cls_re = re.compile(r'<div\s+[^>]*class=(["\'])([^"\']*)\1[^>]*>', re.I)
    changed = True
    while changed:
        changed = False
        for m in list(cls_re.finditer(html)):
            classes = m.group(2).split()
            if not any(c in classes for c in ('layui-layer', 'layui-layer-shade', 'layui-layer-move')):
                continue
            end = _find_div_end(html, m.start())
            if end > m.start():
                html = html[:m.start()] + html[end:]
                changed = True
                break
    return html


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
    html = strip_runtime_overlays(html)
    return html

STATUS_TPL = '<script type="text/html" id="tpl_list">\n        {{if Data && Data != \'null\'}}\n        <table>\n            <tr>\n                <td>{{Data.GameName}}</td>\n                <td>\n                    <div class="hd">\n                        {{if Data.GameType == 1}}\n                            {{var arr = []; arr.length = 10}}\n                            {{each arr as item i}}\n                            <i class="ball-pk10 ball-{{Data[\'Ball\' + (i + 1)]}}"></i>\n                            {{/each}}\n                        {{else if Data.GameType == 2}}\n                            {{var arr = []; arr.length = 5}}\n                            {{each arr as item i}}\n                            <i class="ball-ssc ball-{{Data[\'Ball\' + (i + 1)]}}"></i>\n                            {{/each}}\n                        {{else if Data.GameType == 3}}\n                            {{var arr = []; arr.length = 8}}\n                            {{each arr as item i}}\n                            <i class="ball-klsf ball-{{Data[\'Ball\' + (i + 1)]}}"></i>\n                            {{/each}}\n                        {{else if Data.GameType == 4}}\n                            {{var arr = []; arr.length = 3}}\n                            {{each arr as item i}}\n                            <i class="ball-k3 ball-{{Data[\'Ball\' + (i + 1)]}}"></i>\n                            {{/each}}\n                        {{/if}}\n                    </div>\n                </td>\n            </tr>\n            <tr>\n                <td>{{Data.PeriodNo}}期开奖</td>\n                <td>\n                    <div class="state">{{Data.SumValue}}</div>\n                    <div class="state">{{Data.BigSmall.substr(-1)}}</div>\n                    <div class="state">{{Data.SingleDouble.substr(-1)}}</div>\n                    {{if Data.GameType == 1}}\n                        {{var arr = []; arr.length = 5}}\n                        {{each arr as item i}}\n                        <div class="state">{{Data[\'Code\'+ (i + 1) +\'DragonTiger\']}}</div>\n                        {{/each}}\n                    {{else if Data.GameType == 2}}\n                        <div class="state">{{Data.DragonTiger}}</div>\n                        <div class="state">{{Data.FrontThree}}</div>\n                        <div class="state">{{Data.MiddleThree}}</div>\n                        <div class="state">{{Data.BackThree}}</div>\n                    {{else if Data.GameType == 3}}\n                        <div class="state">{{Data.TailBigSmall.substr(-1)}}</div>\n                        {{var arr = []; arr.length = 4}}\n                        {{each arr as item i}}\n                        <div class="state">{{Data[\'Code\'+ (i + 1) +\'DragonTiger\']}}</div>\n                        {{/each}}\n                    {{/if}}\n                </td>\n            </tr>\n        </table>\n        {{/if}}\n    </script>'


def game_status_extra(html):
    """顶部开奖 iframe 不能保存 capture 当时的赛车快照；模板也必须按游戏类型渲染。"""
    open_tag = '<div id="tbody">'
    start = html.find(open_tag)
    tpl_start = html.find('<script type="text/html" id="tpl_list">', start)
    tpl_end = html.find('</script>', tpl_start) if tpl_start >= 0 else -1
    if start >= 0 and tpl_start >= 0 and tpl_end >= 0:
        html = (html[:start + len(open_tag)] + '\n        \n    </div>\n    ' + STATUS_TPL +
                html[tpl_end + len('</script>'):])
        # 上面的替换保留原模块 div 的闭合标签；原结构中 tpl script 在 result_view 内部。
        html = html.replace('    </script>\n</div>\n\n            <script type="text/javascript" src="/Scripts/app.js', '    </script>\n</div>\n\n            <script type="text/javascript" src="/Scripts/app.js', 1)
    if '.result-view table,.result-view td' not in html:
        html = html.replace('</head>', '    <style>.result-view table,.result-view td,.result-view tr,.result-view tbody{color:inherit}</style>\n</head>', 1)
    return html


def shell_extra(html):
    # ifr_result（开奖结果 iframe）和 ifr_main（游戏主 iframe）本地化
    html = re.sub(r'src="/\(S\(mock\)\)/App/GetLatest[^"]*"', 'src="/g/App/Status"', html)
    html = re.sub(r'src="/\(S\(mock\)\)/Company/RedirectToGame/[^"]*"', 'src="/Company/RedirectToGame/?GameId=2001&p=2"', html)
    # Empty NAVIGATION_URL keeps logout on the same-origin /Member/Login fallback.
    html = re.sub(r'var NAVIGATION_URL\s*=\s*"[^"]*";', 'var NAVIGATION_URL = "";', html, count=1)
    return html

def _png_chunk(kind, data):
    import struct
    import zlib
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)


def _write_png(path, width, height, pixel_func):
    """无依赖写入 RGBA PNG，用于补齐抓取缺失的小尺寸背景图。"""
    import struct
    import zlib
    rows = []
    for y in range(height):
        row = bytearray([0])
        for x in range(width):
            row.extend(pixel_func(x, y))
        rows.append(bytes(row))
    ihdr = struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)
    data = (b'\x89PNG\r\n\x1a\n' + _png_chunk(b'IHDR', ihdr) +
            _png_chunk(b'IDAT', zlib.compress(b''.join(rows), 9)) + _png_chunk(b'IEND', b''))
    path.write_bytes(data)


def ensure_history_assets():
    """账户历史状态按钮 49x21 背景图：真实抓取缺失，本地生成近似样式。"""
    import math
    img_dir = ROOT / 'daxin-member/webroot/Images/Default'
    img_dir.mkdir(parents=True, exist_ok=True)
    specs = {
        'history.png': ((244, 244, 244, 255), (255, 255, 255, 255), (155, 155, 155, 255)),
        'history-on.png': ((255, 232, 137, 255), (255, 246, 184, 255), (198, 132, 0, 255)),
    }
    width, height, radius, border = 49, 21, 4, 1
    for name, (fill, top, edge) in specs.items():
        def pixel(x, y, fill=fill, top=top, edge=edge):
            # 四角透明，形成小圆角。
            cx = radius - x - 1 if x < radius else (x - (width - radius) if x >= width - radius else 0)
            cy = radius - y - 1 if y < radius else (y - (height - radius) if y >= height - radius else 0)
            if cx > 0 and cy > 0 and math.sqrt(cx * cx + cy * cy) > radius:
                return (0, 0, 0, 0)
            if x < border or y < border or x >= width - border or y >= height - border:
                return edge
            return top if y < height // 2 else fill
        target = img_dir / name
        _write_png(target, width, height, pixel)
        print('ensured', target.name, target.stat().st_size)


def game_frame_extra(html):
    # 游戏域根路径在本地挂载为 /g/
    html = html.replace('href="/Styles/', 'href="/g/Styles/')
    html = html.replace('src="/Scripts/', 'src="/g/Scripts/')
    fallback = '''<script type="text/javascript">
    if (!window.parent.Global) {
        window.parent.Global = {
            Level: 11, LevelLimit: 10, IsSubAccount: false,
            ENABLE_GAMES: [{GameId: 2001, GameName: "英国赛车", GameType: 1, BalanceGroup: 1, IsDisplay: true}],
            TOKEN: "", Account: "huiyuan111", Nickname: "huiyuan111"
        };
    }
</script>
'''
    marker = '<script type="text/javascript">\n    Global.ENABLE_GAMES = parent.Global.ENABLE_GAMES;'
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


def local_testspeed_js(data):
    # The disposable sim measures only the lines it issued, not third-party hosts.
    data = re.sub(rb'this\.refer = \[[^\r\n]*\];', b'this.refer = [];', data, count=1)
    return data.replace(b'this.storage.length - 2', b'this.storage.length - this.refer.length')


def sync_entry_assets():
    """同步入口公开静态资源；它们是会员端独立前端资源，不借代理端。"""
    import shutil
    srcbase = CAP / 'grab3/static/entry'
    dstbase = ROOT / 'daxin-member/webroot/e'
    for rel in ['Scripts/TestSpeedAI.js', 'Scripts/App/Libs/jquery.js', 'Styles/ai_frontend.css']:
        src = srcbase / rel
        if src.exists():
            dst = dstbase / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if rel.endswith('.js'):
                data = src.read_bytes().removeprefix(b'\xef\xbb\xbf')
                if rel == 'Scripts/TestSpeedAI.js':
                    data = local_testspeed_js(data)
                dst.write_bytes(data)
            else:
                shutil.copy2(src, dst)
            print('synced entry asset', rel, dst.stat().st_size)
    shell_css = CAP / 'grab3/static/shell/Styles/ai.css'
    if shell_css.exists():
        dst = ROOT / 'daxin-member/webroot/Styles/ai.css'
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(shell_css, dst)
        print('synced shell asset Styles/ai.css', dst.stat().st_size)

def build(src, dst, extra=None):
    html = src.read_text(encoding='utf-8', errors='replace')
    html = clean_common(html)
    if extra: html = extra(html)
    dst.write_text(html, encoding='utf-8')
    print('built', dst.name, len(html))

def agreement_extra(html):
    # The PC agreement module uses its same-origin login fallback when this is empty.
    return re.sub(r'var NAVIGATION_URL\s*=\s*"[^"]*";', 'var NAVIGATION_URL = "";', html, count=1)

def main():
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    from precheck_guard import require_guard
    require_guard()
    PAGES.mkdir(parents=True, exist_ok=True)
    ensure_history_assets()
    build(CAP / 'frame0-dom.html', PAGES / 'index.html', shell_extra)
    build(CAP / 'frame1-dom.html', PAGES / 'game_status.html', game_status_extra)
    multigame_2001 = PAGES / 'games/game2001_index.html'
    if multigame_2001.exists():
        data = multigame_2001.read_text(encoding='utf-8', errors='replace')
        (PAGES / 'game_index.html').write_text(data, encoding='utf-8')
        print('built game_index.html from multigame 2001')
    else:
        game_frame = CAP / 'grab3/raw-html/frame2_App_Index.html'
        if game_frame.exists():
            build(game_frame, PAGES / 'game_index.html', game_frame_extra)
        else:
            build(CAP / 'frame2-dom.html', PAGES / 'game_index.html')
    # 入口三页只使用会员端自己的真实 capture，不再借代理端页面。
    sync_entry_assets()
    rawbase = CAP / 'grab3/raw-html'
    build(rawbase / 'entry.html', PAGES / 'entry.html', entry_extra)
    build(rawbase / 'testspeed.html', PAGES / 'testspeed.html', frontend_extra)
    build(rawbase / 'login.html', PAGES / 'login.html')
    agree_src = rawbase / 'agreement.html'
    if agree_src.exists():
        build(agree_src, PAGES / 'agreement.html', agreement_extra)

if __name__ == '__main__':
    main()
