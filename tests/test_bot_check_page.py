"""Read posting on a site that answers with a bot check, in a real browser (headless Chromium through Playwright): the
card says so and offers a way past it, the jobwatch window's wait shows on the card, and the posting it read fills the
card in. jobwatch's window itself is a stand-in here (challenge.read_posting has its own tests). Every job, company
and address is made up. Skipped where Playwright or its browser isn't installed."""

import threading

import pytest

from jobwatch import challenge, config, sources
from jobwatch.models import Job
from jobwatch.store import Store

sync_api = pytest.importorskip("playwright.sync_api")

POSTING = "https://globex.example/job-detail/4711/"


@pytest.fixture
def blocked_job(watchlist, web, monkeypatch):
    """A job from a VC fund's board with its link alone, whose site answers jobwatch with a bot check; with a resume,
    so its card offers Read posting."""
    (watchlist.parent / "resume.txt").write_text("Platform engineer with ten years of Python and Rust at Globex.")
    watchlist.write_text(watchlist.read_text() + "resume: resume.txt\n")
    job = Job(source="vc", company="fund.example/jobs", id="globex-4711", title="Staff Python Engineer", url=POSTING,
              company_name="Globex", locations=["Remote (US)"])
    store = Store(config.load(watchlist).state)
    try:
        store.keep(job)
    finally:
        store.close()
    real = sources.get_text

    def get(url, timeout=30):
        if url.startswith("https://globex.example/"):
            raise sources.Refused(f"{url}: {sources.CHALLENGED}")
        return real(url, timeout)

    monkeypatch.setattr(sources, "get_text", get)
    return job.key


@pytest.fixture
def window(monkeypatch, watchlist):
    """jobwatch's window, standing in: it waits until `passed` is set, then saves the posting's text."""
    passed = threading.Event()

    def read_posting(cfg, key, tick, cancel, url):
        while not passed.wait(0.1):
            tick("waiting", 3.0)
            if cancel.is_set():
                return challenge.Outcome(key, False, "Stopped before the check was passed: nothing was read.")
        store = Store(cfg.state)
        try:
            store.set_description(key, "Build detection pipelines in Python. " * 12)
        finally:
            store.close()
        return challenge.Outcome(key, True, "Read 444 characters from globex.example; the job's link stays")

    monkeypatch.setattr(challenge, "missing", lambda: "")
    monkeypatch.setattr(challenge, "read_posting", read_posting)
    return passed


def test_a_bot_check_offers_a_way_past_it_and_the_window_read_fills_the_card(server, blocked_job, window):
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(f"no Chromium for Playwright: {e.message.splitlines()[0]}")
        page = browser.new_page(viewport={"width": 1100, "height": 800})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        try:
            page.goto(f"http://127.0.0.1:{server}/#today")
            card = page.locator(f'[id="job-{blocked_job}"]')
            card.locator("button", has_text="Read posting").click()
            panel = card.locator(".bot-pass")
            sync_api.expect(panel).to_contain_text("globex.example asks visitors to prove they are human")
            sync_api.expect(card.locator(".post-msg")).to_contain_text("paste its text here instead")
            assert card.locator("button", has_text="Paste the text instead").is_visible()  # pasting stays
            # without the extension, jobwatch's own window is the first way offered
            sync_api.expect(panel.locator("button.primary")).to_have_text("Use a jobwatch window")
            panel.locator("button", has_text="Use a jobwatch window").click()
            sync_api.expect(panel.locator(".bot-wait")).to_contain_text("Waiting for you to pass the check")
            sync_api.expect(panel.locator("button", has_text="Cancel")).to_be_visible()
            window.set()
            sync_api.expect(card.locator(".bot-pass")).to_have_count(0, timeout=15000)  # the card is drawn again
            sync_api.expect(page.locator("#toast")).to_contain_text("Read 444 characters")
            assert errors == []
        finally:
            browser.close()
