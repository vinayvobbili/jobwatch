"""The page's Read posting button in a real browser (headless Chromium through Playwright): with the extension's page
bridge it asks the extension (here a stand-in that answers) and changes only that card, leaving the scroll position and
every other card alone; without it, it opens the posting in a tab and, when the person comes back, redraws the page
where it was. Every job and company is made up. Skipped where Playwright or its browser isn't installed."""

import json
import re

import pytest

from jobwatch import alerts, config, linkedin, watch
from jobwatch.store import Store

from .conftest import TOKEN, request

sync_api = pytest.importorskip("playwright.sync_api")

# Stands in for the extension's page-bridge.js and service worker: marks the page, and answers a request after a beat
BRIDGE = """
const mark = () => { document.documentElement.dataset.jobwatchBridge = '1'; };
if (document.documentElement) mark(); else document.addEventListener('readystatechange', mark, { once: true });
window.requests = [];
window.addEventListener('message', (e) => {
  if (e.source !== window || !e.data || e.data.type !== 'jobwatch:read-posting') return;
  window.requests.push(e.data);
  const ok = window.bridgeOk !== false;
  // an extension from before the request existed: its service worker answers every message it does not know like this
  const error = window.bridgeOld ? 'Something went wrong: unknown message readInBackground' : 'sign in first';
  // an open posting by default; window.bridgeAnswer adds what a test wants to say (closed, not_scored, scoring...)
  const answer = { type: 'jobwatch:read-posting-done', key: e.data.key, ok: ok && !window.bridgeOld, error,
    closed: false, has_text: true, said: 'Filled in from the pages text; scoring now', ...(window.bridgeAnswer || {}) };
  const send = () => window.postMessage(answer, location.origin);
  // window.bridgeHold: the answer waits until the test calls window.bridgeRelease(), for a test that needs something
  // else to happen first (a timer would race it on a busy machine)
  if (window.bridgeHold) window.bridgeRelease = send;
  else setTimeout(send, window.bridgeOld ? 50 : 1500);
});
"""
# What the bridge writes after asking the extension to `ping` (page-bridge.js): an extension that knows the request, and
# an older one, which answers "unknown message ping" and so has no capabilities
CAPS = {"new": "document.documentElement.dataset.jobwatchCaps = 'readInBackground';",
        "old": "document.documentElement.dataset.jobwatchCaps = '';",
        # opens in front, and knows the neutral address marker
        "marker": "document.documentElement.dataset.jobwatchCaps = 'neutralMarker';"}


@pytest.fixture
def alert_jobs(watchlist, web):
    """Thirty jobs from a LinkedIn alert (title and company only), so Today has cards to scroll past. With a resume,
    each says it has no posting text, which is when its card offers Read posting."""
    (watchlist.parent / "resume.txt").write_text("Platform engineer with ten years of Python and Rust at Globex.")
    watchlist.write_text(watchlist.read_text() + "resume: resume.txt\n")
    store = Store(config.load(watchlist).state)
    try:
        for n in range(1, 31):
            job = alerts.email_job(alerts.Alert(f"Platform Engineer {n}", "Initech", "Remote (US)",
                                                url=f"https://www.linkedin.com/jobs/view/40000000{n:02d}/",
                                                site="linkedin", via="linkedin-alert"))
            store.keep(job)
            store.set_via(job.key, "linkedin-alert")
    finally:
        store.close()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(f"no Chromium for Playwright: {e.message.splitlines()[0]}")
        yield b
        b.close()


