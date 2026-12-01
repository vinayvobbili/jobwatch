"""The Queue's Apply next order in a real browser (headless Chromium through Playwright): no block above the cards (each
card carries its own number and ONE plain line saying why), a one-line muted note under the tab title that says the
order and opens the rules from a real button, the cards in that order with the jobs that are not now under their own
heading with the reason, a flag to look at first (check it is still open, a weaker role at a company you already
applied to) in the text colour and nothing else coloured, the numbers following a job that leaves the queue, and it all
works in the dark theme and at phone width (390 px). Screenshots go to JOBWATCH_SHOTS when it is set. The data is made
up. Skipped where Playwright or its browser isn't installed."""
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
NOTE = "Ordered by Apply next. Open (i) for the rules."
THEMES = [("light", {"color_scheme": "light"}), ("dark", {"color_scheme": "dark"}),
          ("phone", {"viewport": PHONE, "color_scheme": "light"})]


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
        # ...and off its board's latest read (an old posting its board still lists ranks like any other, see applynext)
        gone = (datetime.now(UTC) - timedelta(days=10)).isoformat(timespec="microseconds")
        with store.db:
            store.db.execute("UPDATE jobs SET data=?, last_seen=? WHERE key=?",
                             (json.dumps(old.to_dict()), gone, GLOBEX_OLD))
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
    expect(page.locator(".cards .card.job")).to_have_count(6)
    page.ctx = ctx
    return page


def shut(page):
    assert page.errors == []
    shown = page.locator("body").inner_text()
    assert "[object " not in shown
    page.close()
    page.ctx.close()


def cards_of(page):
    return page.locator(".cards .card.job")


@pytest.mark.parametrize("name, options", THEMES)
def test_no_block_above_the_cards_the_first_card_is_number_one_and_the_note_sits_under_the_title(
        browser, server, queue, name, options):
    page = open_queue(browser, server, **options)
    # the block that repeated the first five cards is gone, with every part of it
    for gone in (".an-block-host", ".an-list", ".an-row", ".an-lead", ".an-more", "[data-apply-next-row]"):
        expect(page.locator(gone)).to_have_count(0)
    assert "An order, not a go" not in page.locator("main").inner_text()
    titles = page.locator("main .panel h2, main .panel h3").filter(has_text=re.compile(r"^Apply next$", re.I))
    assert titles.count() == 0
    # the first card is no. 1, and it is on the first screen, not pushed down by a block
    first = cards_of(page).first
    assert first.get_attribute("id") == f"job-{GLOBEX_ML}"
    expect(first.locator(".an-rank")).to_have_text("1")
    expect(first.locator(".an-line .an-why")).to_have_text("You know 3 people there; pay range reaches your floor")
    assert first.bounding_box()["y"] < page.viewport_size["height"]
    # the note: one muted line under the title, the same words at every size
    note = page.locator("main .pagehead .an-note")
    expect(note).to_have_count(1)
    expect(note).to_have_text(NOTE)
    assert re.sub(r"\s+", " ", note.inner_text()) == NOTE
    head, sub = page.locator("main .pagehead h1").bounding_box(), note.bounding_box()
    assert sub["y"] >= head["y"] + head["height"]
    assert note.evaluate("e => getComputedStyle(e).color") == page.locator("main .pagehead .sub").evaluate(
        "e => getComputedStyle(e).color")  # the muted colour of the line above it
    assert note.evaluate("e => getComputedStyle(e).display") == "block"
    assert sub["x"] >= 0 and sub["x"] + sub["width"] <= page.viewport_size["width"]
    # the tab's "i" is still in the header
    expect(page.locator("#tabInfoBtn")).to_be_visible()
    snap(page, f"queue-no-block-{name}")
    shut(page)


@pytest.mark.parametrize("name, options", THEMES)
def test_the_note_has_a_real_button_that_opens_the_rules_from_the_keyboard_and_gives_focus_back(
        browser, server, queue, name, options):
    page = open_queue(browser, server, **options)
    button = page.locator("main .pagehead .an-note button")
    expect(button).to_have_count(1)
    expect(button).to_have_text("(i)")
    assert button.evaluate("e => e.tagName") == "BUTTON" and button.get_attribute("type") == "button"
    assert "rules" in button.get_attribute("aria-label").lower()
    page.keyboard.press("Tab")  # reachable by Tab from the top of the page
    for _ in range(40):
        if button.evaluate("e => e === document.activeElement"):
            break
        page.keyboard.press("Tab")
    expect(button).to_be_focused()
    assert button.evaluate("e => getComputedStyle(e).outlineStyle") != "none"  # the keyboard focus ring shows
    page.keyboard.press("Enter")
    dialog = page.locator(".tabinfo-dialog")
    expect(dialog).to_be_visible()
    assert dialog.get_attribute("data-info") == "queue"
    expect(dialog.locator('[data-how="queue"] .ti-steps > li')).to_have_count(9)
    snap(page, f"queue-note-rules-{name}")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(button).to_be_focused()
    # the same dialog as the header's "i"
    page.locator("#tabInfoBtn").click()
    expect(page.locator(".tabinfo-dialog")).to_be_visible()
    assert page.locator(".tabinfo-dialog").get_attribute("data-info") == "queue"
    expect(page.locator('.tabinfo-dialog [data-how="queue"]')).to_be_visible()
    page.keyboard.press("Escape")
    shut(page)


