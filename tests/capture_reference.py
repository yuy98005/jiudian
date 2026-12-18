"""Read only the committed, redacted projections from this export."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from sim_ephemeral_fixture import verify_resources  # noqa: E402

MAIN_EVIDENCE = ROOT / 'tests/references'
verify_resources(ROOT)


def reference_path(*parts):
    path = MAIN_EVIDENCE.joinpath(*parts)
    if not path.resolve().is_relative_to(MAIN_EVIDENCE) or not path.exists():
        raise FileNotFoundError(f'missing local reference: {path}')
    return path


evidence_path = reference_path
