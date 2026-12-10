"""The videos' check for the grey strip a recording sometimes has along its bottom (scripts/videos/band.py)."""

import importlib.util
from pathlib import Path

BAND = Path(__file__).resolve().parents[1] / "scripts" / "videos" / "band.py"


def test_only_a_flat_neutral_grey_strip_counts_as_the_padding():
    spec = importlib.util.spec_from_file_location("band_under_test", BAND)
    band = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(band)
    assert band.banded(bytes([128, 128, 128]) * 12)
    assert not band.banded(bytes([244, 243, 255]) * 12)  # the page's own light background
    assert not band.banded(bytes([14, 13, 31]) * 12)  # the dark cards
    assert not band.banded(bytes([128, 128, 128]) * 11 + bytes([90, 60, 200]))  # something drawn in the strip
    assert not band.banded(bytes([118, 120, 134]) * 12)  # a dialog's dimmed, tinted backdrop
