import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts" / "videos"))

import review_frames  # noqa: E402


def test_plan_drops_ticks_next_to_cuts():
    got = review_frames.plan([5.2], 12.0, 5.0)
    assert got == [(0.0, "tick"), (5.2, "cut"), (10.0, "tick")]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_extract_finds_the_cut(tmp_path):
    video = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=red:s=320x180:d=2", "-f", "lavfi",
                    "-i", "color=c=blue:s=320x180:d=2", "-filter_complex", "[0][1]concat=n=2:v=1:a=0",
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    frames = review_frames.extract(video, tmp_path / "out", every=10)
    assert any("cut" in f.name for f in frames)
    with pytest.raises(SystemExit):
        review_frames.extract(video, tmp_path / "out")
