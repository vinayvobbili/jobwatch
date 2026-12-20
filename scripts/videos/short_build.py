"""The build every Short shares: the beats on the Short's clock from what was recorded and how long each line of
narration takes, the layers (background, overlay, recording) put together, the narration and music laid under them, the
poster and the .vtt written. A Short is a `Spec` (what it says and shows) and a function that records its pictures.

Every Short opens with a "hook" beat (one short sentence about the pain, over the page before anything happens), then
the feature's own beats. Burned-in captions are off by default (viewers switch on the .vtt as the caption track);
`Spec.burn_captions`, or `--burn-captions` on a Short's command, puts them back.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import captions  # noqa: E402
import chimes  # noqa: E402
import music  # noqa: E402
import short_art as art  # noqa: E402
import short_layers as layers  # noqa: E402
import short_layout as layout  # noqa: E402
import short_thumb  # noqa: E402
import short_thumbs  # noqa: E402
import sound_probe  # noqa: E402
import wording  # noqa: E402
from chimes import INTRO_SECONDS, OUTRO_SECONDS  # noqa: E402
from common import EXTENSION_TOOLS  # noqa: E402

sys.path.insert(0, str(EXTENSION_TOOLS))
from demo_video import make_tts  # noqa: E402

SHORTS = Path.home() / "work" / "shorts"
BACKGROUND_FPS = 10
CUE_CHARS = 44  # a caption is at most this many letters: one or two short lines on a phone
END_FLOOR = 4.0
CHIME_GAP = 0.1  # between the tagline's last word and the closing chime: a breath, not a hole the ear takes for the end


@dataclass
class Spec:
    """What a Short says and shows. Keys are the beats' names, in the order the recording marks them."""

    slug: str  # file stem under ~/work/shorts, and the work folder
    narration: dict  # beat key (and "end") -> the spoken line
    headlines: dict  # beat key -> HTML, <b> marks the gradient phrase
    poses: dict  # beat key -> Pip's pose
    stickers: Callable[[str], list]  # beat key -> the pills under the card
    rings: dict = field(default_factory=dict)  # beat key -> [(box name, seconds into the beat)]
    seconds: dict = field(default_factory=dict)  # beat key -> least seconds to record
    tagline: str = "Apply more with jobwatch!"  # spoken last and shown big on the end card, then the closing chime
    end_headline: str = "Less typing.<br><b>More applying.</b>"  # under the tagline, with the chips: what it is
    end_chips: tuple = ("Free", "Open source", "On your computer")
    poster: tuple = ("", 3.0)  # beat key, seconds into it (negative: before its end)
    address: str = ""  # the card's address bar for beats whose page is not the side panel
    burn_captions: bool = False  # True: this Short always has them; --burn-captions turns them on for any other
    end_link: str = ""  # where to get it, on the end card
    thumbnail: short_thumb.Thumb | None = None  # overrides short_thumbs.THUMBS[slug]
    bed: str = music.BED  # its music (music.BPM names them); neighbouring Shorts get different ones


def thumb_of(spec: Spec) -> short_thumb.Thumb | None:
    """The Short's thumbnail: its own, else the one short_thumbs.py holds for its slug."""
    return spec.thumbnail or short_thumbs.THUMBS.get(spec.slug)


def thumbnail_path(out: Path) -> Path:
    """Where a Short's designed thumbnail goes: beside its MP4, named after it (several Shorts share a folder)."""
    return out.with_name(out.stem + "_thumbnail.jpg")


def frames_of(seconds: float) -> float:
    return round(seconds * layout.FPS) / layout.FPS


def cues_for(text: str, spoken: float) -> list:
    """Caption cues (start, end, text) for a line spoken from the start of its beat, the time shared by letters."""
    parts = captions.split_text(text, CUE_CHARS)
    total = sum(len(p) for p in parts)
    cues, at = [], 0.0
    for part in parts:
        end = at + spoken * len(part) / total
        cues.append((at, end, part))
        at = end
    return cues


def plan(spec: Spec, marks: dict, spoken: dict) -> tuple[list, float]:
    """The beats on the Short's clock, and the seconds they add up to (the end card comes after). The first beat
    starts with the opening chime, its line and captions after it."""
    beats, clock = [], 0.0
    notes = {b["name"]: b for b in marks["boxes"]}
    for mark in marks["beats"]:
        key = mark["key"]
        lead = 0.0 if beats else INTRO_SECONDS
        seconds = frames_of(max(mark["end"] - mark["start"], lead + spoken[key] + 0.4))
        cues = [(lead + a, lead + b, text) for a, b, text in cues_for(spec.narration[key], spoken[key])]
        beat = art.Beat(key, mark["focus"], clock, seconds, spec.headlines[key], spec.poses[key],
                        cues, spec.stickers(key), address=spec.address)
        for name, at, *until in spec.rings.get(key, []):  # (box name, seconds in[, seconds until])
            beat.rings.append(art.Ring(layout.to_frame(notes[name]["box"]), at=at, until=until[0] if until else None))
        beats.append(beat)
        clock += seconds
    return beats, clock


