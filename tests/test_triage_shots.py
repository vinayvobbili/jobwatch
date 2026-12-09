"""scripts/triage_shots.py: the window sizes it takes. Its shots and verdict check need a browser and a seeded demo, so
they are run by hand (see the script's docstring)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
triage_shots = pytest.importorskip("triage_shots")  # needs Playwright installed


def test_a_size_is_width_by_height():
    assert triage_shots.size("1280x800") == (1280, 800)
    assert triage_shots.size("1600X1000") == (1600, 1000)
    with pytest.raises(ValueError):
        triage_shots.size("wide")
