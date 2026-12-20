"""Shorts 2 to 5 (scripts/videos/short_score.py, short_resume.py, short_prep.py, short_pip.py): each opens
with its hook, the beats keep the order of the story, every beat has the words and pictures the build asks for, and each
stays under 40 seconds. Nothing here opens a browser or speaks."""

import sys
from pathlib import Path

import pytest

VIDEOS = Path(__file__).resolve().parents[1] / "scripts" / "videos"
SHORTS = ("short_score", "short_resume", "short_prep", "short_pip", "short_queue",
          "short_applications", "short_referrals", "short_comps", "short_company")


@pytest.fixture
def modules():
    pytest.importorskip("playwright")
    pytest.importorskip("slidecast")  # the video extra: not in CI's environment
    sys.path.insert(0, str(VIDEOS))
    try:
        import importlib

        yield [importlib.import_module(name) for name in SHORTS]
    finally:
        sys.path.remove(str(VIDEOS))


def test_every_short_has_a_hook_then_its_beats_with_words_and_pictures(modules):
    for short in modules:
        keys = list(short.SECONDS)
        assert keys[0] == "hook"
        assert set(short.NARRATION) == {*keys, "end"}
        assert set(short.HEADLINES) == set(short.POSES) == set(keys)
        assert all(short.stickers(key) for key in keys)
        assert "jobwatch" not in short.NARRATION["hook"]  # the pain first, the name after
        assert "With jobwatch" in short.NARRATION[keys[1]]


def test_beats_run_back_to_back_and_stay_under_forty_seconds(modules):
    for short in modules:
        keys = list(short.SECONDS)
        marks = {"beats": [{"key": k, "focus": "page", "start": 10 * i, "end": 10 * i + short.SECONDS[k]}
                           for i, k in enumerate(keys)],
                 "boxes": [{"name": name, "at": 0, "box": {"x": 1, "y": 2, "width": 3, "height": 4}}
                           for rings in short.SPEC.rings.values() for name, *_ in rings]}
        spoken = {k: len(text.split()) / 2.6 for k, text in short.NARRATION.items()}
        import short_build

        beats, total = short_build.plan(short.SPEC, marks, spoken)
        assert [b.start for b in beats[1:]] == pytest.approx([sum(b.seconds for b in beats[:i])
                                                              for i in range(1, len(beats))])
        assert all(b.seconds >= spoken[b.key] for b in beats)
        assert total + max(short_build.END_FLOOR, spoken["end"] + 0.9) <= 40
