#!/usr/bin/env python3
"""生成本地仿真 RSA 开发密钥。

这些文件只用于本地 sim 加解密契约测试，不属于生产密钥，不提交进 git。
重复执行不会覆盖已有密钥，避免本地 webroot 公钥失配。
"""
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / 'shared' / 'local_rsa_private.pem'
PUBLIC = ROOT / 'shared' / 'local_rsa_public.hex'


def main():
    if PRIVATE.exists() and PUBLIC.exists():
        print('local RSA development key already exists')
        return
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    PRIVATE.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ))
    PRIVATE.chmod(0o600)
    numbers = key.public_key().public_numbers()
    PUBLIC.write_text(format(numbers.n, 'x'))
    print('generated local RSA development key')


if __name__ == '__main__':
    main()
