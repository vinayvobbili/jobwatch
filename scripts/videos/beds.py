"""The videos' energetic beds besides slidecast's own upbeat one: original music written here, note by note, from
slidecast's instruments (its kick, clap, hats, bass, plucks, keys, bells and pads; no samples from anywhere else).

Each is a 4-bar loop in C major, starting on C, between 118 and 132 BPM, so the chimes (C major) fit every one. Like
slidecast's upbeat bed each has a first bar without drums, a build every 8 bars and a landing on the next C bar with a
crash: music.fitted lands one of those under the closing chord. Halfway through a build the chords, lead, pad and bass
drop out, leaving the bells' range to the closing chime's run, and on its last beat the kick gives way to a clap roll
over the riser. The 1-4 kHz speech band is carved out of the finished mix, so the voice stays clear on top.

    STYLES["sunrise"]        # a Style; bed(style, seconds) is its stereo samples at slidecast's rate
"""

from __future__ import annotations

from dataclasses import dataclass

C, Dm, Em, F, G, Am = (60, 64, 67), (62, 65, 69), (59, 64, 67), (60, 65, 69), (59, 62, 67), (60, 64, 69)
ROOT = {C: 36, Dm: 38, Em: 40, F: 41, G: 43, Am: 45}


@dataclass(frozen=True)
class Style:
    """One bed: its tempo, its chords (4 bars, the first C), and where in a bar of 16 sixteenths each part plays."""

    name: str
    bpm: float
    about: str  # one line, for a person choosing by ear
    chords: tuple
    kicks: tuple = (0, 4, 8, 12)
    claps: tuple = (4, 12)
    hats: tuple = tuple((s, 0.3) for s in range(16))  # (step, level)
    open_hats: tuple = (2, 6, 10, 14)
    bass: tuple = (2, 6, 10, 14)  # steps; an octave up on the ones in bass_up
    bass_up: tuple = ()
    stabs: tuple = ()  # steps the chord is struck on
    stab_voice: str = "pluck"
    lead: tuple = ()  # (step, chord tone), an octave over the chord; the odd bars answer it, falling
    lead_voice: str = "pluck"
    pad: float = 0.0  # a held pad under it all, at this level
    pump: float = 0.0  # how deep the pad and chords dip on each beat (a side-chained feel)
    seed: int = 11


STYLES = {s.name: s for s in (
    Style("sunrise", 128, "house piano: bright offbeat chords on C Am F G, four on the floor, open hats",
          (C, Am, F, G), stabs=(0, 3, 6, 10, 12), stab_voice="keys", bass=(2, 6, 10, 14), pad=0.08),
    Style("pulse", 120, "synth-pop drive: a rolling 16th arpeggio and eighth-note bass on C Em F G",
          (C, Em, F, G), kicks=(0, 8, 10), bass=tuple(range(0, 16, 2)), bass_up=(6, 14),
          lead=tuple((s, s % 3) for s in range(0, 16)), pad=0.12, pump=0.35, seed=12),
    Style("bounce", 132, "disco bounce: octave-jumping bass, organ stabs and bells on C F Dm G",
          (C, F, Dm, G), bass=tuple(range(0, 16, 2)), bass_up=(2, 6, 10, 14), stabs=(3, 7, 11, 15),
          stab_voice="organ", lead=((0, 2), (6, 1), (10, 0)), lead_voice="bell", seed=13),
    Style("anthem", 118, "big pop anthem: wide pad, half-time kick, long saw lead on C F Am G",
          (C, F, Am, G), kicks=(0, 6, 8), hats=tuple((s, 0.35) for s in range(0, 16, 2)), open_hats=(14,),
          bass=(0, 4, 8, 12), lead=((0, 2), (8, 1), (12, 0)), lead_voice="saw", pad=0.2, seed=14),
    Style("spark", 126, "electro pump: plucky chords, offbeat 16th bass and a call-and-answer bell on C Am Dm G",
          (C, Am, Dm, G), bass=(1, 3, 5, 7, 9, 11, 13, 15), stabs=(0, 3, 6, 9, 12),
          lead=((0, 0), (4, 2), (7, 1), (10, 2)), lead_voice="bell", pad=0.14, pump=0.55, seed=15),
)}