def open_today(browser, server, bridge: bool, caps: str = "", old: bool = False, answer: dict | None = None,
               view: str = "today", queue_sort: str = ""):
    """Today with the bridge stand-in (`caps`: "new" or "old" for what the ping said, "" for no answer yet; `old`: its
    service worker doesn't know the read request; `answer`: fields its answer to a read adds) or without the bridge.
    `queue_sort`: the Queue's remembered order ("queued" is Oldest first); the default order, Apply next, puts a closed
    posting under Not now, at the end of the list, so its card leaves the page a test is watching."""
    page = browser.new_page(viewport={"width": 1100, "height": 600})
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    if queue_sort:
        page.add_init_script(f"localStorage.setItem('jobwatch.queue.sort', {json.dumps(queue_sort)});")
    if bridge:
        page.add_init_script(f"window.bridgeAnswer = {json.dumps(answer or {})};")
        page.add_init_script(BRIDGE)
        if old:
            page.add_init_script("window.bridgeOld = true;")
        if caps:
            set_caps = CAPS[caps]
            page.add_init_script(
                f"document.addEventListener('readystatechange', () => {{ {set_caps} }}, {{ once: true }});"
                f" if (document.documentElement) {{ {set_caps} }}")
    page.goto(f"http://127.0.0.1:{server}/#{view}")
    page.wait_for_load_state("networkidle")
    try:
        page.locator("button", has_text="Read posting").first.wait_for(timeout=5000)
    except sync_api.Error:
        raise AssertionError(f"no card offers Read posting; {view} shows:\n{page.inner_text('main')[:1500]}") from None
    return page


def scroll_to_a_lower_card(page):
    """The seventh card, scrolled to and then a little past: returns (that card, its id, the scroll position)."""
    card = page.locator("[id^=job-]").nth(6)
    card.scroll_into_view_if_needed()
    page.evaluate("() => window.scrollBy(0, 150)")
    return card, card.get_attribute("id"), page.evaluate("() => window.scrollY")


def test_with_the_bridge_only_that_card_changes_and_the_place_is_kept(browser, server, alert_jobs):
    # an extension from before 0.13.3: it reports `closed` but drops not_scored on its way to the page
    page = open_today(browser, server, bridge=True, answer={"closed": True})
    try:
        card, key, before = scroll_to_a_lower_card(page)
        assert before > 0 and page.evaluate("() => document.documentElement.dataset.jobwatchBridge") == "1", page.errors
        others = [page.locator("[id^=job-]").nth(i).get_attribute("id") for i in (0, 1, 5)]
        page.evaluate("(ids) => ids.forEach((i) => { document.getElementById(i).dataset.same = '1'; })", others)
        card.locator("button", has_text="Read posting").click()
        sync_api.expect(card.locator("button", has_text="Reading")).to_be_visible()
        sync_api.expect(page.locator(f'[id="{key}"]')).to_have_count(0)  # found closed: it leaves Today
        sync_api.expect(page.locator("#toast")).to_contain_text("left Today")
        requests = page.evaluate("() => window.requests")
        assert len(requests) == 1 and requests[0]["url"].startswith("https://www.linkedin.com/jobs/view/")
        assert "#" not in requests[0]["url"]  # the extension adds its own marker (see JWRead.readUrl)
        assert abs(page.evaluate("() => window.scrollY") - before) <= 40  # the page stayed where it was
        # the other cards are the very same elements: nothing re-rendered the list
        assert page.evaluate("(ids) => ids.every((i) => document.getElementById(i).dataset.same === '1')", others)
        assert len(page.context.pages) == 1  # no tab opened from this page
        assert page.errors == []
    finally:
        page.close()


def test_when_the_extension_cannot_read_it_the_page_says_why_and_stays(browser, server, alert_jobs):
    page = open_today(browser, server, bridge=True)
    try:
        page.evaluate("() => { window.bridgeOk = false; }")
        card, key, before = scroll_to_a_lower_card(page)
        card.locator("button", has_text="Read posting").click()
        sync_api.expect(page.locator("#toast")).to_contain_text("Couldn't read the posting: sign in first")
        sync_api.expect(page.locator(f'[id="{key}"] button', has_text="Read posting")).to_be_enabled()
        assert abs(page.evaluate("() => window.scrollY") - before) <= 1
        assert page.errors == []
    finally:
        page.close()


