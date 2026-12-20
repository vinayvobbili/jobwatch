"""scripts/videos/sound_probe.py: a made-up C major groove is heard in C at its tempo, with its gap and its strikes."""

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

PROBE = Path(__file__).resolve().parents[1] / "scripts" / "videos" / "sound_probe.py"


def test_a_c_major_groove_is_measured_for_key_chord_tempo_strikes_and_gap():
    np = pytest.importorskip("numpy")
    spec = importlib.util.spec_from_file_location("sound_probe", PROBE)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    rate, beat, first = probe.RATE, 0.5, 0.1  # 120 BPM, the first beat 0.1 s in
    t = np.arange(int(rate * 0.4)) / rate
    pluck = sum(a * np.sin(2 * np.pi * hz * t) for hz, a in ((130.81, 1.5), (261.63, 1), (329.63, 1), (392.0, 1)))
    pluck *= np.exp(-t * 20)
    x = np.zeros(int(rate * 6))
    for k in range(10):
        at = int((first + k * beat) * rate)
        x[at:at + len(pluck)] += pluck
    x[int(5.3 * rate):] = 0  # a silent tail

    ch = probe.chroma(x)
    assert probe.key_of(ch) in ("C major", "A minor") and probe.chord_of(ch) == "C"
    bpm, phase = probe.tempo(x)
    assert abs(bpm - 120) < 2 and abs(phase - first) < 0.03
    assert [round(t, 1) for t in probe.hits(x)] == [round(first + k * beat, 1) for k in range(10)]
    hits = probe.strikes(x)
    assert len(hits) == 10 and all(abs(ms) <= 15 for ms in probe.off_grid(hits, 120, first)), hits
    assert probe.gaps(x)[-1][1] == pytest.approx(6.0, abs=0.05)
    assert 0.7 <= probe.quiet_tail(x) < 1.5  # the silent tail, and the last pluck's fading end
    assert probe.brightness(x)[0] < probe.brightness(np.random.default_rng(1).standard_normal(rate))[0]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_sound_that_stops_before_its_picture_is_told_apart(tmp_path):
    spec = importlib.util.spec_from_file_location("sound_probe", PROBE)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    video = tmp_path / "short.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=64x64:r=10:d=3",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:v", "libx264", "-c:a", "aac",
                    str(video)], check=True)
    np = pytest.importorskip("numpy")
    tone = np.sin(2 * np.pi * 440 * np.arange(probe.RATE) / probe.RATE)
    assert probe.loudness(tone) - probe.loudness(tone / 2) == pytest.approx(6.0, abs=0.3)
    assert len(probe.pick(tone, [(0.0, 0.25), (0.5, 0.75)])) == pytest.approx(probe.RATE // 2, abs=2)
    found = probe.lengths(video)
    assert found["video"] == pytest.approx(3.0, abs=0.1) and found["audio"] == pytest.approx(1.0, abs=0.1)
    assert probe.out_of_step(video) == pytest.approx(2.0, abs=0.1)
