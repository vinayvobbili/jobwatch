"""Seed made-up queued jobs with the documents Prepare keeps (a tailored resume, a resume score, an ATS check, a cover
letter) and take pictures of the cards' foot and the score badges (light and dark, Standard, Wide and Full widths) with
a headless browser. Prints how tall each card's foot came out.

    python scripts/demo/queue_foot.py -o /tmp/queue-foot --shots /tmp/queue-foot/shots

Made-up companies and people only. Initech has everything kept (and an application there to wait on, so Snooze shows),
Globex a check made before its posting changed, Umbrella nothing yet, Acme a resume held for its headline and
summary (its Prepare dialog can't call it ready to apply); Hooli is an application with both scores. Needs
Playwright (`pip install -e ".[browser]"`).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from jobwatch import config, cover, prepare, resumescore
from jobwatch.score import resume_id
from jobwatch.store import Store

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

WATCHLIST = "companies:\n  - greenhouse:initech\nstate: state.db\ncache: cache\nfetch_every: off\nresume: resume.txt\n"
WIDTHS = ("standard", "wide", "full")
THEMES = ("light", "dark")
POSTING = "Build data pipelines.\n\nRequirements:\n- Python\n- Kubernetes\n- Terraform\n- Airflow\n"
SCORE = {
    "backend": "agy:model-a", "pdf": "/cache/builds/Jordan_Rivera_Resume.pdf", "pages": 2, "version": "demo",
    "scored_at": "2026-11-30T16:22:05-05:00", "flags": [], "errors": {},
    "matches": [{"job": {"title": "Platform Engineer"}, "score": 81, "must_haves_met": 9, "must_haves_total": 11,
                 "summary": "Strong pipelines background.", "gaps": ["Production Airflow experience."],
                 "gap_notes": {}, "requirements": []}],
}


def check(score: int, found: list[str], missing: list[str]) -> dict:
    """An ATS result as ats.check returns it."""
    return {"file": "Jordan_Rivera_Resume.txt", "tailored": True, "read_with": "text", "chars": 2400, "score": score,
            "found": [{"term": t, "kind": "must", "count": 1} for t in found],
            "missing": [{"term": t, "kind": "must", "count": 2} for t in missing], "checks": []}


def build(out: Path) -> Path:
    """A fresh watchlist and state in `out` with the cards; returns the watchlist."""
    out.mkdir(parents=True, exist_ok=True)
    watchlist, mark = out / "jobwatch.yaml", out / ".queue-foot-demo"
    if (out / "state.db").exists() and not mark.exists():
        raise SystemExit(f"{out} holds a state.db and isn't this script's folder: nothing changed")
    mark.touch()
    # any command that exists counts as resume-kit set up (nothing here runs it), so Prepare can be the next step
    watchlist.write_text(WATCHLIST + f"resume_kit: {sys.executable}\n", encoding="utf-8")
    (out / "resume.txt").write_text("Jordan Rivera\nPython, Kubernetes, Terraform\n", encoding="utf-8")
    for old in out.glob("state.db*"):
        old.unlink()
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        def queued(company: str, title: str, fit: int) -> str:
            job = store.add(company, title, status="queued", description=POSTING, location="Boulder, CO",
                            url=f"https://jobs.example.com/{company.lower()}")
            store.save_score(job.key, resume_id(cfg.resume),
                             {"score": fit, "must_haves_met": 4, "must_haves_total": 5, "gaps": ["Airflow"],
                              "summary": "Good.", "scored_by": "claude:claude-sonnet-5-5", "flags": []})
            return job.key

        def keep(key: str, score: int, older: bool = False):
            store.package(key).attach("Jordan_Rivera_Resume.txt", b"Jordan Rivera\nPython, Kubernetes\n", "resume")
            # scored after the resume was attached, or (older) before it was rebuilt
            made = SCORE["scored_at"] if older else datetime.now().astimezone().isoformat()
            resumescore.record(store, key, json.dumps({**SCORE, "scored_at": made}))
            job, _ = store.find(key)
            prepare.save_ats(store, job, job, check(score, ["Python", "Kubernetes"], ["Airflow", "Terraform"]),
                             prepare.resume_for(cfg, store, job))
            cover.save(store, key, "Hello,\n\nA made-up letter.", "direct", "", "m")

        key = queued("Initech", "Platform Engineer", 86)
        keep(key, 47)
        store.add("Initech", "Support Analyst", status="applied")
        key = queued("Globex", "Senior Data Engineer", 74)
        keep(key, 82, older=True)
        store.replace_text(key, POSTING + "- Scala\n")
        queued("Umbrella", "Infrastructure Engineer", 68)
        key = queued("Acme", "Reliability Engineer", 71)  # a resume held: its headline and summary wait for you
        package = store.package(key)
        name = package.attach("Jordan_Rivera_Resume_Acme.txt", b"Jordan Rivera\nPython\n", "resume", auto_draft=True)
        package.mark(name, wording={"ready": False, "source": "general", "headline": "Platform Engineer",
                                    "summary": "Builds data pipelines.", "why": "Not written for this job."})
        job =store.add("Hooli", "Field Engineer", status="applied", description=POSTING)
        keep(job.key, 63)
    finally:
        store.close()
    return watchlist


def shoot(watchlist: Path, shots: Path) -> list[Path]:
    """Pictures of the Queue, the check's dialog and the Applications views in each theme and width."""
    from playwright.sync_api import sync_playwright
    from screenshots import serving

    shots.mkdir(parents=True, exist_ok=True)
    made = []
    with serving(watchlist, band=False) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in THEMES:
            for width in WIDTHS:
                page = browser.new_page(viewport={"width": 1920, "height": 1100}, color_scheme=theme,
                                        reduced_motion="reduce")
                look = "([t, w]) => Object.assign(document.documentElement.dataset, { theme: t, width: w })"
                page.goto(f"{url}#queue")
                page.wait_for_load_state("networkidle")
                page.locator(".card.job").first.wait_for()
                page.evaluate(look, [theme, width])
                page.wait_for_timeout(1200)
                made.append(shots / f"queue-{theme}-{width}.png")
                page.screenshot(path=made[-1], full_page=True)
                print(theme, width, "card width and foot height:", page.evaluate(
                    "[...document.querySelectorAll('.card.job')].map(c => "
                    "[c.offsetWidth, c.querySelector('.jc-foot').offsetHeight])"))
                if width == "standard":  # the job's page, with "Mark it as applied", and the Queue as a table
                    page.locator(".card.job", has_text="Umbrella").locator(".act-details").click()
                    page.locator(".applied-elsewhere").wait_for()
                    page.wait_for_timeout(900)
                    made.append(shots / f"details-{theme}.png")
                    page.screenshot(path=made[-1])
                    page.keyboard.press("Escape")
                    page.evaluate("() => { settings.display = { ...settings.display, list: 'table' }; render(); }")
                    page.locator("tr.jrow").first.wait_for()
                    page.wait_for_timeout(900)
                    made.append(shots / f"table-{theme}.png")
                    page.screenshot(path=made[-1])
                    page.evaluate("() => { settings.display = { ...settings.display, list: 'cards' }; render(); }")
                    page.locator(".card.job").first.wait_for()
                    page.wait_for_timeout(900)
                if width != "full":  # the Prepare dialog on the job with everything kept, and on the one with nothing
                    for company in ("Initech", "Umbrella", "Acme"):
                        page.locator(".card.job", has_text=company).locator(".prepare-go").click()
                        page.locator(".prep-act").nth(3).wait_for()
                        page.wait_for_timeout(600)
                        made.append(shots / f"prepare-{company.lower()}-{theme}-{width}.png")
                        page.screenshot(path=made[-1])
                        page.keyboard.press("Escape")
                if width == "standard":  # a narrow window, Remove under the pointer, then a job put on hold
                    page.set_viewport_size({"width": 820, "height": 1100})
                    page.locator(".card.job", has_text="Initech").locator(".act-remove").hover()
                    page.wait_for_timeout(600)
                    made.append(shots / f"queue-narrow-{theme}.png")
                    page.screenshot(path=made[-1], full_page=True)
                    page.set_viewport_size({"width": 1920, "height": 1100})
                    page.locator(".card.job", has_text="Umbrella").locator(".act-hold").click()
                    page.wait_for_timeout(600)
                    made.append(shots / f"hold-ask-{theme}.png")
                    page.screenshot(path=made[-1])
                    page.locator(".hold-ask .hold-suggest").click()
                    page.locator(".held-list").wait_for()
                    page.locator(".held-list").scroll_into_view_if_needed()
                    page.wait_for_timeout(600)
                    made.append(shots / f"held-{theme}.png")
                    page.screenshot(path=made[-1])
                    page.locator(".held-job button.act-queue").click()
                    page.locator(".card.job", has_text="Umbrella").wait_for()
                    page.wait_for_timeout(600)
                if width == "wide":
                    page.locator("button.rscore.ats").first.click()
                    dialog = page.get_by_role("dialog", name="Keyword pass")
                    dialog.wait_for()
                    page.wait_for_timeout(600)
                    made.append(shots / f"dialog-{theme}.png")
                    page.screenshot(path=made[-1])
                    page.keyboard.press("Escape")
                    page.goto(f"{url}#applied")
                    page.wait_for_load_state("networkidle")
                    page.locator(".card.app").first.wait_for()
                    page.evaluate(look, [theme, width])
                    page.wait_for_timeout(1200)
                    made.append(shots / f"applications-{theme}.png")
                    page.screenshot(path=made[-1], full_page=True)
                    page.goto(f"{url}#company/Initech")
                    page.locator(".pagehead h1", has_text="Initech").wait_for()
                    page.wait_for_load_state("networkidle")
                    page.evaluate(look, [theme, width])
                    page.wait_for_timeout(1200)
                    made.append(shots / f"company-{theme}.png")
                    page.screenshot(path=made[-1], full_page=True)
                page.close()
        browser.close()
    return made


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", type=Path, required=True, help="the demo's folder")
    ap.add_argument("--shots", type=Path, help="also take pictures of the cards into this folder")
    args = ap.parse_args()
    watchlist = build(args.out)
    print(f"Demo watchlist: {watchlist}")
    if args.shots:
        for path in shoot(watchlist, args.shots):
            print(path)


if __name__ == "__main__":
    main()
