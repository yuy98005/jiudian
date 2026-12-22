#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 member-h5-deep 还原 H5 静态资产和原始页面壳。"""
import hashlib, json, os, re, shutil, urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAP = ROOT / 'capture-evidence/member-h5-deep'
WEB = ROOT / 'daxin-member/webroot'
H5 = WEB / 'Areas/H5'
TYPED = WEB / '_h5_assets'
PAGES = WEB / '_pages/h5'

TYPE_BY_PREFIX = {'2001': 1, '2002': 1, '2003': 1, '2102': 2, '2103': 2, '2202': 3, '2203': 3, '2300': 4, '2301': 4}

# Archived JS predates local history, cutoff and week-filter fixes. The tracked
# bundles are the only patched source; verify both sides before writing any asset.
GAME_BUNDLES = {
    1: ('6dcd3def48d4b2a9362747b11fc722b462fec98aad199a732d5021e5db3f3cc8',
        '937c6165d76de8c3eb66b2d8915e196ac58cf42a7c917b03e64f9782c0b5387a'),
    2: ('05d7b8e37f5eaa686f05d23a3be02f19bbf030c45e8f7690413d605d22b0b4d3',
        'c6267b6327e2301003d3b1f17ac025a7f5a2a5711b6044544cd648458941501a'),
    3: ('ffedf32e3e488a2aa12bcb225c3b31ddaea990936b68e515a599c9ed4f1e47f9',
        '37f438018179cfc8d298b85001c4c154dbbcac4c7926d9f1769080ead6322713'),
    4: ('f1548a20ce65a47447577f14e935dc7fe8e60480e71daf08316de47d5f8991c8',
        '806a3d0b3a026ca7a6b81c2a9d885770a06836df40419ed71fd894a3d070270a'),
}


def preserve_game_bundles(chosen):
    for typ, (archive, patched) in GAME_BUNDLES.items():
        key = ('/Areas/H5/Scripts/bundle.js', typ)
        if chosen.get(key, {}).get('sha256') != archive or hashlib.sha256(body(archive) or b'').hexdigest() != archive:
            raise ValueError(f'unrecognized H5 capture for type{typ}')
        target = TYPED / f'type{typ}/Scripts/bundle.js'
        if hashlib.sha256(target.read_bytes()).hexdigest() != patched:
            raise ValueError(f'review local H5 bundle changes for type{typ}')
        del chosen[key]

def body(sha):
    fp = CAP / 'bodies' / sha
    return fp.read_bytes() if fp.exists() else None

