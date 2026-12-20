"""What a stretch of a video's sound is, measured: how loud (LUFS and an RMS envelope), which key and chord it rings in,
its tempo and beat grid, where its strikes fall against that grid, how bright and how pure it is, how long it rings
out, and any silent gaps. Used to tell why a chime sounds pasted onto the music rather than part of it.

    python scripts/videos/sound_probe.py FILE [--at START:SECONDS ...]   # a negative START counts from the end
    python scripts/videos/sound_probe.py FILE --grid BED --at 0:2         # strikes against BED's own beat grid

Prints one JSON line per stretch.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

RATE = 22050
FRAME, HOP = 4096, 512
NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
# Krumhansl-Kessler key profiles, from C
MAJOR = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
MINOR = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)
CHORDS = {"": (0, 4, 7), "m": (0, 3, 7), "maj7": (0, 4, 7, 11), "m7": (0, 3, 7, 10), "7": (0, 4, 7, 10),
          "6": (0, 4, 7, 9), "maj9": (0, 4, 7, 11, 2)}
QUIET_DB = -45.0  # below this an RMS window counts as a gap


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def lengths(path: Path) -> dict[str, float]:
    """Each stream's own length in seconds, by kind ({"video": 34.0, "audio": 30.1}): a file's format duration is the
    longest of them, so it hides a sound that stops before the picture."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "csv=p=0",
                          str(path)], capture_output=True, text=True, check=True).stdout
    found = {}
    for line in out.split():
        kind, _, seconds = line.partition(",")
        if kind in ("video", "audio") and kind not in found and seconds.replace(".", "", 1).isdigit():
            found[kind] = float(seconds)
    return found


def out_of_step(path: Path) -> float:
    """How far apart (seconds) a video's sound and picture end; 0 for a file without both."""
    found = lengths(path)
    return round(abs(found["video"] - found["audio"]), 3) if len(found) == 2 else 0.0


def quiet_tail(x, floor_db: float = -40.0, rate: int = RATE) -> float:
    """Seconds at the end of `x` that stay under `floor_db` (50 ms windows): how long a picture holds on after its
    sound has died away."""
    n = int(0.05 * rate)
    count = 0
    for end in range(len(x), n - 1, -n):
        if db(x[end - n:end]) >= floor_db:
            break
        count += 1
    return round(count * 0.05, 2)


def span(path: Path, start: float, seconds: float) -> tuple[float, float]:
    """(start, seconds) with a negative start counted back from the file's end."""
    return (max(0.0, duration(path) + start), seconds) if start < 0 else (start, seconds)


def read(path: Path, start: float = 0.0, seconds: float | None = None):
    """Mono floats at RATE from `start` for `seconds` (all of it with None)."""
    import numpy as np

    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{start:.3f}", "-i", str(path)]
    cmd += ["-t", f"{seconds:.3f}"] if seconds else []
    cmd += ["-vn", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype="<f4").astype("float64")


def lufs(path: Path, start: float, seconds: float) -> float:
    """Integrated loudness (LUFS) of the stretch, by ffmpeg's ebur128."""
    run = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i",
                          str(path), "-vn", "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    found = re.findall(r"I:\s*(-?[\d.]+|-inf) LUFS", run.stderr)
    return float(found[-1]) if found else float("-inf")


def loudness(x, rate: int = RATE) -> float:
    """Integrated loudness (LUFS) of mono floats, by ffmpeg's ebur128 (at least 0.4 s of them)."""
    import numpy as np

    run = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "-",
                          "-af", "ebur128", "-f", "null", "-"], input=np.asarray(x, dtype="<f4").tobytes(),
                         capture_output=True)
    found = re.findall(r"I:\s*(-?[\d.]+|-inf) LUFS", run.stderr.decode(errors="replace"))
    return float(found[-1]) if found else float("-inf")


def pick(x, spans: list[tuple[float, float]], rate: int = RATE):
    """The samples of `x` inside `spans` (seconds), end to end."""
    import numpy as np

    parts = [x[int(a * rate):int(b * rate)] for a, b in spans if b > a]
    return np.concatenate(parts) if parts else np.zeros(0)


def db(x) -> float:
    import numpy as np

    return round(float(20 * np.log10(max(float(np.sqrt(np.mean(x * x))) if len(x) else 0.0, 1e-9))), 1)


def envelope(x, step: float = 0.25) -> list[float]:
    """RMS level (dBFS) of each `step` seconds."""
    n = int(step * RATE)
    return [db(x[i:i + n]) for i in range(0, len(x) - n + 1, n)]


