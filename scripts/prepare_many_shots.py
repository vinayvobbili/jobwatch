"""Screenshot Batch Prepare on made-up jobs: the Queue with its button, the modal with packets ready to review and a
long list of jobs in every state (waiting, running, at the batch service, ready, failed), the picker with its cost, a
packet's Prepare dialog in the morning review with a redo's changes and a note for tonight, and Settings > Prepare with
overnight packets on.
Light and dark, at a wide window (the whole page check of the ui-style skill).

    python scripts/prepare_many_shots.py -o shots/              # queue-THEME.png, picker-, review-, settings-
    python scripts/prepare_many_shots.py --serve 8942           # the same made-up page to try by hand, until Ctrl+C

It writes its own watchlist and state in a temporary folder. Nothing is prepared: the background runner is held, so
no model or batch is called.
"""

from __future__ import annotations

import argparse
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright
from screenshots import serving

from jobwatch import config, cover, filelock, prepmany, prepnotes, resumeredo
from jobwatch.score import resume_id
from jobwatch.store import Store
from jobwatch.web import App, serve

WATCHLIST = ("companies:\n  - greenhouse:globex\nstate: state.db\ncache: cache\nfetch_every: off\nresume: cv.md\n"
             "prepare:\n  overnight: {on: true, at: \"22:00\", ready: 10, min_fit: 80}\n"
             "resume_kit: /usr/bin/true\n")  # never run here: it makes the dialog offer the resume's redo
COMPANIES = ("Initech", "Globex", "Umbrella", "Hooli", "Vandelay", "Acme", "Soylent", "Stark Works", "Wonka",
             "Gringotts", "Cyberdyne", "Tyrell", "Monarch", "Oscorp", "Wayne Labs", "Dunder", "Pied Piper",
             "Massive Dynamic")
TITLES = ("Staff Platform Engineer", "Senior Detection Engineer", "Lead Software Engineer",
          "Principal Security Engineer", "Senior Cloud Engineer", "Engineering Manager, Platform")
STATES = ("ready", "ready", "ready", "running", "asking", "asking", "waiting", "waiting", "failed", "ready", "asking",
          "failed")
EXPIRED = "The batch service let this request expire before answering. Retry it now, at the normal price."
NO_FIT = "resume-kit couldn't fit the resume on two pages."
LEFT = ((12, "Fit 59 is under 80"), (13, "Fit 56 is under 80"), (14, "The ready shelf is full (10)"),
        (15, "Possibly the same opening as Senior Cloud Engineer: check it first"), (16, "No fit score yet"),
        (17, "On hold: waiting on a referral"))
REDO = {"note": "lead with the detection work", "version": "globex-staff-2",
        "added": ["Built detection pipelines that cut alert triage time by half",
                  "Detection engineering, threat hunting, SIEM content"],
        "removed": ["Platform engineering, Kubernetes, Terraform"],
        "not_shown": ["a FedRAMP authorization"]}


def _stamp(t: datetime) -> str:
    return t.isoformat(timespec="seconds")


def _states(keys: list[str], now: datetime):
    """prep-many.json's items in every state, and last night's summary."""
    def put(d):
        for i, (key, state) in enumerate(zip(keys, STATES, strict=False)):
            it = d["items"][key]
            it.update(state=state, since=_stamp(now - timedelta(seconds=40 + 70 * i)),
                      rounds=2 if state == "asking" else 0, step="cover" if state == "running" else "",
                      done=[] if state == "waiting" else ["open", "tailor", "ats"],
                      usd=0.18 if state == "ready" else 0)
            if state == "failed":
                it["why"] = EXPIRED if i % 2 else NO_FIT
            if state == "running":
                it["mode"] = "live"
        night = now - timedelta(hours=10)
        left = [{"company": COMPANIES[c], "title": TITLES[c % len(TITLES)], "why": why} for c, why in LEFT]
        d["night"].update(last=_stamp(night), summary={
            "at": _stamp(night), "picked": [{"key": k, "company": "", "title": "", "fit": 90} for k in keys[:8]],
            "redo": [keys[0]], "shelf": 2, "usd": 1.46, "left_n": 15, "left": left})
    return put