def test_without_the_bridge_the_tab_opens_and_coming_back_keeps_the_place(browser, server, alert_jobs):
    page = open_today(browser, server, bridge=False)
    try:
        page.evaluate("() => { window.opened = []; window.open = (u) => { window.opened.push(u); return null; }; }")
        card, key, before = scroll_to_a_lower_card(page)
        card.locator("button", has_text="Read posting").click()
        opened = page.evaluate("() => window.opened")
        assert len(opened) == 1 and opened[0].startswith("https://www.linkedin.com/jobs/view/")
        assert opened[0].endswith("#jobwatch-read")
        page.evaluate("() => window.dispatchEvent(new Event('focus'))")  # the person comes back
        page.wait_for_timeout(2500)
        page.wait_for_load_state("networkidle")
        # the redraw keeps the place (the page may end a few pixels differently once redrawn) and the same card in view
        assert abs(page.evaluate("() => window.scrollY") - before) <= 40
        sync_api.expect(page.locator(f'[id="{key}"]')).to_be_in_viewport()  # drawn again, and in view
        assert page.errors == []
    finally:
        page.close()


def test_an_extension_that_knows_the_neutral_marker_gets_it_and_an_older_one_the_old(browser, server, alert_jobs):
    """LinkedIn's and Indeed's scripts can read the address: #rp-read names nothing. The Web Store build may be older,
    so only an extension that says "neutralMarker" gets it; any other gets #jobwatch-read, which every version reads."""
    for caps, marker in (("marker", "#rp-read"), ("old", "#jobwatch-read")):
        page = open_today(browser, server, bridge=True, caps=caps)
        try:
            page.evaluate("() => { window.opened = []; window.open = (u) => { window.opened.push(u); return null; }; }")
            card, _key, _before = scroll_to_a_lower_card(page)
            card.locator("button", has_text="Read posting").click()
            opened = page.evaluate("() => window.opened")
            assert len(opened) == 1 and opened[0].endswith(marker), (caps, opened)
        finally:
            page.close()


def test_with_an_extension_that_has_the_capability_it_reads_in_the_background(browser, server, alert_jobs):
    page = open_today(browser, server, bridge=True, caps="new")
    try:
        card, _key, _before = scroll_to_a_lower_card(page)
        card.locator("button", has_text="Read posting").click()
        sync_api.expect(page.locator("#toast")).to_contain_text("scoring now")
        assert len(page.evaluate("() => window.requests")) == 1 and len(page.context.pages) == 1
        assert "Update or reload" not in page.inner_text("#toast")
        assert page.errors == []
    finally:
        page.close()


def test_an_extension_that_does_not_answer_the_ping_opens_the_posting_in_front_with_a_hint(browser, server, alert_jobs):
    page = open_today(browser, server, bridge=True, caps="old")
    try:
        page.evaluate("() => { window.opened = []; window.open = (u) => { window.opened.push(u); return null; }; }")
        card, _key, before = scroll_to_a_lower_card(page)
        card.locator("button", has_text="Read posting").click()
        opened = page.evaluate("() => window.opened")
        assert len(opened) == 1 and opened[0].endswith("#jobwatch-read")
        assert page.evaluate("() => window.requests") == []  # the request it can't answer is never sent
        sync_api.expect(page.locator("#toast")).to_contain_text("Update or reload the jobwatch extension")
        page.evaluate("() => window.dispatchEvent(new Event('focus'))")  # the person comes back
        page.wait_for_timeout(2500)
        page.wait_for_load_state("networkidle")
        assert abs(page.evaluate("() => window.scrollY") - before) <= 40
        assert page.errors == []
    finally:
        page.close()


