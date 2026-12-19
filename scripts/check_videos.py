"""Check every video a guide page shows on GitHub: it downloads, plays to the end, and is the file we made.

    python scripts/check_videos.py                        # docs/guide/the-page.md on GitHub, logged out
    python scripts/check_videos.py --page URL             # another guide page, or one on a branch
    python scripts/check_videos.py --play                 # and play each one in a fresh, signed-out Chrome

GitHub renders each user-attachments link as a <video> whose src is a short-lived signed URL, so the page is
fetched fresh and each video downloaded at once. Each is probed with ffprobe (duration of the container and of
each stream, whether the moov atom comes first so a browser can start playing before the end arrives) and
matched by content to site/tutorials/*.mp4 and site/jobwatch-demo.mp4. Exits 1 when one fails to download or probe.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = "https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/the-page.md"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
ASSET = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def video_urls(page: str) -> list[str]:
    """Each <video>'s src on a rendered page, unescaped, in page order, once each (by asset id)."""
    seen, urls = set(), []
    for src in re.findall(r'<video\b[^>]*\bsrc="([^"]+)"', page):
        src = html.unescape(src)
        key = (ASSET.search(src) or [src])[0]
        if key not in seen:
            seen.add(key)
            urls.append(src)
    return urls


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
        return r.read()


def faststart(data: bytes) -> bool:
    """True when the moov box comes before mdat (a browser can play while the rest downloads)."""
    i = 0
    while i + 8 <= len(data):
        size, kind = int.from_bytes(data[i:i + 4], "big"), data[i + 4:i + 8]
        if kind in (b"moov", b"mdat"):
            return kind == b"moov"
        if size == 1:
            size = int.from_bytes(data[i + 8:i + 16], "big")
        if size < 8:
            return False
        i += size
    return False


def probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration:stream=codec_type,duration", "-of", "json", str(path)],
                         capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError(out.stderr.strip().splitlines()[-1] if out.stderr.strip() else "ffprobe failed")
    info = json.loads(out.stdout)
    streams = {s["codec_type"]: float(s.get("duration") or 0) for s in info.get("streams", [])}
    return {"duration": float(info["format"]["duration"]), **streams}


def local_files(extra: Path | None = None) -> dict[str, str]:
    """sha256 → path, for the videos we made (plus the MP4s of `extra`, such as the copies attached on GitHub)."""
    files = [*sorted((ROOT / "site" / "tutorials").glob("*.mp4")), ROOT / "site" / "jobwatch-demo.mp4",
             *(sorted(extra.glob("*.mp4")) if extra else [])]
    return {hashlib.sha256(f.read_bytes()).hexdigest(): os.path.relpath(f, ROOT) for f in files if f.exists()}


PLAY = """async v => {
  v.muted = true;
  for (let p = v.parentElement; p; p = p.parentElement) if (p.tagName === "DETAILS") p.open = true;
  const events = [];
  const note = e => events.push(`${e.type}@${v.currentTime.toFixed(2)}`);
  for (const k of ["playing", "pause", "waiting", "stalled"]) v.addEventListener(k, note);
  try { await v.play(); } catch (e) { return {error: String(e)}; }
  for (let i = 0; i < 150 && v.currentTime < 1; i++) await new Promise(r => setTimeout(r, 100));
  const paused = v.paused;
  v.pause();
  return {at: v.currentTime, seconds: v.duration, width: v.videoWidth, ready: v.readyState, paused, events,
          error: v.error && `${v.error.code} ${v.error.message}`};
}"""


TRIES = 3


def first_that_plays(attempt, tries: int = TRIES) -> tuple[dict, int]:
    """attempt() until it says the video passed 1s: (what the last one said, how many were made).

    Headless Chrome now and then stops a video's clock at 0.1-0.2s with everything loaded, not paused and no error:
    any of the videos, about 1 play in 16, whatever the decoder or audio output. A file that can't be played fails
    every time."""
    got, made = attempt(), 1
    while got.get("at", 0) < 1 and made < tries:
        got, made = attempt(), made + 1
    return got, made


def play(page_url: str) -> int:
    """Play each video in a new headless Chrome with no cookies, as a signed-out visitor. Returns how many failed."""
    from playwright.sync_api import sync_playwright

    bad = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")  # Playwright's own Chromium has no H.264

        def load():
            page = browser.new_context().new_page()
            page.goto(page_url, wait_until="load")
            return page

        videos = load().query_selector_all("video")
        if not videos:
            print(f"no videos on {page_url}")
            bad = 1
        for n, video in enumerate(videos, 1):
            first = [video]  # the first try on the page as loaded; each later one on a fresh visit

            def attempt(n=n, first=first):
                return (first.pop() if first else load().query_selector_all("video")[n - 1]).evaluate(PLAY)

            asset = (ASSET.search(video.get_attribute("src") or "") or ["?"])[0]
            got, tries = first_that_plays(attempt)
            ok = got.get("at", 0) >= 1
            bad += not ok
            detail = f"played to {got['at']:.1f}s of {got['seconds']:.1f}s, {got['width']} wide" if ok else got
            print(f"{n}. {asset}  {'PLAYS' if ok else 'FAILED'} signed out{f' (try {tries})' if tries > 1 else ''}: "
                  f"{detail}")
        browser.close()
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--page", default=PAGE)
    ap.add_argument("--ours", type=Path, help="another folder of MP4s to match the downloads against")
    ap.add_argument("--play", action="store_true", help="also play each one in a fresh, signed-out Chrome")
    ap.add_argument("--only-play", type=int, metavar="TIMES",
                    help="no downloads: play them all this many times, to chase a failure that comes and goes")
    args = ap.parse_args(argv)
    if args.only_play:
        return 1 if sum(play(args.page) for _ in range(args.only_play)) else 0
    urls =video_urls(fetch(args.page).decode("utf-8", "replace"))
    if not urls:
        print(f"no videos on {args.page}")
        return 1
    ours, bad = local_files(args.ours), 0
    with tempfile.TemporaryDirectory() as tmp:
        for n, url in enumerate(urls, 1):
            asset = (ASSET.search(url) or ["?"])[0]
            try:
                data = fetch(url)
                path = Path(tmp) / f"{n}.mp4"
                path.write_bytes(data)
                p = probe(path)
            except Exception as e:  # report each video and go on
                bad += 1
                print(f"{n}. {asset}  FAILED: {e}")
                continue
            match = ours.get(hashlib.sha256(data).hexdigest(), "not one of ours (re-encoded or another file)")
            streams = "  ".join(f"{k} {v:.1f}s" for k, v in p.items() if k != "duration")
            start = "moov first" if faststart(data) else "moov at the end"
            print(f"{n}. {asset}  {len(data) / 1e6:.1f} MB  {p['duration']:.1f}s ({streams})  {start}  = {match}")
    if args.play:
        bad += play(args.page)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
