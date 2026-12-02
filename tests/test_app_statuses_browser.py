"""The Applications tab's status chips in a real browser: All, Open and Closed on a top row (Open + Closed = All) with
Your move beside them, a row of chips under the top picked, and a row of sub-chips under In progress, Awaiting reply and
Rejected, every row adding up to its parent. Your move lists a round to prep, a follow-up due or a reply to send, each
with its one-line reason, and is counted once more apart from the sums. A furthest stage nobody reached has no chip, and
Offer shows only while there is one. Old #applied/needs links land on the new chips. Skipped where Playwright or its
browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import re
from datetime import date, timedelta

import pytest

from jobwatch import config
from jobwatch.store import Store

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)

expect = sync_api.expect


def day(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


@pytest.fixture
def apps(watchlist):
    """Twelve made-up applications, one or more of every kind. List it before `page` in a test's arguments."""
    s = Store(config.load(watchlist).state)

    def add(company, title, status="applied", **kw):
        return s.add(company, title, status=status, **kw).key

    round_ = add("Initech", "Platform Engineer", "interviewing", applied=day(-20))
    s.add_round(round_, kind="panel", day=day(5))  # a round ahead: Your move, to prep
    reply = add("Wayne Corp", "Data Lead", "interviewing", applied=day(-20), next_step="Reply to Sam with times")
    s.add_round(reply, kind="recruiter_screen", state="done", day=day(-9))
    verdict = add("Globex", "Data Analyst", "screening", applied=day(-18))
    s.add_round(verdict, kind="recruiter_screen", state="done", day=day(-6))  # done, nothing ahead: their turn
    chase = add("Hooli", "Field Engineer", applied=day(-12), follow_up=day(-3))
    s.add_round(chase, kind="recruiter_screen", state="done", day=day(-10))  # called, and its follow-up day has passed
    add("Umbrella", "Support Engineer", applied=day(-3), follow_up=day(10))
    add("Soylent", "Analyst", applied=day(-60))  # cold for weeks: gone quiet
    s.snooze(add("Stark Labs", "SRE", applied=day(-30)), 14)  # asleep: gone quiet, and said so
    for company, title, kind in (("Vehement", "Support Lead", None),
                                 ("Acme Robotics", "Controls Engineer", "recruiter_screen"),
                                 ("Initrode", "Backend Engineer", "technical")):
        key = add(company, title, applied=day(-40))
        if kind:
            s.add_round(key, kind=kind, state="done", day=day(-30))
        s.set_status([key], "rejected")
    s.set_status([add("Pied Piper", "Platform Lead", applied=day(-40))], "withdrawn")
    s.set_status([add("Aperture", "Test Engineer", applied=day(-40))], "closed")
    s.close()


def open_applications(page, path="#applied"):
    """Open the tab and wait until the chips are drawn and the cards have finished rising into place."""
    with page.expect_response(lambda r: r.url.split("?")[0].endswith("/api/applications") and r.ok):
        page.goto(page.url.split("#")[0] + path)
    expect(page.locator(".group-filter .sf").first).to_be_visible(timeout=15000)
    settle(page)


def settle(page):
    """Every animation that ends has ended (cards rise in, tiles glow), so a position read is the final one."""
    page.wait_for_function("""() => document.getAnimations().every(
      a => a.playState !== "running" || !Number.isFinite(a.effect.getComputedTiming().endTime))""")


def row(page, name):
    return page.locator({"top": ".group-filter .sf", "chips": ".stage-filter .sf", "subs": ".reach-filter .sf"}[name])


def chip(page, rowname, label):
    return row(page, rowname).filter(has_text=re.compile(rf"^{re.escape(label)}\s*\d"))


def labels(page, rowname):
    return [t.split("\n")[0].strip() for t in row(page, rowname).all_inner_texts()]


def count(page, rowname, label):
    return int(chip(page, rowname, label).locator(".c").inner_text())


def counts(page, rowname):
    return {label: count(page, rowname, label) for label in labels(page, rowname)}


def titles(page):
    return page.locator(".card.app .title").all_inner_texts()


def test_the_top_row_adds_up_and_your_move_stands_apart(apps, page):
    open_applications(page)
    assert labels(page, "top") == ["All", "Open", "Closed", "Your move"]
    top = counts(page, "top")
    assert top["Open"] + top["Closed"] == top["All"] == 12
    assert (top["Open"], top["Closed"], top["Your move"]) == (7, 5, 3)
    expect(chip(page, "top", "All")).to_have_attribute("aria-pressed", "true")
    expect(chip(page, "top", "Your move")).to_have_attribute("title", re.compile("not another bucket.*counted once"))
    # the tiles: your move, in progress, awaiting reply, closed
    expect(page.locator(".hero .stat .num")).to_have_text(["3", "3", "4", "5"])
    expect(page.locator(".hero .stat").first).to_have_attribute("title", re.compile("shortcut"))
    # under All the chips of both tops, adding up to All
    assert counts(page, "chips") == {"In progress": 3, "Awaiting reply": 4, "Rejected": 3, "Withdrawn by you": 1,
                                     "Position closed": 1}  # no Offer chip: there is no offer
    assert sum(counts(page, "chips").values()) == top["All"] - 0
    expect(row(page, "subs").first).to_be_hidden()  # a sub row needs a chip
    assert page.errors == []


