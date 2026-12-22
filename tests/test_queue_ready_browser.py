"""The Queue puts finished packets first (queue-ready.js) in a real browser: the "Ready to review and apply" group with
its count heads the list, above the cards still to prepare, and its card's main action is Review. The server says which
jobs are ready (`ready` on the list; tests/test_prepready.py), so here the list answer is given one. Made-up data."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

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
    expect(page.locator("[data-ready-head] .rd-count")).to_have_text("1")
    expect(cards.first.locator(".rd-chip")).to_have_count(3)
    expect(cards.first.locator("[data-review]")).to_be_visible()
    expect(page.locator(f"[id='job-{GLOBEX_ML}'] [data-review]")).to_have_count(0)
    for theme in ("light", "dark"):  # with JOBWATCH_SHOTS set, a picture of each theme
        page.evaluate(f"document.documentElement.dataset.theme = '{theme}'")
        snap(page, f"queue-ready-{theme}")
    ctx.close()
