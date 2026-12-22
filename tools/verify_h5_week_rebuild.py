"""Check the guarded H5 export against the checked-in, locally patched assets."""
import hashlib
import sys
from pathlib import Path


def check_export(export):
    root = Path(__file__).resolve().parents[1]
    if export.resolve() == root:
        raise ValueError('supply the independent guarded build output')
    for family in range(1, 5):
        rel = Path(f'daxin-member/webroot/_h5_assets/type{family}/Scripts/bundle.js')
        source = (root / rel).read_bytes()
        output = (export / rel).read_bytes()
        if b'weekStatFilter' not in source or source != output:
            raise ValueError(f'weekly report bundle changed during rebuild: {rel}')
        print(family, hashlib.sha256(output).hexdigest())


if __name__ == '__main__':
    check_export(Path(sys.argv[1]))