def main():
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    from precheck_guard import require_guard
    require_guard()
    entries = []
    for line in (CAP/'index.jsonl').read_text(encoding='utf-8', errors='ignore').splitlines():
        try: x = json.loads(line)
        except Exception: continue
        if x.get('kind') != 'response' or x.get('status') != 200 or not x.get('sha256'): continue
        entries.append(x)
    # 每个 path/type 保留最后一个可读 body
    chosen = {}
    for x in entries:
        p = urllib.parse.urlsplit(x['url']).path
        host = urllib.parse.urlsplit(x['url']).netloc
        gid = host.split('f2')[0] if 'f2.' in host else ''
        typ = TYPE_BY_PREFIX.get(gid, 0)
        key = (p, typ)
        chosen[key] = x
    preserve_game_bundles(chosen)
    copied = []
    for (p, typ), x in sorted(chosen.items()):
        if not p.startswith('/Areas/H5/'):
            continue
        rel = p[len('/Areas/H5/'):]
        if Path(rel).is_absolute() or '..' in Path(rel).parts:
            raise ValueError('unsafe H5 asset path')
        data = body(x['sha256'])
        if not data: continue
        if rel in ('Scripts/bundle.js', 'Styles/default.css'):
            fp = TYPED / ('type%d' % typ if typ else 'common') / rel
        else:
            fp = H5 / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_bytes(data)
        copied.append((str(fp.relative_to(ROOT)), len(data), typ))
    # 原始页面壳
    page_specs = {
        'login.html': '22c6fc0559d6fee952be8e5b4894aee0ef390abb759d02849488464321b796f8',
        'agreement.html': 'ed7c12b51bb489679818fdd55c675adb6078b4af535bca3b4f8579bb63fee4ca',
        'index.html': 'b11734cfeb125f1bf5f0b14a3fd43c2882e502c26ddfc7fdc8fe1d9f371e2b53',
    }
    game_specs = {
        2001: '576f5e50323b41a781c2db46447bdaac0def2e17df1ac830e3491c80e00c4924',
        2002: '8db6fceaaeb4bb1e57b79aeea82257ffa6668ab1289ff8084f33865f1dd66bb1',
        2003: 'fbdc2bcb9402b096907928abb993aef9379bdcdbcc58a8d37e299797a4120f48',
        2102: '3b1077f0cef9b69a4141898c2013a025dccd4115524abcebddc68e106f981152',
        2103: 'e211359a87fe58af5212f3e005a734ca2d4cc2e2d52e068420f9a9ed9abd852c',
        2202: '0cddf644c4d0a85b5ec81740b5da66b0590a3d87e0e88bc37bcefd9815045942',
        2203: 'fb2578f251ba8441cd09f1bb7e4be85d9fb25f34bb0865c024e3236f75c414c1',
        2300: '5cbe9a75733505cfe7981654ad033f24c7540a169c9ccb340f4da6ddebfcf299',
        2301: 'c7b43cacb8b84ddc34f7c85c4354bc7aacd76f278e785eca88d1c8a4db2ad340',
    }
    PAGES.mkdir(parents=True, exist_ok=True)
    for name, sha in page_specs.items():
        data = body(sha)
        if data: (PAGES/name).write_bytes(data)
    for gid, sha in game_specs.items():
        data = body(sha)
        if data: (PAGES/('game%d.html' % gid)).write_bytes(data)
    # 页面引用重写：外层/登录/协议用 common，游戏壳按 type 分型。
    common_pages = ('login.html', 'agreement.html', 'index.html')
    for name in common_pages:
        fp = PAGES/name
        if not fp.exists(): continue
        txt = fp.read_text(encoding='utf-8', errors='ignore')
        txt = txt.replace('/Areas/H5/Scripts/bundle.js', '/_h5_assets/common/Scripts/bundle.js')
        txt = txt.replace('/Areas/H5/Styles/default.css', '/_h5_assets/common/Styles/default.css')
        if name == 'index.html':
            entry = '<script src="/_h5_assets/common/Scripts/game-entry.js"></script>'
            bundle = '<script src="/_h5_assets/common/Scripts/bundle.js'
            if entry not in txt:
                txt = txt.replace(bundle, entry + '\n    ' + bundle, 1)
            txt = txt.rstrip() + '\n'
            # A literal src triggers a browser request before Vue evaluates v-if.
            txt = re.sub(r'(<iframe v-if="show_netspeed") src="/Htmls/net-test\.html[^"]*"',
                         r'''\1 :src="'/Htmls/net-test.html'"''', txt)
            # Keep same-origin H5 logout fallback after asset rebuild.
            # Capture body still carries the original navigation host; empty it
            # only on the H5 shell so generated page and build source stay equivalent.
            txt = re.sub(r'var NAVIGATION_URL\s*=\s*"[^"]*"', 'var NAVIGATION_URL = ""', txt, count=1)
        if name == 'agreement.html':
            txt = re.sub(r'(?m)^[ \t]*var NAVIGATION_URL = "[^"]*";\n', '', txt)
            txt = re.sub(r'(do_disagree\(\) \{\n).*?(\n            \},)',
                         r'\g<1>                location.href = "/";\g<2>', txt,
                         count=1, flags=re.S)
        fp.write_text(txt, encoding='utf-8')
    for gid in game_specs:
        fp = PAGES/('game%d.html' % gid)
        if not fp.exists(): continue
        typ = TYPE_BY_PREFIX[str(gid)]
        txt = fp.read_text(encoding='utf-8', errors='ignore')
        txt = txt.replace('/Areas/H5/Scripts/bundle.js', '/_h5_assets/type%d/Scripts/bundle.js' % typ)
        txt = txt.replace('/Areas/H5/Styles/default.css', '/_h5_assets/type%d/Styles/default.css' % typ)
        fp.write_text(txt, encoding='utf-8')
    # 本地 127.0.0.1 不是可设置 document.domain 的后缀；保护后继续定义 SID/SESSIONID。
    for fp in PAGES.glob('*.html'):
        txt = fp.read_text(encoding='utf-8', errors='ignore')
        txt = re.sub(r'document\.domain\s*=\s*arr_domain\.slice\(-2\)\.join\("\."\);',
                     'try{document.domain=arr_domain.slice(-2).join(".");}catch(e){}', txt)
        fp.write_text(txt, encoding='utf-8')
    # 本地仿真适配：H5 RSA 公钥必须对应 shared/local_rsa_private.pem，
    # 否则浏览器加密后的 Info 在服务端无法解密；原始 capture 不改动。
    try:
        pub = (ROOT / 'shared/local_rsa_public.hex').read_text().strip()
        secret_fp = H5 / 'Scripts/Secret/Secret.js'
        if secret_fp.exists():
            txt = secret_fp.read_text(encoding='utf-8')
            txt = re.sub(r'const pk = "[0-9A-F]+";', 'const pk = "%s";' % pub, txt)
            secret_fp.write_text(txt, encoding='utf-8')
    except Exception:
        pass
    print(json.dumps({'assets': len(copied), 'bytes': sum(x[1] for x in copied), 'pages': len(page_specs)+len(game_specs)}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
