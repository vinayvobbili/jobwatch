"""Apply next (applynext.py): the order to apply to the queued jobs in, each with its reasons. One test for each rule
(referral, freshness, value, company limits, the jobs left out) and for the tie-breaks. All data is made up."""

import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from jobwatch import applynext, config
from jobwatch.applynext import OLD_DAYS, Order, held, order
from jobwatch.dupes import SAME_TITLE, Match
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.watch import Entry, save_job

NOW = datetime(2026, 11, 29, 12, tzinfo=UTC)
FLOOR = "pay: {floor: 180000}\n"


@pytest.fixture
def setup(watchlist):
    watchlist.write_text(watchlist.read_text() + FLOOR)
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    yield cfg, store
    store.close()


def job(n, days=10, low=195000, high=240000, company="Initech", title=None, place=None):
    return Job("lever", company.lower(), str(n), title or f"Staff Engineer {n}", f"https://example.com/{n}",
               company_name=company, salary_min=low, salary_max=high, locations=[place] if place else [],
               posted=None if days is None else NOW - timedelta(days=days, hours=1))


def messaged(days_ago):
    """The day a contact was last messaged, as the contacts file keeps it."""
    return (NOW - timedelta(days=days_ago)).date().isoformat()


def entry(j, fit=90, people=0, strength=0, record=None, last=30, contacts=None, **extra):
    """`people` contacts, each last messaged `last` days ago (None: never), or exactly these `contacts`."""
    score = fit if isinstance(fit, dict) or fit is None else {"score": fit, "must_haves_met": 4, "must_haves_total": 4}
    contacts = contacts if contacts is not None else [
        {"name": f"Person {i}", "strength": strength, "last_message": "" if last is None else messaged(last)}
        for i in range(people)]
    rec = {"status": "queued", "status_at": "2026-11-20T10:00:00+00:00", "first_seen": "2026-11-01T10:00:00+00:00",
           **(record or {})}
    return Entry(j, rec, 0, [], fit=score, contacts=contacts, **extra)


def keys(got: Order) -> list[str]:
    return [p.entry.job.id for p in got.ranked]


def go(setup, *entries) -> Order:
    cfg, store = setup
    return order(cfg, store, list(entries), now=NOW)


def test_the_example_line_says_who_you_know_when_it_was_posted_the_pay_and_the_fit(setup):
    got = go(setup, entry(job(1, days=4), fit=94, people=3))
    pick = got.ranked[0]
    assert pick.rank == 1
    assert pick.line == "You know 3 people there; posted 4 days ago; pay above your floor; fit 94"
    assert [r.rule for r in pick.reasons] == ["referral", "fresh", "pay", "fit"]
    assert pick.to_dict()["reasons"][0] == {"rule": "referral", "text": "You know 3 people there"}


def test_a_referral_goes_before_a_fresher_better_job_and_more_people_before_fewer(setup):
    got = go(setup, entry(job(1, days=1), fit=99), entry(job(2, days=40), fit=60, people=1),
             entry(job(3, days=30), fit=60, people=2))
    assert keys(got) == ["3", "2", "1"]


def test_among_equal_numbers_of_people_the_closer_tie_goes_first(setup):
    got = go(setup, entry(job(1), people=2, strength=3), entry(job(2), people=2, strength=12))
    assert keys(got) == ["2", "1"]


def test_one_person_is_said_in_the_singular(setup):
    assert go(setup, entry(job(1), people=1)).ranked[0].reasons[0].text == "You know 1 person there"


def test_a_newer_posting_goes_before_an_older_one_a_band_apart_whatever_the_fit(setup):
    got = go(setup, entry(job(1, days=20), fit=99), entry(job(2, days=2), fit=70), entry(job(3, days=6), fit=80))
    assert keys(got) == ["2", "3", "1"]


def test_inside_a_freshness_band_value_decides_not_the_day(setup):
    got = go(setup, entry(job(1, days=1), fit=70), entry(job(2, days=3), fit=95))  # both in the first 3 days
    assert keys(got) == ["2", "1"]


def test_the_cards_reasons_leave_out_the_posting_age_its_meta_line_already_shows(setup):
    pick = go(setup, entry(job(1, days=4), people=3, fit=94)).ranked[0]
    assert pick.line == "You know 3 people there; posted 4 days ago; pay above your floor; fit 94"  # CLI, MCP keep it
    assert [r.text for r in pick.card_reasons] == ["You know 3 people there", "pay above your floor"]
    assert pick.to_dict()["card_reasons"] == [r.to_dict() for r in pick.card_reasons]
    assert [r.text for r in pick.reasons][1] == "posted 4 days ago"  # the order's own reasons are unchanged
    assert go(setup, entry(job(2, days=0))).ranked[0].card_reasons[0].text == "pay above your floor"