def test_an_extension_that_says_unknown_message_falls_back_and_hints_once(browser, server, alert_jobs):
    """The ping not answered yet (or lost), the request goes out and comes back "unknown message": the posting still
    opens, and the hint is said the first time only."""
    page = open_today(browser, server, bridge=True, old=True)
    try:
        page.evaluate("() => { window.opened = []; window.open = (u) => { window.opened.push(u); return null; }; }")
        card = page.locator("[id^=job-]").nth(2)
        card.locator("button", has_text="Read posting").click()
        sync_api.expect(page.locator("#toast")).to_contain_text("Update or reload the jobwatch extension")
        assert "Couldn't read the posting" not in page.inner_text("#toast")
        assert len(page.evaluate("() => window.opened")) == 1
        sync_api.expect(card.locator("button", has_text="Read posting")).to_be_enabled()
        page.evaluate("() => { document.getElementById('toastText').textContent = ''; }")  # the first toast's words
        card = page.locator("[id^=job-]").nth(3)
        card.locator("button", has_text="Read posting").click()
        sync_api.expect(page.locator("#toast")).to_contain_text("Opened on LinkedIn")
        assert "Update or reload" not in page.inner_text("#toast")
        assert len(page.evaluate("() => window.opened")) == 2
        assert page.errors == []
    finally:
        page.close()


def test_a_card_read_says_it_is_scoring_and_shows_the_score_when_it_arrives(browser, server, alert_jobs, watchlist,
                                                                            monkeypatch):
    """Read posting is asking for the score: the card shows a spinner in the score's place (named "Scoring…" for a
    screen reader and a tooltip, no small print, not "in line"), and the score the server sends as an event takes its
    place, with no click on Score."""
    def fake(jobs, resume, backend, cache_dir, model="", **kw):
        return {j.key: {"score": 70, "must_haves_met": 2, "must_haves_total": 3, "gaps": [], "summary": "",
                        "scored_by": f"{backend}:{model}"} for j in jobs}, {}
    monkeypatch.setattr(watch, "score_jobs", fake)
    page = open_today(browser, server, bridge=True, caps="new")
    try:
        card = page.locator("[id^=job-]").nth(2)
        card.scroll_into_view_if_needed()
        card_id = card.get_attribute("id")
        card.locator("button", has_text="Read posting").click()
        spinner = card.locator(".fitbox.scoring-now")
        sync_api.expect(spinner).to_have_attribute("aria-label", re.compile(r"^Scoring, \d+ seconds? so far$"))
        sync_api.expect(spinner.locator(".score-spin")).to_be_visible()
        sync_api.expect(card).not_to_contain_text("scoring it now")  # no small print
        assert card.locator("[data-fit]").count() == 0
        # what the extension does on the server meanwhile: save the text, which scores the job
        store = Store(config.load(watchlist).state)
        try:
            pid = linkedin.job_id(store.find(card_id.removeprefix("job-"))[0].url)
        finally:
            store.close()
        token = json.loads(request(server, "GET", "/api/extension", headers={"X-Jobwatch-Token": TOKEN})[1])["token"]
        body = {"linkedin": pid, "company": "Initech", "title": "Platform Engineer", "text": "Requirements: Python"}
        status, data = request(server, "POST", "/ext/posting", body, headers={"X-Jobwatch-Extension": token})
        assert status == 200 and json.loads(data)["scoring"] is True
        sync_api.expect(page.locator(f'[id="{card_id}"] [data-fit]')).to_be_visible(timeout=10000)
        sync_api.expect(page.locator(f'[id="{card_id}"] .score-spin')).to_have_count(0)  # the score took its place
        assert page.errors == []
    finally:
        page.close()


