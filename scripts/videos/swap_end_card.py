"""Replace the closing card of a finished video with a new picture, without recording anything again.

    python scripts/videos/swap_end_card.py VIDEO.mp4 OUT.mp4 --card CARD.png [--at SECONDS]
    python scripts/videos/swap_end_card.py VIDEO.mp4 OUT.mp4 --demo-closing   # the extension demo's closing card

From the last scene change on (or --at) the picture is the card; everything before it, the sound, the captions and
the poster inside the file are the old video's. Needs ffmpeg on the PATH.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from review_frames import cut_times

EXTENSION_TOOLS = Path(__file__).resolve().parents[2] / "chrome-extension" / "tools"


def streams(video: Path) -> list[dict]:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(video)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"]


def swap(video: Path, card: Path, out: Path, at: float | None = None, until: float | None = None) -> float:
    """Write `out`: `video` with `card` over the picture from `at` (the last cut) to `until` (default the end).
    Returns `at`. A card at the start is swap_title_card.py's: at 0, until the title's 3 s are over."""
    if out.exists():
        raise SystemExit(f"{out} already exists")
    if at is None:
        cuts = cut_times(video, 0.02)
        if not cuts:
            raise SystemExit(f"{video}: no scene change found; say where the card starts with --at")
        at = cuts[-1]
    found = streams(video)
    main = next(s for s in found if s["codec_type"] == "video" and not s["disposition"]["attached_pic"])
    pictures = [s["index"] for s in found if s["disposition"]["attached_pic"]]
    window = f"gte(t,{at - 0.001:.3f})" if until is None else f"between(t,{at - 0.001:.3f},{until - 0.001:.3f})"
    graph = (f"[1:v]scale={main['width']}:{main['height']}:flags=lanczos[card];"
             f"[0:{main['index']}][card]overlay=enable='{window}':shortest=1,format=yuv420p[v]")
    command = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(video),
               "-loop", "1", "-framerate", main["r_frame_rate"], "-i", str(card), "-filter_complex", graph,
               "-map", "[v]", "-map", "0:a?", "-map", "0:s?", *(x for i in pictures for x in ("-map", f"0:{i}")),
               "-c", "copy", "-c:v:0", "libx264", "-crf", "16", "-preset", "slow"]
    for n in range(len(pictures)):
        command += [f"-disposition:v:{n + 1}", "attached_pic"]
    subprocess.run([*command, "-movflags", "+faststart", str(out)], check=True)
    return at


def demo_closing_card(out: Path, icon_file: Path | None = None) -> Path:
    """The extension demo's closing card at twice the video's size. `icon_file` is the icon an older render used,
    so the card matches the rest of that video."""
    sys.path.insert(0, str(EXTENSION_TOOLS))
    import demo_video
    import harness
    import store_assets
    from playwright.sync_api import sync_playwright

    width, height = demo_video.SIZE
    icon = store_assets.data_uri(icon_file or harness.EXTENSION_DIR / "icons" / "icon128.png")
    page_html = demo_video.CLOSING_HTML.format(w=width, h=height, icon=icon)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=2)
            page.set_content(page_html)
            page.screenshot(path=str(out))
        finally:
            browser.close()
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video", type=Path)
    ap.add_argument("out", type=Path)
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--card", type=Path, help="the new card as a picture")
    what.add_argument("--demo-closing", action="store_true", help="draw the extension demo's closing card")
    ap.add_argument("--icon", type=Path, help="with --demo-closing: the icon the old video shows")
    ap.add_argument("--at", type=float,help="seconds where the card starts (default: the last scene change)")
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        card = args.card or demo_closing_card(Path(tmp) / "card.png", args.icon)
        at = swap(args.video, card, args.out, args.at)
    print(f"Wrote {args.out} (the new card from {at:.2f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
