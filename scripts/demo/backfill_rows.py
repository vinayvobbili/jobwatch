"""Seed made-up Activity rows of a resume-score backfill, to see how they read beside a score asked for today, and take
pictures of the Scored list with a headless browser.

    python scripts/demo/backfill_rows.py -o /tmp/backfill --shots /tmp/backfill/shots

Made-up companies only; resume-kit is stood in for, so nothing is scored. Globex was scored today; then a backfill over
past applications scores Initech, skips Umbrella and Hooli (their sent resumes fail today's fact checks) and fails on
Soylent (the scorer ran out). Needs Playwright (`pip install -e ".[browser]"`).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from jobwatch import config, resumescore, tailor
from jobwatch.store import Store

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

WATCHLIST = "companies:\n  - lever:globex\nstate: state.db\ncache: cache\nfetch_every: off\nscoring: {auto: false}\n"
VIEWS = (("light", 1280), ("dark", 1280), ("light", 1920), ("dark", 860))
# (company, title, status, what the stand-in resume-kit does with its resume, in a backfill)
APPLICATIONS = (("Globex", "Platform Engineer", "applied", "scores", False),
                ("Initech", "Data Engineer", "rejected", "scores", True),
                ("Umbrella", "Backend Engineer", "rejected", "stale", True),
                ("Hooli", "Site Reliability Engineer", "rejected", "stale", True),
                ("Soylent", "Software Engineer", "rejected", "fails", True))


def _kit(argv, **kw):
    """Stands in for `resume list` and `resume score VERSION --json`: the version's name says what happens."""
    argv = argv[3:] if argv[0] == "nice" else argv
    if argv[1] == "list":
        listed = [{"name": f"{c.lower()}-{how}", "title": t, "output": "Alex_Rivera_Resume", "posting": "",
                   "applied": ""} for c, t, _, how, _ in APPLICATIONS]
        return subprocess.CompletedProcess(argv, 0, json.dumps(listed), "")
    version = argv[2]
    if version.endswith("stale"):
        return subprocess.CompletedProcess(argv, 1, "", f"error: {version} fails fact checks:\n  a claim since "
                                                        "withdrawn")
    if version.endswith("fails"):
        return subprocess.CompletedProcess(argv, 1, "", "shortlist failed (1): out of quota")
    scored = {"version": version, "backend": "local", "matches": [{
        "job": {"title": version}, "score": 82, "must_haves_met": 8, "must_haves_total": 10,
        "gaps": ["Production Kubernetes experience."]}]}
    return subprocess.CompletedProcess(argv, 0, json.dumps(scored), "")


def build(out: Path) -> Path:
    """A fresh watchlist and state in `out` with the applications and their rows; returns the watchlist."""
    out.mkdir(parents=True, exist_ok=True)
    watchlist, mark = out / "jobwatch.yaml", out / ".backfill-demo"
    if (out / "state.db").exists() and not mark.exists():
        raise SystemExit(f"{out} holds a state.db and isn't this script's folder: nothing changed")
    mark.touch()
    watchlist.write_text(WATCHLIST, encoding="utf-8")
    for old in out.glob("state.db*"):
        old.unlink()
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    applied = (date.today() - timedelta(days=40)).isoformat()
    try:
        batch = resumescore.batch_start()
        with mock.patch.object(subprocess, "run", _kit), mock.patch.object(tailor, "command", lambda _: ["resume"]):
            for company, title, status, how, backfill in APPLICATIONS:
                key = store.add(company, title, status=status, applied=applied).key
                try:
                    resumescore.run(cfg, store, key, f"{company.lower()}-{how}", batch=batch if backfill else "")
                except resumescore.ResumeScoreError:
                    pass  # said in Activity, which is what this shows
    finally:
        store.close()
    return watchlist


def shoot(watchlist: Path, shots: Path) -> list[Path]:
    """Pictures of Activity's Scored list in each theme and width; returns the files."""
    from playwright.sync_api import sync_playwright
    from screenshots import serving

    shots.mkdir(parents=True, exist_ok=True)
    made = []
    with serving(watchlist, band=False) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme, width in VIEWS:
            page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=theme,
                                    reduced_motion="reduce")
            page.add_init_script("localStorage.setItem('jobwatch.activity.kind', 'score,pay,logos')")
            page.goto(f"{url}#activity")
            page.wait_for_load_state("networkidle")
            page.get_by_role("button", name="Scored").first.click()
            page.locator("div.act.backfill").first.wait_for()
            page.evaluate("t => { document.documentElement.dataset.theme = t; }", theme)
            page.wait_for_timeout(800)
            made.append(shots / f"activity-{theme}-{width}.png")
            page.screenshot(path=made[-1])
            page.close()
        browser.close()
    return made


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", type=Path, required=True, help="the demo's folder")
    ap.add_argument("--shots", type=Path, help="also take pictures of the list into this folder")
    args = ap.parse_args()
    watchlist = build(args.out)
    print(f"Demo watchlist: {watchlist}")
    if args.shots:
        for path in shoot(watchlist, args.shots):
            print(path)


if __name__ == "__main__":
    main()
