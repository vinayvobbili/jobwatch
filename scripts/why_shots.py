"""Screenshot the job cards' Why row on made-up jobs: a strong fit whose bottom line is about the place with pay above
the target, a skip for low pay beside it, and a score with only its summary. Light and dark, the cards on Today and the
first card's Details.

    python scripts/why_shots.py -o shots/                 # NAME-today-THEME-WIDTH.png, NAME-details-THEME.png
    python scripts/why_shots.py -o shots/ --name before   # with PYTHONPATH at another checkout, to compare

It writes its own watchlist and state in a temporary folder; no model is called and no board is checked.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright
from screenshots import serving

from jobwatch import config
from jobwatch.models import Job
from jobwatch.score import resume_id
from jobwatch.store import Store

WATCHLIST = (
    "companies:\n  - greenhouse:globex\n  - greenhouse:initech\n  - greenhouse:umbrella\n"
    "state: state.db\ncache: cache\nfetch_every: off\nresume: cv.md\nkeywords:\n  Python: 2\n  Kafka: 2\n"
    "filters:\n  locations: [remote, Denver]\npay: {target: 150000-170000, floor: 120000}\n")
HUBS = ["Austin, Texas", "Chicago, Illinois", "Portland, Oregon", "Atlanta, Georgia"]
OFFICE = "Logistics: on-site visits to clients and our office in Austin (Downtown) 2/week."


def met(*subjects: str) -> list[dict]:
    return [{"requirement": s, "verdict": "met", "kind": "must_have", "core": True} for s in subjects]


# (company, title, locations, top of pay, the posting's text, its fit score)
JOBS = (
    ("globex", "Staff Engineer, Platform", HUBS, 200_000, OFFICE,
     {"score": 98, "must_haves_met": 7, "must_haves_total": 7, "gaps": [], "flags": [],
      "requirements": met("Python services", "Kafka", "Kubernetes"),
      "summary": "The resume covers every must-have, with production services behind each."}),
    ("initech", "Senior Engineer, Data", ["Remote (United States)"], 110_000, "Build data services.",
     {"score": 84, "must_haves_met": 4, "must_haves_total": 5, "gaps": ["data modeling"], "flags": [],
      "requirements": met("Python services", "streaming pipelines"),
      "summary": "Most must-haves are covered; the warehouse tool is the one missing."}),
    ("umbrella", "Engineer, Developer Tools", ["Remote (United States)"], 185_000, "Build developer tools.",
     {"score": 78, "must_haves_met": 3, "must_haves_total": 4, "gaps": ["Go"], "flags": [],
      "summary": "Tooling work lines up well, while the Go services are new."}),
)


# In the page: each Why bullet that has an icon in the open details, as "sign: the icon's colour and size".
MARKS = """() => [...document.querySelectorAll(".whylist li > svg")].filter(s => !s.closest(".card.job"))
  .map(s => s.parentElement.className + ": " + getComputedStyle(s).color + ", "
    + Math.round(s.getBoundingClientRect().width) + "px")"""


def seed(folder: Path) -> Path:
    path = folder / "jobwatch.yaml"
    path.write_text(WATCHLIST, encoding="utf-8")
    (folder / "cv.md").write_text("Python services, Kafka, Kubernetes", encoding="utf-8")
    cfg = config.load(path)
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    now = datetime.now(UTC)
    store = Store(cfg.state)
    try:
        for n, (company, title, locations, pay, text, fit) in enumerate(JOBS):
            job = Job(source="greenhouse", company=company, id=str(n), company_name=company.title(), title=title,
                      url=f"https://boards.example/{n}", locations=locations, remote=True, description=text,
                      salary_min=pay - 40_000, salary_max=pay, posted=now - timedelta(days=2 + n))
            stamp = now.isoformat()
            with store.db:
                store.db.execute("INSERT INTO jobs (key, source, company, data, first_seen, last_seen, status, "
                                 "status_at) VALUES (?, ?, ?, ?, ?, ?, 'new', ?)",
                                 (job.key, job.source, job.company, json.dumps(job.to_dict()), stamp, stamp, stamp))
            store.save_score(job.key, rid, fit)
    finally:
        store.close()
    return path


def shoot(out: Path, name: str, themes=("light", "dark"), widths=(1280, 1920)) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    taken = []
    with tempfile.TemporaryDirectory() as tmp, serving(seed(Path(tmp)), band=False) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in themes:
            for width in widths:
                page = browser.new_page(viewport={"width": width, "height": 1100}, color_scheme=theme,
                                        reduced_motion="reduce")
                page.on("pageerror", lambda e: print(f"page error: {e}"))
                page.goto(f"{url}#today")
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(1500)
                cards = page.locator("main .card.job")
                if not cards.count():
                    page.screenshot(path=out / f"{name}-no-cards.png")
                    raise SystemExit(f"no job cards on Today; see {out / f'{name}-no-cards.png'}")
                boxes = [cards.nth(i).bounding_box() for i in range(cards.count())]
                left, top = min(b["x"] for b in boxes), min(b["y"] for b in boxes)
                right = max(b["x"] + b["width"] for b in boxes)
                bottom = max(b["y"] + b["height"] for b in boxes)
                taken.append(out / f"{name}-today-{theme}-{width}.png")
                page.screenshot(path=taken[-1], full_page=True, animations="disabled",
                                clip={"x": left - 8, "y": top - 8, "width": right - left + 16,
                                      "height": bottom - top + 16})
                for i, box in enumerate(boxes):
                    why = cards.nth(i).locator(".krow[data-row='why']").inner_text()
                    print(f"{theme} {width} card {i + 1} ({round(box['height'])}px): {' | '.join(why.split(chr(10)))}")
                if width == widths[0]:
                    cards.filter(has_text="Globex").get_by_role("button", name="Details").first.click()
                    page.wait_for_timeout(1500)
                    taken.append(out / f"{name}-details-{theme}.png")
                    page.screenshot(path=taken[-1], animations="disabled")
                    marks = page.evaluate(MARKS)
                    if marks:
                        print(f"{theme} details' marked bullets: {marks}")
                page.close()
        browser.close()
    return taken


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-o", "--out", type=Path, default=Path("shots"))
    ap.add_argument("--name", default="why", help="what the files' names start with")
    args = ap.parse_args(argv)
    for path in shoot(args.out, args.name):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