@pytest.mark.parametrize("name, options", THEMES)
def test_the_cards_follow_the_order_and_what_is_held_back_or_not_now_is_still_said(browser, server, queue, name,
                                                                                    options):
    page = open_queue(browser, server, **options)
    cards = cards_of(page)
    assert [c.get_attribute("id")[4:] for c in cards.all()] == [*ORDER, UMBRELLA]
    assert [c.locator(".an-rank").inner_text() for c in cards.all()] == ["1", "2", "3", "4", "5", "–"]
    said = {c.get_attribute("id")[4:]: c for c in cards.all()}
    # held back: a weaker role at a company where an application is already in flight, and a posting to check
    expect(said[ACME].locator(".an-why")).to_have_text(
        "Pay above your floor; 1 application already in flight at Acme; a weaker role there, so it ranks lower")
    expect(said[GLOBEX_OLD].locator(".an-why")).to_have_text(
        "You know 3 people there; location needs an exception; pay under your floor; check it is still open")
    # an undated, unscored posting says so
    expect(said[HOOLI].locator(".an-why")).to_have_text("Posting date unknown; pay not posted; not scored yet")
    # not now: its own heading, with the reason on the card
    expect(page.locator(".an-sep h3")).to_have_text("Not now")
    expect(page.locator(".an-sep p")).to_have_text("Left out of the order, each with its reason.")
    expect(said[UMBRELLA].locator(".an-line .an-why")).to_have_text(
        "On hold: Out of the queue until January: a limit of two applications every 60 days.")
    # the Not now heading sits between the last ranked card and the first one that is not now
    order = page.evaluate("[...document.querySelectorAll('.cards > *')].map(e => e.className.split(' ')[0])")
    assert order == ["card"] * 5 + ["an-sep", "card"]
    said[ACME].scroll_into_view_if_needed()
    snap(page, f"queue-held-back-{name}")
    page.locator(".an-sep").scroll_into_view_if_needed()
    snap(page, f"queue-not-now-{name}")
    shut(page)


@pytest.mark.parametrize("name, options", THEMES)
def test_a_card_says_the_postings_age_once_in_its_meta_line_not_again_in_its_reason(browser, server, queue, name,
                                                                                    options):
    page = open_queue(browser, server, **options)
    cards = cards_of(page)
    age = re.compile(r"\b\d+ days? ago\b|\bposted (today|yesterday)\b|\b\d+d ago\b|\btoday\b", re.I)
    said = {c.get_attribute("id")[4:]: c for c in cards.all()}
    expect(said[GLOBEX_ML].locator(".posted")).to_have_text("10d ago")
    expect(said[GLOBEX_ML].locator(".an-why")).to_have_text("You know 3 people there; pay range reaches your floor")
    expect(said[INITECH].locator(".an-why")).to_have_text("You know 1 person there; pay above your floor")
    expect(said[GLOBEX_OLD].locator(".posted")).to_have_text("90d ago")
    # a posting with no date has no age in its meta line, so its reason keeps saying so
    expect(said[HOOLI].locator(".posted")).to_have_count(0)
    for key, card in said.items():
        why = card.locator(".an-why").inner_text()
        assert not why.startswith(("; ", " ")) and why[:1].isupper(), (key, why)
        if card.locator(".posted").count():
            assert not age.search(why), (key, why)
            assert len(age.findall(card.inner_text())) == 1, (key, card.inner_text())  # the meta line's, once
    said[GLOBEX_ML].scroll_into_view_if_needed()
    page.evaluate("window.scrollBy(0, -80)")
    snap(page, f"apply-next-card-age-{name}")
    shut(page)


