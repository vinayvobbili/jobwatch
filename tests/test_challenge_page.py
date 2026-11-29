"""Solve in browser on the page, in a real browser: a board blocked by a "prove you are human" check offers it, with a
line saying what it does; pressing it shows the solve's progress on the card each second and then what was read, in
place; a missing Playwright is said on the card. The solve itself (challenge.solve, tested in test_challenge.py) is
faked here: no window opens. Skipped where Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import threading

import pytest

from jobwatch import challenge, config, sources
from jobwatch.store import Store

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)

LEVER = "lever:globex"
GLOBEX = "https://api.lever.co/v0/postings/globex?mode=json"


def row(page, entry):
    return page.locator(f'.health-row[data-entry="{entry}"]')


@pytest.fixture
def blocked(watchlist, web, page):
    """Globex's board met a bot check four checks in a row, Acme's refused outright (HTTP 403); Activity is open."""
    store = Store(config.load(watchlist).state)
    for _ in range(4):
        store.save_board_failure(LEVER, "blocked", f"{GLOBEX}: {sources.CHALLENGED}")
    store.save_board_failure("greenhouse:acme", "blocked", "https://boards-api.greenhouse.io/v1/boards/acme/jobs: "
                             "HTTP 403")
    store.close()
    page.goto(page.url.split("#")[0] + "#activity")
    page.wait_for_load_state("networkidle")


def test_a_board_behind_a_bot_check_offers_solve_in_browser_and_says_what_it_does(page, blocked):
    checked = row(page, LEVER)
    sync_api.expect(checked.get_by_role("button", name="Solve in browser")).to_be_visible()
    sync_api.expect(checked.locator(".hl-hint")).to_contain_text("opens the site in a window of jobwatch's own")
    assert checked.get_by_role("button", name="Retry now").count() == 1
    refused = row(page, "greenhouse:acme")  # a refusal isn't a check a person can pass: no window helps
    assert refused.get_by_role("button", name="Solve in browser").count() == 0
    assert refused.locator(".hl-hint").count() == 0
    assert page.errors == []


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_card_fits_a_phone_in_both_themes(page, blocked, scheme):
    page.set_viewport_size({"width": 390, "height": 800})
    page.emulate_media(color_scheme=scheme)
    checked = row(page, LEVER)
    button = checked.get_by_role("button", name="Solve in browser")
    sync_api.expect(button).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= 390  # no sideways scroll
    for el in (button, checked.locator(".hl-hint")):
        box = el.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= 390
    assert page.errors == []


def test_solve_shows_its_progress_on_the_card_then_what_was_read(page, blocked, watchlist, monkeypatch):
    go = threading.Event()

    def fake_solve(cfg, name, tick, by):
        tick("opening", 0.0)
        tick("waiting", 3.0)
        go.wait(15)
        tick("reading", 5.0)
        store = Store(cfg.state)
        store.save_board_read(LEVER, 1.0, 2)  # the board answers: it no longer needs attention
        store.close()
        return challenge.Outcome(LEVER, True, "Globex answers: 2 open jobs, 2 new. Later checks read it in "
                                 "jobwatch's own browser while the site lets them.", jobs=2, new=2, seconds=6)

    monkeypatch.setattr(challenge, "missing", lambda: "")
    monkeypatch.setattr(challenge, "solve", fake_solve)
    card = row(page, LEVER)
    card.get_by_role("button", name="Solve in browser").click()
    sync_api.expect(card.locator("button .busy-spin")).to_be_visible()  # the ring, with its seconds
    sync_api.expect(card.locator(".hl-note")).to_contain_text("Waiting for you to finish the check in the window… 3 s",
                                                              timeout=10000)
    go.set()
    done = row(page, LEVER)
    sync_api.expect(done.locator(".badge.health")).to_have_text("Read", timeout=10000)
    sync_api.expect(done).to_contain_text("Globex answers: 2 open jobs, 2 new.")
    done.get_by_role("button", name="OK").click()
    sync_api.expect(row(page, LEVER)).to_have_count(0)
    assert page.errors == []


def test_a_solve_that_read_nothing_stays_on_the_card_and_says_so(page, blocked, monkeypatch):
    said = ("Read nothing: Globex's page opened past its check, but its job list named no jobs (none at all, or none "
            "with your title words).")

    def fake_solve(cfg, name, tick, by):
        store = Store(cfg.state)
        store.save_board_read(LEVER, 1.0, 0)  # answered, with nothing: no longer failing
        store.close()
        return challenge.Outcome(LEVER, False, said)

    monkeypatch.setattr(challenge, "missing", lambda: "")
    monkeypatch.setattr(challenge, "solve", fake_solve)
    row(page, LEVER).get_by_role("button", name="Solve in browser").click()
    done = row(page, LEVER)
    sync_api.expect(done.locator(".badge.health")).to_have_text("Read nothing", timeout=10000)
    sync_api.expect(done).to_contain_text(said)
    done.get_by_role("button", name="OK").click()
    sync_api.expect(row(page, LEVER)).to_have_count(0)
    assert page.errors == []


def test_solve_without_playwright_says_how_to_install_it_on_the_card(page, blocked, monkeypatch):
    monkeypatch.setattr(challenge, "missing", lambda: challenge.MISSING)
    card = row(page, LEVER)
    card.get_by_role("button", name="Solve in browser").click()
    sync_api.expect(card.locator(".hl-note")).to_contain_text("pip install 'jobwatch[browser]'")
    sync_api.expect(card.get_by_role("button", name="Solve in browser")).to_be_enabled()
    page.errors.clear()  # the 409 that said so is the answer here
