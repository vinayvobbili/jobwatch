"""Screenshot Today's "Score it" on made-up jobs, light and dark: the add form, the wait while it scores, the scored
card, one with no posting text, and the Applications tab's add form (which adds as before).

    python scripts/score_first_shots.py -o shots/

It writes its own watchlist and state in a temporary folder and stands in for the scorer: no model is called and no
board is checked. Exits non-zero if the page had a script error.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from screenshots import serving

from jobwatch import score, watch

WATCHLIST = ("companies:\n  - greenhouse:globex\nstate: state.db\ncache: cache\nfetch_every: off\nresume: cv.md\n"
             "scoring: {auto: false}\nfilters:\n  titles: [engineer]\n")
FIT = {"score": 72, "must_haves_met": 2, "must_haves_total": 4, "gaps": ["Go services in production", "Terraform"],
       "summary": "The Python and data work line up well; the Go services would be new.",
       "requirements": [{"requirement": r, "verdict": v, "kind": "must_have", "evidence": []} for r, v in
                        (("Python services", "met"), ("Streaming pipelines", "met"), ("Go services", "not_met"),
                         ("Infrastructure as code", "partial"))]}
POSTING = ("Build developer tools.\nRequirements\n- 6+ years building Python services\n- Go services in production\n"
           "- This role is on-site in our Boulder office.\nPay: $150,000 - $170,000")
WAIT_S = 4  # long enough to photograph the spinner counting


def stand_in(jobs, *args, **kwargs):
    time.sleep(WAIT_S)
    return {j.key: dict(FIT) for j in jobs}, {}


def add_job(page, company: str, text: str):
    page.get_by_role("button", name="Add a job").click()
    page.get_by_placeholder("Company").fill(company)
    page.get_by_placeholder("Job title").fill("Developer Tools Lead")
    page.get_by_placeholder("Paste the posting here").fill(text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-o", "--out", type=Path, required=True)
    out = ap.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    watch.score_jobs = stand_in
    score.installed = lambda: True  # the stand-in is the scorer
    os.environ["RESUME_KIT_CONTENT"] = str(out / "no-profile")  # never this computer's own profile
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in ("light", "dark"):
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                (folder / "jobwatch.yaml").write_text(WATCHLIST, encoding="utf-8")
                (folder / "cv.md").write_text("Python services, streaming pipelines", encoding="utf-8")
                with serving(folder / "jobwatch.yaml", band=False) as url:
                    page = browser.new_page(color_scheme=theme, viewport={"width": 1360, "height": 1000})
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    shot = lambda name, t=theme, pg=page: pg.screenshot(path=out / f"{name}-{t}.png")  # noqa: E731
                    page.goto(url + "#today")
                    page.wait_for_load_state("networkidle")
                    add_job(page, "Initech", POSTING)
                    shot("1-form")
                    page.get_by_role("button", name="Score it", exact=True).click()
                    card = page.locator(".decide-card")
                    expect(card.locator(".dc-wait")).to_be_visible()
                    page.wait_for_timeout(2200)
                    shot("2-scoring")
                    expect(card.locator(".dc-cols")).to_be_visible(timeout=20_000)
                    page.wait_for_timeout(1500)
                    shot("3-scored")
                    add_job(page, "Globex", "")
                    page.get_by_role("button", name="Score it", exact=True).click()
                    expect(page.locator(".dc-paste")).to_be_visible(timeout=20_000)
                    page.wait_for_timeout(800)
                    shot("4-no-text")
                    page.locator('[data-tab="applied"]').first.click()
                    page.wait_for_load_state("networkidle")
                    page.get_by_role("button", name="Add an application").click()
                    page.get_by_placeholder("Company").fill("Umbrella")
                    page.get_by_placeholder("Job title").fill("Platform Lead")
                    expect(page.get_by_role("button", name="Score it")).to_have_count(0)
                    page.wait_for_timeout(600)
                    shot("5-applications-form")
                    page.get_by_role("button", name="Add", exact=True).click()
                    page.get_by_role("button", name="Done", exact=True).click()  # past the offer to watch its board
                    expect(page.locator(".card.app")).to_contain_text("Platform Lead", timeout=20_000)
                    page.close()
        browser.close()
    print("\n".join(errors) or f"shots in {out}, no script errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
