"""Quick triage, in a real browser (headless Chromium through Playwright): Today's jobs one at a time, Q queues the one
in view and moves on, U takes it back, the arrows step, S skips, and closing it leaves Today without the skipped job.
What the server keeps is read back through the API, so the keys are checked against the store, not only the screen.
Skipped where Playwright or its browser isn't installed."""

import json

import pytest

from jobwatch import config, watch
from jobwatch.store import Store

from .conftest import TOKEN, request
from .test_loading_screen_browser import snap

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(f"no Chromium for Playwright: {e.message.splitlines()[0]}")
        yield b
        b.close()


def status_of(port, key):
    return json.loads(request(port, "GET", f"/api/job?key={key}", headers={"X-Jobwatch-Token": TOKEN})[1])["status"]


def without_text(watchlist):
    """One fetched job loses its posting text and its link, so only a paste can give it one, and there is a resume to
    score against. Returns its key."""
    resume = watchlist.parent / "cv.md"
    resume.write_text("# Jane Doe\nPython\n")
    watchlist.write_text(watchlist.read_text() + f"resume: {resume}\nscoring:\n  auto: false\n")
    store = Store(config.load(watchlist).state)
    job, _ = store.find(store.db.execute("SELECT key FROM jobs ORDER BY key LIMIT 1").fetchone()[0])
    job.description, job.url = "", ""
    store.update(job)
    store.close()
    return job.key


def test_keys_queue_undo_step_and_skip_one_job_at_a_time(browser, server, watchlist, monkeypatch):
    def scored(jobs, resume, backend, cache_dir, model="", **kw):  # stands for the model: none is called
        return {j.key: {"score": 81, "must_haves_met": 1, "must_haves_total": 1, "gaps": [], "summary": "Good.",
                        "flags": [], "scored_by": f"{backend}:{model}"} for j in jobs}, {}
    monkeypatch.setattr(watch, "score_jobs", scored)
    assert request(server, "POST", "/api/fetch", {}, headers={"X-Jobwatch-Token": TOKEN})[0] == 200
    bare = without_text(watchlist)
    page = browser.new_page(viewport={"width": 1600, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#today")
    expect(page.locator(".card.job").first).to_be_visible()
    page.locator(".tri-open").click()
    dialog = page.locator(".tri-dialog")
    expect(dialog).to_be_visible()

    # a job with no posting text: nothing is claimed about it, and R brings the card's own way to give it one
    for _ in range(int(dialog.locator(".tri-count").inner_text().split()[-1])):
        if dialog.locator(".tri-card").get_attribute("data-key") == bare:
            break
        page.keyboard.press("ArrowRight")
    expect(dialog.locator(".tri-card")).to_have_attribute("data-key", bare)
    expect(dialog.locator(".t-must")).to_contain_text("Not known yet")
    snap(page, "triage-no-text")
    page.keyboard.press("r")
    dialog.locator(".tri-act:visible textarea").fill("We need five years of Python and on-call experience.")
    snap(page, "triage-paste")
    dialog.locator(".tri-act:visible .post-form .btn").click()
    expect(dialog.locator(".t-must")).not_to_contain_text("Not known yet", timeout=15000)
    expect(dialog.locator(".tri-card")).to_have_attribute("data-key", bare)
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    page.locator(".tri-open").click()
    card = dialog.locator(".tri-card")
    first = card.get_attribute("data-key")
    expect(dialog.locator(".tri-count")).to_contain_text("1 of ")
    expect(card.locator(".t-must")).not_to_contain_text("Couldn't")  # the job's must-haves came from /api/job
    if first != bare:  # F scores it (the pasted one may have been scored already) and the view fills in
        expect(dialog.locator(".tri-act:visible .act-score")).to_be_visible()
        page.keyboard.press("f")
        expect(card.locator(".t-fit")).to_contain_text("81/100", timeout=15000)

    page.keyboard.press("q")
    expect(dialog.locator(".tri-card")).not_to_have_attribute("data-key", first)  # on to the next one
    expect(dialog.locator(".tri-tally .q")).to_have_text("1")
    assert status_of(server, first) == "queued"

    page.keyboard.press("u")
    expect(dialog.locator(".tri-card")).to_have_attribute("data-key", first)  # back to it, undecided
    expect(dialog.locator(".tri-tally .q")).to_have_text("0")
    assert status_of(server, first) != "queued"

    page.keyboard.press("ArrowRight")
    second = dialog.locator(".tri-card").get_attribute("data-key")
    assert second != first
    expect(dialog.locator(".tri-count")).to_contain_text("2 of ")
    page.keyboard.press("s")
    expect(dialog.locator(".tri-tally .s")).to_have_text("1")
    assert status_of(server, second) == "skipped"

    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(page.locator(f'[id="job-{second}"]')).to_have_count(0)  # Today drawn again, without it
    expect(page.locator(f'[id="job-{first}"]')).to_have_count(1)
    assert errors == []
    page.close()
