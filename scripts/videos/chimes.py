"""The videos' two chimes, the same bytes every time, made of the tour's own sound: the bells, kick, low boom and
reverb of slidecast's calm stings, which the jobwatch tour (rendered 12/11) opened and closed on, under the calm bed
music.py uses. Both are in the bed's key (C major: Fmaj7 G6 Em7 Am7) and ring through the same kind of reverb as its
keys and pad, so they sound like its first and last bars, not a sound laid on top.

To open, ONE strike: the tour's Cmaj9 bell chord with its kick and low boom, ringing out on its own (no run of bells
before it, which was heard as a second chime). To close, the tour's ending, G5 E5 C5 G4 falling onto a wide Cmaj7 that
rings out to silence (`CLOSING = "bells"`), or that Cmaj7 struck alone (`"chord"`). Nothing is cut while it rings: each
fades only over its last second or less, where it is already past -40 dB, and the video ends just after it.

`write` makes the pair; `check` fails a finished video that doesn't open and close on them, whose last moments are
not silent (an end cut while something still rings), whose picture holds on long after its sound has died away, or
whose sound and picture end apart.

    python scripts/videos/chimes.py VIDEO.mp4     # how well its start and end match them, the notes, the last level
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sound_probe

RATE = 44100  # slidecast.sound's
OPEN_CHORD = (72, 76, 79, 83, 86)  # C5 E5 G5 B5 D6, the tour's opening chord (Cmaj9), as MIDI notes
CLOSE_RUN = (79, 76, 72, 67)  # G5 E5 C5 G4: the tour's closing bells, 0.16 s apart
CLOSE_CHORD = (48, 60, 64, 67, 71, 76)  # the wide Cmaj7 they fall onto, at 0.75 s
GAP, CLOSE_HIT = 0.16, 0.75
STRIKE = 0.01  # where a chord strikes in its file
CLOSING = "bells"  # or "chord": the closing chord struck alone
INTRO_SECONDS = 1.75  # a Short's voice starts here, the chord rung down by about 30 dB
OPEN_LENGTH, OPEN_FADE = 3.0, 0.5  # the opening rings to about -60 dB by its end
OUTRO_SECONDS, OUTRO_FADE = 3.0, 0.9  #the closing rings out to under -50 dB; the bed fades out over the same seconds
MATCH = 0.5  # the least a video's start or end may match its chime
MATCH_RATE = 8000
PITCH_BAND = (350, 1200)  # where pitches() looks for each bell (G4 is 392 Hz)
PARTIALS = (1, 2, 3.01)  # a bell's lowest partials (slidecast's bell)
LISTEN = 0.14  # seconds after a strike that pitches() listens to
ENDING_SECONDS, ENDING_DB = 0.3, -50.0  # a video's last 0.3 s must be quieter than this: no end cut mid-ring
TAIL_DB, TAIL_MOST = -40.0, 1.0  # nor may its picture hold on more than 1 s after the sound falls under -40 dB
IN_STEP = 0.1  # seconds the sound and the picture may end apart


def hz(midi: int) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def fade_out(x, seconds: float):
    """`x` with its last `seconds` faded to nothing."""
    import numpy as np

    ramp = np.clip((len(x) - np.arange(len(x))) / (seconds * RATE), 0.0, 1.0)
    return x * (ramp[:, None] if x.ndim == 2 else ramp)


def opening():
    """The tour's opening chord struck once at STRIKE, with its kick and low boom, ringing out through its reverb:
    stereo floats at RATE, OPEN_LENGTH long."""
    import numpy as np
    from slidecast import sound  # the bell, kick and reverb are the stings' own, so the chimes share their timbre

    out = np.zeros(int(OPEN_LENGTH * RATE))
    for m in OPEN_CHORD:
        sound._place(out, 0.22 * sound._bell(hz(m), 3.0), STRIKE)
    sound._place(out, 0.6 * sound._kick(0.8), STRIKE)
    t = np.arange(int(1.5 * RATE)) / RATE
    sound._place(out, 0.3 * np.sin(2 * np.pi * hz(36) * t) * np.exp(-t * 3), STRIKE)
    return fade_out(sound._reverb(out, 2.0, 0.4, seed=2)[:len(out)], OPEN_FADE)


def closing(kind: str = CLOSING):
    """The closing, rung out to near silence: stereo floats at RATE, OUTRO_SECONDS long. "bells" is the tour's own
    (slidecast's calm outro), "chord" its last chord alone."""
    import numpy as np
    from slidecast import sound

    if kind == "bells":
        return fade_out(sound.outro_sting(style="calm")[:int(OUTRO_SECONDS * RATE)].copy(), OUTRO_FADE)
    if kind != "chord":
        raise ValueError(f"no closing {kind!r}: bells or chord")
    out = np.zeros(int(OUTRO_SECONDS * RATE))
    for m in CLOSE_CHORD:
        sound._place(out, 0.16 * sound._bell(hz(m), 3.5), STRIKE)
    sound._place(out, 0.4 * sound._kick(0.8), STRIKE)
    return fade_out(sound._reverb(out, 2.5, 0.45, seed=3)[:len(out)], OUTRO_FADE)


def chord_at(kind: str = CLOSING) -> float:
    """Seconds into the closing chime where its last chord strikes: the moment the bed resolves on."""
    return CLOSE_HIT if kind == "bells" else STRIKE


def strikes(kind: str = CLOSING) -> dict:
    """Each chime's strikes as (seconds into its file, the notes struck), for the check."""
    run = [(k * GAP, (CLOSE_RUN[k],)) for k in range(len(CLOSE_RUN))]
    return {"opening": [(STRIKE, OPEN_CHORD)],
            "closing": run if kind == "bells" else [(STRIKE, CLOSE_CHORD)]}


def write(folder: Path, kind: str = CLOSING) -> tuple[Path, Path]:
    """(the opening chime, the closing one) as WAV files in `folder`."""
    from slidecast import write_wav

    folder.mkdir(parents=True, exist_ok=True)
    up, down = folder / "chime_open.wav", folder / f"chime_close_{kind}.wav"
    write_wav(up, opening())
    write_wav(down, closing(kind))
    return up, down


def stings(folder: Path, kind: str = CLOSING):
    """The pair as slidecast Stings at the tour's levels (the opening 0.75, the closing 0.7), written to `folder`."""
    from slidecast import Sting

    up, down = write(folder, kind)
    return Sting(str(up), volume=0.75), Sting(str(down), volume=0.7)


def samples(path: Path):
    """A file's sound as mono floats at MATCH_RATE."""
    import numpy as np

    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar",
                          str(MATCH_RATE), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype="<f4").astype("float64")


