"""The videos' music (scripts/videos/music.py): a render never goes silent without being asked."""

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

MUSIC = Path(__file__).resolve().parents[1] / "scripts" / "videos" / "music.py"


@pytest.fixture(scope="module")
def music():
    spec = importlib.util.spec_from_file_location("music", MUSIC)
    module = importlib.util.module_from_spec(spec)
    sys.modules["music"] = module
    spec.loader.exec_module(module)
    yield module
    sys.modules.pop("music", None)


def fill(folder: Path, music) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name in music.FILES:
        (folder / name).write_bytes(b"x")
    return folder


def test_an_explicit_folder_without_the_files_is_an_error_naming_them(music, tmp_path):
    (tmp_path / "music_bed.wav").write_bytes(b"x")
    with pytest.raises(SystemExit) as stop:
        music.music_dir(tmp_path)
    assert "intro_sting.wav" in str(stop.value) and "--no-music" in str(stop.value)


def test_the_first_folder_that_has_the_set_is_used_and_nothing_is_composed(music, tmp_path):
    ready = fill(tmp_path / "ready", music)
    made = []
    found = music.music_dir(None, make=made.append, candidates=(tmp_path / "none", ready))
    assert found == ready and not made


def test_a_missing_set_is_composed_into_the_last_folder_or_fails_loudly(music, tmp_path):
    target = tmp_path / "cache"
    found = music.music_dir(None, make=lambda folder: fill(folder, music), candidates=(tmp_path / "none", target))
    assert found == target
    with pytest.raises(SystemExit):
        music.music_dir(None, make=lambda folder: None, candidates=(tmp_path / "none", tmp_path / "empty"))


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_silent_opening_fails_the_check_and_a_chime_passes(music, tmp_path):
    def clip(name: str, source: str) -> Path:
        out = tmp_path / name
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", source, "-t", "4", str(out)], check=True)
        return out

    with pytest.raises(SystemExit):
        music.check_opening(clip("quiet.wav", "anullsrc=r=44100:cl=mono"))
    assert music.check_opening(clip("tone.wav", "sine=frequency=440:sample_rate=44100")) > music.SILENT_DB


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_trim_sting_cuts_a_long_sting_to_the_asked_length(music, tmp_path):
    long = tmp_path / "long.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
                    "-t", "5", str(long)], check=True)
    short = music.trim_sting(long, tmp_path / "out" / "short.wav", seconds=2.5)
    length = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                             str(short)], capture_output=True, text=True, check=True).stdout
    assert abs(float(length) - 2.5) < 0.1
