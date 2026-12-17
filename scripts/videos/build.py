"""Record and render jobwatch's videos: the 1.5-minute tour and the seven tutorials.

    python scripts/videos/build.py --dry                  # screenshots of every scene: check framing, cheaply
    python scripts/videos/build.py [NAME ...] [--out DIR] # record and render (default: every video)
    python scripts/videos/build.py --clips-only           # record the clips, render nothing

Each scene is a screen recording of the real `jobwatch ui` (or the extension's side panel) on made-up data: a cursor
glides to each target, clicks ripple, and nothing may be cut off at the frame's edges (slidecast's framing check
fails the scene). The story, in slidecast's shape: a silent title card, the problem, the tagline at the turn, the
walkthrough, and the title card again. Writes OUT/videos/NAME/ (clips, the video, its poster and its captions,
NAME.vtt) and, for the tour, a 1440p `-youtube.mp4`. See scripts/videos/README.md.
"""

from __future__ import annotations

import argparse
import itertools
import shutil
import sys
from pathlib import Path

import band
import captions
import cards
import extension
import frame
import narration_check
import realpages
import thumb_art
from beside import beside
from common import (
    EXTENSION_TOOLS,
    SIDE_VIEW,
    Scene,
    Video,
    cue_times,
    demo_running,
    problem_seconds,
    seconds_to_say,
)
from music import check_opening, music_dir, trim_sting
from playwright.sync_api import sync_playwright
from slidecast import MLXKokoroTTS, Music, Reel, Sting
from slidecast.recorder import Recorder

OUT = Path(__file__).resolve().parent.parent / "demo" / "out"
PHONETIC = {r"\bjobwatch\b": "job watch", r"\bMCP\b": "M C P", r"\bLinkedIn\b": "LinkedIn"}  # "A P I" read "AP, I"
TITLE_SECONDS = 3.0
PROBLEM_SECONDS = 7.0
# The tags naming the model that made a score are noise to a first-time viewer. Added before the page loads: added
# after it, they showed in a scene's first frame, which the reel holds for a moment.
HIDE_TAGS = ("document.addEventListener('DOMContentLoaded', () => { const s = document.createElement('style'); "
             "s.textContent = '.scorer { display: none !important }'; document.head.append(s); });")


def open_page(rec, demo, url: str) -> None:
    """The scene's page, with the model tags and the temp folder's path hidden before the clip starts."""
    rec.page.add_init_script(HIDE_TAGS)
    rec.page.goto(url)
    rec.page.wait_for_load_state("networkidle")
    demo.hide_path(rec.page)
    rec.page.wait_for_timeout(1200)
    rec.begin()


def record_scene(demo, scene: Scene, clip: Path | None, shots: Path | None) -> None:
    """Record one scene to `clip` (or, with `shots`, only screenshot it). The clip lasts as long as its narration."""
    if scene.side:
        extension.prepare_suggestions(demo)
        opened = beside(demo, scene.url(demo), clip, view=SIDE_VIEW, size=(1920, 1080), shots=shots)
    else:
        url = scene.url(demo)
        app = url.startswith(demo.url)  # jobwatch's own page, which open_page loads; any other loads as it is
        opened = Recorder.open(demo.browser, "" if app else url, clip, shots=shots, pace=1.0)
    with opened as rec:
        if not scene.side and app:
            open_page(rec, demo, url)
        if scene.run:
            scene.run(rec, demo)
        rec.hold_until(max(scene.min_seconds, seconds_to_say(scene.say)))


def record(video: Video, work: Path, dry: bool, broken: list[str] | None = None,
           only: list[str] | None = None) -> list[Path]:
    """record_once, again when a clip came out with the grey strip at the bottom (band.py): a fresh demo each time,
    since a scene changes what the next one sees."""
    for attempt in range(1, 4):
        clips = record_once(video, work, dry, broken, only)
        bad = [clip.name for clip in clips if clip and band.has_band(clip)]
        if not bad:
            return clips
        print(f"  {video.name}: grey strip in {', '.join(bad)} (take {attempt} of 3)", flush=True)
    raise SystemExit(f"{video.name}: still a grey strip in {', '.join(bad)} after 3 takes")


