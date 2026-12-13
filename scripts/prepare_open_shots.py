"""Screenshot the still-open look on made-up jobs: the Prepare dialog's (a posting found closed, one that can't be
confirmed, the rows' "made on" lines on a letter written before its resume was built), then Apply's (the waiting tab,
and the dialog for a posting found closed). Light and dark.

    python scripts/prepare_open_shots.py -o shots/     # open-STATE-THEME.png, made-THEME.png, apply-*-THEME.png
    python scripts/prepare_open_shots.py --serve 8941  # the same made-up page to try by hand, until Ctrl+C

It writes its own watchlist and state in a temporary folder; the look's answer is made up, so no board is checked and
no model is called.
"""

from __future__ import annotations

import argparse
import os
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright
from screenshots import serving

from jobwatch import config, cover, stillopen
from jobwatch.store import Store
from jobwatch.web import App, serve

WATCHLIST = "companies:\n  - greenhouse:globex\nstate: state.db\ncache: cache\nfetch_every: off\n"
# (company, title, what the made-up look answers)
JOBS = (
    ("Initech", "Senior Field Engineer", ("closed", "is no longer accepting applications (found closed Jan 5).")),
    ("Umbrella", "Lead Software Engineer", ("unknown", "that site doesn't let jobwatch read it")),
    ("Globex", "Staff Platform Engineer", ("open", "")),
)
SLOW = 5  # seconds the open job's look takes, so the waiting tab can be seen


def seed(folder: Path) -> tuple[Path, dict[str, str]]:
    path = folder / "jobwatch.yaml"
    path.write_text(WATCHLIST, encoding="utf-8")
    app, keys = App(path), {}
    for company, title, _ in JOBS:
        link = f"https://careers.{company.lower()}.example/jobs/1"
        keys[company] = app.post_add({"company": company, "title": title, "status": "queued", "url": link})["key"]
    store = Store(config.load(path).state)
    try:  # a letter from four days ago, then a resume built since
        key = keys["Initech"]
        cover.save(store, key, "Hello Initech team,\n\nThank you for your time.\n", "direct", "", "m")
        then = time.time() - 4 * 86400
        os.utime(cover.folder(store, key) / "v1.md", (then, then))
        store.package(key).attach("Jordan_Rivera_Resume_Initech.pdf", b"%PDF-1 made up", "resume")
    finally:
        store.close()
    return path, keys


def made_up(keys: dict[str, str]):
    """stillopen's live look, answering from JOBS."""
    answers = {keys[company]: (company, title, answer) for company, title, answer in JOBS}

    def look(cfg, key, get, page):
        company, title, (state, why) = answers[key]
        if state == "open":
            time.sleep(SLOW)
        say = f"{company}: {title} {why}" if state == "closed" else \
            f"jobwatch couldn't confirm that {company}: {title} is still open: {why}."
        return {"key": key, "state": state, "say": say, "day": "Jan 5", "cached": False,
                "url": f"https://careers.{company.lower()}.example/jobs/1"}
    return look


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = p.add_mutually_exclusive_group(required=True)
    what.add_argument("-o", "--out", type=Path)
    what.add_argument("--serve", type=int, metavar="PORT")
    p.add_argument("--width", type=int, default=1280)
    args = p.parse_args()
    if args.serve:
        with tempfile.TemporaryDirectory() as tmp:
            path, keys = seed(Path(tmp))
            stillopen._look = made_up(keys)
            serve(path, port=args.serve, open_browser=False).serve_forever()
        return
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        path, keys = seed(Path(tmp))
        stillopen._look = made_up(keys)
        with serving(path, band=False) as url, sync_playwright() as pw:
            browser = pw.chromium.launch()
            for theme in ("light", "dark"):
                page = browser.new_page(viewport={"width": args.width, "height": 900}, color_scheme=theme)
                errors: list[str] = []
                page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                for company, _, (state, _) in JOBS[:2]:
                    page.goto("about:blank")
                    page.goto(f"{url}#queue")
                    page.locator(f'[id="job-{keys[company]}"] .prepare-go').click()
                    page.locator('.prep-dialog [data-run="all"]').click()
                    page.locator(f'.prep-gate[data-state="{state}"]').wait_for()
                    page.wait_for_timeout(900)  # let entrance animations settle
                    page.screenshot(path=args.out / f"open-{state}-{theme}.png")
                page.goto("about:blank")
                page.goto(f"{url}#queue")
                page.locator(f'[id="job-{keys["Initech"]}"] .prepare-go').click()
                page.locator('.prep-act[data-act="cover"] .pa-stale').wait_for()
                page.locator('.prep-act[data-act="cover"]').scroll_into_view_if_needed()
                page.wait_for_timeout(900)
                page.screenshot(path=args.out / f"made-{theme}.png")
                page.goto("about:blank")
                page.goto(f"{url}#queue")
                with page.context.expect_page() as tab:
                    page.locator(f'[id="job-{keys["Globex"]}"] a.act-apply').click()
                tab.value.locator(".apply-wait").wait_for()
                tab.value.wait_for_timeout(2000)
                tab.value.screenshot(path=args.out / f"apply-wait-{theme}.png")
                tab.value.close()
                page.locator(f'[id="job-{keys["Initech"]}"] a.act-apply').click()
                page.locator(".shut-dialog").wait_for()
                page.wait_for_timeout(900)
                page.screenshot(path=args.out / f"apply-closed-{theme}.png")
                for e in errors:
                    print(f"{theme}: page error: {e}")
                page.close()
            browser.close()
    print(f"Wrote screenshots to {args.out}")


if __name__ == "__main__":
    main()
