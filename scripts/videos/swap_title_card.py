"""Give finished videos their per-video title card (thumb_art.py) without recording or narrating anything again.

    python scripts/videos/swap_title_card.py OUTDIR NAME [NAME ...]
    python scripts/videos/swap_title_card.py OUTDIR            # every video in thumb_art.THUMBS

Reads OUTDIR/NAME/NAME.mp4 (what build.py wrote) and writes OUTDIR/NAME/NAME.new.mp4 plus NAME_poster.new.jpg: the
card replaces the picture of the first 3 s (build.TITLE_SECONDS); sound, timing and every later frame are the old
render's. Then `swap_title_card.py --promote OUTDIR NAME` keeps the old render as NAME.old-titlecard.mp4 (build.py's
keep_old) and puts the new one in its place, ready for publish.py. Needs ffmpeg and Playwright.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

TAG = "titlecard"
TITLE_SECONDS = 3.0  # build.TITLE_SECONDS; not imported, since build pulls in the whole recorder


def card_picture(name: str, out: Path, length: str = "", first_frame: bool = False) -> Path:
    """`name`'s title card as a 1920 x 1080 picture; `length` and `first_frame` as in cards.title_card."""
    import cards
    import thumb_art
    from playwright.sync_api import sync_playwright
    from stories import VIDEOS as TOUR
    from tutorials import TUTORIALS

    video = {**TOUR, **TUTORIALS}[name]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            words = thumb_art.LINES[name] if first_frame or length else video.subtitle
            page.set_content(cards.title_card(words, thumb_art.art(name), length, first_frame))
            page.wait_for_timeout(1500)  # Pip draws itself in a script
            page.screenshot(path=str(out))
        finally:
            browser.close()
    return out


def poster(video: Path, out: Path) -> None:
    import publish

    publish.frame(video, out, 1.5, 960)


def make(outdir: Path, name: str) -> Path:
    import swap_end_card

    where = outdir / name
    new = where / f"{name}.new.mp4"
    new.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        card = card_picture(name, Path(tmp) / "card.png")
        swap_end_card.swap(where / f"{name}.mp4", card, new, at=0.0, until=TITLE_SECONDS)
    poster(new, where / f"{name}_poster.new.jpg")
    return new


def promote(outdir: Path, name: str) -> Path:
    import build

    where = outdir / name
    new, new_poster = where / f"{name}.new.mp4", where / f"{name}_poster.new.jpg"
    if not new.is_file():
        raise SystemExit(f"{new} is missing: make it first")
    captions = where / f"{name}.vtt"
    text = captions.read_bytes() if captions.is_file() else None
    build.keep_old(where, name, TAG)
    if text is not None:
        captions.write_bytes(text)  # sound and timing are unchanged, so the new render keeps them for publish.py
    new.rename(where / f"{name}.mp4")
    if new_poster.is_file():
        new_poster.rename(where / f"{name}_poster.jpg")
    return where / f"{name}.mp4"


def main(argv: list[str] | None = None) -> int:
    import thumb_art

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", type=Path, help="the folder build.py wrote (scripts/demo/out/videos)")
    ap.add_argument("names", nargs="*", help="which videos (default: every one with a picture)")
    ap.add_argument("--promote", action="store_true", help="put the .new.mp4 in place, keeping the old render aside")
    args = ap.parse_args(argv)
    for name in args.names or list(thumb_art.THUMBS):
        done = promote(args.out, name) if args.promote else make(args.out, name)
        print(f"Wrote {done}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
