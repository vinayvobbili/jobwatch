"""Insights' race card in a real browser (headless Chromium through Playwright), on made-up applications: it opens on
the last week's standings, Replay plays it, and under reduced motion the step buttons go week by week instead. Skipped
where Playwright or its browser isn't installed."""

import pytest

from jobwatch import config
from jobwatch.store import Store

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


def test_the_race_plays_and_steps_week_by_week_under_reduced_motion(browser, server, watchlist):
    store = Store(config.load(watchlist).state)
    for company, applied in (("Initech", "2026-10-05"), ("Globex", "2026-10-13"), ("Globex", "2026-10-21"),
                             ("Umbrella", "2026-10-28"), ("Initech", "2026-10-29"), ("Hooli", "2026-10-29"),
                             ("Soylent", "2026-10-29"), ("Wonka", "2026-10-29")):
        store.add(company, "Platform Engineer", applied=applied, description="Python and SQL.")
    store.close()
    errors = []
    for motion in ("no-preference", "reduce"):
        page = browser.new_page(viewport={"width": 1600, "height": 1000}, reduced_motion=motion)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{server}/#insights")
        card = page.locator(".ins-race")
        card.get_by_role("button", name="Company").click()
        week = card.locator(".ins-race-week b")
        expect(week).to_have_text("Oct 26")  # the last week's standings first
        shown = card.locator(".ins-race-bar[aria-hidden=false] .ins-race-name")
        expect(shown).to_have_text(["Globex", "Initech", "Hooli", "Soylent", "Umbrella", "Wonka"])  # all six: no Others
        card.get_by_role("group", name="How many bars to show").get_by_role("button", name="5", exact=True).click()
        expect(shown).to_have_text(["Globex", "Initech", "Hooli", "Soylent", "Umbrella", "Others"])
        expect(card.locator(".ins-race-bar.other .ins-race-n")).to_have_text("1")  # Wonka: the bars and Others add up
        expect(card.locator(".ins-race-sub.run")).to_contain_text("everything so far")
        card.get_by_role("group", name="How many bars to show").get_by_role("button", name="8", exact=True).click()
        if motion == "reduce":
            expect(card.get_by_role("button", name="Replay")).to_have_count(0)
            card.get_by_role("button", name="Week before").click()
            expect(week).to_have_text("Oct 19")
        else:
            card.get_by_role("button", name="Replay").click()
            expect(card.get_by_role("button", name="Pause")).to_be_visible()
            expect(card.get_by_role("button", name="Replay")).to_be_visible(timeout=10000)  # played to the end
        assert not errors
        page.close()