def find(sound, want, *, closing: bool) -> tuple[float, int]:
    """(how much of the sound's start, or end when closing, is `want`, 0 to 1; where it begins): the best normalised
    correlation there, give or take half a second. Loudness doesn't change it; other sound lowers it."""
    import numpy as np

    reach = len(want) + MATCH_RATE // 2
    first = max(0, len(sound) - reach) if closing else 0
    near = sound[first:first + reach]
    if len(near) < len(want):
        return 0.0, 0
    dots = np.correlate(near, want, mode="valid")
    power = np.concatenate(([0.0], np.cumsum(near * near)))
    norms = np.sqrt(np.maximum(power[len(want):] - power[:-len(want)], 1e-12) * float(want @ want))
    scores = np.abs(dots) / np.maximum(norms, 1e-12)
    best = int(np.argmax(scores))
    return float(scores[best]), first + best


def heard_as(found: float, midi: int) -> bool:
    """Is `found` (Hz) that bell: its note or one of its next partials (2x, 3.01x), within a quarter tone? A low bell
    under the ones still ringing is sometimes heard by its octave, as the tour's closing G4 is."""
    import math

    return any(abs(12 * math.log2(found / (hz(midi) * m))) < 0.5 for m in PARTIALS)


def pitches(sound, at: int, struck: list) -> list[list[int]]:
    """What each strike of a chime beginning at `at` adds: the frequencies in PITCH_BAND that grew the most, as a
    ratio, from just before the strike to just after it (up to three for a chord, one for a bell). The bells before it
    still ring and the bed plays on underneath, often on the same notes, so the loudest frequency is not always new."""
    import numpy as np

    size = int(LISTEN * MATCH_RATE)
    freqs = np.fft.rfftfreq(1 << 14, 1 / MATCH_RATE)
    band = (freqs >= PITCH_BAND[0]) & (freqs <= PITCH_BAND[1])

    def spectrum(first: int):
        piece = sound[first:first + size] if first >= at else np.zeros(size)  # before the chime: nothing of it
        return np.abs(np.fft.rfft(piece * np.hanning(len(piece)), 1 << 14))[band]

    found = []
    for seconds, notes in struck:
        strike = at + int(seconds * MATCH_RATE)
        after, before = spectrum(strike + int(0.01 * MATCH_RATE)), spectrum(strike - size)
        grown = after / (before + 0.1 * after.max() + 1e-12)
        peaks: list[int] = []
        for i in np.argsort(grown)[::-1]:
            f = float(freqs[band][i])
            if all(abs(12 * np.log2(f / p)) >= 1 for p in peaks):
                peaks.append(round(f))
            if len(peaks) == min(3, len(notes)):
                break
        found.append(peaks)
    return found


