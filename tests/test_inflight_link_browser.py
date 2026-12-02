"""The "N applications already in flight at COMPANY" reason on a Queue card, and the "N open" in its Check row, are
links (real ones: Tab reaches them, Enter follows them): one open application goes straight to that application
(its details dialog, the same one the Applications tab opens), several open the company's page (the Company tab) which
lists them.
A click on the link never reaches the card's own click handlers. The plain text of both lines is the same as before.
Headless Chromium through Playwright; the data is made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser and test_apply_next_browser by name, as test_why_row_browser's do)

from datetime import date, timedelta

import pytest

from jobwatch import config
from jobwatch.score import resume_id
from jobwatch.store import Store
from jobwatch.watch import save_job

from .test_apply_next_browser import GLOBEX_ML, INITECH, shut, watchlist  # noqa: F401
from .test_browser import browser, jobs, sync_api  # noqa: F401

expect = sync_api.expect


@pytest.fixture
def queue(watchlist, jobs):
    """Two queued jobs: Initech's, with one application in flight there, and Globex's, with two (one applied, one in a
    screening) and a rejected one that is not in flight."""
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        store.set_status([GLOBEX_ML, INITECH], "queued")
        for key in (GLOBEX_ML, INITECH):
            store.save_score(key, resume_id(cfg.resume), {
                "score": 90, "must_haves_met": 4, "must_haves_total": 4, "gaps": [], "summary": "",
                "scored_by": "claude:claude-sonnet-5-5", "flags": []})
        day = lambda n: (date.today() - timedelta(days=n)).isoformat()  # noqa: E731
        save_job(store, company="Initech", title="Support Engineer", status="applied", applied=day(4))
        save_job(store, company="Globex", title="Platform Engineer", status="applied", applied=day(5))
        save_job(store, company="Globex", title="Data Engineer", status="screening", applied=day(3))
        save_job(store, company="Globex", title="Field Engineer", status="rejected", applied=day(20))
    finally:
        store.close()


def open_queue(browser, server, **options):
    ctx = browser.new_context(**options)
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#queue")
    page.wait_for_load_state("networkidle")
    expect(page.locator(".cards .card.job")).to_have_count(2)
    page.ctx = ctx
    # every click that reaches a card (the page's own handlers on it) is counted
    page.evaluate("""() => { window.cardClicks = 0;
      for (const c of document.querySelectorAll('.cards .card.job'))
        c.addEventListener('click', () => window.cardClicks++); }""")
    return page


def card(page, key):
    return page.locator(f'[id="job-{key}"]')


def test_the_reason_and_the_check_row_say_the_same_words_with_the_number_a_link(browser, server, queue):
    page = open_queue(browser, server)
    initech, globex = card(page, INITECH), card(page, GLOBEX_ML)
    expect(initech.locator(".an-why")).to_contain_text("1 application already in flight at Initech")
    expect(globex.locator(".an-why")).to_contain_text("2 applications already in flight at globex")  # the board's name
    for c, n in ((initech, 1), (globex, 2)):
        reason = c.locator(".an-why .inlink")
        expect(reason).to_have_count(1)
        expect(reason).to_have_text(str(n))
        check = c.locator('[data-row="check"] .inlink')
        expect(check).to_have_count(1)
        expect(check).to_have_text(f"{n} open")
    expect(initech.locator('[data-row="check"]')).to_contain_text("at Initech before: 1 open (applied ")
    expect(globex.locator('[data-row="check"]')).to_contain_text("at globex before: 1 rejected (")
    expect(globex.locator('[data-row="check"]')).to_contain_text("2 open (applied ")
    shut(page)


@pytest.mark.parametrize("where", ["reason", "check"])
def test_one_application_opens_that_application(browser, server, queue, where):
    page = open_queue(browser, server)
    c = card(page, INITECH)
    link = c.locator(".an-why .inlink" if where == "reason" else '[data-row="check"] .inlink')
    expect(link).to_have_accessible_name("Open the application at Initech")
    link.click()
    dialog = page.locator("#dialog")
    expect(dialog.locator("h2")).to_have_text("Support Engineer")
    expect(dialog).to_contain_text("Initech")
    assert page.evaluate("window.cardClicks") == 0  # the card's own handlers never saw the click
    assert page.url.endswith("#queue")
    shut(page)


@pytest.mark.parametrize("where", ["reason", "check"])
def test_several_applications_open_the_companys_page_which_lists_them(browser, server, queue, where):
    page = open_queue(browser, server)
    c = card(page, GLOBEX_ML)
    link = c.locator(".an-why .inlink" if where == "reason" else '[data-row="check"] .inlink')
    expect(link).to_have_accessible_name("Open the applications at globex")
    link.click()
    expect(page).to_have_url(f"http://127.0.0.1:{server}/#company/globex")
    main = page.locator("main")
    for title in ("Platform Engineer", "Data Engineer"):
        expect(main).to_contain_text(title)
    assert page.evaluate("window.cardClicks") == 0
    shut(page)


def test_the_links_work_from_the_keyboard(browser, server, queue):
    page = open_queue(browser, server)
    link = card(page, INITECH).locator(".an-why .inlink")
    link.focus()
    expect(link).to_be_focused()
    assert link.evaluate("e => getComputedStyle(e).outlineStyle") != "none"  # a focus ring shows
    page.keyboard.press("Enter")
    expect(page.locator("#dialog h2")).to_have_text("Support Engineer")
    page.keyboard.press("Escape")
    expect(page.locator("#overlay")).to_be_hidden()
    page.wait_for_load_state("networkidle")
    many = card(page, GLOBEX_ML).locator('[data-row="check"] .inlink')
    many.focus()
    page.keyboard.press("Enter")
    expect(page).to_have_url(f"http://127.0.0.1:{server}/#company/globex")
    shut(page)
