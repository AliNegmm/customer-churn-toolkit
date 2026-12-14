import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples"))


@pytest.fixture
def root() -> Path:
    return ROOT


@pytest.fixture
def bank_csv(tmp_path) -> Path:
    """A small synthetic bank file with different column names from the telecom demo."""
    from make_bank_data import make

    path = tmp_path / "bank.csv"
    make(n=2500, seed=3).to_csv(path, index=False)
    return path