def seed(folder: Path) -> Path:
    path = folder / "jobwatch.yaml"
    path.write_text(WATCHLIST, encoding="utf-8")
    (folder / "cv.md").write_text("Python, detection engineering, cloud platforms", encoding="utf-8")
    app, keys = App(path), []
    for i, company in enumerate(COMPANIES):
        link = f"https://careers.{company.lower().replace(' ', '')}.example/jobs/{i}"
        job = {"company": company, "title": TITLES[i % len(TITLES)], "status": "queued", "url": link}
        keys.append(app.post_add(job)["key"])
    cfg = config.load(path)
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    store = Store(cfg.state)
    now = datetime.now().astimezone()
    try:
        for i, key in enumerate(keys):
            store.save_score(key, rid, {"score": 95 - i * 3, "must_haves_met": 3, "must_haves_total": 4, "gaps": [],
                                        "summary": "Covers the platform work."})
        shaped = [{"id": "n0", "text": REDO["note"], "what": "resume", "scope": "night"}]
        prepmany.add(cfg, store, keys[:len(STATES)], "batch", by="night", notes={keys[0]: shaped})
        prepmany.edit(store, _states(keys, now))
        prepnotes.add(store, "keep the summary to three lines", "resume", "night", keep=True)
        prepnotes.add(store, "open with why this team, not with my title", "cover", "night")
        for key, state in zip(keys, STATES, strict=False):  # each ready packet: a resume, a letter and a redo
            if state != "ready":
                continue
            prepnotes.add(store, "put the incident response work first", "resume", "job", key=key)
            cover.save(store, key, "Hello team,\n\nThank you for reading.\n", "direct", "", "m")
            store.package(key).attach("Jordan_Rivera_Resume.pdf", b"%PDF-1 made up", "resume")
            where = cover.folder_of(store, key)
            where.mkdir(parents=True, exist_ok=True)
            filelock.write_json(where / resumeredo.FILE, REDO | {"at": _stamp(now)})
    finally:
        store.close()
    return path


def shoot(url: str, out: Path, theme: str, page) -> None:
    page.goto(f"{url}#queue")
    page.locator(".batch-open .bp-ready").wait_for()
    page.wait_for_timeout(1200)
    page.screenshot(path=out / f"queue-{theme}.png", full_page=True)
    page.locator(".batch-open").click()
    page.locator(".pm-ready").wait_for()
    page.wait_for_timeout(600)
    page.screenshot(path=out / f"batch-{theme}.png")
    for width in ("wide", "full"):
        page.evaluate("w => document.documentElement.dataset.width = w", width)
        page.wait_for_timeout(400)
        page.screenshot(path=out / f"batch-{width}-{theme}.png")
    page.evaluate("() => document.documentElement.dataset.width = 'standard'")
    page.get_by_role("button", name="Pick jobs to prepare").click()
    page.get_by_role("button", name="Best 10").click()
    page.locator(".pm-cost b").wait_for()
    page.wait_for_timeout(600)
    page.screenshot(path=out / f"picker-{theme}.png")
    page.keyboard.press("Escape")
    page.locator(".batch-open").click()
    page.locator(".pm-ready").click()
    page.locator(".prep-dialog .pn-redo").wait_for()
    page.wait_for_timeout(1200)
    page.screenshot(path=out / f"review-{theme}.png")
    page.locator(".prep-dialog .prep-note[data-what=cover]").scroll_into_view_if_needed()
    page.wait_for_timeout(400)
    page.screenshot(path=out / f"review-note-{theme}.png")
    page.keyboard.press("Escape")  # the packet, then the batch under it
    page.keyboard.press("Escape")
    page.locator(".pm-shade").wait_for(state="detached")
    print(f"{theme}: focus after closing: " + page.evaluate("() => document.activeElement.className"))
    page.goto("about:blank")
    page.goto(f"{url}#settings/ai")
    page.locator(".overnight-set").wait_for()
    page.locator(".overnight-set").scroll_into_view_if_needed()
    page.wait_for_timeout(900)
    page.screenshot(path=out / f"settings-{theme}.png")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = p.add_mutually_exclusive_group(required=True)
    what.add_argument("-o", "--out", type=Path)
    what.add_argument("--serve", type=int, metavar="PORT")
    p.add_argument("--width", type=int, default=2450)
    args = p.parse_args()
    prepmany.Runner.start = lambda self: None  # nothing is prepared: the states are made up
    prepmany.Runner.wake = lambda self: None
    with tempfile.TemporaryDirectory() as tmp:
        path = seed(Path(tmp))
        if args.serve:
            serve(path, port=args.serve, open_browser=False).serve_forever()
            return
        args.out.mkdir(parents=True, exist_ok=True)
        with serving(path, band=False) as url, sync_playwright() as pw:
            browser = pw.chromium.launch()
            for theme in ("light", "dark"):
                page = browser.new_page(viewport={"width": args.width, "height": 1300}, color_scheme=theme)
                errors: list[str] = []
                page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                shoot(url, args.out, theme, page)
                for e in errors:
                    print(f"{theme}: page error: {e}")
                page.close()
            browser.close()
    print(f"Wrote screenshots to {args.out}")


if __name__ == "__main__":
    main()
