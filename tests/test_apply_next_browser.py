"""The Queue's Apply next block in a real browser (headless Chromium through Playwright): at the top the first five
queued jobs in the order to apply (a small neutral number, title, company and ONE plain line saying why), every card
below in that order with its number and the same line, the jobs that are not now under their own heading with the
reason, a flag to look at first (check it is still open, a weaker role at a company you already applied to) in the
attention colour and nothing else coloured, the block and the numbers following a job that leaves the queue, a click on
a row going to its card, and it all works in the dark theme and at phone width (390 px). Screenshots go to
JOBWATCH_SHOTS when it is set. The data is made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_why_row_browser's do)

import json
import re
from datetime import UTC, date, datetime, timedelta

import pytest
import yaml

from jobwatch import applynext, config
from jobwatch.advice import BUSY, TURNED_DOWN
from jobwatch.score import resume_id
from jobwatch.store import Store
from jobwatch.watch import STRONG_FIT, save_job

from .test_browser import FILTERS, browser, jobs, sync_api  # noqa: F401
from .test_loading_screen_browser import snap

expect = sync_api.expect
GLOBEX_ML = "lever:globex:aaaa-1111"      # 10 days old, the posted pay reaches the floor; you know three people there
INITECH = "ashby:initech:c1"              # posted today, pay above the floor; you know one person there
ACME = "greenhouse:acme:101"              # 3 days old, but you applied at Acme this week and the fit is only fair
GLOBEX_OLD = "lever:globex:bbbb-2222"     # 90 days old: check it is still open
HOOLI = "manual:hooli:platform-engineer"  # no posting date, not scored
UMBRELLA = "manual:umbrella:field-engineer"  # its note says it is out of the queue
ORDER = [GLOBEX_ML, INITECH, HOOLI, ACME, GLOBEX_OLD]
PHONE = {"width": 390, "height": 844}


@pytest.fixture
def watchlist(tmp_path):
    cv = tmp_path / "cv.md"
    cv.write_text("# Jane Doe")
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": ["greenhouse:acme", "lever:globex", {"source": "ashby", "board": "initech", "name": "Initech"}],
        "filters": {**FILTERS, "exclude_titles": []}, "keywords": {"Python": 2, "LLM": 3},
        "state": "state.db", "cache": "cache", "resume": str(cv), "scoring": {"auto": False},
        "pay": {"floor": 180000}}))
    return path


@pytest.fixture
def queue(watchlist, jobs):
    """Six queued jobs (one of them with its note out of the queue), three people at Globex and one at Initech, and an
    application at Acme from this week."""
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        rid = resume_id(cfg.resume)
        save_job(store, company="Hooli", title="Platform Engineer", status="queued")
        save_job(store, company="Umbrella", title="Field Engineer", status="queued",
                 note="2026-11-02: Out of the queue until January: a limit of two applications every 60 days.")
        save_job(store, company="Acme", title="Support Engineer", status="applied",
                 applied=(date.today() - timedelta(days=4)).isoformat())
        store.set_status([GLOBEX_ML, INITECH, ACME, GLOBEX_OLD], "queued")
        old, _ = store.find(GLOBEX_OLD)  # the fake board's date is read as today: make it the 90 days it should be
        old.posted = datetime.now(UTC) - timedelta(days=90, hours=1)
        with store.db:
            store.db.execute("UPDATE jobs SET data=? WHERE key=?", (json.dumps(old.to_dict()), GLOBEX_OLD))
        for key, value in ((GLOBEX_ML, 90), (INITECH, 86), (ACME, 70), (GLOBEX_OLD, 80)):
            store.save_score(key, rid, {"score": value, "must_haves_met": 4, "must_haves_total": 4, "gaps": [],
                                        "summary": "", "scored_by": "claude:claude-sonnet-5-5", "flags": []})
        for name in ("Pat Lee", "Sam Ortiz", "Ana Rossi"):
            store.add_person(name, "Globex", "Engineering Manager")
        store.add_person("Kim Novak", "Initech", "Staff Engineer")
    finally:
        store.close()


def open_queue(browser, server, **options):
    ctx = browser.new_context(**options)
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#queue")
    page.wait_for_load_state("networkidle")
    expect(page.locator("[data-apply-next-row]")).to_have_count(5)
    page.ctx = ctx
    return page


def shut(page):
    assert page.errors == []
    shown = page.locator("body").inner_text()
    assert "[object " not in shown
    page.close()
    page.ctx.close()


def rows(page):
    return page.locator("[data-apply-next-row]")


def test_the_block_names_the_first_five_in_order_each_with_one_plain_line(browser, server, queue):
    page = open_queue(browser, server)
    assert [r.get_attribute("data-apply-next-row") for r in rows(page).all()] == ORDER, rows(page).all_inner_texts()
    assert rows(page).nth(0).locator(".an-rank").inner_text() == "1"
    assert rows(page).nth(0).locator(".an-title").inner_text() == "Machine Learning Engineer"
    assert rows(page).nth(0).locator(".an-co").inner_text() == "globex"  # a Lever board names no company: its slug
    expect(rows(page).nth(0).locator(".an-why")).to_have_text(
        "You know 3 people there; posted 10 days ago; pay range reaches your floor; fit 90")
    expect(rows(page).nth(1).locator(".an-why")).to_have_text(
        "You know 1 person there; posted today; pay above your floor; fit 86")
    expect(rows(page).nth(2).locator(".an-why")).to_have_text(
        "Posting date unknown; pay not posted; not scored yet")
    expect(rows(page).nth(3).locator(".an-why")).to_have_text(
        "Posted 3 days ago; pay above your floor; fit 70; 1 application already in flight at Acme; "
        "a weaker role there, so it ranks lower")
    expect(rows(page).nth(4).locator(".an-why")).to_have_text(
        "You know 3 people there; location needs an exception; posted 90 days ago; pay under your floor; fit 80; "
        "check it is still open")
    expect(page.locator(".an-lead")).to_have_text(
        "An order, not a go: a recent referral first, then a place that works, then the freshest postings, "
        "then the best value.")
    expect(page.locator(".an-more")).to_have_text("1 not now, with the reason, at the end of the list.")
    snap(page, "apply-next-light")
    shut(page)


def test_the_cards_follow_the_same_order_with_their_number_and_line_and_not_now_comes_last(browser, server, queue):
    page = open_queue(browser, server)
    cards = page.locator(".cards .card.job")
    assert [c.get_attribute("id")[4:] for c in cards.all()] == [*ORDER, UMBRELLA]
    assert [c.locator(".an-rank").inner_text() for c in cards.all()] == ["1", "2", "3", "4", "5", "–"]
    expect(cards.nth(0).locator(".an-line .an-why")).to_have_text(
        "You know 3 people there; pay range reaches your floor; fit 90")  # its meta line says "10d ago"
    expect(page.locator(".an-sep h3")).to_have_text("Not now")
    expect(cards.nth(5).locator(".an-line .an-why")).to_have_text(
        "On hold: Out of the queue until January: a limit of two applications every 60 days.")
    # the Not now heading sits between the last ranked card and the first one that is not now
    order = page.evaluate("[...document.querySelectorAll('.cards > *')].map(e => e.className.split(' ')[0])")
    assert order == ["card"] * 5 + ["an-sep", "card"]
    shut(page)


@pytest.mark.parametrize("name, options", [
    ("light", {"color_scheme": "light"}), ("dark", {"color_scheme": "dark"}),
    ("phone", {"viewport": PHONE, "color_scheme": "light"})])
def test_a_card_says_the_postings_age_once_in_its_meta_line_not_again_in_its_reason(browser, server, queue, name,
                                                                                    options):
    page = open_queue(browser, server, **options)
    cards = page.locator(".cards .card.job")
    age = re.compile(r"\b\d+ days? ago\b|\bposted (today|yesterday)\b|\b\d+d ago\b|\btoday\b", re.I)
    said = {c.get_attribute("id")[4:]: c for c in cards.all()}
    expect(said[GLOBEX_ML].locator(".posted")).to_have_text("10d ago")
    expect(said[GLOBEX_ML].locator(".an-why")).to_have_text(
        "You know 3 people there; pay range reaches your floor; fit 90")
    expect(said[INITECH].locator(".an-why")).to_have_text("You know 1 person there; pay above your floor; fit 86")
    expect(said[GLOBEX_OLD].locator(".posted")).to_have_text("90d ago")
    expect(said[GLOBEX_OLD].locator(".an-why")).to_have_text(
        "You know 3 people there; location needs an exception; pay under your floor; fit 80; check it is still open")
    # a posting with no date has no age in its meta line, so its reason keeps saying so
    expect(said[HOOLI].locator(".posted")).to_have_count(0)
    expect(said[HOOLI].locator(".an-why")).to_have_text("Posting date unknown; pay not posted; not scored yet")
    for key, card in said.items():
        why = card.locator(".an-why").inner_text()
        assert not why.startswith(("; ", " ")) and why[:1].isupper(), (key, why)
        if card.locator(".posted").count():
            assert not age.search(why), (key, why)
            assert len(age.findall(card.inner_text())) == 1, (key, card.inner_text())  # the meta line's, once
    # the block at the top has no meta line, so its rows keep the age
    expect(rows(page).nth(0).locator(".an-why")).to_contain_text("posted 10 days ago")
    said[GLOBEX_ML].scroll_into_view_if_needed()
    page.evaluate("window.scrollBy(0, -80)")
    snap(page, f"apply-next-card-age-{name}")
    shut(page)


def test_a_flag_to_look_at_first_stands_out_by_weight_not_by_a_new_colour_in_both_themes(browser, server, queue):
    for scheme in ("light", "dark"):
        page = open_queue(browser, server, color_scheme=scheme)
        flags = page.locator(".an-flag")
        assert flags.count() == 4  # the Acme row and card, the 90 day row and card
        style = "e => { const s = getComputedStyle(e); return [s.color, s.fontWeight]; }"
        text = page.evaluate("getComputedStyle(document.body).color")
        assert flags.first.evaluate(style) == [text, "500"]  # the text colour, a little heavier: no hue of its own
        assert page.locator(".an-why").first.evaluate(style)[0] != text  # the reasons are muted
        chip = page.evaluate("(() => { const d = document.createElement('i'); d.style.background = 'var(--chip)'; "
                             "document.body.append(d); const c = getComputedStyle(d).backgroundColor; d.remove(); "
                             "return c; })()")
        assert page.locator(".an-rank").first.evaluate("e => getComputedStyle(e).backgroundColor") == chip  # neutral
        snap(page, f"apply-next-{scheme}")
        page.locator(".cards").first.scroll_into_view_if_needed()
        page.evaluate("window.scrollBy(0, 140)")
        snap(page, f"apply-next-{scheme}-cards")
        shut(page)


def test_at_phone_width_nothing_spills_sideways(browser, server, queue):
    page = open_queue(browser, server, viewport=PHONE, color_scheme="light")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    box = page.locator(".an-block-host .panel").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= PHONE["width"]
    for r in rows(page).all():
        edge = r.bounding_box()
        assert edge["x"] + edge["width"] <= PHONE["width"]
    # stacked, the block comes right after the count and before the sort, the list and the steps
    tops = {name: page.locator(sel).first.bounding_box()["y"] for name, sel in
            {"count": ".hero", "block": ".an-block-host .panel", "sort": ".an-sort", "cards": ".cards",
             "steps": ".an-steps"}.items()}
    assert tops["count"] < tops["block"] < tops["sort"] < tops["cards"] < tops["steps"]
    snap(page, "apply-next-phone")
    page.locator(".cards").first.scroll_into_view_if_needed()
    page.evaluate("window.scrollBy(0, 140)")
    snap(page, "apply-next-phone-cards")
    shut(page)


def test_at_phone_width_in_the_dark_theme_too(browser, server, queue):
    page = open_queue(browser, server, viewport=PHONE, color_scheme="dark")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    snap(page, "apply-next-phone-dark")
    shut(page)


def test_a_click_on_a_row_goes_to_its_card(browser, server, queue):
    page = open_queue(browser, server)
    rows(page).nth(4).locator(".an-title").click()
    card = page.locator(f'[id="job-{GLOBEX_OLD}"]')
    expect(card).to_be_in_viewport()
    expect(card).to_have_class(re.compile(r"\bping\b"))
    shut(page)


def test_the_other_orders_keep_the_block_and_the_numbers(browser, server, queue):
    page = open_queue(browser, server)
    page.get_by_role("button", name="Oldest first").click()
    cards = page.locator(".cards .card.job")
    expect(page.locator(".an-sep")).to_have_count(0)  # no heading outside the order
    assert [c.locator(".an-rank").inner_text() for c in cards.all()].count("–") == 1  # the one not now
    expect(rows(page)).to_have_count(5)
    assert sorted(c.locator(".an-rank").inner_text() for c in cards.all()) == ["1", "2", "3", "4", "5", "–"]
    shut(page)


def test_when_a_job_leaves_the_queue_the_block_and_the_numbers_close_the_gap(browser, server, queue):
    page = open_queue(browser, server)
    card = page.locator(f'[id="job-{GLOBEX_ML}"]')
    card.get_by_role("button", name="I applied").click()
    expect(page.locator(f'[id="job-{GLOBEX_ML}"]')).to_have_count(0)
    assert [r.get_attribute("data-apply-next-row") for r in rows(page).all()] == ORDER[1:]
    assert [r.locator(".an-rank").inner_text() for r in rows(page).all()] == ["1", "2", "3", "4"]
    numbers = [c.locator(".an-rank").inner_text() for c in page.locator(".cards .card.job").all()]
    assert numbers == ["1", "2", "3", "4", "–"]
    shut(page)


@pytest.mark.parametrize("name, options", [
    ("light", {"color_scheme": "light"}), ("dark", {"color_scheme": "dark"}),
    ("phone", {"viewport": PHONE, "color_scheme": "light"}),
    ("phone-dark", {"viewport": PHONE, "color_scheme": "dark"})])
def test_the_about_dialog_explains_the_order_in_the_apps_own_words_and_numbers(browser, server, queue, watchlist,
                                                                               name, options):
    said = applynext.rules(config.load(watchlist))
    page = open_queue(browser, server, **options)
    page.locator("#tabInfoBtn").click()
    how = page.locator('.tabinfo-dialog [data-how="queue"]')
    expect(how).to_be_visible()
    steps = how.locator(".ti-steps > li")
    expect(steps).to_have_count(9)
    assert [re.sub(r"\s+", " ", s.inner_text()) for s in steps.all()] == said.steps
    assert [li.locator("b").inner_text() for li in steps.all()][:4] == ["Referral.", "Place.", "Staffing firm.",
                                                                        "Freshness."]
    text = how.inner_text()
    for number in (config.REFERRAL_DAYS, *applynext.BANDS, applynext.OLD_DAYS, STRONG_FIT, BUSY, TURNED_DOWN):
        assert str(number) in text, number
    for heading in ("Held back, and postings to check", "Not now", "An order, not a go"):
        expect(how.locator(".ti-more h3", has_text=heading)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    box = how.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= page.viewport_size["width"]
    how.scroll_into_view_if_needed()
    snap(page, f"apply-next-about-{name}")
    page.keyboard.press("Escape")
    expect(page.locator(".tabinfo-dialog")).to_have_count(0)
    shut(page)


def test_other_tabs_have_no_rules_block(browser, server, queue):
    page = open_queue(browser, server)
    page.goto(f"http://127.0.0.1:{server}/#today")
    page.wait_for_load_state("networkidle")
    page.locator("#tabInfoBtn").click()
    expect(page.locator(".tabinfo-dialog")).to_be_visible()
    expect(page.locator("[data-how]")).to_have_count(0)
    shut(page)


def test_a_queue_with_nothing_to_apply_to_shows_no_block(browser, server, queue, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        for key in ORDER:
            store.add_note(key, "Out of the queue until spring")
    finally:
        store.close()
    ctx = browser.new_context()
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#queue")
    page.wait_for_load_state("networkidle")
    expect(page.locator(".cards .card.job")).to_have_count(6)
    expect(page.locator(".an-block-host .panel")).to_have_count(0)
    page.ctx = ctx
    shut(page)
