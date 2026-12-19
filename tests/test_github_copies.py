"""scripts/videos/github_copies.py: the copies attached on GitHub fit its limit and never replace an original."""

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "videos" / "github_copies.py"


@pytest.fixture
def copies():
    spec = importlib.util.spec_from_file_location("github_copies", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_bit_rate_fits_the_limit(copies):
    seconds = 150
    total = (copies.video_kbps(seconds) + copies.AUDIO_KBPS) * 1000 * seconds / 8
    assert total < copies.LIMIT < 10_000_000


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_a_thumbnail_is_the_first_frame_and_the_length_and_sound_stay(copies, tmp_path):
    def ffmpeg(*args):
        return subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", *args], capture_output=True, check=True)

    source = tmp_path / "a.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=blue:s=320x180:r=25:d=2", "-f", "lavfi", "-i", "sine=duration=2",
           "-pix_fmt", "yuv420p", str(source))
    ffmpeg("-f", "lavfi", "-i", "color=red:s=160x90", "-frames:v", "1", str(tmp_path / "a.jpg"))
    out = copies.copy_for_github(source, tmp_path / "out", thumbs=tmp_path)

    def pixel(at):  # the colour of the bottom right corner, which the small thumbnail only reaches once scaled up
        return ffmpeg("-ss", at, "-i", str(out), "-frames:v", "1", "-vf", "crop=2:2:318:178,scale=1:1",
                      "-f", "rawvideo", "-pix_fmt", "rgb24", "-").stdout

    first, later = pixel("0"), pixel("1")
    assert first[0] > 200 > first[2] and later[2] > 200 > later[0]
    assert abs(copies.duration(out) - copies.duration(source)) < 0.1
    streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0",
                              str(out)], capture_output=True, text=True, check=True).stdout.split()
    assert streams == ["video", "audio"]


def test_new_uploads_replace_the_old_ones_everywhere_or_not_at_all(tmp_path):
    spec = importlib.util.spec_from_file_location("swap_uploads", SCRIPT.with_name("swap_uploads.py"))
    uploads = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(uploads)
    (tmp_path / "docs" / "guide").mkdir(parents=True)
    (tmp_path / "jobwatch" / "data").mkdir(parents=True)
    for name in ("README.md", "docs/guide/a.md", "jobwatch/data/videos.json"):
        (tmp_path / name).write_text("see user-attachments/assets/aaa ")
    with pytest.raises(SystemExit):
        uploads.swap([("aaa", "bbb"), ("typo", "ccc")], tmp_path)
    assert "aaa" in (tmp_path / "README.md").read_text()
    assert len(uploads.swap([("aaa", "bbb")], tmp_path)) == 3
    assert (tmp_path / "docs" / "guide" / "a.md").read_text() == "see user-attachments/assets/bbb "

    (tmp_path / "jobwatch/data/videos.json").write_text('[{"github": "user-attachments/assets/bbb"}]')
    assert uploads.in_order("user-attachments/assets/ddd\n", tmp_path) == [("bbb", "ddd")]
    with pytest.raises(SystemExit):  # an upload that didn't finish
        uploads.in_order("", tmp_path)


def test_a_small_video_is_copied_and_an_original_is_never_written_over(copies, tmp_path):
    source = tmp_path / "a.mp4"
    source.write_bytes(b"x" * 100)
    assert copies.copy_for_github(source, tmp_path / "out").read_bytes() == source.read_bytes()
    with pytest.raises(SystemExit):
        copies.copy_for_github(source, tmp_path)
    assert source.read_bytes() == b"x" * 100
    ours = source.rename(tmp_path / "jobwatch-demo.mp4")  # ours go up under their titles, which the player shows
    assert copies.copy_for_github(ours, tmp_path / "out").name == "Full-tour.mp4"
