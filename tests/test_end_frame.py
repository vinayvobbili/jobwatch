"""scripts/videos/end_frame.py: a remix that ends on a card missing its details is told from one that ends on it."""

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

END_FRAME = Path(__file__).resolve().parents[1] / "scripts" / "videos" / "end_frame.py"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_card_without_its_lines_is_not_the_original_ending(tmp_path):
    pytest.importorskip("numpy")
    spec = importlib.util.spec_from_file_location("end_frame", END_FRAME)
    end_frame = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(end_frame)

    def card(name: str, lines: bool) -> Path:  # a dark card; the full one has a headline and a row of chips on it
        boxes = ",drawbox=x=200:y=900:w=680:h=120:c=white:t=fill,drawbox=x=150:y=1100:w=780:h=70:c=violet:t=fill"
        out = tmp_path / name
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=c=0x1d1640:s=1080x1920:r=10:d=1", "-vf", "format=yuv420p" + (boxes if lines else ""),
                        str(out)], check=True)
        return out

    full, bare = card("full.mp4", True), card("bare.mp4", False)
    assert end_frame.same_ending(card("again.mp4", True), full) < 1.0
    with pytest.raises(SystemExit):
        end_frame.same_ending(bare, full)
