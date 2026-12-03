"""scripts/audio_samples.py: the WAV files of Pip's sounds and of a made-up morning brief. Kokoro is a stand-in here;
the sounds are really rendered where Playwright and its browser are installed."""

import io
import sys
import wave
from array import array
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import audio_samples

from jobwatch import briefvoice

NOW = datetime(2026, 12, 7, 8, 30)


def clip(samples: int, rate: int = 24000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(2 * samples))
    return out.getvalue()


def length(path: Path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def test_each_sound_gets_a_file_and_one_has_them_all(tmp_path):
    tone = array("h", [3000, -3000] * 2205).tobytes()                          # a tenth of a second
    lines = audio_samples.sounds(tmp_path, [("hop", tone), ("coo", tone)])
    assert length(tmp_path / "pip-hop.wav") == pytest.approx(0.1)
    assert length(tmp_path / "pip-sounds-all.wav") == pytest.approx(0.2 + 2 * (0.1 + audio_samples.BETWEEN))
    assert "hop" in lines[0] and "peak 0.09" in lines[0]
    assert (tmp_path / "pip-sounds.txt").read_text().splitlines() == lines


def test_the_brief_sample_is_the_pages_words_read_in_turn(tmp_path, monkeypatch):
    asked = []

    def speak(texts, folder):
        asked.extend(texts)
        return [clip(24000) for _ in texts]
    monkeypatch.setattr(briefvoice, "available", lambda: True)
    monkeypatch.setattr(briefvoice, "speak", speak)
    [said] = audio_samples.brief(tmp_path, NOW)
    assert (tmp_path / "brief-sample.txt").read_text().splitlines() == asked
    assert any("Globex" in line for line in asked)
    assert length(tmp_path / "brief-sample.wav") == pytest.approx(len(asked) * (1 + audio_samples.BREATH))
    assert "read by af_heart" in said
    assert sorted(p.name for p in tmp_path.iterdir()) == ["brief-sample.txt", "brief-sample.wav"]


def test_without_kokoro_the_words_are_still_written(tmp_path, monkeypatch):
    monkeypatch.setattr(briefvoice, "available", lambda: False)
    [said] = audio_samples.brief(tmp_path, NOW)
    assert "no sound" in said and (tmp_path / "brief-sample.txt").exists()


def test_the_pages_own_code_renders_every_sound_quietly():
    sync_api = pytest.importorskip("playwright.sync_api")
    try:
        rendered = audio_samples.render_sounds()
    except sync_api.Error as e:                                                # no browser installed
        pytest.skip(str(e).splitlines()[0])
    assert len(rendered) >= 13
    for act, pcm in rendered:
        samples = array("h", pcm)
        peak = max(map(abs, samples)) / 32767
        assert 0.01 < peak < 0.3, (act, peak)                                  # heard, and never loud
        assert len(samples) / audio_samples.RATE < 1.1, act
        assert abs(samples[0]) < 100 and abs(samples[-1]) < 100, act           # starts and ends in silence: no clicks
