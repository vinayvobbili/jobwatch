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
    with pytest.raises(SystemExit) as stop:
        music.music_dir(tmp_path)
    assert "music_bed.wav" in str(stop.value) and "--no-music" in str(stop.value)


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


@pytest.mark.parametrize("name", ["upbeat", "anthem"])  # each bed by its own tempo
def test_a_fitted_bed_lands_a_build_on_the_closing_chord_and_then_fades_out(music, tmp_path, name):
    np = pytest.importorskip("numpy")
    import wave

    rate, before_end, bar = 8000, 2.25, music.bar(name)
    bed = tmp_path / "bed.wav"
    with wave.open(str(bed), "wb") as w:  # the bar number in every sample, to see where the cut entered
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        bars = (np.arange(int(40 * bar * rate)) / rate / bar).astype("<i2") + 1
        w.writeframes(np.repeat(bars, 2).astype("<i2").tobytes())
    for chord_bar in (5, 9, 14):
        length = chord_bar * bar + before_end
        out = music.fitted(bed, tmp_path / "fitted.wav", length, before_end, name)
        with wave.open(str(out), "rb") as r:
            x = np.frombuffer(r.readframes(r.getnframes()), dtype="<i2")[::2]
        assert x[int(0.01 * rate)] - 1 == music.entry_bar(length, before_end, name)  # it enters on a bar line
        # just before the chord plays bar entry + chord_bar - 1 (stored + 1), so the chord lands on a phrase's first bar
        assert x[int((chord_bar * bar - 0.01) * rate)] % music.PHRASE == 0
        assert not x[int((length - before_end + music.RING) * rate):].any()  # faded out after it
    assert music.on_bar(bar * 2 + 0.01, name) == pytest.approx(bar * 3)
    assert music.on_bar(bar * 2, name) == pytest.approx(bar * 2)
    with pytest.raises(SystemExit):
        music.bar("no-such-bed")
