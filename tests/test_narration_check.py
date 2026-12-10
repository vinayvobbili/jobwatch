"""The build's check that a video says what its script says (scripts/videos/narration_check.py)."""

import importlib.util
import sys
from pathlib import Path

import pytest

VIDEOS = Path(__file__).resolve().parents[1] / "scripts" / "videos"


@pytest.fixture(scope="module")
def check():
    sys.path.insert(0, str(VIDEOS))
    spec = importlib.util.spec_from_file_location("narration_check", VIDEOS / "narration_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    yield module
    sys.path.remove(str(VIDEOS))


LONG = " ".join(["word"] * 90)


def test_a_long_line_with_a_short_clip_of_audio_fails_and_a_cut_off_line_fails(check):
    assert check.length_problems(["", LONG], [0.0, 33.0], [3.0, 34.0]) == []
    assert check.length_problems([LONG], [2.4], [24.0])  # another line's audio stood in
    assert check.length_problems([LONG], [33.0], [20.0])  # the segment ends before the voice does


def test_another_lines_words_are_not_heard_as_this_one(check):
    line = "On the company's own form, the extension needs one press: Fill this application."
    assert check.heard_share(line, "On the company's own form the extension needs 1 press, fill this application") > .9
    assert check.heard_share(line, "To apply to a job, click apply.") < check.HEARD
    assert check.heard_share("Meet jobwatch.", "Meet Job Watch.") == 1.0