def end_line(spec: Spec) -> str:
    """What the end card says: its own line, if any, then the tagline. A Short without a tagline is an error."""
    if not spec.tagline.strip():
        sys.exit(f"{spec.slug}: no tagline; every Short ends on one (Spec.tagline)")
    return " ".join(line for line in (spec.narration.get("end", "").strip(), spec.tagline.strip()) if line)


def card_missing(card: str, spec: Spec) -> list[str]:
    """What of the Short's details its end card HTML lacks: the tagline, the headline's words, each chip, the link."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", card))
    words = html.unescape(re.sub(r"<[^>]+>", " ", spec.end_headline)).split()
    wanted = [("tagline", spec.tagline), *(("chip", c) for c in spec.end_chips), ("link", spec.end_link)]
    missing = [f"{kind} {value!r}" for kind, value in wanted if value and value not in text]
    return missing + [f"headline word {w!r}" for w in words if w not in text.split()]


def end_card(spec: Spec, cues: list) -> str:
    """The end card: the tagline big (said as the card comes in), then the headline, the chips and the link. Exits
    when any of them did not make it onto the card (12/20: a tagline once took the headline's place)."""
    card = art.end_card(spec.end_headline, spec.end_chips, cues, spec.end_link, spec.tagline)
    if missing := card_missing(card, spec):
        sys.exit(f"{spec.slug}: the end card lacks its {', '.join(missing)}")
    return card


def end_seconds(spoken_end: float, start: float | None = None, closing: str = chimes.CLOSING,
                bed: str = music.BED) -> float:
    """How long the end card stays: its line, a breath, then the closing chime until it has rung out. With the card's
    `start` on the reel's clock, the breath grows (by under a bar, the beat playing on) until the closing chord
    strikes on a bar line of the bed, where the fitted bed lands on C."""
    seconds = max(spoken_end + CHIME_GAP + OUTRO_SECONDS, END_FLOOR)
    if start is not None:
        before_end = OUTRO_SECONDS - chimes.chord_at(closing)
        seconds = music.on_bar(start + seconds - before_end, bed) - start + before_end
    return frames_of(seconds)


def voiced(line: Path, seconds: float) -> float:
    """Where a spoken line's voice stops: its file's length less the quiet the voice model leaves after it, so the
    closing chime follows the last word, not that quiet (a hole the ear took for the end, 12/20)."""
    return max(seconds - sound_probe.quiet_tail(sound_probe.read(line)), 0.0)


def build(spec: Spec, record: Callable[[Path, dict], dict], work: Path, out: Path, voice: str, reuse: bool) -> Path:
    import slidecast
    from playwright.sync_api import sync_playwright

    work.mkdir(parents=True, exist_ok=True)
    tts = make_tts(voice)
    narration = {**spec.narration, "end": end_line(spec)}
    spoken = {key: (tts.synthesize(text, work / f"measure-{key}.wav") or 0.0) if text else 0.0
              for key, text in narration.items()}
    if not (reuse and (work / "marks.json").exists()):
        seconds = {k: max(spec.seconds[k], spoken[k] + 0.5 + (INTRO_SECONDS if i == 0 else 0.0))
                   for i, k in enumerate(spec.seconds)}
        record(work, seconds)
    marks = json.loads((work / "marks.json").read_text())
    beats, total = plan(spec, marks, spoken)
    # the closing chime starts after the tagline's last word and rings out before the end
    ending = end_seconds(voiced(work / "measure-end.wav", spoken["end"]), total, bed=spec.bed)
    sound = music.tour_mix(work, length=total + ending, bed=spec.bed)  # its bed, and the chimes every video shares
    ffmpeg = slidecast.find_ffmpeg()
    clips = work / "clips"
    shutil.rmtree(clips, ignore_errors=True)
    clips.mkdir()
    mask = layers.corner_mask(work / "mask.png", layout.PAGE_PX, layout.RADIUS)
    end_cues = cues_for(narration["end"], spoken["end"])
    card = end_card(spec, end_cues if spec.burn_captions else [])
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            bg, fg = work / "bg", work / "fg"
            for folder in (bg, fg):
                shutil.rmtree(folder, ignore_errors=True)
            print(f"rendering {total:.1f} s of background and overlay", flush=True)
            layers.animate(browser, art.background(), bg, seconds=total + 0.5, fps=BACKGROUND_FPS, transparent=False)
            layers.animate(browser, art.overlay(beats, total, spec.burn_captions), fg, seconds=total,
                           fps=layout.FPS, transparent=True)
            files = []
            for beat, mark in zip(beats, marks["beats"], strict=True):
                files.append(layers.compose(clips / f"{beat.key}.mp4", seconds=beat.seconds, fps=layout.FPS,
                                            background=bg, background_fps=BACKGROUND_FPS, overlay=fg, start=beat.start,
                                            recording=work / f"{beat.focus}.mp4", recording_start=mark["start"],
                                            mask=mask))
            reel = slidecast.Reel(width=layout.W, height=layout.H, fps=layout.FPS, tts=tts,
                                  renderer=slidecast.PlaywrightRenderer(browser=browser), **sound,
                                  lead_in=0, loudness=-16, close_on_title=False)
            # the first beat in two: its opening silent under the chime, then its line over the rest
            opening, rest = layers.split(files[0], INTRO_SECONDS)
            reel.add_clip(opening, "", min_duration=INTRO_SECONDS)
            reel.add_clip(rest, narration[beats[0].key], tail_pad=0.0,
                          min_duration=beats[0].seconds - INTRO_SECONDS)
            for beat, clip in zip(beats[1:], files[1:], strict=True):
                reel.add_clip(clip, narration[beat.key], tail_pad=0.0, min_duration=beat.seconds)
            reel.add_animated(card, narration["end"], seconds=ending, min_duration=ending)
            out.parent.mkdir(parents=True, exist_ok=True)
            reel.render(out, ffmpeg=ffmpeg, cache=False, workdir=work / "reel")
        finally:
            browser.close()
    print(f"heard: {chimes.check(out, Path(sound['intro'].file), Path(sound['outro'].file))}", flush=True)
    cues = [(beat.start + a, beat.start + b, text) for beat in beats for a, b, text in beat.cues]
    cues += [(total + a, total + b, text) for a, b, text in end_cues]
    out.with_suffix(".vtt").write_text(captions.vtt(cues), encoding="utf-8")
    shot = next(b for b in beats if b.key == spec.poster[0])
    offset = spec.poster[1]
    slidecast.video.poster(out, out.with_name(out.stem + "_poster.jpg"),
                           at=shot.start + offset if offset >= 0 else shot.end + offset, ffmpeg=ffmpeg)
    if thumb := thumb_of(spec):
        short_thumb.render(thumb, thumbnail_path(out))
    return out


def main(spec: Spec, record: Callable[[Path, dict], dict], argv: list[str] | None = None, doc: str = "") -> None:
    """The command every Short has: `build [--work DIR] [--out MP4] [--voice V] [--reuse-recording]
    [--burn-captions]`, `dry`, and `thumbnail [--out MP4]` (NAME_thumbnail.jpg beside that MP4)."""
    ap = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["build", "dry", "thumbnail"],
                    help="dry: record a still after each beat, no video; thumbnail: only the designed thumbnail")
    ap.add_argument("--work", type=Path, default=SHORTS / "work" / spec.slug)
    ap.add_argument("--out", type=Path, default=SHORTS / f"{spec.slug}.mp4")
    ap.add_argument("--voice", default="kokoro", help="'kokoro' (the house voice), a macOS voice, or 'silent'")
    ap.add_argument("--reuse-recording", action="store_true", help="cut the recording already in --work")
    ap.add_argument("--burn-captions", action="store_true", help="draw the captions into the picture (default: off)")
    args = ap.parse_args(argv)
    wording.assert_clean()
    spec.burn_captions = spec.burn_captions or args.burn_captions
    work, out = args.work.expanduser().resolve(), args.out.expanduser().resolve()
    if args.command == "thumbnail":
        if not thumb_of(spec):
            ap.error("this Short has no designed thumbnail")
        print(f"Wrote {short_thumb.render(thumb_of(spec), thumbnail_path(out))}")
        return
    if args.command == "dry":
        seconds = {k: max(v, 3.0) for k, v in spec.seconds.items()}
        marks = record(work, seconds, True)
        print(f"{len(marks['beats'])} beats; stills in {work / 'stills'}")
        return
    print(f"Wrote {build(spec, record, work, out, args.voice, args.reuse_recording)}")
