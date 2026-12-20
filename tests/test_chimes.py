"""The videos' chimes (scripts/videos/chimes.py): each is found where it is and heard as its own notes, other sound is
not taken for one, and an ending cut while it still rings is told from one that rang out."""

import importlib.util
from pathlib import Path

import pytest

CHIMES = Path(__file__).resolve().parents[1] / "scripts" / "videos" / "chimes.py"


@pytest.fixture(scope="module")
def chimes():
    pytest.importorskip("numpy")
    pytest.importorskip("slidecast")
    spec = importlib.util.spec_from_file_location("video_chimes", CHIMES)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.MATCH_RATE = module.RATE // (module.RATE // module.MATCH_RATE)  # near enough: the notes are under 4 kHz
    return module


@pytest.mark.parametrize("kind", ["bells", "chord"])
def test_each_chime_is_found_and_heard_as_its_notes(chimes, kind):
    import numpy as np

    step = chimes.RATE // chimes.MATCH_RATE

    def mono(x):
        x = x.mean(axis=1)[::step]
        return x / abs(x).max()

    up, down = mono(chimes.opening()), mono(chimes.closing(kind))
    other = np.random.default_rng(1).uniform(-1, 1, chimes.MATCH_RATE * 3)
    sound = np.concatenate([up * 0.5, other, down * 0.5])  # quieter is still the chime
    struck = chimes.strikes(kind)
    for which, want, closing in (("opening", up, False), ("closing", down, True)):
        score, at = chimes.find(sound, want, closing=closing)
        heard = chimes.pitches(sound, at, struck[which])
        assert score > 0.9
        assert all(any(chimes.heard_as(f, m) for m in notes)
                   for peaks, (_, notes) in zip(heard, struck[which], strict=True) for f in peaks), heard
    assert len(struck["opening"]) == 1  # one strike: one chime, not a run and then a chord
    assert chimes.find(other, up, closing=False)[0] < chimes.MATCH


def test_an_ending_cut_mid_ring_is_loud_and_one_rung_out_is_silent(chimes):
    rung = chimes.closing().mean(axis=1)
    cut = rung[:int(chimes.RATE * 1.2)]  # stopped while the chord still rings
    assert chimes.ending_db(rung, chimes.RATE) < chimes.ENDING_DB < chimes.ending_db(cut, chimes.RATE)
    # the closing ends soon after it dies away: no picture held on in silence (the 12/20 Short's last 4 s)
    assert chimes.sound_probe.quiet_tail(rung, chimes.TAIL_DB, chimes.RATE) <= chimes.TAIL_MOST
    last = chimes.ending_db(rung, chimes.RATE)
    assert chimes.faults(last, {"tail": 0.3, "apart": 0.0}) == []
    assert len(chimes.faults(last, {"tail": 4.0, "apart": 0.0})) == 1
    assert len(chimes.faults(last, {"tail": 0.3, "apart": 4.0})) == 1
