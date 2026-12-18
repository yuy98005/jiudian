# -*- coding: utf-8 -*-
"""一次性 RSA / sim 夹具统一入口（RIZ-1528）。

干净 `git archive` 导出不含 `shared/local_rsa_*.pem`（gitignore 的开发密钥）。
预检 harness、测试隔离和各验证驱动都调用本模块，不再各自生成密钥或替换 webroot。

公钥替换保留两种打包写法：内联 `RSAKeyPair(...)`，以及先赋给变量再传入
（H5 `const pk`，RIZ-1491）。只替换前者时 H5 登录入口会停在登录页。

约束：
- 不写仓库 `shared/`、`daxin-*/webroot/`；产物只在私有目录。
- 私钥只落在夹具目录（0600）。`ensure_local_rsa_key.py` 是唯一会写仓库
  gitignore 密钥的显式开发入口，测试和预检不调用它。
- 依赖缺失时直接 RuntimeError 并点名缺失路径，禁止静默回落静态 mock。
"""
import atexit
import hashlib
import json
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / 'shared'
ISOLATED_ROOT = Path('/opt/ops/tmp/daxin-state-isolation')

SERVER_DIRS = {
    'admin': 'daxin-frontend',
    'frontend': 'daxin-frontend',
    'agent': 'daxin-agent',
    'member': 'daxin-member',
}

# 与集成线 tools/local_sim_harness.py 的跨目录清单一致。sim.py 用
# os.path.join(BASE, '..', ...) 读这些目录；缺一个时 mock_api 会吞异常回落静态 mock。
FIXTURE_DEPENDENCIES = (
    'docs/data',
    'daxin-agent/mock',
    'daxin-agent/webroot/game-assets',
    # sim._operator_seed_file 按运行端在 daxin-frontend / daxin-agent 之间选择目录，
    # 字面量扫描看不到管理端。测试进程改加载夹具 sim 后，缺这份 mock 会把管理端目录读成空。
    'daxin-frontend/mock',
    'daxin-member/mock',
)
FIXTURE_REQUIRED_FILES = ('docs/data/game-catalog.json',)
SIM_RESOURCES = FIXTURE_REQUIRED_FILES + tuple(
    f'{folder}/webroot/Htmls/net-test.html' for folder in sorted(set(SERVER_DIRS.values())))

SHARED_BLOCKED = {'__pycache__', 'state.json', 'bets.json',
                  'local_rsa_private.pem', 'local_rsa_public.hex'}

RSA_MODULUS_HEX_CHARS = 512
RSA_HEX_RE = re.compile(rb'[0-9a-fA-F]{%d}' % RSA_MODULUS_HEX_CHARS)
RSA_INLINE_RE = re.compile(rb'(RSAKeyPair\([^)]*?)[0-9a-fA-F]{%d}' % RSA_MODULUS_HEX_CHARS)
RSA_ASSIGN_RE = re.compile(
    rb'((?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*["\'])[0-9a-fA-F]{%d}' % RSA_MODULUS_HEX_CHARS)
RSA_CALL_RE = re.compile(rb'RSAKeyPair\(([^)]*)\)')
LOGIN_ENTRY_SCRIPTS = {
    'admin': ('Scripts/app.js',),
    'frontend': ('Scripts/app.js',),
    'agent': ('Scripts/app.js',),
    'member': ('Scripts/app.js', 'Areas/H5/Scripts/Secret/Secret.js'),
}

