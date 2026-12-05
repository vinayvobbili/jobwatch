"""Seed made-up Today cards scored by different models, to see what each card's bottom line and Why row say about a
strong fit (what the score found, never the score again), and take pictures of them with a headless browser.

    python scripts/demo/why_row.py -o /tmp/why-row --shots /tmp/why-row/shots

Made-up companies only. Globex's card (Sonnet, its requirements kept) holds off for two other roles there, so its Why
row says what the fit rests on; Umbrella's (a local model) has only a summary; Hooli's (agy) lists no must-haves, only
nice-to-haves; Soylent's kept neither, so its card says nothing for the fit at all. Needs Playwright
(`pip install -e ".[browser]"`).
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from jobwatch import config
from jobwatch.models import Job
from jobwatch.score import resume_id
from jobwatch.store import Store

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

WATCHLIST = "companies:\n  - lever:globex\nstate: state.db\ncache: cache\nfetch_every: off\nresume: cv.md\n" \
            "scoring: {auto: false}\n"
THEMES = ("light", "dark")


def req(text: str, verdict: str = "met", kind: str = "must_have", core: bool = False) -> dict:
    return {"id": text[:12], "requirement": text, "kind": kind, "core": core, "verdict": verdict, "evidence": [],
            "evidence_verified": True}


# (board, company, title, model, score, must-haves met and total, summary, requirements)
CARDS = [
    ("globex", "Globex", "Senior Software Engineer, Platform AI", "claude:claude-sonnet-5-5", 96, 4, 4,
     "Platform and Python services work line up; GPU serving isn't shown.",
     [req("5+ years of experience building Python services, ideally on AWS", core=True),
      req("Proficiency in Kubernetes operations", core=True), req("Bachelor's degree in Computer Science"),
      req("Experience with GPU model serving", "not_met", kind="nice_to_have")]),
    ("umbrella", "Umbrella", "Staff Backend Engineer", "local:mlx-community/Qwen3.5-9B-MLX-4bit", 84, 3, 4,
     "Event pipelines and Go services match the role, though on-call leadership is thin.", []),
    ("hooli", "Hooli", "Senior Data Platform Engineer", "agy:gemini-3.8-flash-medium", 100, 0, 0, "",
     [req("Strong Spark experience", kind="nice_to_have"), req("Hands-on Airflow", kind="nice_to_have")]),
    ("soylent", "Soylent", "Senior Software Engineer", "claude:claude-haiku-5", 88, 4, 4, "", []),
]


def build(out: Path) -> Path:
    """A fresh watchlist and state in `out` with the cards; returns the watchlist."""
    out.mkdir(parents=True, exist_ok=True)
    watchlist, mark = out / "jobwatch.yaml", out / ".why-row-demo"
    if (out / "state.db").exists() and not mark.exists():
        raise SystemExit(f"{out} holds a state.db and isn't this script's folder: nothing changed")
    mark.touch()
    watchlist.write_text(WATCHLIST, encoding="utf-8")
    (out / "cv.md").write_text("# Alex Rivera\n\nPython services on AWS, Kubernetes, Go, Spark, Airflow.\n")
    for old in out.glob("state.db*"):
        old.unlink()
    cfg = config.load(watchlist)
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    store = Store(cfg.state)
    try:
        for n, (board, name, title, model, score, met, total, summary, rows) in enumerate(CARDS):
            job = Job("lever", board, f"demo-{n}", title, f"https://jobs.example.com/{board}/{n}", company_name=name,
                      locations=["Boulder, CO (Remote)"], remote=True, description=f"{title} at {name}.",
                      posted=datetime.now(UTC) - timedelta(days=2 + n))
            store.sync("lever", board, [job])
            store.save_score(job.key, rid, {"score": score, "must_haves_met": met, "must_haves_total": total,
                                            "gaps": [r["requirement"] for r in rows if r["verdict"] != "met"
                                                     and r["kind"] == "must_have"],
                                            "summary": summary, "requirements": rows, "scored_by": model,
                                            "flags": []})
        long_ago = (date.today() - timedelta(days=20)).isoformat()
        store.add("Globex", "Data Engineer", status="applied", applied=long_ago)  # two more there: hold off
        store.add("Globex", "Site Reliability Engineer", status="queued")
    finally:
        store.close()
    return watchlist


def shoot(watchlist: Path, shots: Path) -> list[Path]:
    """Pictures of Today's cards in each theme; returns the files."""
    from playwright.sync_api import sync_playwright
    from screenshots import serving

    shots.mkdir(parents=True, exist_ok=True)
    made = []
    with serving(watchlist, band=False) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in THEMES:
            page = browser.new_page(viewport={"width": 1600, "height": 1300}, color_scheme=theme,
                                    reduced_motion="reduce")
            page.goto(f"{url}#today")
            page.wait_for_load_state("networkidle")
            page.locator(".card.job .verdict").first.wait_for()
            page.evaluate("t => { document.documentElement.dataset.theme = t; }", theme)
            page.wait_for_timeout(800)
            made.append(shots / f"today-{theme}.png")
            page.locator(".cards.grid-cards").screenshot(path=made[-1])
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