def voice(kind: str, freq: float, beat: float):
    """One note of an instrument, as mono samples."""
    import numpy as np
    from slidecast import sound

    if kind == "keys":
        return sound._keys(freq, 0.6)
    if kind == "bell":
        return 0.7 * sound._bell(freq, 1.2)
    if kind == "saw":
        return 0.8 * sound._tone_stack(freq, 2 * beat, 1.2, bright=6000)
    if kind == "organ":
        t = sound._t(0.22)
        return sum(a * np.sin(2 * np.pi * freq * k * t) for k, a in ((1, 1), (2, .5), (3, .3), (4, .15))) * \
            sound._env(len(t), 0.005, 0.06) * 0.6
    return sound._tone_stack(freq, 0.26, 9)


def bed(style: Style, length: float):
    """`length` seconds of the bed, as a (samples, 2) float array at slidecast's sample rate."""
    import numpy as np
    from slidecast import sound

    rate, rng = sound.SAMPLE_RATE, np.random.default_rng(style.seed)
    beat = 60 / style.bpm
    bar, step = 4 * beat, beat / 4
    n = int((length + 3) * rate)
    chords, lead, pad, bass, drums = (np.zeros(n) for _ in range(5))
    held = np.ones(n)  # the tuned parts' gain: they drop out for each build's second half
    kick, clap, crash = sound._kick(0.3), sound._clap(rng), sound._crash(rng)
    hats, open_hat = [sound._hat(rng), sound._hat(rng)], sound._hat(rng, open_=True)
    for b in range(int(np.ceil(length / bar))):
        at, chord = b * bar, style.chords[b % 4]
        build, landing = b % 8 == 7, b % 8 == 0 and b > 0
        if build:  # its second half: drums, claps and the riser alone, the bells' range left to the closing's run
            first, last = int((at + 7 * step) * rate), int((at + bar) * rate)
            held[first:last] = np.clip(np.linspace(1, -7, last - first), 0, 1)  # out over one 16th
        for s in style.stabs:
            for note in chord:
                sound._place(chords, voice(style.stab_voice, sound._hz(note), beat), at + s * step)
        for s in style.bass:
            up = 12 if s in style.bass_up else 0
            sound._place(bass, sound._bass_note(sound._hz(ROOT[chord] + up), 0.3), at + s * step)
        if style.pad:
            for note in chord:
                sound._place(pad, sound._pad_voice(rng, sound._hz(note - 12), bar + 0.6), at)
        if b == 0:  # the first bar: chords, bass and hats only; the beat drops in on the second
            for s in range(0, 16, 2):
                sound._place(drums, hats[(s // 2) % 2] * 0.3, at + s * step)
            continue
        motif = style.lead if b % 2 == 0 else tuple((s, 2 - tone) for s, tone in style.lead)
        for s, tone in motif:
            sound._place(lead, voice(style.lead_voice, sound._hz(chord[tone] + 12), beat), at + s * step)
        for s in style.kicks:
            if not (build and s >= 12):
                sound._place(drums, kick, at + s * step)
        for s in style.claps:
            if not (build and s >= 12):
                sound._place(drums, clap * 0.9, at + s * step)
        for s, level in style.hats:
            if not (build and s >= 12):
                sound._place(drums, hats[s % 2] * level, at + s * step)
        for s in style.open_hats:
            sound._place(drums, open_hat * 0.35, at + s * step)
        if build:  # a clap roll in 32nds over the last beat, and a riser under the bar
            for i in range(8):
                sound._place(drums, clap * (0.35 + 0.08 * i), at + (12 + i * 0.5) * step)
            sound._place(drums, 0.35 * sound._riser(rng, bar), at)
        if landing:
            sound._place(drums, 0.5 * crash, at)
    if style.pump:  # every beat the held parts duck and swell back, under the kick
        since = (np.arange(n) / rate) % beat
        pumped = 1 - style.pump * np.exp(-since * 14)
        chords, pad = chords * pumped, pad * pumped
    melodic = sound._reverb(held * (0.2 * chords + 0.2 * lead + style.pad * pad), 0.8, 0.22, seed=style.seed)[:n]
    low = 0.55 * held * bass + 0.95 * drums
    mix = sound._carve_speech_band((melodic + np.stack([low, low], axis=1))[:int(length * rate)])
    mix = np.tanh(1.6 * mix / max(float(np.max(np.abs(mix))), 1e-9))  # louder on average, without a hard ceiling
    return mix * sound._env(len(mix), 1.5, 3.0)[:, None]


def write(path, name: str, length: float):
    """Compose bed `name` `length` seconds long into the WAV `path` (16-bit stereo, as slidecast writes its own)."""
    from slidecast import write_wav

    return write_wav(path, bed(STYLES[name], length))