_CACHE = {}
_TEMP_ROOTS = []


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as fp:
        for chunk in iter(lambda: fp.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def verify_resources(root, required=None):
    """Check pinned inputs even in git archive exports without .git."""
    root = Path(root).resolve()
    manifest = root / 'tools/fixture-sha256.json'
    if manifest.resolve() != manifest:
        raise RuntimeError(f'redirected resource manifest: {manifest}')
    hashes = json.loads(manifest.read_text(encoding='utf-8'))
    if required is None:
        required = set(SIM_RESOURCES) | set(hashes)
        required.update(str(p.relative_to(root)) for p in (root / 'tests/references').rglob('*')
                        if p.is_file())
    for name in sorted(required):
        path = root / name
        expected = hashes.get(name)
        if not expected or not path.is_relative_to(root) or path.resolve() != path or not path.is_file():
            raise RuntimeError(f'missing or redirected resource {name} from {manifest} sha256={expected}')
        if _sha256_file(path) != expected:
            raise RuntimeError(f'resource differs: {name} from {manifest} sha256={expected}')


def _remove_tree(path):
    shutil.rmtree(str(path), ignore_errors=True)


def _cleanup():
    while _TEMP_ROOTS:
        _remove_tree(_TEMP_ROOTS.pop())


atexit.register(_cleanup)


def _modulus_bytes(modulus):
    if isinstance(modulus, str):
        modulus = modulus.strip().encode('ascii')
    else:
        modulus = bytes(modulus).strip()
    if not re.fullmatch(rb'[0-9A-Fa-f]{512}', modulus):
        raise RuntimeError('ephemeral RSA fixture modulus is invalid')
    return modulus


def generate_keypair(shared_dir):
    """在 shared_dir 生成一次性密钥对；已存在则原样复用。

    返回 (private_path, public_hex_path, modulus)。modulus 为大写十六进制。
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    shared_dir = Path(shared_dir)
    shared_dir.mkdir(parents=True, exist_ok=True)
    private = shared_dir / 'local_rsa_private.pem'
    public = shared_dir / 'local_rsa_public.hex'
    if private.is_file() and public.is_file():
        modulus = public.read_text(encoding='utf-8').strip()
        if not re.fullmatch(r'[0-9A-Fa-f]{512}', modulus):
            raise RuntimeError('ephemeral RSA fixture has an invalid public key: %s' % public)
        return private, public, modulus.upper()

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ))
    private.chmod(0o600)
    modulus = format(key.public_key().public_numbers().n, 'X')
    public.write_text(modulus + '\n', encoding='utf-8')
    return private, public, modulus


def copy_shared(fixture_root):
    """复制 shared/ 到夹具根目录并生成一次性密钥；已复制则复用。"""
    fixture_root = Path(fixture_root)
    shared_dst = fixture_root / 'shared'
    if not shared_dst.exists():
        shutil.copytree(SHARED, shared_dst,
                        ignore=lambda _d, names: {n for n in names if n in SHARED_BLOCKED})
        sim_py = shared_dst / 'sim.py'
        body = sim_py.read_text(encoding='utf-8')
        body = body.replace('/opt/ops/secrets/daxin.env',
                            str(fixture_root / 'no-host-secrets.env'))
        sim_py.write_text(body, encoding='utf-8')
    private, public, modulus = generate_keypair(shared_dst)
    return {'shared': shared_dst, 'private_pem': private,
            'public_hex': public, 'modulus': modulus}


def copy_dependencies(fixture_root, dependencies=FIXTURE_DEPENDENCIES,
                      required_files=FIXTURE_REQUIRED_FILES, root=None):
    """复制并校验 sim 的跨目录依赖；缺失、空目录或内容不符直接点名失败。"""
    fixture_root = Path(fixture_root)
    root = Path(root) if root is not None else ROOT
    missing = []
    for rel in dependencies:
        source = root / rel
        if not source.exists() or not any(source.iterdir() if source.is_dir() else [source]):
            missing.append(rel + (' (empty)' if source.exists() else ''))
            continue
        target = fixture_root / rel
        if not target.exists():
            shutil.copytree(source, target, ignore=shutil.ignore_patterns('__pycache__'))
    for rel in required_files:
        source = root / rel
        target = fixture_root / rel
        if not source.is_file() or not target.is_file():
            missing.append(rel)
        elif _sha256_file(source) != _sha256_file(target):
            raise RuntimeError('ephemeral sim fixture dependency differs from source: %s' % rel)
    if missing:
        raise RuntimeError('ephemeral sim fixture is missing dependencies: %s'
                           % ', '.join(sorted(set(missing))))
    verify_resources(root, SIM_RESOURCES)
    catalog = fixture_root / 'docs/data/game-catalog.json'
    try:
        families = json.loads(catalog.read_text(encoding='utf-8')).get('families')
    except Exception as exc:
        raise RuntimeError('ephemeral sim fixture catalog is unreadable: %s' % exc)
    if not families:
        raise RuntimeError('ephemeral sim fixture catalog has no families')


def replace_rsa_modulus(data, modulus):
    """把脚本里打包的公钥换成一次性夹具公钥，返回 (body, 逐写法计数)。"""
    modulus = _modulus_bytes(modulus)
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError('RSA script body must be bytes')
    body, inline = RSA_INLINE_RE.subn(lambda match: match[1] + modulus, bytes(data))
    key_names = set()
    for args in RSA_CALL_RE.findall(body):
        key_names.update(re.findall(rb'[A-Za-z_$][\w$]*', args))
    counts = {'inline': inline, 'variable': 0}

    def bind_variable(match):
        if match[2] not in key_names:
            return match[0]
        counts['variable'] += 1
        return match[1] + modulus

    return RSA_ASSIGN_RE.sub(bind_variable, body), counts


def stale_rsa_moduli(data, modulus):
    modulus = _modulus_bytes(modulus)
    return [item for item in RSA_HEX_RE.findall(data) if item.lower() != modulus.lower()]


def assert_fixture_modulus(where, data, modulus):
    stale = stale_rsa_moduli(data, modulus)
    if stale:
        raise RuntimeError('%s still carries a non-fixture RSA modulus (%d occurrences)'
                           % (where, len(stale)))


def patch_webroot(webroot_dir, modulus):
    """替换 webroot 内全部打包公钥。返回 {相对路径: 计数}。"""
    webroot_dir = Path(webroot_dir)
    if not webroot_dir.is_dir():
        raise RuntimeError('ephemeral sim fixture has no webroot to patch: %s' % webroot_dir)
    modulus = _modulus_bytes(modulus)
    replaced = {}
    total = 0
    for script in sorted(webroot_dir.rglob('*.js')):
        data = script.read_bytes()
        if not RSA_HEX_RE.search(data):
            continue
        body, counts = replace_rsa_modulus(data, modulus)
        rel = script.relative_to(webroot_dir).as_posix()
        assert_fixture_modulus('ephemeral sim fixture %s' % rel, body, modulus)
        script.write_bytes(body)
        replaced[rel] = counts
        total += counts['inline'] + counts['variable']
    if not total:
        raise RuntimeError('ephemeral sim fixture has no RSA public key to replace')
    return replaced


def replace_webroot_rsa(webroot_dir, modulus):
    """替换 webroot 公钥并返回替换次数。没有可替换公钥时直接失败。"""
    replaced = patch_webroot(webroot_dir, modulus)
    return sum(counts['inline'] + counts['variable'] for counts in replaced.values())


def bundled_key_entry_scripts(end, server_dirs=None, root=None):
    """仓库里该端登录入口脚本中确实带打包公钥的相对路径。"""
    end = str(end).lower()
    server_dirs = server_dirs or SERVER_DIRS
    root = Path(root) if root is not None else ROOT
    webroot = root / server_dirs[end] / 'webroot'
    found = []
    for rel in LOGIN_ENTRY_SCRIPTS.get(end, ()):
        script = webroot / rel
        if script.is_file() and RSA_HEX_RE.search(script.read_bytes()):
            found.append(rel)
    return found


def write_rsa_fixture_manifest(fixture_root, end, modulus, replaced):
    modulus = _modulus_bytes(modulus)
    path = Path(fixture_root) / 'rsa-fixture.json'
    try:
        manifest = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        manifest = {'modulus_sha256': hashlib.sha256(modulus).hexdigest(),
                    'modulus_hex_chars': len(modulus), 'ends': {}}
    manifest.setdefault('ends', {}).setdefault(end, {})['replaced'] = replaced
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True) + '\n',
                    encoding='utf-8')


def verify_served_rsa_fixture(end, url, fixture_root, server_dirs=None):
    """启动后按登录入口取回脚本，确认服务出去的字节就是夹具公钥。"""
    end = str(end).lower()
    server_dirs = server_dirs or SERVER_DIRS
    fixture_root = Path(fixture_root)
    modulus = (fixture_root / 'shared/local_rsa_public.hex').read_bytes().strip()
    manifest_path = fixture_root / 'rsa-fixture.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    served = manifest.setdefault('ends', {}).setdefault(end, {}).setdefault('served', {})
    for rel in LOGIN_ENTRY_SCRIPTS.get(end, ()):
        if not (fixture_root / server_dirs[end] / 'webroot' / rel).is_file():
            continue
        request = urllib.request.Request(url.rstrip('/') + '/' + rel)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                status, body = response.status, response.read()
        except urllib.error.HTTPError as exc:
            status, body = exc.code, b''
        served[rel] = {'http_status': status, 'sha256': hashlib.sha256(body).hexdigest()}
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True) + '\n',
            encoding='utf-8')
        if status != 200:
            raise RuntimeError('ephemeral sim fixture login entry not served: %s/%s (HTTP %s)'
                               % (end, rel, status))
        assert_fixture_modulus('served %s/%s' % (end, rel), body, modulus)


def build_fixture(parent=None, prefix='sim-fixture-', keep=False):
    """在私有目录构建完整夹具（shared + 密钥 + 依赖），返回路径字典。"""
    parent = Path(parent) if parent is not None else ISOLATED_ROOT
    parent.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix=prefix, dir=str(parent)))
    if not keep:
        _TEMP_ROOTS.append(root)
    copy_dependencies(root)
    info = copy_shared(root)
    info['root'] = root
    return info


def ensure_fixture(parent=None, prefix='sim-fixture-'):
    """进程内缓存的夹具入口；同进程重复调用返回同一套密钥。"""
    key = (str(parent or ISOLATED_ROOT), prefix)
    if key not in _CACHE:
        _CACHE[key] = build_fixture(parent=parent, prefix=prefix)
    return _CACHE[key]


def prepare_end_fixture(end, fixture_root, server_dirs=None, root=None):
    """复制被启动端目录到夹具并换成一次性公钥，返回可启动的端目录。

    端目录每次重抄，公钥替换和 server.py 改写每次重做（两者都幂等）。
    """
    end = str(end).lower()
    server_dirs = server_dirs or SERVER_DIRS
    if end not in server_dirs:
        raise KeyError('unknown local sim end: %r' % end)
    root = Path(root) if root is not None else ROOT
    fixture_root = Path(fixture_root)
    fixture_root.mkdir(parents=True, exist_ok=True)
    verify_resources(root, SIM_RESOURCES)
    shared = copy_shared(fixture_root)
    source = root / server_dirs[end]
    target = fixture_root / server_dirs[end]
    if not (source / 'server.py').is_file():
        raise RuntimeError('missing server.py: %s' % source)
    shutil.copytree(source, target, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('__pycache__'))
    modulus = (fixture_root / 'shared/local_rsa_public.hex').read_bytes().strip()
    replaced = patch_webroot(target / 'webroot', modulus)
    unreplaced = [rel for rel in bundled_key_entry_scripts(end, server_dirs, root)
                  if rel not in replaced]
    if unreplaced:
        raise RuntimeError('ephemeral sim fixture login entry keeps bundled RSA key: %s'
                           % ', '.join(unreplaced))
    write_rsa_fixture_manifest(fixture_root, end, modulus, replaced)
    server_py = target / 'server.py'
    body = server_py.read_text(encoding='utf-8')
    body = body.replace('/opt/ops/tmp/mock-404.log', str(fixture_root / 'mock-404.log'))
    server_py.write_text(body, encoding='utf-8')
    copy_dependencies(fixture_root, root=root)
    shared['root'] = fixture_root
    return target


def copy_webroot(fixture_root=None, dest=None, source=None):
    """复制 webroot 到私有目录并换成一次性公钥，供浏览器/静态断言使用。"""
    fixture_root = Path(fixture_root) if fixture_root is not None else ensure_fixture()['root']
    source = Path(source) if source is not None else ROOT / 'daxin-frontend' / 'webroot'
    if not source.is_dir():
        raise RuntimeError('ephemeral sim fixture is missing webroot: %s' % source)
    dest = Path(dest) if dest is not None else fixture_root / 'webroot-copy'
    if dest.exists():
        shutil.rmtree(str(dest))
    shutil.copytree(source, dest, ignore=shutil.ignore_patterns('__pycache__'))
    modulus = (fixture_root / 'shared' / 'local_rsa_public.hex').read_text(encoding='utf-8').strip()
    replace_webroot_rsa(dest, modulus)
    return dest
