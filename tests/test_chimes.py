"""The videos' chimes (scripts/videos/chimes.py): the opening one rises, the closing one falls, and a finished sound
missing either is told apart."""

import importlib.util
from pathlib import Path

import pytest

CHIMES = Path(__file__).resolve().parents[1] / "scripts" / "videos" / "chimes.py"


def test_each_chime_is_found_where_it_is_and_heard_going_its_way():
    numpy = pytest.importorskip("numpy")
    pytest.importorskip("slidecast")
    spec = importlib.util.spec_from_file_location("video_chimes", CHIMES)
    chimes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(chimes)
    step = chimes.RATE // chimes.MATCH_RATE  # near enough to the check's rate: the notes are well under 4 kHz
    rate = chimes.MATCH_RATE = chimes.RATE // step
    up = chimes.opening().mean(axis=1)[::step]
    down = chimes.closing().mean(axis=1)[::step]
    up, down = up / abs(up).max(), down / abs(down).max()
    other = numpy.random.default_rng(1).uniform(-1, 1, int(rate * 3))
    sound = numpy.concatenate([up * 0.5, other, down * 0.5])  # quieter is still the chime

    for want, notes, closing in ((up, chimes.UP, False), (down, chimes.DOWN, True)):
        score, at = chimes.find(sound, want, closing=closing)
        heard = chimes.pitches(sound, at, chimes.GAP)
        assert score > 0.9 and all(chimes.heard_as(hz, note) for hz, note in zip(heard, notes, strict=True)), heard
        assert not all(chimes.heard_as(hz, note) for hz, note in zip(heard, notes[::-1], strict=True))  # not reversed
    assert chimes.find(other, up, closing=False)[0] < chimes.MATCH
