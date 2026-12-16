#!/usr/bin/env python3
"""生成本地仿真 RSA 开发密钥。

这些文件只用于本地 sim 加解密契约测试，不属于生产密钥，不提交进 git。
重复执行不会覆盖已有密钥，避免本地 webroot 公钥失配。
密钥生成统一走 tools/sim_ephemeral_fixture.py（RIZ-1528）。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))

import sim_ephemeral_fixture  # noqa: E402

PRIVATE = ROOT / 'shared' / 'local_rsa_private.pem'
PUBLIC = ROOT / 'shared' / 'local_rsa_public.hex'


def main():
    if PRIVATE.exists() and PUBLIC.exists():
        print('local RSA development key already exists')
        return
    sim_ephemeral_fixture.generate_keypair(ROOT / 'shared')
    print('generated local RSA development key')


if __name__ == '__main__':
    main()
