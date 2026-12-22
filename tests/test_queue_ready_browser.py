"""The Queue puts finished packets first (queue-ready.js) in a real browser: the finished job leads the list with a
"Ready to apply" badge and no banner, and its card's main action is Review. The server says which
jobs are ready (`ready` on the list; tests/test_prepready.py), so here the list answer is given one. Made-up data."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

from jobwatch import config
from jobwatch.store import Store

from .test_apply_next_browser import GLOBEX_ML, INITECH, queue, watchlist  # noqa: F401
from .test_browser import browser, jobs, sync_api  # noqa: F401
from .test_loading_screen_browser import snap

expect = sync_api.expect


def test_a_finished_packet_comes_first_under_its_own_heading_with_review_as_its_action(browser, server, queue):
    ready = {"at": "2026-12-20T23:12:00-05:00", "by": "night", "reviewed": False, "resume": "initech.pdf", "ats": 82,
             "letter": 1, "auto_draft": False}

    def answer(route):
        rows = route.fetch().json()
        for row in rows:
            row["ready"] = ready if row["key"] == INITECH else None
        route.fulfill(json=rows)

    ctx = browser.new_context(viewport={"width": 1800, "height": 1000})
    page = ctx.new_page()
    page.route("**/api/queue?part=list", answer)
    page.goto(f"http://127.0.0.1:{server}/#queue")
    cards = page.locator(".cards .card.job")
    expect(cards.first).to_have_attribute("id", f"job-{INITECH}")  # not the apply-next number one (the Globex role)
    expect(cards.first.locator(".badge.ready")).to_have_text("Ready to apply")
    expect(page.locator(".badge.ready")).to_have_count(1)
    expect(page.get_by_text("Ready to Apply", exact=True)).to_have_count(0)  # no banner
    expect(page.get_by_text("Still to prepare")).to_have_count(0)
    expect(cards.first.locator("[data-review]")).to_be_visible()
    expect(page.locator(f"[id='job-{GLOBEX_ML}'] [data-review]")).to_have_count(0)
    for theme in ("light", "dark"):  # with JOBWATCH_SHOTS set, a picture of each theme
        page.evaluate(f"document.documentElement.dataset.theme = '{theme}'")
        snap(page, f"queue-ready-{theme}")
    ctx.close()


def test_the_review_dialog_follows_an_application_recorded_elsewhere_and_offers_i_applied_with_undo(
        browser, server, queue, watchlist):
    """The review dialog kept saying "Next: apply" after the application was recorded: it now reads the job again when
    the page is shown again, says Applied, and the job leaves Ready to Apply. "I applied" is there all along."""
    ready = {"at": "2026-12-20T23:12:00-05:00", "by": "night", "reviewed": False, "resume": "initech.pdf", "ats": 82,
             "letter": 1, "auto_draft": False}

    def answer(route):
        rows = route.fetch().json()
        for row in rows:
            row["ready"] = ready if row["key"] == INITECH else None
        route.fulfill(json=rows)

    ctx = browser.new_context(viewport={"width": 1800, "height": 1000})
    page = ctx.new_page()
    page.route("**/api/queue?part=list", answer)
    page.goto(f"http://127.0.0.1:{server}/#queue")
    page.locator(f"[id='job-{INITECH}'] [data-review]").click()
    foot = page.locator(".prep-dialog .prep-next")
    mine = foot.locator("[data-applied='mark']")
    expect(mine).to_be_visible()
    mine.click()
    expect(foot).to_have_attribute("data-ready", "applied")
    expect(page.locator(".badge.ready")).to_have_count(0)  # no longer ready to apply
    page.get_by_role("button", name="Undo").click()
    expect(mine).to_be_visible()
    # recorded by the extension meanwhile: shown when the page is back
    store = Store(config.load(watchlist).state)
    try:
        store.set_status([INITECH], "applied")
    finally:
        store.close()
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(foot).to_have_attribute("data-ready", "applied")
    expect(page.locator(f"[id='job-{INITECH}']")).to_have_count(0)
    ctx.close()