def record_once(video: Video, work: Path, dry: bool, broken: list[str] | None = None,
                only: list[str] | None = None) -> list[Path]:
    """Record every scene of the video (or those named in `only`); returns the clips (empty for a dry run, which
    writes screenshots). With `broken` (a dry run's --keep-going), a scene that fails is noted there and the rest
    still run."""
    clips: list[Path | None] = [None] * len(video.scenes)  # None: a card, not a recording
    raw = None if dry else work / video.name / "raw"  # the extension's browser records into this folder
    if raw:
        shutil.rmtree(raw, ignore_errors=True)
        raw.mkdir(parents=True)
    numbered = [(i, s) for i, s in enumerate(video.scenes, 1) if not s.html and (not only or s.name in only)]
    # Consecutive scenes on the same demo share one running copy of it.
    for kind, group in itertools.groupby(numbered, key=lambda item: video.kind(item[1])):
        with demo_running(more=kind == "more", empty=kind == "empty", applying=kind == "apply",
                          extension=video.extension, record=raw) as demo:
            for i, scene in group:
                name = f"{i:02d}-{scene.name or 'scene'}"
                print(f"  {video.name}: scene {name}", flush=True)
                if dry:
                    try:
                        record_scene(demo, scene, None, work / "dry" / video.name / name)
                    except Exception as exc:
                        if broken is None:
                            raise
                        broken.append(f"{video.name} {name}: {' '.join(str(exc).split())[:300]}")
                else:
                    clips[i - 1] = work / video.name / "clips" / f"{name}.mp4"
                    record_scene(demo, scene, clips[i - 1], None)
    return clips


def keep_old(where: Path, name: str, keep_as: str = "") -> list[Path]:
    """The last render's files (video, poster, 1440p copy, captions) renamed to NAME.old.mp4 and the like, never over
    an older .old: .old-2, .old-3. With `keep_as` ("1209d") they are NAME.old-1209d.mp4 instead, and a copy already
    under that tag stays as it is (the batch's first render is the one kept). Returns the new names."""
    kept = []
    for old in (where / f"{name}{tail}" for tail in (".mp4", "_poster.jpg", "-youtube.mp4", ".vtt")):
        if not old.is_file():
            continue
        if keep_as:
            target = old.with_suffix(f".old-{keep_as}{old.suffix}")
            if not target.exists():
                kept.append(old.rename(target))
            continue
        n, target = 1, old.with_suffix(f".old{old.suffix}")
        while target.exists():
            n += 1
            target = old.with_suffix(f".old-{n}{old.suffix}")
        kept.append(old.rename(target))
    return kept


def assemble(video: Video, clips: list[Path], work: Path, music: Path | None, youtube: bool,
             keep_as: str = "") -> Path:
    """The reel: title card, the warm opening, the turn, the clips with their narration, and the closing card."""
    where = work / video.name
    keep_old(where, video.name, keep_as)
    keep_old(work / "review-with-subtitles", video.name, keep_as)
    # Nothing is carried over from the last render: its sNNN files are what the narration check and captions read.
    shutil.rmtree(where / "work", ignore_errors=True)
    clips = in_browser_window(video, clips, where)
    tts =MLXKokoroTTS(voice="af_heart", phonetic=PHONETIC)
    options = {}
    if music:
        options = {"music": Music(str(music / "music_bed.wav"), volume=0.3, fade_in=1.0, fade_out=3.0, duck=True,
                                  duck_db=16),
                   "intro": Sting(str(music / "intro_sting.wav"), volume=0.75),
                   "outro": Sting(str(trim_sting(music / "outro_sting.wav", where / "work" / "outro_short.wav")),
                                  volume=0.7)}
    reel = Reel(width=1920, height=1080, fps=25, tts=tts, lead_in=0, loudness=-16, theme=cards.THEME,
                close_on_title=False, **options)  # the video ends on its own closing card, with the next step
    reel.title_card(cards.title_card(video.subtitle, thumb_art.art(video.name)), seconds=TITLE_SECONDS)
    seconds = problem_seconds(video.problem_say, PROBLEM_SECONDS)
    delays = cue_times(video.problem_say, video.problem_cues)
    shots = realpages.opening_shots(video.problem_art, where / "stills")
    reel.problem(cards.opener_scene(video.problem_art, delays, video.problem_hero, shots), video.problem_say,
                 seconds=seconds)
    reel.add_animated(cards.turn_card(video.tagline), video.turn, seconds=3.5, tail_pad=0.4)
    for scene, clip in zip(video.scenes, clips, strict=True):
        if clip is None:
            reel.add_animated(card_page(scene, where / "stills"), scene.say, seconds=scene.seconds, tail_pad=0.3)
        else:
            reel.add_clip(clip, scene.say, tail_pad=0.3)
    reel.add_animated(cards.closing_card(*video.closing), video.closing_say, seconds=6.0, tail_pad=1.0)
    if video.finale:
        reel.add_animated(cards.finale_card(video.finale), video.finale_say, seconds=4.5, tail_pad=1.0)
    out = where / f"{video.name}.mp4"
    reel.render(out, make_poster=True, workdir=where / "work", youtube=youtube, cache=False)
    vtt = captions.write_for(video, where)
    captions.embed(out, vtt, work / "review-with-subtitles" / out.name)
    if wrong := narration_check.check(video, where):
        sys.exit(f"{video.name}: the narration does not match its script:\n  " + "\n  ".join(wrong))
    return out