def test_the_cards_reasons_leave_out_the_fit_and_the_must_have_gaps_the_card_shows_but_keep_the_full_reasons(setup):
    pick = go(setup, entry(job(1, days=4), fit={"score": 83, "must_haves_met": 8, "must_haves_total": 10})).ranked[0]
    assert pick.line == "Posted 4 days ago; pay above your floor; fit 83; 2 must-have gaps"  # CLI, MCP, digest keep it
    assert [r.text for r in pick.card_reasons] == ["pay above your floor"]  # the ring has 83, the card's line the gaps
    assert [r["text"] for r in pick.to_dict()["reasons"]] == ["posted 4 days ago", "pay above your floor", "fit 83",
                                                              "2 must-have gaps"]


def test_the_cards_reasons_keep_the_hard_gaps_since_the_must_haves_line_does_not_say_them(setup):
    fit = {"score": 83, "must_haves_met": 8, "must_haves_total": 10,
           "gap_tiers": [{"gap": "g0", "tier": "hard"}, {"gap": "g1", "tier": "hard"}]}
    pick = go(setup, entry(job(1, days=4), fit=fit)).ranked[0]
    assert pick.line == "Posted 4 days ago; pay above your floor; fit 83; 2 hard gaps"
    assert [r.text for r in pick.card_reasons] == ["pay above your floor", "2 hard gaps"]


def test_the_cards_reasons_keep_the_must_have_gaps_when_the_card_has_no_must_haves_line_to_say_them(setup):
    # no score number: no ring and no "must-haves 8/10" line, so the gap clause is the only place the gaps appear
    pick = go(setup, entry(job(1, days=4), fit={"score": None, "must_haves_met": 8, "must_haves_total": 10})).ranked[0]
    assert [r.text for r in pick.card_reasons] == ["pay above your floor", "not scored yet", "2 must-have gaps"]


def test_the_cards_reasons_keep_not_scored_yet_since_no_ring_number_says_it(setup):
    pick = go(setup, entry(job(1, days=4), fit=None)).ranked[0]
    assert [r.text for r in pick.card_reasons] == ["pay above your floor", "not scored yet"]


def test_a_job_whose_only_reason_was_the_fit_has_no_card_reasons_left(setup):
    cfg, store = setup
    cfg = replace(cfg, pay=replace(cfg.pay, floor=0))  # no floor to compare the pay with, so no pay reason
    pick = order(cfg, store, [entry(job(1, days=4), fit=83)], now=NOW).ranked[0]
    assert pick.line == "Posted 4 days ago; fit 83"
    assert pick.card_reasons == []


def test_the_cards_reasons_leave_an_unknown_date_to_the_meta_line_too(setup):
    pick = go(setup, entry(job(1, days=None), fit=80)).ranked[0]
    assert pick.reasons[0].text == "posting date unknown"  # CLI, MCP keep it
    assert [r.text for r in pick.card_reasons] == ["pay above your floor"]  # the card's meta line says "date unknown"


def test_a_posting_over_60_days_old_sinks_below_the_rest_and_says_to_check_it_is_still_open(setup):
    got = go(setup, entry(job(1, days=OLD_DAYS + 20), fit=99, people=2), entry(job(2, days=50), fit=50))
    assert keys(got) == ["2", "1"]
    old = got.ranked[1]
    assert old.line.endswith("check it is still open") and old.flags[0].rule == "open"
    assert "posted 80 days ago" in old.line
    assert go(setup, entry(job(3, days=OLD_DAYS))).ranked[0].flags == []  # 60 days is still in


def board_read(store, hours_ago=2, entry="lever:globex"):
    """The board was read `hours_ago` before NOW, with jobs (board_checks.read_at); returns when, as the stamps are."""
    read = NOW - timedelta(hours=hours_ago)
    store.save_board_read(entry, 1.0, 5)
    stamp = read.isoformat(timespec="microseconds")
    store.db.execute("UPDATE board_checks SET read_at=? WHERE entry=?", (stamp, entry))
    return read


def old_one(setup, record, company="Globex"):
    """A fit-100 posting 77 days old (job 1, with this record) against a fit-50 one 50 days old: the order it makes."""
    return go(setup, entry(job(1, days=77, company=company), fit=100, record=record), entry(job(2, days=50), fit=50))


