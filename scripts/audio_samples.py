#!/usr/bin/env python3
"""Samples of jobwatch's audio to listen to, as WAV files in a folder of your choice: Pip's sounds, rendered by the
page's own code in headless Chromium (an OfflineAudioContext, so nothing plays while it renders), and the morning
brief written from made-up facts and read by Kokoro where it is installed (`pip install 'jobwatch[video]'`, Apple
Silicon).

    scripts/audio_samples.py OUTDIR [--no-brief]

OUTDIR gets pip-<trick>.wav for every trick, pip-sounds-all.wav (all of them in turn, pip-sounds.txt says which is
when), brief-sample.txt and brief-sample.wav. Nothing is read from your data and nothing is sent: the page is loaded
from this checkout with no server behind it. The sounds need Playwright and its Chromium (`playwright install
chromium`).
"""

import argparse
import base64
import io
import tempfile
import time
import wave
from array import array
from datetime import datetime, timedelta
from pathlib import Path

from jobwatch import briefvoice, daybrief
from jobwatch.pagesource import page_file

PAGE = Path(__file__).resolve().parent.parent / "jobwatch" / "static" / "index.html"
ORIGIN = "http://jobwatch.invalid/"  # never resolved: every request is answered here
RATE = 44100                         # of Pip's sounds
BETWEEN = 0.7                        # seconds of quiet between two sounds in pip-sounds-all.wav
BREATH = 0.25                        # and between two sentences of the brief

# every trick's sound as [name, base64 of 16-bit samples], made by the page's own pipSchedule
RENDER_JS = """async rate => {
  const out = [];
  for (const [act, notes] of Object.entries(PIP_SOUNDS)) {
    const long = Math.max(...notes.map(n => n.at + n.len));
    const ctx = new OfflineAudioContext(1, Math.ceil((long + .1) * rate), rate);
    pipSchedule(ctx, act, .02);
    const heard = (await ctx.startRendering()).getChannelData(0);
    const pcm = new Int16Array(heard.length);
    heard.forEach((v, i) => { pcm[i] = Math.round(Math.max(-1, Math.min(1, v)) * 32767); });
    let bytes = "";
    for (const b of new Uint8Array(pcm.buffer)) bytes += String.fromCharCode(b);
    out.push([act, btoa(bytes)]);
  }
  return out;
}"""


def write_wav(path: Path, pcm: bytes, rate: int) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)


def quiet(seconds: float, rate: int) -> bytes:
    return bytes(2 * round(seconds * rate))


def render_sounds() -> list[tuple[str, bytes]]:
    from playwright.sync_api import sync_playwright
    html = page_file(PAGE)  # the parts it links put in: every other request here is refused
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.route("**/*", lambda route: route.fulfill(content_type="text/html", body=html)
                       if route.request.url == ORIGIN else route.fulfill(status=503, body=""))
            page.goto(ORIGIN)
            return [(act, base64.b64decode(data)) for act, data in page.evaluate(RENDER_JS, RATE)]
        finally:
            browser.close()


def sounds(folder: Path, rendered: list[tuple[str, bytes]]) -> list[str]:
    """Writes each sound and all of them in turn; returns the lines of pip-sounds.txt."""
    every, lines = quiet(0.2, RATE), []
    for act, pcm in rendered:
        write_wav(folder / f"pip-{act}.wav", pcm, RATE)
        samples = array("h", pcm)
        peak = max(map(abs, samples), default=0) / 32767
        lines.append(f"{len(every) / 2 / RATE:5.1f}s  {act:9}  lasts {len(samples) / RATE:.2f}s, "
                     f"peak {peak:.2f} of full scale")
        every += pcm + quiet(BETWEEN, RATE)
    write_wav(folder / "pip-sounds-all.wav", every, RATE)
    (folder / "pip-sounds.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines


def made_up(now: datetime) -> daybrief.Facts:
    """A busy morning at companies that don't exist."""
    today = now.date()
    later = now.replace(hour=10, minute=0) + timedelta(days=2)
    return daybrief.Facts(
        now.astimezone(),
        meetings=(daybrief.Meeting("Globex", today, now.replace(hour=14, minute=30), "Hiring manager"),
                  daybrief.Meeting("Initech", later.date(), later, "Recruiter screen", True)),
        due=("Umbrella", "Hooli"), applications=6,
        new=(daybrief.Match("Senior Platform Engineer", "Initech", 88),
             daybrief.Match("Staff Data Engineer", "Globex", 84), daybrief.Match("Backend Engineer", "Umbrella", 79)),
        queued=4)


def brief(folder: Path, now: datetime) -> list[str]:
    """Writes the brief's words and, with Kokoro here, its sound; returns what to say about it."""
    texts = [s["text"] for s in daybrief.write(made_up(now))]
    (folder / "brief-sample.txt").write_text("\n".join(texts) + "\n", encoding="utf-8")
    words = sum(len(t.split()) for t in texts)
    if not briefvoice.available():
        return [f"brief: {words} words in brief-sample.txt; no sound, as Kokoro isn't installed here"]
    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        clips = briefvoice.speak(texts, Path(scratch))
    took = time.monotonic() - started
    pcm, rate = b"", 0
    for clip in clips:
        with wave.open(io.BytesIO(clip)) as w:
            rate = w.getframerate()
            pcm += w.readframes(w.getnframes()) + quiet(BREATH, rate)
    write_wav(folder / "brief-sample.wav", pcm, rate)
    return [f"brief: {words} words, {len(pcm) / 2 / rate:.0f}s read by {briefvoice.VOICE} ({briefvoice.LABEL}), "
            f"made in {took:.0f}s"]


def main(argv: list[str] | None = None) -> None:
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("outdir", type=Path)
    args.add_argument("--no-brief", action="store_true", help="only Pip's sounds")
    opts = args.parse_args(argv)
    opts.outdir.mkdir(parents=True, exist_ok=True)
    said = sounds(opts.outdir, render_sounds())
    if not opts.no_brief:
        said += brief(opts.outdir, datetime.now().replace(hour=8, minute=30, second=0, microsecond=0))
    print("\n".join(said))
    print(f"written to {opts.outdir.resolve()}")


if __name__ == "__main__":
    main()
