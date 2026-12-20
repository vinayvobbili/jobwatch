"""scripts/videos/remix.py: the bed ducks under the spoken lines only, on the reel's clock."""

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REMIX = Path(__file__).resolve().parents[1] / "scripts" / "videos" / "remix.py"


def tone(path: Path, seconds: float, hz: int) -> None:
    source = f"sine=frequency={hz}:duration={seconds}" if hz else f"anullsrc=r=24000:cl=mono:d={seconds}"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", source, "-t", str(seconds),
                    str(path)], check=True)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_only_spoken_lines_count_from_where_their_segment_starts(tmp_path):
    pytest.importorskip("numpy")
    spec = importlib.util.spec_from_file_location("remix", REMIX)
    remix = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(remix)
    for name, segment, line, hz in (("s001", 2.0, 2.0, 0), ("s002", 3.0, 1.5, 440)):
        tone(tmp_path / f"{name}.mkv", segment, 0)
        tone(tmp_path / f"{name}.wav", line, hz)
    found = remix.spans(sorted(tmp_path.glob("*.mkv")))
    sys.modules.pop("music", None)
    assert len(found) == 1 and found[0] == pytest.approx((2.0, 3.5), abs=0.05)
    # --levels measures the bed at full level only in the pauses, less the duck's ramps around each line
    pauses = remix.mix_levels.pauses([(3.0, 5.0), (5.5, 6.0), (9.0, 10.0)], 0.5, 12.0)
    assert pauses == [(0.5, 2.75), (6.6, 8.75), (10.6, 12.0)]