def gaps(x, least: float = 0.08) -> list[tuple[float, float]]:
    """Stretches of at least `least` seconds quieter than QUIET_DB, as (start, end) seconds."""
    n = int(0.02 * RATE)
    quiet = [db(x[i:i + n]) < QUIET_DB for i in range(0, len(x) - n + 1, n)]
    out, begin = [], None
    for k, q in enumerate([*quiet, False]):
        if q and begin is None:
            begin = k
        elif not q and begin is not None:
            if (k - begin) * 0.02 >= least:
                out.append((round(begin * 0.02, 2), round(k * 0.02, 2)))
            begin = None
    return out


def spectra(x, size: int = FRAME):
    """Magnitude spectra of Hann-windowed frames `size` long, HOP apart (frames x bins), and the bins' frequencies."""
    import numpy as np

    if len(x) < size:
        x = np.pad(x, (0, size - len(x)))
    starts = range(0, len(x) - size + 1, HOP)
    frames = np.stack([x[s:s + size] for s in starts]) * np.hanning(size)
    return np.abs(np.fft.rfft(frames, axis=1)), np.fft.rfftfreq(size, 1 / RATE)


def chroma(x):
    """How much of each pitch class (C to B) sounds between 100 and 2000 Hz, summing to 1."""
    import numpy as np

    mags, hz = spectra(x, 4 * FRAME)  # fine enough that a low note doesn't spill into its neighbour
    keep = (hz >= 100) & (hz <= 2000)
    classes = np.round(12 * np.log2(hz[keep] / 261.6256)).astype(int) % 12
    out = np.bincount(classes, weights=(mags[:, keep] ** 2).sum(axis=0), minlength=12)
    return out / max(float(out.sum()), 1e-12)


def key_of(ch) -> str:
    """The best-fitting major or minor key (Krumhansl-Schmuckler)."""
    import numpy as np

    best = max((float(np.corrcoef(np.roll(profile, root), ch)[0, 1]), f"{NAMES[root]} {mode}")
               for mode, profile in (("major", MAJOR), ("minor", MINOR)) for root in range(12))
    return best[1]


def chord_of(ch) -> str:
    """The chord whose notes hold the most of the chroma, a note's share counted against the chord's size."""
    best = max((sum(ch[(root + i) % 12] for i in tones) - 0.12 * len(tones), NAMES[root] + kind)
               for kind, tones in CHORDS.items() for root in range(12))
    return best[1]


def top_notes(ch, k: int = 4) -> list[str]:
    import numpy as np

    return [NAMES[i] for i in np.argsort(ch)[::-1][:k]]


ONSET_FRAME = 1024


def peaks(x, k: int = 4) -> list[int]:
    """The `k` strongest frequencies (Hz) between 100 and 4000, at least a semitone apart, loudest first."""
    import numpy as np

    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x)), 1 << 16))
    hz = np.fft.rfftfreq(1 << 16, 1 / RATE)
    spectrum[(hz < 100) | (hz > 4000)] = 0
    out: list[int] = []
    for i in np.argsort(spectrum)[::-1]:
        if all(abs(12 * np.log2(hz[i] / f)) >= 1 for f in out):
            out.append(round(float(hz[i])))
        if len(out) == k:
            break
    return out


def onset_curve(x):
    """Spectral flux per hop: how much new sound starts in each frame. Entry i is at onset_time(i)."""
    import numpy as np

    mags, _ = spectra(x, ONSET_FRAME)
    flux = np.maximum(np.diff(np.log1p(100 * mags), axis=0), 0).sum(axis=1)
    return np.concatenate(([0.0], flux))


def onset_time(i):
    """The time (s) entry i of the onset curve stands for: its frame's middle."""
    return (i * HOP + ONSET_FRAME / 2) / RATE


def strikes(x, least_gap: float = 0.07) -> list[float]:
    """When notes or hits start (seconds): peaks of the onset curve well above its median."""
    import numpy as np

    flux = onset_curve(x)
    if not len(flux):
        return []
    floor = float(np.median(flux)) + 0.3 * float(flux.max() - np.median(flux))
    out = []
    for i in range(1, len(flux) - 1):
        if flux[i] >= floor and flux[i] >= flux[i - 1] and flux[i] > flux[i + 1]:
            at = float(onset_time(i))
            if not out or at - out[-1] >= least_gap:
                out.append(round(at, 3))
    return out


def hits(x, rise_db: float = 4.0, within_db: float = 20.0) -> list[float]:
    """When something is struck that a listener hears as a new event (seconds): where the level of 30 ms windows,
    10 ms apart, starts climbing at least `rise_db` above the window just before it, to within `within_db` of the
    stretch's loudest moment. Unlike strikes() it ignores the quiet bed under a chime, and the beating between the
    notes of one ringing chord (a 30 ms window spans its fastest beats)."""
    size, step = int(0.03 * RATE), int(0.01 * RATE)
    levels = [db(x[i:i + size]) for i in range(0, max(len(x) - size + 1, 1), step)]
    top, out, was = max(levels), [], False
    for i, level in enumerate(levels):
        rising = level - (levels[i - 3] if i >= 3 else -120.0) >= rise_db and level >= top - within_db
        if rising and not was and (not out or i * 0.01 - out[-1] >= 0.07):
            out.append(round(i * 0.01, 2))
        was = rising
    return out


