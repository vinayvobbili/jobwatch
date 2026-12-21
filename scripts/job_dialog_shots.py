"""Screenshot the job dialog on made-up jobs: the top block, Why and Gaps, the quiet strip and the folded posting, then
the posting opened and Pip's slide-over panel open. Light and dark, Standard, Wide and Full.

    python scripts/job_dialog_shots.py -o shots/          # NAME-THEME-WIDTH-{closed,posting,pip}.png

It writes its own watchlist and state in a temporary folder (why_shots.py's seed); no model is called.
"""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

import why_shots
from playwright.sync_api import sync_playwright
from screenshots import serving

from jobwatch import config
from jobwatch.models import Job
from jobwatch.store import Store

POSTING = "\n\n".join(
    f"{head}\n" + "\n".join(f"- {line} {n}" for n, line in enumerate(
        ["Design and run production services in Python", "Own the on-call rotation with your team",
         "Work with product to shape what ships next", "Write clear docs that new people can follow"] * 2))
    for head in ("About the team", "What you will do", "What we look for", "Benefits", "How we work", "The process"))
WIDTHS = {"standard": 1440, "wide": 1920, "full": 2450}


NOTE = ("Long shot: posting is on-site in Austin, will consider remote in the second round if they are open to it. "
        "Ask the recruiter about the relocation budget before the first call.")


def seed(folder: Path) -> Path:
    """why_shots' jobs, with an undated note on the first one so the History block shows."""
    path = why_shots.seed(folder)
    cfg = config.load(path)
    store = Store(cfg.state)
    try:
        store.track(Job(source="greenhouse", company="globex", id="0", title="", url="").key, note=NOTE)
    finally:
        store.close()
    return path


def shoot(out: Path, name: str) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    why_shots.JOBS = tuple((c, t, loc, pay, POSTING, fit) for c, t, loc, pay, _, fit in why_shots.JOBS)
    taken = []
    with (tempfile.TemporaryDirectory() as tmp, sync_playwright() as p,
          serving(seed(Path(tmp)), band=False) as url):
        browser = p.chromium.launch()
        for theme in ("light", "dark"):
            for width, px in WIDTHS.items():
                page = browser.new_page(viewport={"width": px, "height": 1200}, color_scheme=theme,
                                        reduced_motion="reduce")
                page.on("pageerror", lambda e: print(f"page error: {e}"))
                page.goto(f"{url}#today")
                page.wait_for_load_state("networkidle")
                page.evaluate(f"document.documentElement.dataset.width = '{width}'")
                page.wait_for_timeout(1200)
                # a perfect fit with a place warning, then a fit with gaps (closed, posting opened, Pip's panel open)
                opened = [("closed", None), ("posting", ".jd-posting > summary"), ("pip", ".jd-pip-fab")]
                for company, shots in (("Initech", [("gaps", None)]), ("Globex", opened)):
                    card = page.locator("main .card.job").filter(has_text=company)
                    card.get_by_role("button", name="Details").first.click()
                    page.wait_for_selector(".jd-posting")
                    page.wait_for_timeout(1200)
                    for label, click in shots:
                        if click:
                            page.locator(click).click()
                            page.wait_for_timeout(700)
                        taken.append(out / f"{name}-{theme}-{width}-{label}.png")
                        page.screenshot(path=taken[-1], animations="disabled")
                    page.keyboard.press("Escape")
                    page.keyboard.press("Escape")
                page.close()
        browser.close()
    return taken


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-o", "--out", type=Path, default=Path("shots"))
    ap.add_argument("--name", default="jobdialog")
    args = ap.parse_args(argv)
    for path in shoot(args.out, args.name):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