@pytest.mark.parametrize("name, options", THEMES)
def test_a_card_says_the_fit_once_on_its_ring_not_again_in_its_reason(browser, server, queue, name, options):
    page = open_queue(browser, server, **options)
    said = {c.get_attribute("id")[4:]: c for c in cards_of(page).all()}
    for key, number in ((GLOBEX_ML, "90"), (INITECH, "86"), (ACME, "70"), (GLOBEX_OLD, "80")):
        expect(said[key].locator(".ring span").first).to_have_text(number)
        assert not re.search(r"\bfit \d+", said[key].locator(".an-why").inner_text(), re.I), key
    # a posting that is not scored has no number on a ring, so its reason keeps saying so
    expect(said[HOOLI].locator(".an-why")).to_contain_text("not scored yet")
    said[GLOBEX_ML].scroll_into_view_if_needed()
    page.evaluate("window.scrollBy(0, -80)")
    snap(page, f"apply-next-card-fit-{name}")
    shut(page)


def rescore(watchlist, key, **result):
    """Save a new score for a job: 4 of 4 must-haves unless the result says otherwise."""
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        base = {"score": 90, "must_haves_met": 4, "must_haves_total": 4, "gaps": [], "summary": "",
                "scored_by": "claude:claude-sonnet-5-5", "flags": []}
        store.save_score(key, resume_id(cfg.resume), {**base, **result})
    finally:
        store.close()


@pytest.mark.parametrize("name, options", THEMES)
def test_a_card_says_its_must_have_gaps_once_in_its_must_haves_line_not_again_in_its_reason(
        browser, server, queue, watchlist, name, options):
    rescore(watchlist, GLOBEX_ML, must_haves_met=8, must_haves_total=10)
    rescore(watchlist, INITECH, score=86, must_haves_met=8, must_haves_total=10,
            gap_tiers=[{"gap": "Terraform", "tier": "hard"}, {"gap": "Go", "tier": "hard"}])
    page = open_queue(browser, server, **options)
    said = {c.get_attribute("id")[4:]: c for c in cards_of(page).all()}
    expect(said[GLOBEX_ML].locator(".fitstats small").first).to_have_text("must-haves 8/10")
    expect(said[GLOBEX_ML].locator(".an-why")).to_have_text("You know 3 people there; pay range reaches your floor")
    # a hard gap is not in the must-haves line, so the reason keeps it
    expect(said[INITECH].locator(".fitstats small").first).to_have_text("must-haves 8/10")
    expect(said[INITECH].locator(".an-why")).to_have_text("You know 1 person there; pay above your floor; 2 hard gaps")
    for key, card in said.items():
        if card.locator(".fitstats small").count():  # the card says its must-haves, so its reason does not say the gaps
            assert not re.search(r"must-have gaps?", card.locator(".an-line").inner_text(), re.I), key
    # no score, so no must-haves line and no gaps to say: its reason keeps saying it is not scored
    expect(said[HOOLI].locator(".fitstats")).to_have_count(0)
    expect(said[HOOLI].locator(".an-why")).to_contain_text("not scored yet")
    said[GLOBEX_ML].scroll_into_view_if_needed()
    page.evaluate("window.scrollBy(0, -80)")
    snap(page, f"apply-next-card-gaps-{name}")
    shut(page)


def test_a_card_with_no_reason_left_after_the_fit_has_no_empty_line(browser, server, queue, watchlist):
    # Initech: posted today (the age is in the meta line), scored 86 (the ring says it); with no pay floor and nobody
    # known there, nothing is left to say
    config.save(watchlist, {"pay": {}})
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        for person in store.added_people():
            store.remove_person(person["key"])
    finally:
        store.close()
    page = open_queue(browser, server)
    card = page.locator(f'[id="job-{INITECH}"]')
    expect(card.locator(".ring span").first).to_have_text("86")
    expect(card.locator(".an-line")).to_have_count(0)
    for line in page.locator(".an-line .an-why").all():
        assert line.inner_text().strip() != ""  # never an empty reason line
    shut(page)


def test_a_flag_to_look_at_first_stands_out_by_weight_not_by_a_new_colour_in_both_themes(browser, server, queue):
    for scheme in ("light", "dark"):
        page = open_queue(browser, server, color_scheme=scheme)
        flags = page.locator(".an-flag")
        assert flags.count() == 2  # the Acme card and the 90 day card
        style = "e => { const s = getComputedStyle(e); return [s.color, s.fontWeight]; }"
        text = page.evaluate("getComputedStyle(document.body).color")
        assert flags.first.evaluate(style) == [text, "500"]  # the text colour, a little heavier: no hue of its own
        assert page.locator(".an-why").first.evaluate(style)[0] != text  # the reasons are muted
        chip = page.evaluate("(() => { const d = document.createElement('i'); d.style.background = 'var(--chip)'; "
                             "document.body.append(d); const c = getComputedStyle(d).backgroundColor; d.remove(); "
                             "return c; })()")
        assert page.locator(".an-rank").first.evaluate("e => getComputedStyle(e).backgroundColor") == chip  # neutral
        shut(page)


