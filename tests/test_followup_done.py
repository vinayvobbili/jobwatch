"""A due follow-up is finished in a click: a dated line in the note and the day cleared, then the next one picked on
the card (in a week, a day, none), with Undo. The store, the API, and the card in a real browser (skipped where
Playwright or its browser isn't installed)."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import json
from datetime import date, datetime, timedelta

import pytest

from jobwatch import config
from jobwatch.store import Store

from .conftest import TODAY, TOKEN, request
from .test_app_statuses_browser import open_applications
from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)

pytestmark = pytest.mark.usefixtures("held_day")  # the follow-up days are counted from TODAY
NOTE = "2026-11-02: Dana Lee (recruiter) called."


def day(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


def record(watchlist, key):
    s = Store(config.load(watchlist).state)
    try:
        return s.find(key)[1]
    finally:
        s.close()


def seed(watchlist) -> dict:
    s = Store(config.load(watchlist).state)
    keys = {"due": s.add("Initech", "Platform Engineer", applied=day(-12), follow_up=day(-1), note=NOTE).key,
            "ahead": s.add("Globex", "Data Engineer", applied=day(-3), follow_up=day(4)).key}
    s.close()
    return keys


def test_done_notes_it_clears_the_day_and_undo_puts_both_back(tmp_path):
    s = Store(tmp_path / "state.db")
    key = s.add("Initech", "Platform Engineer", follow_up=day(-1), note=NOTE).key
    done = s.follow_up_done(key)
    was = date.fromisoformat(day(-1))
    assert done == {"follow_up": day(-1), "line": f"{TODAY}: Followed up (it was due {was:%b} {was.day})."}
    rec = s.find(key)[1]
    assert rec["follow_up"] is None and rec["note"] == f"{NOTE} {done['line']}"
    with pytest.raises(ValueError, match="no follow-up day"):
        s.follow_up_done(key)
    s.track(key, follow_up=day(7))          # the next one picked, then Undo
    s.add_note(key, "Sent the portfolio.")  # a line added since stays
    s.follow_up_undo(key, done["line"], done["follow_up"])
    rec = s.find(key)[1]
    assert rec["follow_up"] == day(-1) and rec["note"] == f"{NOTE} {TODAY}: Sent the portfolio."
    with pytest.raises(ValueError, match="nothing to undo"):
        s.follow_up_undo(key, done["line"], done["follow_up"])
    s.close()


def test_the_api_does_it_and_refuses_what_it_cannot(watchlist, server):
    keys = seed(watchlist)
    auth = {"X-Jobwatch-Token": TOKEN}
    assert request(server, "POST", "/api/followup/done", {"key": keys["due"]})[0] in (401, 403)
    assert request(server, "POST", "/api/followup/done", {"key": "nope"}, headers=auth)[0] == 404
    status, data = request(server, "POST", "/api/followup/done", {"key": keys["due"]}, headers=auth)
    done = json.loads(data)
    assert status == 200 and record(watchlist, keys["due"])["follow_up"] is None
    assert request(server, "POST", "/api/followup/done", {"key": keys["due"]}, headers=auth)[0] == 400
    assert request(server, "POST", "/api/followup/undo", {"key": keys["due"]}, headers=auth)[0] == 400
    assert request(server, "POST", "/api/followup/undo", {"key": keys["due"], **done}, headers=auth)[0] == 200
    assert record(watchlist, keys["due"]) | {"follow_up": day(-1), "note": NOTE} == record(watchlist, keys["due"])


def card(page, company):
    return page.locator(".card.app", has=page.locator(".meta b", has_text=company)).first


def start(page, watchlist):
    keys = seed(watchlist)
    page.clock.set_fixed_time(datetime.now().astimezone())  # the held clock (held_day), for the browser too
    open_applications(page)
    return keys


def test_only_a_due_follow_up_has_done_and_a_week_is_one_more_click(watchlist, page):
    keys = start(page, watchlist)
    expect = sync_api.expect
    initech = card(page, "Initech")
    expect(card(page, "Globex").locator("[data-field=follow]")).to_have_count(1)
    expect(card(page, "Globex").locator(".follow-done")).to_have_count(0)  # not due yet
    initech.locator(".follow-done").click()
    follow = initech.locator("[data-field=follow]")
    expect(follow.locator(".follow-noted")).to_have_text("Done, noted today. Next one?")
    expect(page.locator("#toast")).to_contain_text("follow-up done, noted today")
    assert record(watchlist, keys["due"])["follow_up"] is None
    assert "Followed up" in record(watchlist, keys["due"])["note"]
    follow.get_by_role("button", name="In a week").click()
    expect(page.locator("#toast")).to_contain_text("next follow-up in a week")
    expect(initech.locator(".follow-done")).to_have_count(0)
    expect(initech.locator("[data-field=follow] .fl-val")).to_contain_text("in 7 days")
    assert record(watchlist, keys["due"])["follow_up"] == day(7)
    page.locator("#toastUndo").click()  # takes the whole thing back
    expect(initech.locator(".follow-done")).to_have_count(1)
    assert record(watchlist, keys["due"])["follow_up"] == day(-1) and record(watchlist, keys["due"])["note"] == NOTE
    assert page.errors == []


def test_pick_a_date_none_and_the_undo_in_the_field(watchlist, page):
    keys = start(page, watchlist)
    expect = sync_api.expect
    initech = card(page, "Initech")
    follow = initech.locator("[data-field=follow]")
    initech.locator(".follow-done").click()
    follow.get_by_role("button", name="Undo").click()
    expect(initech.locator(".follow-done")).to_have_count(1)
    assert record(watchlist, keys["due"])["note"] == NOTE
    initech.locator(".follow-done").click()
    follow.get_by_role("button", name="Pick a date…").click()
    follow.get_by_label("Next follow-up day").fill(day(12))
    follow.get_by_role("button", name="Set").click()
    expect(initech.locator("[data-field=follow] .fl-val")).to_contain_text("in 12 days")
    assert record(watchlist, keys["due"])["follow_up"] == day(12)
    s = Store(config.load(watchlist).state)
    s.track(keys["due"], follow_up=day(0))  # due today
    s.close()
    page.reload()
    open_applications(page)
    initech.locator(".follow-done").click()
    follow.get_by_role("button", name="None").click()
    expect(initech.locator("[data-field=follow]")).to_have_count(0)
    assert record(watchlist, keys["due"])["follow_up"] is None
    assert page.errors == []
