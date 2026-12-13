"""The card the page shows while it looks for the boards of companies newly counted as near you, in headless
Chromium: what was found for each, or why not, as it comes. Screenshots go to JOBWATCH_SHOTS when it is set. The data
is made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser and test_devmode by name)

import pytest

from jobwatch import officeboards, officewatch

from .conftest import TOKEN
from .test_browser import browser, jobs, sync_api, watchlist  # noqa: F401
from .test_devmode import role_server  # noqa: F401
from .test_loading_screen_browser import snap

expect = sync_api.expect
CARD = ".office-boards"
FOUND = [officeboards.Result("Initech", "added", "greenhouse:initech", "its postings name them"),
         officeboards.Result("Umbrella", "unsupported", why="its pages link no board jobwatch can read",
                             system="Phenom")]


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_each_company_says_what_was_found(jobs, role_server, browser, scheme):
    port, srv = role_server("", background=False)
    ctx = browser.new_context(color_scheme=scheme, viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{port}/?t={TOKEN}")
    page.wait_for_load_state("networkidle")

    def run(cfg, store, names, again, progress):
        for r in FOUND:
            progress(r)
    srv.app.office_boards = officewatch.OfficeBoards(srv.app, run)
    srv.app.office_boards.look(["Initech", "Umbrella"])
    card = page.locator(CARD)
    expect(card.locator(".ob-title")).to_have_text("Their job boards")
    expect(card.locator("li")).to_have_count(2)
    expect(card).to_contain_text("Initech: watching greenhouse:initech")
    expect(card).to_contain_text("Umbrella: can't watch it yet (Phenom)")
    snap(page, f"office-boards-{scheme}")
    card.locator(".ob-close").click()
    expect(card).to_have_count(0)
    ctx.close()
    assert not errors
