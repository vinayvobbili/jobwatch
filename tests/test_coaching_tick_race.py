"""A Profile tick made before the slow skills call lands stays ticked (the late skills redraw once used the checklist
as first read, and put the tile back to 0 of N: the CI flake of 12/16). Held open here, so the order is certain."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

from .test_browser import browser, jobs, sync_api, watchlist  # noqa: F401

expect = sync_api.expect


def test_a_tick_survives_the_skills_landing_after_it(watchlist, jobs, browser, server):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    held = []
    page.route("**/api/skills", lambda route: held.append(route))
    page.goto(f"http://127.0.0.1:{server}/#coaching/profile")
    tick = page.get_by_role("checkbox", name="A headline that names the job you want")
    tick.click()
    badge = page.locator('.coach-tile[data-sec="profile"] .ct-badge')
    expect(badge).to_have_text("1 of 11", timeout=10000)
    assert held, "the skills call was meant to still be held"
    held[0].continue_()
    expect(page.get_by_text("Reading what your jobs ask for")).to_have_count(0)  # the skills redraw has happened
    expect(page.locator(".coach-ring b")).to_have_text("1")
    expect(badge).to_have_text("1 of 11")
    expect(tick).to_have_attribute("aria-checked", "true")
    page.close()