def test_open_has_in_progress_and_awaiting_reply_that_add_up_to_it(apps, page):
    open_applications(page)
    chip(page, "top", "Open").click()
    expect(chip(page, "top", "Open")).to_have_attribute("aria-pressed", "true")
    assert counts(page, "chips") == {"In progress": 3, "Awaiting reply": 4}
    assert sum(counts(page, "chips").values()) == count(page, "top", "Open")
    assert page.url.endswith("#applied/open")
    chip(page, "chips", "In progress").click()
    assert counts(page, "subs") == {"Your move": 2, "Awaiting their verdict": 1}
    assert sum(counts(page, "subs").values()) == count(page, "chips", "In progress")
    assert page.url.endswith("#applied/open/in_progress")
    expect(page.locator(".card.app")).to_have_count(3)
    chip(page, "subs", "Awaiting their verdict").click()
    expect(page.locator(".card.app")).to_have_count(1)
    expect(page.locator(".card.app")).to_contain_text("Data Analyst")
    chip(page, "chips", "Awaiting reply").click()
    assert counts(page, "subs") == {"Recent": 2, "Gone quiet": 2}
    assert sum(counts(page, "subs").values()) == count(page, "chips", "Awaiting reply")
    expect(row(page, "subs").first.locator("xpath=..").locator(".sub-label")).to_contain_text("1 snoozed")
    chip(page, "subs", "Gone quiet").click()
    expect(page.locator(".card.app")).to_have_count(2)
    expect(page.locator(".card.app .badge.snooze")).to_have_count(1)
    assert page.errors == []


def test_closed_has_its_chips_and_rejected_only_the_stages_somebody_reached(apps, page):
    open_applications(page)
    chip(page, "top", "Closed").click()
    assert counts(page, "chips") == {"Rejected": 3, "Withdrawn by you": 1, "Position closed": 1}  # Offer hidden at zero
    assert sum(counts(page, "chips").values()) == count(page, "top", "Closed")
    chip(page, "chips", "Position closed").click()
    expect(page.locator(".card.app")).to_have_count(1)
    expect(page.locator(".card.app")).to_contain_text("Test Engineer")
    chip(page, "chips", "Rejected").click()
    assert counts(page, "subs") == {"Rejected without an interview": 1, "After recruiter screen": 1,
                                    "After tech interview": 1}
    # no zero chip, and the row still adds up
    assert sum(counts(page, "subs").values()) == count(page, "chips", "Rejected")
    for nobody in ("After coding assignment", "After system design", "After panel / onsite", "After exec round",
                   "After HR round", "After another call", "After hiring manager"):
        expect(row(page, "subs").filter(has_text=nobody)).to_have_count(0)
    chip(page, "subs", "After tech interview").click()
    expect(page.locator(".card.app.reached-card")).to_have_count(1)
    expect(page.locator(".card.app.reached-card")).to_contain_text("Backend Engineer")
    expect(page.locator(".card.app .reached")).to_contain_text("Furthest: Tech interview")
    chip(page, "subs", "Rejected without an interview").click()
    expect(page.locator(".card.app")).to_have_count(1)
    expect(page.locator(".card.app")).to_contain_text("Support Lead")
    expect(page.locator(".reached-note")).to_contain_text("Nothing is recorded")
    assert "someone else" not in page.locator("main").inner_text().lower()  # we can't tell filled from pulled
    assert page.errors == []


def test_an_offer_chip_shows_while_there_is_an_offer(apps, watchlist, page):
    s = Store(config.load(watchlist).state)
    s.add("Hooli", "Staff Engineer", status="offer", applied=day(-30))
    s.close()
    open_applications(page)
    assert (count(page, "top", "Closed"), count(page, "top", "All")) == (6, 13)
    chip(page, "top", "Closed").click()
    assert counts(page, "chips")["Offer"] == 1
    assert sum(counts(page, "chips").values()) == 6
    assert page.errors == []


