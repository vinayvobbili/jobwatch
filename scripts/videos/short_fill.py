"""YouTube Short 1: "One-press Fill on a form". 25 to 35 seconds, 1080 x 1920, narrated and captioned.

    python scripts/videos/short_fill.py build [--work DIR] [--out MP4] [--voice kokoro|silent] [--reuse-recording]

The story: press Fill this application (the side panel), the answers go into the form and the ones to check wear an
orange tag, hover a tag to see why, change an answer and press Submit yourself (jobwatch never does), and the next
application's draft comes from that edit. The pictures are the real extension on the demo form (short_record.py);
the look, overlay and end card are short_art.py; the layering is short_layers.py; the voice and music are slidecast's,
as in the other videos. Made-up data only (Initech, Globex, Boulder, round figures). Writes MP4, poster and .vtt.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import captions  # noqa: E402
import short_art as art  # noqa: E402
import short_layers as layers  # noqa: E402
import short_layout as layout  # noqa: E402
import short_record as record  # noqa: E402
from common import EXTENSION_TOOLS  # noqa: E402

sys.path.insert(0, str(EXTENSION_TOOLS))
from demo_video import make_tts  # noqa: E402

WORK = Path.home() / "work" / "shorts" / "work" / "fill"
OUT = Path.home() / "work" / "shorts" / "jobwatch-short-01-fill.mp4"
BACKGROUND_FPS = 10
CUE_CHARS = 44  # a burned-in caption is at most this many letters: one or two short lines on a phone

NARRATION = {
    "press": "One press fills the whole application.",
    "fill": "Your answers go in. The ones to check wear an orange tag.",
    "why": "Tap a tag to see where its answer came from.",
    "edit": "Change anything, then press Submit yourself. jobwatch never does.",
    "next": "Your edits teach the next draft.",
    "end": "jobwatch is free, open source, and runs on your computer.",
}
HEADLINES = {
    "press": "One press<br><b>fills the form.</b>",
    "fill": "Answers go in.<br><b>Orange means check.</b>",
    "why": "Tap a tag.<br><b>See why.</b>",
    "edit": "Edit freely.<br><b>You press Submit.</b>",
    "next": "Your edits<br><b>teach the next draft.</b>",
}
POSES = {"press": "eager", "fill": "ready", "why": "detective", "edit": "focused", "next": "studying"}
END_FLOOR = 4.0


def stickers(key: str) -> list:
    """The pills under the card, and when in the beat each pops in."""
    S = art.Sticker
    return {"press": [S("\U0001F446 Press once", "violet", 0.5)],
            "fill": [S("✓ From you", "green", 2.7), S("! Check", "orange", 3.4)],
            "why": [S("\U0001F50D Where it came from", "violet", 0.9)],
            "edit": [S("✋ You press Submit", "pink", 3.0), S("\U0001F512 Never jobwatch", "violet", 4.2)],
            "next": [S("↻ Learned from your edit", "green", 1.0)]}[key]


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


def plan(marks: dict, spoken: dict) -> tuple[list, float]:
    """The beats on the Short's clock, from what was recorded and how long each line of narration takes; and the
    seconds they add up to (the end card comes after)."""
    beats, clock = [], 0.0
    notes = {b["name"]: b for b in marks["boxes"]}
    for mark in marks["beats"]:
        key = mark["key"]
        seconds = frames_of(max(mark["end"] - mark["start"], spoken[key] + 0.4))
        beat = art.Beat(key, mark["focus"], clock, seconds, HEADLINES[key], POSES[key],
                        cues_for(NARRATION[key], spoken[key]), stickers(key))
        for name in ("press", "tag"):  # a ring on the box a beat points at
            if name == key or (name == "tag" and key == "why"):
                beat.rings.append(art.Ring(layout.to_frame(notes[name]["box"]), at=0.5 if name == "tag" else 0.7))
        beats.append(beat)
        clock += seconds
    return beats, clock


def build(work: Path, out: Path, voice: str, reuse: bool) -> Path:
    import slidecast
    from playwright.sync_api import sync_playwright

    work.mkdir(parents=True, exist_ok=True)
    tts = make_tts(voice)
    spoken = {key: tts.synthesize(text, work / f"measure-{key}.wav") or 0.0 for key, text in NARRATION.items()}
    if not (reuse and (work / "marks.json").exists()):
        seconds = {k: record.SECONDS[k] if spoken[k] + 0.5 < record.SECONDS[k] else spoken[k] + 0.5
                   for k in record.SECONDS}
        record.record(work, seconds)
    marks = json.loads((work / "marks.json").read_text())
    beats, total = plan(marks, spoken)
    end_seconds = frames_of(max(spoken["end"] + 0.9, END_FLOOR))
    ffmpeg = slidecast.find_ffmpeg()
    clips = work / "clips"
    shutil.rmtree(clips, ignore_errors=True)
    clips.mkdir()
    mask = layers.corner_mask(work / "mask.png", layout.PAGE_PX, layout.RADIUS)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            bg, fg = work / "bg", work / "fg"
            for folder in (bg, fg):
                shutil.rmtree(folder, ignore_errors=True)
            print(f"rendering {total:.1f} s of background and overlay", flush=True)
            layers.animate(browser, art.background(), bg, seconds=total + 0.5, fps=BACKGROUND_FPS, transparent=False)
            layers.animate(browser, art.overlay(beats, total), fg, seconds=total, fps=layout.FPS, transparent=True)
            files = []
            for beat, mark in zip(beats, marks["beats"], strict=True):
                source = work / f"{beat.focus}.mp4"
                files.append(layers.compose(clips / f"{beat.key}.mp4", seconds=beat.seconds, fps=layout.FPS,
                                            background=bg, background_fps=BACKGROUND_FPS, overlay=fg, start=beat.start,
                                            recording=source, recording_start=mark["start"], mask=mask))
            end_cues = cues_for(NARRATION["end"], spoken["end"])
            reel = slidecast.Reel(width=layout.W, height=layout.H, fps=layout.FPS, tts=tts,
                                  renderer=slidecast.PlaywrightRenderer(browser=browser),
                                  music=slidecast.Music("compose", volume=0.3, fade_in=1.0, fade_out=2.5, duck=True,
                                                        style="upbeat"),
                                  lead_in=0, loudness=-16,
                                  close_on_title=False)
            for beat, clip in zip(beats, files, strict=True):
                reel.add_clip(clip, NARRATION[beat.key], tail_pad=0.0, min_duration=beat.seconds)
            reel.add_animated(art.end_card("Less typing.<br><b>More applying.</b>",
                                           ("Free", "Open source", "On your computer"), end_cues),
                              NARRATION["end"], seconds=end_seconds, tail_pad=0.6, min_duration=end_seconds)
            out.parent.mkdir(parents=True, exist_ok=True)
            reel.render(out, ffmpeg=ffmpeg, cache=False, workdir=work / "reel")
        finally:
            browser.close()
    cues = [(beat.start + a, beat.start + b, text) for beat in beats for a, b, text in beat.cues]
    cues += [(total + a, total + b, text) for a, b, text in end_cues]
    out.with_suffix(".vtt").write_text(captions.vtt(cues), encoding="utf-8")
    fill = next(b for b in beats if b.key == "fill")  # the poster: the form filled, its tags on, the headline up
    slidecast.video.poster(out, out.with_name(out.stem + "_poster.jpg"), at=fill.start + 3.2, ffmpeg=ffmpeg)
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["build"])
    ap.add_argument("--work", type=Path, default=WORK)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--voice", default="kokoro", help="'kokoro' (the house voice), a macOS voice, or 'silent'")
    ap.add_argument("--reuse-recording", action="store_true", help="cut the recording already in --work")
    args = ap.parse_args(argv)
    work, out = args.work.expanduser().resolve(), args.out.expanduser().resolve()
    print(f"Wrote {build(work, out, args.voice, args.reuse_recording)}")


if __name__ == "__main__":
    main()