def ending_db(sound, rate: int | None = None) -> float:
    """The RMS level (dBFS) of the sound's last ENDING_SECONDS (`rate`: its samples a second, MATCH_RATE's default)."""
    import numpy as np

    tail = sound[-int(ENDING_SECONDS * (rate or MATCH_RATE)):]
    return round(float(20 * np.log10(max(float(np.sqrt(np.mean(tail * tail))) if len(tail) else 0.0, 1e-9))), 1)


def measure(video: Path, up: Path, down: Path, kind: str = CLOSING) -> list[tuple[str, float, list, bool]]:
    """(which, match, the notes heard, whether they are its notes) for the video's opening and closing."""
    return listen(samples(video), samples(up), samples(down), kind)


def listen(sound, up, down, kind: str = CLOSING) -> list[tuple[str, float, list, bool]]:
    """measure's rows for a sound's samples (mono, MATCH_RATE) and the chimes' own."""
    out = []
    for which, want, closing in (("opening", up, False), ("closing", down, True)):
        if not closing:  # the voice starts while the opening still rings: match only what comes before it
            want = want[:int(INTRO_SECONDS * MATCH_RATE)]
        score, at = find(sound, want, closing=closing)
        struck = strikes(kind)[which]
        heard = pitches(sound, at, struck) if score >= MATCH else []
        right = bool(heard) and all(any(heard_as(f, m) for m in notes)
                                    for peaks, (_, notes) in zip(heard, struck, strict=True) for f in peaks)
        out.append((which, score, heard, right))
    return out


def report(rows: list, last_db: float | None = None, ending: dict | None = None) -> str:
    said = "; ".join(f"{which} chime {score:.2f}, notes {' / '.join(' '.join(map(str, p)) for p in heard) or 'none'}"
                     f" Hz" for which, score, heard, _ in rows)
    said += f"; last {ENDING_SECONDS:g} s at {last_db:g} dB" if last_db is not None else ""
    if ending:
        said += (f"; the picture holds {ending['tail']:g} s after the sound falls under {TAIL_DB:g} dB; sound and "
                 f"picture end {ending['apart']:g} s apart")
    return said


def ending_of(video: Path, sound) -> dict:
    """How the video ends: its picture's hold after the sound dies away, and how far apart sound and picture end."""
    return {"tail": sound_probe.quiet_tail(sound, TAIL_DB, MATCH_RATE), "apart": sound_probe.out_of_step(video)}


def faults(last_db: float, ending: dict) -> list[str]:
    """What is wrong with an ending: a cut while the closing still rings, a picture held on in silence, or sound and
    picture that end apart."""
    wrong = []
    if last_db > ENDING_DB:
        wrong.append(f"it ends abruptly (its last {ENDING_SECONDS:g} s at {last_db:g} dB, above {ENDING_DB:g})")
    if ending["tail"] > TAIL_MOST:
        wrong.append(f"its picture holds {ending['tail']:g} s after its sound has died away (at most {TAIL_MOST:g})")
    if ending["apart"] > IN_STEP:
        wrong.append(f"its sound and picture end {ending['apart']:g} s apart (at most {IN_STEP:g})")
    return wrong


def check(video: Path, up: Path, down: Path, kind: str = CLOSING) -> str:
    """Exit loudly unless the video opens and closes on the chimes and ends well (faults); returns what was heard."""
    rows = measure(video, up, down, kind)
    sound = samples(video)
    last, ending = ending_db(sound), ending_of(video, sound)
    wrong = [f"the {which} chime is missing or wrong" for which, _, _, right in rows if not right]
    wrong += faults(last, ending)
    if wrong:
        sys.exit(f"{video.name}: {', and '.join(wrong)}: {report(rows, last, ending)}")
    return report(rows, last, ending)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="How a video opens and closes: its match with the chimes, the notes, and "
                                             "how quiet its last moments are.")
    ap.add_argument("video", type=Path)
    ap.add_argument("--closing", choices=["bells", "chord"], default=CLOSING)
    args = ap.parse_args(argv)
    sound = samples(args.video)
    with tempfile.TemporaryDirectory() as tmp:
        print(report(measure(args.video, *write(Path(tmp), args.closing), args.closing), ending_db(sound),
                     ending_of(args.video, sound)))


if __name__ == "__main__":
    main()