def test_a_score_that_comes_before_the_extensions_answer_waits_for_it(browser, server, alert_jobs, watchlist,
                                                                    monkeypatch):
    """The server scores as the extension saves the text, so the score event can reach the page before the extension's
    own answer: the button keeps its "Reading" until the answer, then the card is drawn with the score on it."""
    def fake(jobs, resume, backend, cache_dir, model="", **kw):
        return {j.key: {"score": 70, "must_haves_met": 2, "must_haves_total": 3, "gaps": [], "summary": "",
                        "scored_by": f"{backend}:{model}"} for j in jobs}, {}
    monkeypatch.setattr(watch, "score_jobs", fake)
    page = open_today(browser, server, bridge=True, caps="new")
    try:
        page.evaluate("() => { window.bridgeHold = true; }")  # the stand-in answers only when this test says so
        card = page.locator("[id^=job-]").nth(2)
        card.scroll_into_view_if_needed()
        card_id = card.get_attribute("id")
        button = card.locator("button", has_text="Reading")
        card.locator("button", has_text="Read posting").click()
        sync_api.expect(button).to_be_visible()
        store = Store(config.load(watchlist).state)
        try:
            pid = linkedin.job_id(store.find(card_id.removeprefix("job-"))[0].url)
        finally:
            store.close()
        token = json.loads(request(server, "GET", "/api/extension", headers={"X-Jobwatch-Token": TOKEN})[1])["token"]
        body = {"linkedin": pid, "company": "Initech", "title": "Platform Engineer", "text": "Requirements: Python"}
        assert request(server, "POST", "/ext/posting", body, headers={"X-Jobwatch-Extension": token})[0] == 200
        sync_api.expect(page.locator("#toast")).to_contain_text("New score: 70")  # heard before the stand-in answers
        sync_api.expect(button).to_be_visible()
        assert page.locator(f'[id="{card_id}"] [data-fit]').count() == 0  # the card waits for the answer
        page.evaluate("() => window.bridgeRelease()")
        sync_api.expect(page.locator(f'[id="{card_id}"] [data-fit]')).to_be_visible(timeout=10000)
        sync_api.expect(page.locator(f'[id="{card_id}"] button', has_text="Reading")).to_have_count(0)
        assert page.errors == []
    finally:
        page.close()


# -- a read that ends closed: no score, no spinner (a card that spun for 7 minutes and said "Score it first") ----

@pytest.fixture
def scorer_calls(monkeypatch):
    """Stand in for the scorer: the job keys it was asked to score. A closed posting must never reach it."""
    keys = []

    def fake(jobs, resume, backend, cache_dir, model="", **kw):
        keys.extend(j.key for j in jobs)
        return {j.key: {"score": 70, "must_haves_met": 2, "must_haves_total": 3, "gaps": [], "summary": "",
                        "scored_by": f"{backend}:{model}"} for j in jobs}, {}
    monkeypatch.setattr(watch, "score_jobs", fake)
    return keys


def extension_posting(server, pid: str, **body):
    """What the extension does on the server when it has read a posting: POST /ext/posting."""
    token = json.loads(request(server, "GET", "/api/extension", headers={"X-Jobwatch-Token": TOKEN})[1])["token"]
    status, data = request(server, "POST", "/ext/posting", {"linkedin": pid, "company": "Initech",
                           "title": "Platform Engineer", "text": "Requirements: Python", **body},
                           headers={"X-Jobwatch-Extension": token})
    assert status == 200, data
    return json.loads(data)


def job_pid(watchlist, card_id: str) -> str:
    store = Store(config.load(watchlist).state)
    try:
        return linkedin.job_id(store.find(card_id.removeprefix("job-"))[0].url)
    finally:
        store.close()


def test_a_read_that_ends_closed_shows_why_it_was_not_scored(browser, server, alert_jobs, watchlist, scorer_calls):
    """The extension's answer carries not_scored through its bridge (0.13.3): the card says so, calmly, with no
    spinner and no score. In the Queue, which keeps a closed card. (The stand-in hands over no posting text, so there
    is nothing to "Score anyway"; the server's read-finished test below has the text and that button.)"""
    said = "the posting is closed (Dec 3), so it was not scored"
    store = Store(config.load(watchlist).state)
    try:
        store.set_status([j.key for j, _ in store.jobs(("new", "shown"))], "queued")
    finally:
        store.close()
    page = open_today(browser, server, bridge=True, caps="new", view="queue", queue_sort="queued", answer={
        "closed": True, "scoring": False, "not_scored": {
            "code": "closed", "text": "Closed Dec 3: not scored. Press Score to score it anyway.", "said": said}})
    try:
        card = page.locator("[id^=job-]").nth(2)
        card.scroll_into_view_if_needed()
        card = page.locator(f'[id="{card.get_attribute("id")}"]')  # this job's card, wherever the Queue puts it
        card.locator("button", has_text="Read posting").click()
        sync_api.expect(page.locator("#toast")).to_contain_text(f"Read it: {said}.")
        sync_api.expect(card).to_contain_text(f"Read: {said}")
        sync_api.expect(card.locator(".badge.closed")).to_be_visible()
        sync_api.expect(card.locator(".fitbox.scoring-now")).to_have_count(0)
        sync_api.expect(card).not_to_contain_text("Score it first")
        assert card.locator("[data-fit]").count() == 0 and scorer_calls == []
        assert page.errors == []
    finally:
        page.close()