def listed(read, minutes_before=1):
    """A record of a job that read listed: store.sync stamped it just before the read was recorded."""
    return {"last_seen": (read - timedelta(minutes=minutes_before)).isoformat(timespec="microseconds")}


def test_an_old_posting_its_board_still_lists_is_ranked_by_the_rules_with_its_age_and_no_flag(setup):
    _, store = setup
    read = board_read(store)
    old, fresh = job(1, days=77, company="Globex"), job(2, days=2, company="Globex")
    got = go(setup, entry(old, fit=100, record=listed(read)), entry(fresh, fit=60),
             entry(job(3, days=40, company="Globex"), fit=50))
    pick = got.by_key()[old.key]
    assert pick.flags == [] and pick.group == 0
    assert pick.line == "Posted 77 days ago; pay above your floor; fit 100"
    assert [r.rule for r in pick.card_reasons] == ["pay"]  # the card's meta line has the age, the ring the fit
    assert "check it is still open" not in pick.line
    assert keys(got) == ["2", "3", "1"]  # the 60+ day band is the last band, but inside the one group
    # and it outranks an equally old posting with a worse fit: the usual value rules decide
    other = job(4, days=77, company="Globex")
    got = go(setup, entry(other, fit=70, record=listed(read)), entry(old, fit=100, record=listed(read)))
    assert keys(got) == ["1", "4"]


def test_an_old_posting_not_seen_on_its_boards_latest_read_stays_last_and_flagged(setup):
    _, store = setup
    read = board_read(store)
    rows = {
        "hand-added after the read": {"last_seen": (read + timedelta(minutes=30)).isoformat()},
        "last seen on an older read": {"last_seen": (read - timedelta(days=1)).isoformat()},
        "never stamped": {},
    }
    for what, record in rows.items():
        got = old_one(setup, record)
        assert keys(got) == ["2", "1"], what
        assert got.ranked[1].flags[0].rule == "open" and got.ranked[1].line.endswith("check it is still open"), what
    # a board that is not watched lists nothing the page can trust
    board_read(store, entry="lever:hooli")
    hooli = old_one(setup, listed(read), company="Hooli")
    assert keys(hooli) == ["2", "1"] and hooli.ranked[1].flags[0].rule == "open"


def test_an_old_posting_on_a_board_read_long_ago_stays_flagged(setup):
    _, store = setup
    read = board_read(store, hours_ago=24 * 4)  # past LISTED_DAYS
    got = old_one(setup, listed(read))
    assert keys(got) == ["2", "1"] and got.ranked[1].flags[0].rule == "open"
    read = board_read(store, hours_ago=24 * 2)  # within it
    assert old_one(setup, listed(read)).by_key()["lever:globex:1"].flags == []


def test_a_posting_the_board_lists_that_is_not_old_or_that_may_have_closed_is_not_changed(setup):
    _, store = setup
    read = board_read(store)
    got = go(setup, entry(job(1, days=OLD_DAYS, company="Globex"), record=listed(read)))
    assert got.ranked[0].flags == []  # 60 days: in, listed or not
    closed = {**listed(read), "closed": "2026-11-28T00:00:00+00:00"}
    got = go(setup, entry(job(2, days=5, company="Globex"), record=closed))
    assert got.ranked[0].flags[0].text == "the posting may have closed: check it is still open"  # found closed once
    got = go(setup, entry(job(3, days=90, company="Globex"), record=closed))
    assert got.ranked[0].group == 2 and got.ranked[0].flags[0].rule == "open"  # old and found closed: still checked


def test_a_posting_that_may_have_closed_sinks_and_is_flagged(setup):
    got = go(setup, entry(job(1, days=2), record={"closed": "2026-11-28T00:00:00+00:00"}), entry(job(2, days=40)))
    assert keys(got) == ["2", "1"]
    assert "may have closed" in got.ranked[1].line


def test_a_posting_with_no_date_ranks_in_the_middle_never_fresh(setup):
    got = go(setup, entry(job(1, days=40)), entry(job(2, days=None)), entry(job(3, days=3)))
    assert keys(got) == ["3", "2", "1"]
    assert got.ranked[1].reasons[0].text == "posting date unknown"


