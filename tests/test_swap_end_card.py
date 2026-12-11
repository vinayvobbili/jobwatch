"""scripts/videos/swap_end_card.py: only the picture from the card's start on changes."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "videos"))
import swap_end_card

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


def make(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", *args], check=True)


def colour(video, second):
    return subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", str(second), "-i", str(video),
                           "-frames:v", "1", "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                          capture_output=True, check=True).stdout


def test_the_card_replaces_the_end_and_the_sound_stays(tmp_path):
    video, card, out = tmp_path / "v.mp4", tmp_path / "c.png", tmp_path / "o.mp4"
    make("-f", "lavfi", "-i", "color=red:s=64x64:d=1", "-f", "lavfi", "-i", "color=blue:s=64x64:d=1",
         "-f", "lavfi", "-i", "sine=d=2", "-filter_complex", "[0][1]concat=n=2", "-pix_fmt", "yuv420p", str(video))
    make("-f", "lavfi", "-i", "color=green:s=128x128", "-frames:v", "1", str(card))
    assert swap_end_card.swap(video, card, out) == pytest.approx(1.0, abs=0.05)
    assert colour(out, 0.5)[0] > 200 and colour(out, 1.5)[1] > 100 and colour(out, 1.5)[2] < 60
    assert [s["codec_type"] for s in swap_end_card.streams(out)] == ["video", "audio"]