def in_browser_window(video: Video, clips: list, where: Path) -> list:
    """The recorded clips inside a drawn browser window; the first one, right after the turn, fades in from it."""
    made, windows = list(clips), {}
    with sync_playwright() as p:
        turn = frame.still(p, cards.turn_card(video.tagline), where / "framed" / "turn.png", wait=3.0)
        for i, (scene, clip) in enumerate(zip(video.scenes, clips, strict=True)):
            if clip is None:
                continue
            address = frame.address_for(scene)
            if address not in windows:
                windows[address] = frame.still(p, frame.window_html(address),
                                               where / "framed" / f"window-{len(windows)}.png")
            made[i] = frame.framed(clip, windows[address], where / "framed" / clip.name,
                                   fade_from=turn if i == 0 else None)
    return made


def card_page(scene: Scene, work: Path) -> str:
    """A card scene's page: as written, or made now by its function (close-ups of the extension for the card)."""
    if not callable(scene.html):
        return scene.html
    sys.path.insert(0, str(EXTENSION_TOOLS))
    with sync_playwright() as p:
        return scene.html(p, work)


def main() -> None:
    from stories import VIDEOS as TOUR
    from tutorials import TUTORIALS

    VIDEOS = {**TOUR, **TUTORIALS}
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help=f"which videos (default all): {', '.join(VIDEOS)}")
    ap.add_argument("--out", type=Path, default=OUT / "videos", help="where to write (git ignores the default)")
    ap.add_argument("--dry", action="store_true", help="screenshot each scene instead of recording and rendering")
    ap.add_argument("--keep-going", action="store_true",
                    help="with --dry: run every scene and list the broken ones at the end")
    ap.add_argument("--clips-only", action="store_true", help="record the clips but don't render the videos")
    ap.add_argument("--scene", action="append", metavar="NAME",
                    help="with --dry or --clips-only: just the scenes of this name (repeatable)")
    ap.add_argument("--music", type=Path, default=None, metavar="DIR",
                    help="the folder with music_bed.wav, intro_sting.wav, outro_sting.wav (default: the demo's out/, "
                         "else ~/.cache/jobwatch-videos/music, composed there with `slidecast compose` if missing)")
    ap.add_argument("--no-music", action="store_true", help="render silent, with no bed or stings")
    ap.add_argument("--keep-as", default="", metavar="TAG",
                    help="keep the last render as NAME.old-TAG.mp4 (and its poster, captions) instead of .old-N")
    args = ap.parse_args()
    names = args.names or list(VIDEOS)
    unknown = [n for n in names if n not in VIDEOS]
    if unknown:
        sys.exit(f"no such video: {', '.join(unknown)}")
    if args.scene and not (args.dry or args.clips_only):
        sys.exit("--scene needs --dry or --clips-only: a video is rendered from all its scenes")
    work = args.out.expanduser().resolve()
    music = None if args.no_music or args.dry or args.clips_only else music_dir(args.music)
    broken: list[str] | None = [] if args.dry and args.keep_going else None
    for name in names:
        video = VIDEOS[name]
        if not args.dry:
            shutil.rmtree(work / name / "clips", ignore_errors=True)
        clips = record(video, work, args.dry, broken, args.scene)
        if args.dry or args.clips_only:
            continue
        out = assemble(video, clips, work, music, youtube=name == "jobwatch-demo", keep_as=args.keep_as)
        if music:
            print(f"Wrote {out} (opening {check_opening(out):g} dB)")
        else:
            print(f"Wrote {out} (no music)")
    if broken:
        sys.exit("broken scenes:\n" + "\n".join(broken))


if __name__ == "__main__":
    main()