def test_pay_above_the_floor_goes_before_a_range_reaching_it_then_no_pay_then_pay_under_it(setup):
    got = go(setup, entry(job(1, low=100000, high=150000)), entry(job(2, low=None, high=None)),
             entry(job(3, low=170000, high=210000)), entry(job(4, low=190000, high=230000)))
    assert keys(got) == ["4", "3", "2", "1"]
    assert [next(r.text for r in p.reasons if r.rule == "pay") for p in got.ranked] == [
        "pay above your floor", "pay range reaches your floor", "pay not posted", "pay under your floor"]


def test_pay_says_nothing_and_counts_for_nothing_without_a_floor(watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    got = order(cfg, store, [entry(job(1, low=100000, high=120000)), entry(job(2, low=300000, high=320000))], now=NOW)
    assert keys(got) == ["1", "2"]  # tied on everything: the key
    assert all("pay" not in p.line for p in got.ranked)
    store.close()


def test_the_fit_score_then_fewer_hard_gaps_then_fewer_missing_must_haves_break_a_tie_in_value(setup):
    def scored(score, met=4, hard=0):
        return {"score": score, "must_haves_met": met, "must_haves_total": 4,
                "gap_tiers": [{"gap": f"g{i}", "tier": "hard"} for i in range(hard)]}
    got = go(setup, entry(job(1), fit=scored(80)), entry(job(2), fit=scored(90, met=2)),
             entry(job(3), fit=scored(90, met=3, hard=2)), entry(job(4), fit=scored(90, met=3)),
             entry(job(5), fit=None))
    # 90/100 with no hard gap and one missing must-have first; hard gaps count before missing must-haves
    assert keys(got) == ["4", "2", "3", "1", "5"]
    assert got.ranked[1].reasons[-1].text == "2 must-have gaps"
    assert got.ranked[2].reasons[-1].text == "2 hard gaps"
    assert got.ranked[4].reasons[-1].text == "not scored yet"  # an unscored job comes after the scored ones


# An open application there older than IN_FLIGHT_DAYS (one from the past 30 days leaves the job out: see the next tests)
OLDER = "2026-10-20"


def test_an_open_application_there_from_the_past_30_days_leaves_the_job_out_until_it_answers(setup):
    cfg, store = setup
    save_job(store, company="Globex", title="Platform Engineer", status="applied", applied="2026-11-20")
    save_job(store, company="Umbrella", title="Data Engineer", status="rejected", applied="2026-11-25")  # an answer
    save_job(store, company="Initech", title="Data Engineer", status="applied", applied="2026-10-25")  # 35 days: no
    got = order(cfg, store, [entry(job(1, company="Globex", days=1), fit=92),
                             entry(job(2, company="Umbrella", days=1), fit=80),
                             entry(job(3, company="Initech", days=1), fit=70)], now=NOW)
    assert keys(got) == ["2", "3"]  # a rejection there, or an older open one, stays rankable
    assert [p.not_now for p in got.not_now] == ["Application in flight (applied Nov 20)"]


def test_a_weak_role_at_a_company_with_an_application_in_flight_is_held_back_and_flagged(setup):
    cfg, store = setup
    save_job(store, company="Globex", title="Platform Engineer", status="applied", applied=OLDER)
    got = order(cfg, store, [entry(job(1, company="Globex", days=1), fit=70, people=2),
                             entry(job(2, company="Initech", days=30), fit=60)], now=NOW)
    assert keys(got) == ["2", "1"]
    flagged = got.ranked[1]
    assert [f.rule for f in flagged.flags] == ["company", "held"]
    assert "it's 2 levels above your Platform Engineer application at Globex" in flagged.line
    assert "ranks lower" in flagged.line and flagged.hold  # the overnight picker leaves it out


def test_a_role_related_to_the_application_there_and_within_a_level_is_not_flagged(setup):
    cfg, store = setup
    save_job(store, company="Globex", title="Platform Engineer", status="applied", applied=OLDER)
    save_job(store, company="Globex", title="Sales Director", status="queued")  # queued: never counts
    got = order(cfg, store, [entry(job(1, company="Globex", days=1, title="Senior Platform Engineer"), fit=70)],
                now=NOW)
    assert got.ranked[0].flags == [] and not got.ranked[0].hold


def test_a_strong_fit_at_a_company_with_an_application_in_flight_is_only_flagged(setup):
    cfg, store = setup
    save_job(store, company="Globex", title="Platform Engineer", status="interviewing", applied=OLDER)
    got = order(cfg, store, [entry(job(1, company="Globex", days=1), fit=92),
                             entry(job(2, company="Initech", days=30), fit=60)], now=NOW)
    assert keys(got) == ["1", "2"]
    assert [f.rule for f in got.ranked[0].flags] == ["company"]


def test_the_in_flight_flag_names_the_applications_by_key_for_a_page_to_link_and_the_line_stays_plain(setup):
    cfg, store = setup
    first, _ = save_job(store, company="Globex", title="Platform Engineer", status="applied", applied=OLDER)
    second, _ = save_job(store, company="Globex", title="Data Engineer", status="screening", applied="2026-10-22")
    save_job(store, company="Globex", title="Old Engineer", status="rejected", applied="2026-10-01")
    got = order(cfg, store, [entry(job(1, company="Globex", days=1)), entry(job(2, company="Initech", days=1))],
                now=NOW)
    globex, initech = got.ranked
    flag = next(f for f in globex.flags if f.rule == "company")
    assert flag.text.startswith("it's 2 levels above your ") and flag.text.endswith(" Engineer application at Globex")
    assert sorted(flag.keys) == sorted([first.key, second.key])  # the rejected one is not in flight
    assert flag.text in globex.line
    # the JSON says the keys with the reason; a reason with nothing to link says no keys at all
    said = globex.to_dict()
    assert next(f for f in said["flags"] if f["rule"] == "company")["keys"] == flag.keys
    assert all("keys" not in r for r in said["reasons"]) and initech.flags == []


def test_a_busy_week_at_one_company_is_flagged(setup):
    cfg, store = setup
    for n in (1, 2):
        save_job(store, company="Globex", title=f"Engineer {n}", status="rejected", applied="2026-11-27")
    got = order(cfg, store, [entry(job(1, company="Globex"))], now=NOW)
    assert any("you applied to 2 roles at Globex this past week" in f.text for f in got.ranked[0].flags)


def test_rejections_after_a_call_hold_a_role_back_and_cold_ones_only_ask_for_a_referral(setup):
    cfg, store = setup
    for n in (1, 2):
        j, _ = save_job(store, company="Globex", title=f"Engineer {n}", status="screening", applied="2026-09-01")
        store.set_status([j.key], "rejected")
        save_job(store, company="Umbrella", title=f"Engineer {n}", status="rejected", applied="2026-09-01")
    got = order(cfg, store, [entry(job(1, company="Globex"), fit=60), entry(job(2, company="Umbrella"), fit=60)],
                now=datetime.now(UTC))
    globex, umbrella = sorted(got.ranked, key=lambda p: p.entry.job.display_company)
    assert any("turned you down after a call 2 times" in f.text for f in globex.flags) and globex.hold
    assert umbrella.rank == 1 and not umbrella.hold  # cold ones never rank it lower
    assert [f.rule for f in umbrella.flags] == ["cold"]
    assert "find a referral first" in umbrella.flags[0].text


def test_queued_roles_at_the_same_company_are_not_in_flight(setup):
    cfg, store = setup
    save_job(store, company="Globex", title="Platform Engineer", status="queued")
    assert order(cfg, store, [entry(job(1, company="Globex"), fit=60)], now=NOW).ranked[0].flags == []


def test_ties_go_to_the_newer_posting_then_the_key(setup):
    same = dict(fit=90)
    newer = job(7, days=1)
    older = job(8, days=2)
    assert keys(go(setup, entry(older, **same), entry(newer, **same))) == ["7", "8"]
    twins = [job(2, days=2), job(1, days=2)]
    assert keys(go(setup, *[entry(j, **same) for j in twins])) == ["1", "2"]


def test_the_order_does_not_depend_on_the_order_the_jobs_come_in(setup):
    entries = [entry(job(n, days=n * 3, low=150000 + n * 8000, high=260000), fit=60 + n * 4, people=n % 3)
               for n in range(1, 12)]
    want = keys(go(setup, *entries))
    for seed in range(5):
        shuffled = random.Random(seed).sample(entries, len(entries))
        assert keys(go(setup, *shuffled)) == want
    assert [p.rank for p in go(setup, *entries).ranked] == list(range(1, 12))


def test_a_closed_posting_is_not_now(setup):
    got = go(setup, entry(job(1), record={"closed": "2026-11-20T00:00:00+00:00", "closed_confirmed": 1}), entry(job(2)))
    assert keys(got) == ["2"]
    assert got.not_now[0].not_now == "The posting is closed" and got.not_now[0].rank is None


def twin(other, status, day="2026-11-10", why="same req", applied=None):
    rec = {"status": status, "status_at": f"{day}T10:00:00+00:00", "applied_at": applied}
    return Match(other, rec, why)


def test_the_same_opening_as_one_you_applied_to_or_skipped_is_not_now(setup):
    done, skipped = job(90, title="Platform Engineer"), job(91, title="Data Engineer")
    got = go(setup, entry(job(1), duplicate=twin(done, "applied", applied="2026-11-10")),
             entry(job(2), duplicate=twin(skipped, "skipped")), entry(job(3)))
    assert keys(got) == ["3"]
    reasons = {p.entry.job.id: p.not_now for p in got.not_now}
    assert reasons["1"] == "Already applied 2026-11-10: same opening as Platform Engineer"
    assert reasons["2"] == "You skipped the same opening (Data Engineer) on 2026-11-10"


def test_of_two_queued_copies_of_one_opening_the_one_queued_first_stays(setup):
    a = entry(job(1), record={"status_at": "2026-11-20T10:00:00+00:00"})
    b = entry(job(2), record={"status_at": "2026-11-25T10:00:00+00:00"})
    a.duplicate = twin(b.job, "queued", day="2026-11-25")
    b.duplicate = twin(a.job, "queued", day="2026-11-20")
    got = go(setup, a, b)
    assert keys(got) == ["1"] and got.ranked[0].flags == []
    assert got.not_now[0].not_now == "Same opening as Staff Engineer 1, which you queued 2026-11-20: apply to that one"


def test_a_possible_duplicate_of_an_application_is_not_now_but_of_a_queued_job_only_flagged(setup):
    applied, queued = job(90, title="Platform Engineer"), job(91, title="Data Engineer")
    got = go(setup, entry(job(1), duplicate=twin(applied, "applied", why=SAME_TITLE, applied="2026-11-10")),
             entry(job(2), duplicate=twin(queued, "queued", why=SAME_TITLE)))
    assert keys(got) == ["2"]
    assert got.not_now[0].not_now.startswith("Possible duplicate of your 2026-11-10 application")
    assert got.ranked[0].flags[0].rule == "duplicate"
    assert "possible duplicate of a job you queued" in got.ranked[0].line


def test_a_note_that_says_out_of_the_queue_makes_it_not_now_with_the_reason_until_it_is_lifted(setup):
    note = "2026-11-02: Out of the queue 11/2: Globex allows 2 applications per 60 days. Next slot ~12/27."
    got = go(setup, entry(job(1), record={"note": note}), entry(job(2)))
    assert keys(got) == ["2"]
    assert got.not_now[0].not_now == "On hold: Out of the queue 11/2: Globex allows 2 applications per 60 days. " \
                                     "Next slot ~12/27."
    lifted = note + " 2026-11-29: Back in the queue: a slot opened."
    assert keys(go(setup, entry(job(1), record={"note": lifted}))) == ["1"]
    assert held("2026-11-02: Posting text sent from the page. 2026-11-03: Put on hold until January") \
        == "Put on hold until January"
    assert held("") == "" and held(None) == ""
    # as shown after "On hold": the word HOLD is not said twice, and the line's day is the day held
    assert applynext.hold("2026-11-02: HOLD: waiting for a referral") == {
        "day": "2026-11-02", "text": "waiting for a referral"}
    assert applynext.hold("2026-11-02: HOLD") == {"day": "2026-11-02", "text": ""}
    assert applynext.hold("Hold off until May")["text"] == "Hold off until May"
    assert applynext.hold("2026-11-02: HOLD: ask 2026-11-03: UNHOLD") is None


def test_only_the_lifting_phrases_lift_a_hold_and_a_note_about_the_resume_does_not():
    hold = "2026-11-02: Out of the queue until January. "
    assert held(hold + "2026-11-05: Resume tailored for it.") == "Out of the queue until January."
    for phrase in ("Back in the queue", "In the queue again", "Off hold", "Resume applying"):
        assert held(f"{hold}2026-11-29: {phrase}.") == "", phrase


def test_a_job_that_is_no_longer_queued_is_left_out(setup):
    assert go(setup, entry(job(1), record={"status": "applied"})).not_now[0].not_now.startswith("Already applied")


def test_nothing_queued_is_an_empty_order(setup):
    got = go(setup)
    assert got.ranked == [] and got.not_now == [] and got.top() == []


def test_the_top_is_five_by_default(setup):
    got = go(setup, *[entry(job(n)) for n in range(1, 9)])
    assert [p.rank for p in got.top()] == [1, 2, 3, 4, 5] and len(got.ranked) == 8
