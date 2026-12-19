"""The Hold button on a queued job's card in a real browser: the job moves to the Queue's "On hold (N)" list with its
reason (said once) and the day, Undo and "Back to queue" bring it back, and the job's note is what records it.
Screenshots (dark and light) go to JOBWATCH_SHOTS when it is set. The data is made up."""
# ruff: noqa: F811  (the fixtures come from the other browser tests by name)

from jobwatch import applynext, config
from jobwatch.store import Store

from .test_apply_next_browser import HOOLI, INITECH, queue, watchlist  # noqa: F401
from .test_browser import browser, jobs, sync_api  # noqa: F401
from .test_loading_screen_browser import snap

expect = sync_api.expect


def note_of(watchlist, key):
    store = Store(config.load(watchlist).state)
    try:
        return store.find(key)[1].get("note") or ""
    finally:
        store.close()


def test_a_job_is_held_from_its_card_listed_with_its_reason_and_brought_back(browser, server, queue, watchlist):
    store = Store(config.load(watchlist).state)
    try:
        store.add_note(HOOLI, "Out of the queue until January: two applications every 60 days.")
    finally:
        store.close()
    page = browser.new_page(color_scheme="dark", viewport={"width": 1440, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#queue")
    page.wait_for_load_state("networkidle")
    cards, held = page.locator(".cards .card.job"), page.locator(".held-job")
    card = page.locator(f'[id="job-{INITECH}"]')
    # a hold typed by hand in older words is already on the list, not among the cards
    expect(page.locator(".held-list h3")).to_have_text("On hold (1)")
    expect(held).to_have_attribute("data-held", HOOLI)
    expect(cards).to_have_count(5)
    snap(page, "hold-card-dark")
    card.locator("button.act-hold").click()
    snap(page, "hold-ask-dark")
    page.locator(".hold-ask .hold-suggest").click()
    expect(card).to_have_count(0)
    mine = page.locator(f'[data-held="{INITECH}"]')
    expect(page.locator(".held-list h3")).to_have_text("On hold (2)")
    expect(mine.locator(".held-why")).to_have_text("waiting for a referral")
    expect(mine.locator(".hold-badge")).to_have_text("On hold", ignore_case=True)
    expect(mine.locator(".held-foot")).to_contain_text("Held ")
    assert applynext.hold(note_of(watchlist, INITECH))["text"] == "waiting for a referral"
    page.locator(".held-list").scroll_into_view_if_needed()
    snap(page, "hold-list-dark")
    page.emulate_media(color_scheme="light")
    snap(page, "hold-list-light")
    # Undo takes the line out of the note again
    page.locator("#toastUndo").click()
    expect(card).to_have_count(1)
    assert "HOLD" not in note_of(watchlist, INITECH)
    # Enter holds with nothing typed, and Back to queue lifts it with a line of its own
    card.locator("button.act-hold").click()
    snap(page, "hold-ask-light")
    page.keyboard.press("Enter")
    expect(mine.locator(".held-why")).to_have_text("No reason given")
    page.reload()
    page.wait_for_load_state("networkidle")
    mine.locator("button.act-queue").click()
    expect(card).to_have_count(1)
    expect(held).to_have_count(1)
    assert "UNHOLD" in note_of(watchlist, INITECH) and applynext.hold(note_of(watchlist, INITECH)) is None
    snap(page, "hold-card-light")
    assert errors == []
    page.close()