def tempo(x) -> tuple[float, float]:
    """(BPM between 60 and 180, the time of its first beat): the onset curve's autocorrelation, then the phase
    whose beats carry the most onset."""
    import numpy as np

    flux = onset_curve(x)
    flux = flux - flux.mean()
    hop = HOP / RATE
    lags = np.arange(int(60 / 180 / hop), int(60 / 60 / hop) + 1)
    ac = np.array([float(flux[:-lag] @ flux[lag:]) for lag in lags])
    lag = int(lags[int(np.argmax(ac))])
    while lag // 2 - 1 >= lags[0]:  # a bar or half-bar is not the beat: halve while half the lag rings nearly as well
        near = [lag // 2 - 1, lag // 2, lag // 2 + 1]
        half = max(near, key=lambda k: ac[k - lags[0]])
        if ac[half - lags[0]] < 0.6 * ac.max():
            break
        lag = half
    # refine to a fraction of a hop: the best of nearby periods by how sharply onsets line up
    periods = np.linspace((lag - 1) * hop, (lag + 1) * hop, 41)
    times = onset_time(np.arange(len(flux)))
    weights = np.maximum(flux, 0)
    score = [abs(np.sum(weights * np.exp(2j * np.pi * times / p))) for p in periods]
    period = float(periods[int(np.argmax(score))])
    phase = float(np.angle(np.sum(weights * np.exp(2j * np.pi * times / period)))) / (2 * np.pi) * period
    return round(60 / period, 2), round(phase % period, 3)


def off_grid(times: list[float], bpm: float, first: float, division: int = 4) -> list[int]:
    """Each time's distance (ms) from the nearest 1/`division` of a beat on the grid starting at `first`."""
    step = 60 / bpm / division
    return [round(1000 * (((t - first) + step / 2) % step - step / 2)) for t in times]


def brightness(x) -> tuple[int, float]:
    """(spectral centroid in Hz, flatness 0 to 1: near 0 a few pure tones, higher noise and many partials)."""
    import numpy as np

    mags, hz = spectra(x)
    power = (mags ** 2).sum(axis=0)
    centroid = float((hz * power).sum() / max(float(power.sum()), 1e-12))
    band = mags[:, (hz > 60) & (hz < 8000)].mean(axis=0) + 1e-12
    flat = float(np.exp(np.mean(np.log(band))) / np.mean(band))
    return round(centroid), round(flat, 4)


def ring_out(x) -> float:
    """Seconds from the loudest 50 ms to 30 dB below it: how long the sound rings (dry bells short, reverb long)."""
    levels = envelope(x, 0.05)
    if not levels:
        return 0.0
    top = max(range(len(levels)), key=levels.__getitem__)
    below = next((k for k in range(top, len(levels)) if levels[k] < levels[top] - 30), len(levels))
    return round((below - top) * 0.05, 2)


def describe(path: Path, start: float, seconds: float, grid: tuple[float, float] | None = None) -> dict:
    """Everything above for one stretch; `grid` (bpm, first beat on the file's clock) places its strikes."""
    start, seconds = span(path, start, seconds)
    x = read(path, start, seconds)
    ch = chroma(x)
    bpm, first = grid or tempo(x)
    onsets = strikes(x)
    centroid, flat = brightness(x)
    return {"file": path.name, "start": round(start, 2), "seconds": seconds, "lufs": lufs(path, start, seconds),
            "rms_db": db(x), "envelope_db": envelope(x), "gaps": gaps(x), "key": key_of(ch), "chord": chord_of(ch),
            "notes": top_notes(ch), "peaks_hz": peaks(x), "bpm": bpm,
            "first_beat": round((first - start) % (60 / bpm), 3), "strikes": onsets, "hits": hits(x),
            "off_16th_ms": off_grid([start + t for t in onsets], bpm, first),
            "centroid_hz": centroid, "flatness": flat, "ring_out_s": ring_out(x)}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", type=Path)
    ap.add_argument("--at", action="append", default=[], metavar="START:SECONDS",
                    help="a stretch to measure (repeatable; default the whole file)")
    ap.add_argument("--grid", type=Path, metavar="BED", help="take the beat grid from this file (it starts at 0)")
    args = ap.parse_args(argv)
    grid = tempo(read(args.grid, 0, 30)) if args.grid else None
    for at in args.at or [f"0:{duration(args.file)}"]:
        start, seconds = (float(v) for v in at.split(":"))
        print(json.dumps(describe(args.file, start, seconds, grid)), flush=True)


if __name__ == "__main__":
    main()