def test_your_move_lists_each_with_its_reason_and_what_is_owed_adds_up(apps, page):
    open_applications(page)
    heads = [t.lower() for t in page.locator(".section h3").all_inner_texts()]
    assert heads[0] == "your move"  # first among All's sections
    chip(page, "top", "Your move").click()
    expect(chip(page, "top", "Your move")).to_have_attribute("aria-pressed", "true")
    assert page.url.endswith("#applied/move")
    expect(page.locator(".card.app")).to_have_count(3)
    # a round, then a follow-up, then a reply
    assert titles(page) == ["Platform Engineer", "Field Engineer", "Data Lead"]
    reasons = page.locator(".card.app .move-line span").all_inner_texts()
    assert re.fullmatch(r"Round to prep on \d{1,2}/\d{1,2}", reasons[0])
    assert re.fullmatch(r"Follow-up due \d{1,2}/\d{1,2}", reasons[1])
    assert reasons[2] == "Reply to send: Reply to Sam with times"
    assert counts(page, "chips") == {"Round to prep": 1, "Follow-up due": 1, "Reply to send": 1}
    assert sum(counts(page, "chips").values()) == count(page, "top", "Your move")
    chip(page, "chips", "Follow-up due").click()
    expect(page.locator(".card.app")).to_have_count(1)
    expect(page.locator(".card.app")).to_contain_text("Field Engineer")
    # each one is counted once in its Open chip as well: Open still adds up without them being taken out
    chip(page, "top", "Open").click()
    assert sum(counts(page, "chips").values()) == count(page, "top", "Open") == 7
    assert page.errors == []


def test_old_links_and_a_kept_choice_land_on_the_new_chips(apps, page):
    for old, top, picked, sub_ in (("needs", "Your move", None, None), ("waiting", "Open", "Awaiting reply", "Recent"),
                                   ("quiet", "Open", "Awaiting reply", "Gone quiet"), ("closed", "Closed", None, None)):
        open_applications(page, f"#applied/{old}")
        expect(chip(page, "top", top)).to_have_attribute("aria-pressed", "true")
        if picked:
            expect(chip(page, "chips", picked)).to_have_attribute("aria-pressed", "true")
            expect(chip(page, "subs", sub_)).to_have_attribute("aria-pressed", "true")
    open_applications(page, "#applied/waiting")
    expect(chip(page, "subs", "Recent")).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".card.app")).to_have_count(2)  # Umbrella, fresh; Hooli, fresh and with a follow-up due
    assert sorted(titles(page)) == ["Field Engineer", "Support Engineer"]
    with page.expect_response(lambda r: r.url.split("?")[0].endswith("/api/applications") and r.ok):
        page.reload()
    expect(chip(page, "subs", "Recent")).to_have_attribute("aria-pressed", "true", timeout=15000)
    assert page.errors == []


def test_the_old_words_are_gone_from_the_tab(apps, page):
    open_applications(page)
    text = page.locator("main").inner_text()
    for old in ("Needs you", "need you", "Waiting to hear", "Follow up now"):
        assert old not in text, old
    expect(page.locator(".pagehead .sub")).to_contain_text("Your move comes first")
    assert page.errors == []


def test_a_stage_chip_shows_only_with_somebody_in_it_and_an_unknown_one_says_why(apps, watchlist, page):
    s = Store(config.load(watchlist).state)
    coded = s.add("Hooli", "Data Scientist", status="applied", applied=day(-40)).key
    s.add_round(coded, kind="coding_assessment", state="done", day=day(-30))
    s.set_status([coded], "rejected")
    vague = s.add("Globex", "Support Analyst", status="applied", applied=day(-40)).key
    s.set_status([vague], "screening")
    s.set_status([vague], "rejected")  # a screening status, but no round held: how far it got isn't known
    s.close()
    open_applications(page, "#applied/closed/rejected")
    assert count(page, "subs", "After coding assignment") == 1
    assert count(page, "subs", "After an interview, stage unknown") == 1
    assert sum(counts(page, "subs").values()) == count(page, "chips", "Rejected") == 5
    chip(page, "subs", "After an interview, stage unknown").click()
    expect(page.locator(".reached-note")).to_contain_text("how far they got isn't known")
    card = page.locator(".card.app.reached-card", has_text="Support Analyst")
    card.get_by_role("button", name="Timeline").click()
    expect(page.locator("#dialog .rounds")).to_be_visible(timeout=10000)
    assert page.errors == []


@pytest.mark.parametrize("scheme", ["dark", "light"])
def test_the_rows_wrap_in_a_narrow_frame(apps, page, scheme):
    page.set_viewport_size({"width": 390, "height": 800})
    page.evaluate(f"document.documentElement.dataset.theme = {scheme!r}")
    open_applications(page, "#applied/open/awaiting")
    settle(page)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), scheme
    for name in ("top", "chips", "subs"):
        expect(row(page, name).last).to_be_visible()
    box = chip(page, "top", "Your move").bounding_box()
    assert box and box["x"] >= 0 and box["x"] + box["width"] <= 391  # wrapped onto its own line, not cut off
    assert page.errors == []