def test_the_server_says_a_read_finished_closed_and_the_spinner_stops(browser, server, alert_jobs, watchlist,
                                                                      scorer_calls):
    """Whatever the extension's answer left on the card ("scoring it now": an older extension drops not_scored), the
    server's own read-finished event ends the spinner and the card says the posting is closed and was not scored."""
    store = Store(config.load(watchlist).state)
    try:
        store.set_status([j.key for j, _ in store.jobs(("new", "shown"))], "queued")  # the Queue keeps a closed card
    finally:
        store.close()
    # the answer says: open, scoring now. Oldest first: in Apply next order the closed card would sink to Not now.
    page = open_today(browser, server, bridge=True, caps="new", view="queue", queue_sort="queued")
    try:
        card = page.locator("[id^=job-]").nth(2)
        card.scroll_into_view_if_needed()
        card_id = card.get_attribute("id")
        card.locator("button", has_text="Read posting").click()
        sync_api.expect(card.locator(".fitbox.scoring-now")).to_be_visible()  # the spinner that used to run on
        got = extension_posting(server, job_pid(watchlist, card_id), closed=True,
                                closed_text="No longer accepting applications")
        assert got["closed"] is True and got["not_scored"]["code"] == "closed" and not got.get("scoring")
        sync_api.expect(page.locator(f'[id="{card_id}"] .fitbox.scoring-now')).to_have_count(0, timeout=10000)
        sync_api.expect(page.locator(f'[id="{card_id}"] .badge.closed')).to_be_visible()
        sync_api.expect(page.locator(f'[id="{card_id}"]')).to_contain_text("not scored")
        sync_api.expect(page.locator(f'[id="{card_id}"] button', has_text="Score anyway").first).to_be_visible()
        sync_api.expect(page.locator(f'[id="{card_id}"]')).not_to_contain_text("Score it first")
        assert page.locator(f'[id="{card_id}"] [data-fit]').count() == 0 and scorer_calls == []
        assert page.errors == []
    finally:
        page.close()


def test_a_scoring_ring_that_hears_nothing_gives_up_in_plain_words(browser, server, alert_jobs, scorer_calls):
    """No score and no event for far longer than a score takes: the ring stops, says so and offers Score, instead of
    spinning for minutes."""
    page = browser.new_page(viewport={"width": 1100, "height": 600})
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.clock.install()
    page.add_init_script(BRIDGE)
    page.add_init_script("window.bridgeAnswer = {};")
    page.add_init_script("document.addEventListener('readystatechange', () => { "
                         "document.documentElement.dataset.jobwatchCaps = 'readInBackground'; }, { once: true });")
    try:
        page.goto(f"http://127.0.0.1:{server}/#today")
        page.wait_for_load_state("networkidle")
        card = page.locator("[id^=job-]").nth(2)
        card.locator("button", has_text="Read posting").first.wait_for(timeout=5000)
        card.locator("button", has_text="Read posting").click()
        page.clock.run_for(2000)  # the stand-in answers after a beat: "scoring now", and no score ever comes
        sync_api.expect(card.locator(".fitbox.scoring-now")).to_be_visible()
        page.clock.run_for("04:00")  # four minutes with nothing heard
        sync_api.expect(card.locator(".fitbox.scoring-now")).to_have_count(0)
        sync_api.expect(card.locator(".fitbox.stalled")).to_contain_text("no answer")
        sync_api.expect(card.locator(".fitbox.stalled")).to_have_attribute(
            "title", re.compile(r"^No answer after .*Press Score"))
        sync_api.expect(card.locator(".fitbox.stalled button", has_text="Score")).to_be_visible()
        assert page.errors == []
    finally:
        page.close()
