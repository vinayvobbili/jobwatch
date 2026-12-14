"""Today's "Score it" in a real browser: the job is scored without being queued and stays at the top of Today, though
the title filter would hide it, until Queue or Skip. One with no posting text says to paste it, and scores once it is.
Companies are made up, and the scorer is a stand-in."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import pytest
import yaml

from jobwatch import config, watch
from jobwatch.store import Store

from .test_browser import browser, page, sync_api  # noqa: F401 (fixtures)

expect = sync_api.expect
FIT = {"score": 71, "must_haves_met": 1, "must_haves_total": 2, "gaps": ["Go services"], "summary": "Half of it.",
       "requirements": [{"requirement": "Python services", "verdict": "met", "kind": "must_have", "evidence": []},
                        {"requirement": "Go services", "verdict": "not_met", "kind": "must_have", "evidence": []}]}


@pytest.fixture
def watchlist(tmp_path, monkeypatch):
    path = tmp_path / "jobwatch.yaml"
    (tmp_path / "cv.md").write_text("Python")
    path.write_text(yaml.safe_dump({"companies": ["greenhouse:acme"], "filters": {"titles": ["engineer"]},
                                    "resume": "cv.md", "scoring": {"auto": False},
                                    "state": "state.db", "cache": "cache"}))
    monkeypatch.setattr(watch, "score_jobs", lambda jobs, *a, **kw: ({j.key: dict(FIT) for j in jobs}, {}))
    return path


def add(page, company, text=""):
    page.get_by_role("button", name="Add a job").click()
    page.get_by_placeholder("Company").fill(company)
    page.get_by_placeholder("Job title").fill("Office Wizard")
    page.get_by_placeholder("Paste the posting here").fill(text)
    page.get_by_role("button", name="Score it", exact=True).click()


def status(watchlist, company):
    store = Store(config.load(watchlist).state)
    try:
        return store.find(f"manual:{company.lower()}:office-wizard")[1]["status"]
    finally:
        store.close()


def test_score_first_then_queue_or_skip(page, watchlist):
    add(page, "Initech", "Build services in Python and Go.")
    card = page.locator(".decide-card")
    expect(card).to_contain_text("Must-haves: 1 of 2 met")
    expect(card.locator(".gaplist")).to_contain_text("Go services")
    page.reload()
    expect(card).to_contain_text("Initech")  # still pinned, though no title of yours is in it
    assert status(watchlist, "Initech") != "queued"
    card.get_by_role("button", name="Queue").click()
    expect(card).to_have_count(0)
    assert status(watchlist, "Initech") == "queued"

    add(page, "Globex")
    expect(card).to_contain_text("There is no posting text yet")
    card.get_by_label("The posting's text").fill("Build services in Python.")
    card.get_by_role("button", name="Save and score").click()
    expect(card).to_contain_text("Must-haves: 1 of 2 met")
    card.get_by_role("button", name="Skip").click()
    expect(card).to_have_count(0)
    assert status(watchlist, "Globex") == "skipped"
    assert page.errors == []