def test_at_phone_width_nothing_spills_sideways_and_the_cards_come_before_the_steps(browser, server, queue):
    page = open_queue(browser, server, viewport=PHONE, color_scheme="light")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    # stacked, the count comes first, then the sort and the cards (no block between), the steps after
    tops = {name: page.locator(sel).first.bounding_box()["y"] for name, sel in
            {"count": ".hero", "sort": ".an-sort", "cards": ".cards", "steps": ".an-steps"}.items()}
    assert tops["count"] < tops["sort"] < tops["cards"] < tops["steps"]
    for card in cards_of(page).all():
        edge = card.bounding_box()
        assert edge["x"] >= 0 and edge["x"] + edge["width"] <= PHONE["width"]
    # the title row keeps the "i" and the Add a job button on screen beside the title
    for sel in ("#tabInfoBtn", "main .pagehead .btn.primary"):
        box = page.locator(sel).bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= PHONE["width"], sel
    shut(page)


def test_the_note_follows_the_order_chosen_and_the_title_line_says_which(browser, server, queue):
    page = open_queue(browser, server)
    sub = page.locator("main .pagehead .sub")
    expect(sub).to_contain_text("in the order to apply to them.")
    page.get_by_role("button", name="Oldest first").click()
    expect(page.locator("main .pagehead .an-note")).to_have_count(0)  # not the Apply next order: no claim that it is
    expect(sub).to_contain_text("oldest first.")
    assert [c.locator(".an-rank").inner_text() for c in cards_of(page).all()].count("–") == 1  # numbers stay
    expect(page.locator(".an-sep")).to_have_count(0)  # no heading outside the order
    assert sorted(c.locator(".an-rank").inner_text() for c in cards_of(page).all()) == ["1", "2", "3", "4", "5", "–"]
    page.get_by_role("button", name="Apply next").click()
    expect(page.locator("main .pagehead .an-note")).to_have_text(NOTE)
    expect(sub).to_contain_text("in the order to apply to them.")
    shut(page)


def test_when_a_job_leaves_the_queue_the_numbers_close_the_gap(browser, server, queue):
    page = open_queue(browser, server)
    card = page.locator(f'[id="job-{GLOBEX_ML}"]')
    card.get_by_role("button", name="I applied").click()
    expect(page.locator(f'[id="job-{GLOBEX_ML}"]')).to_have_count(0)
    assert [c.get_attribute("id")[4:] for c in cards_of(page).all()] == [*ORDER[1:], UMBRELLA]
    assert [c.locator(".an-rank").inner_text() for c in cards_of(page).all()] == ["1", "2", "3", "4", "–"]
    expect(page.locator("main .pagehead .an-note")).to_have_text(NOTE)
    shut(page)


@pytest.mark.parametrize("name, options", [*THEMES, ("phone-dark", {"viewport": PHONE, "color_scheme": "dark"})])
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
    # the tab's own list of things to do no longer points at a block that is gone
    assert "block at the top" not in page.locator(".tabinfo-dialog").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    box = how.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= page.viewport_size["width"]
    how.scroll_into_view_if_needed()
    snap(page, f"apply-next-about-{name}")
    page.keyboard.press("Escape")
    expect(page.locator(".tabinfo-dialog")).to_have_count(0)
    shut(page)


def test_other_tabs_have_no_rules_block_and_no_note(browser, server, queue):
    page = open_queue(browser, server)
    page.goto(f"http://127.0.0.1:{server}/#today")
    page.wait_for_load_state("networkidle")
    expect(page.locator(".an-note")).to_have_count(0)
    page.locator("#tabInfoBtn").click()
    expect(page.locator(".tabinfo-dialog")).to_be_visible()
    expect(page.locator("[data-how]")).to_have_count(0)
    shut(page)


def test_a_queue_with_nothing_in_the_order_makes_no_claim_of_one(browser, server, queue, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        for key in ORDER:
            store.add_note(key, "Out of the queue until spring")
    finally:
        store.close()
    page = open_queue(browser, server)
    assert [c.locator(".an-rank").inner_text() for c in cards_of(page).all()] == ["–"] * 6
    expect(page.locator("main .pagehead .an-note")).to_have_count(0)
    expect(page.locator(".an-block-host")).to_have_count(0)
    shut(page)
