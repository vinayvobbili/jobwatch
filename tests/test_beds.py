"""The videos' beds (scripts/videos/beds.py, fitted by music.py): over every one, at the videos' levels, the chimes are
still heard as their own notes, and the video still ends rung out."""

import shutil
import sys
import wave
from pathlib import Path

import pytest

VIDEOS = Path(__file__).resolve().parents[1] / "scripts" / "videos"
BARS = 7  # bars of video before the closing chord: enough for a fitted bed's build and landing under it


@pytest.fixture(scope="module")
def parts():
    pytest.importorskip("numpy")
    pytest.importorskip("slidecast")
    if not shutil.which("ffmpeg"):
        pytest.skip("needs ffmpeg")
    sys.path.insert(0, str(VIDEOS))
    import beds
    import chimes
    import music

    return beds, chimes, music


def mixed(name, parts, folder: Path) -> Path:
    """A short video's sound with no voice, as a WAV: the fitted bed at the default volume, down DUCK_DB under
    each chime, and the chimes at their Sting levels."""
    import numpy as np
    from slidecast import sound, write_wav

    beds, chimes, music = parts
    before_end = chimes.OUTRO_SECONDS - chimes.chord_at()
    length = BARS * music.bar(name) + before_end  # the closing chord on a bar line, as short_build.end_seconds puts it
    beds.write(folder / "long.wav", name, length + music.PHRASE * music.bar(name) + 2)
    music.fitted(folder / "long.wav", folder / "fitted.wav", length, before_end, name)
    with wave.open(str(folder / "fitted.wav"), "rb") as src:
        bed = np.frombuffer(src.readframes(src.getnframes()), dtype="<i2").reshape(-1, 2) / 32768
    rate, n = chimes.RATE, int(length * chimes.RATE)
    t = np.arange(n) / rate
    stinging = (t < chimes.INTRO_SECONDS) | (t >= length - chimes.OUTRO_SECONDS)
    out = bed[:n] * music.VOLUME * np.where(stinging, 10 ** (-music.DUCK_DB / 20), 1.0)[:, None]
    for c in range(2):
        sound._place(out[:, c], 0.75 * chimes.opening()[:, c], 0.0)
        sound._place(out[:, c], 0.7 * chimes.closing()[:, c], length - chimes.OUTRO_SECONDS)
    write_wav(folder / "mix.wav", out)
    return folder / "mix.wav"


@pytest.mark.parametrize("name", ["sunrise", "pulse", "bounce", "anthem", "spark"])
def test_every_bed_keeps_the_chimes_and_the_ending(parts, name, tmp_path):
    beds, chimes, music = parts
    mix = mixed(name, parts, tmp_path)
    up, down = chimes.write(tmp_path)
    rows = chimes.measure(mix, up, down)  # as a finished video is checked: through ffmpeg, at its match rate
    assert all(right for *_, right in rows), chimes.report(rows)
    assert chimes.ending_db(chimes.samples(mix)) < chimes.ENDING_DB
    assert music.BPM[name] == beds.STYLES[name].bpm and 118 <= music.BPM[name] <= 132
    assert beds.STYLES[name].chords[0] == beds.C  # every landing is on C, the chimes' key


def test_every_video_names_a_bed_and_neighbours_differ(parts):
    import importlib
    import itertools

    from stories import VIDEOS
    from tutorials import TUTORIALS

    _, _, music = parts
    names = ("fill", "score", "resume", "prep", "pip", "queue")
    shorts = [importlib.import_module(f"short_{n}").SPEC.bed for n in names]
    tutorials = [video.bed for video in TUTORIALS.values()]
    assert set(shorts + tutorials + [VIDEOS["jobwatch-demo"].bed]) <= set(music.BPM)
    assert len(set(shorts)) == len(shorts)  # each Short its own
    assert all(a != b for a, b in itertools.pairwise(tutorials))
