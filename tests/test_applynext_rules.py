"""Apply next, the second round (applynext.py): only a recent contact counts as a referral (the window is
apply_next.referral_days), a place that needs an exception sinks right after the referral rank, and the plain-words
account of the whole order (applynext.rules) is made from the same constants as the code. Made-up data."""
# ruff: noqa: F811  (the setup fixture comes from test_applynext by name, as test_why_row_browser's fixtures do)

from datetime import timedelta

import pytest

from jobwatch import config
from jobwatch.applynext import BANDS, OLD_DAYS, UNKNOWN_BAND, Rules, order, rules
from jobwatch.store import Store
from jobwatch.watch import STRONG_FIT

from .test_applynext import NOW, entry, go, job, keys, messaged, setup  # noqa: F401
from .test_docs import ROOT


def with_window(watchlist, days):
    watchlist.write_text(watchlist.read_text() + f"apply_next: {{referral_days: {days}}}\n")
    return config.load(watchlist)


def ordered(cfg, *entries):
    store = Store(cfg.state)
    try:
        return order(cfg, store, list(entries), now=NOW)
    finally:
        store.close()


# -- the 12-month window -------------------------------------------------------------------------------------------

def test_the_window_is_a_named_setting_that_defaults_to_a_year(watchlist):
    assert config.load(watchlist).apply_next.referral_days == config.REFERRAL_DAYS == 365


def test_a_contact_messaged_exactly_a_year_ago_counts_and_one_day_older_does_not(setup):
    got = go(setup, entry(job(1), people=1, last=365), entry(job(2), people=1, last=366))
    assert [p.reasons[0].rule for p in got.ranked] == ["referral", "known"]
    assert keys(got) == ["1", "2"]
    assert keys(go(setup, entry(job(2), people=1, last=366), entry(job(1), people=1, last=365))) == ["1", "2"]


def test_a_contact_who_was_never_messaged_does_not_count(setup):
    got = go(setup, entry(job(1, days=20), people=3, last=None), entry(job(2, days=2)))
    assert keys(got) == ["2", "1"]  # three names, no message: no boost, so the fresher job goes first


def test_a_job_where_nobody_is_recent_says_so_in_muted_words_and_gets_no_boost(setup):
    got = go(setup, entry(job(1, days=20), people=12, last=800), entry(job(2, days=2)))
    assert keys(got) == ["2", "1"]
    first = got.ranked[1].reasons[0]
    assert (first.rule, first.text) == ("known", "You know 12 people there, none recently contacted")
    assert got.ranked[1].line.startswith("You know 12 people there, none recently contacted; posted 20 days ago")
    one = go(setup, entry(job(3), people=1, last=800)).ranked[0].reasons[0].text
    assert one == "You know 1 person there, none recently contacted"


def test_only_the_recent_ones_count_and_the_line_says_how_many(setup):
    contacts = [{"name": "A", "strength": 5, "last_message": messaged(10)},
                {"name": "B", "strength": 9, "last_message": messaged(900)},
                {"name": "C", "strength": 9, "last_message": ""}]
    got = go(setup, entry(job(1, days=20), contacts=contacts), entry(job(2, days=20), people=2))
    assert keys(got) == ["2", "1"]  # two recent people beat one
    assert got.ranked[1].reasons[0].text == "You know 3 people there, 1 recently contacted"
    assert got.ranked[0].reasons[0].text == "You know 2 people there"


def test_among_recent_contacts_the_closer_tie_goes_first_then_the_more_recent_message(setup):
    got = go(setup, entry(job(1), people=2, strength=3, last=5), entry(job(2), people=2, strength=12, last=300))
    assert keys(got) == ["2", "1"]  # same count: the closer tie
    got = go(setup, entry(job(1), people=2, strength=4, last=200), entry(job(2), people=2, strength=4, last=20))
    assert keys(got) == ["2", "1"]  # same count and tie: the one messaged more recently
    got = go(setup, entry(job(1), people=2, strength=4, last=20), entry(job(2), people=2, strength=4, last=20))
    assert keys(got) == ["1", "2"]  # all equal: the key at the end


def test_an_old_contacts_closeness_does_not_count_for_anything(setup):
    old = [{"name": "A", "strength": 50, "last_message": messaged(900)}]
    new = [{"name": "B", "strength": 1, "last_message": messaged(3)}]
    got = go(setup, entry(job(1, days=1), contacts=old), entry(job(2, days=30), contacts=new))
    assert keys(got) == ["2", "1"]


def test_someone_added_by_hand_counts_from_the_day_they_were_added(setup):
    mine = [{"name": "A", "strength": 5, "by_hand": True, "added_at": NOW.isoformat()}]
    stale = [{"name": "B", "strength": 5, "by_hand": True, "added_at": (NOW - timedelta(days=400)).isoformat()}]
    blank = [{"name": "C", "strength": 5, "by_hand": True, "added_at": ""}]
    got = go(setup, entry(job(1, days=20), contacts=mine), entry(job(2, days=20), contacts=stale),
             entry(job(3, days=2), contacts=blank))
    assert keys(got) == ["1", "3", "2"]


def test_a_different_window_moves_the_edge(watchlist):
    cfg = with_window(watchlist, 30)
    got = ordered(cfg, entry(job(1), people=1, last=30), entry(job(2), people=1, last=31))
    assert [p.reasons[0].rule for p in got.ranked] == ["referral", "known"]


def test_a_window_of_zero_counts_everyone_you_know_however_long_ago(watchlist):
    cfg = with_window(watchlist, 0)
    got = ordered(cfg, entry(job(1), people=1, last=4000), entry(job(2, days=1)))
    assert keys(got) == ["1", "2"] and got.ranked[0].reasons[0].text == "You know 1 person there"


def test_a_bad_window_is_refused(watchlist):
    base = watchlist.read_text()
    watchlist.write_text(base + "apply_next: {referral_days: -1}\n")
    with pytest.raises(config.ConfigError, match=r"apply_next\.referral_days"):
        config.load(watchlist)
    watchlist.write_text(base + "apply_next: {referral_days: soon}\n")
    with pytest.raises(config.ConfigError, match="referral_days"):
        config.load(watchlist)
    watchlist.write_text(base + "apply_next: {days: 3}\n")
    with pytest.raises(config.ConfigError, match="unknown apply_next setting"):
        config.load(watchlist)


# -- location --------------------------------------------------------------------------------------------------------

BAD, GOOD = "Seattle, WA", "Denver, CO"  # the test watchlist wants remote and Denver


def test_a_place_that_needs_an_exception_sinks_below_one_that_works_and_says_so(setup):
    got = go(setup, entry(job(1, place=BAD), fit=95), entry(job(2, place=GOOD), fit=70))
    assert keys(got) == ["2", "1"]
    sunk = got.ranked[1]
    assert [r.rule for r in sunk.reasons] == ["location", "fresh", "pay", "fit"]
    assert sunk.reasons[0].text == "location needs an exception"
    assert sunk.line.startswith("Location needs an exception; posted 10 days ago")
    assert "location" not in got.ranked[0].line.lower()  # a place that works says nothing
    assert got.not_now == []  # sunk, never left out: an exception can be asked for


def test_remote_works(setup):
    got = go(setup, entry(job(1, place="Remote - United States"), fit=70), entry(job(2, place=BAD), fit=99))
    assert keys(got) == ["1", "2"]


def test_a_place_problem_outranks_freshness_pay_and_fit(setup):
    got = go(setup, entry(job(1, days=1, place=BAD, low=250000), fit=99),
             entry(job(2, days=50, place=GOOD, low=100000, high=120000), fit=50))
    assert keys(got) == ["2", "1"]


def test_a_referral_outranks_the_place(setup):
    got = go(setup, entry(job(1, place=BAD), people=1), entry(job(2, place=GOOD), fit=99))
    assert keys(got) == ["1", "2"]
    assert [r.rule for r in got.ranked[0].reasons][:2] == ["referral", "location"]  # said in the order it counts


def test_among_the_places_that_need_an_exception_the_usual_order_still_holds(setup):
    got = go(setup, entry(job(1, days=40, place=BAD)), entry(job(2, days=2, place=BAD)))
    assert keys(got) == ["2", "1"]


def test_a_job_added_by_hand_or_with_no_place_is_not_judged(setup):
    typed = job(1, place="Remote (NC)")
    typed.source = "manual"
    got = go(setup, entry(typed, fit=70), entry(job(2), fit=99), entry(job(3, place=BAD), fit=99))
    assert keys(got) == ["2", "1", "3"]
    assert all(r.rule != "location" for p in got.ranked[:2] for r in p.reasons)


def test_nothing_is_judged_when_the_watchlist_names_no_places(watchlist):
    watchlist.write_text(watchlist.read_text().replace("locations: [remote, Denver]", "locations: []"))
    got = ordered(config.load(watchlist), entry(job(1, place=BAD)))
    assert got.ranked[0].reasons[0].rule != "location"


# -- the account of the order ----------------------------------------------------------------------------------------

def test_the_account_names_every_rule_in_the_order_with_the_numbers_the_code_uses(watchlist):
    r = rules(config.load(watchlist))
    assert isinstance(r, Rules) and len(r.steps) == 9
    first, second, staffing, third, fourth, fifth, sixth, seventh, eighth = (s.lower() for s in r.steps)
    assert "referral" in first and f"{config.REFERRAL_DAYS} days" in first
    assert "place" in second and "exception" in second
    assert "staffing firm" in staffing and "never left out" in staffing
    assert "fresh" in third and all(str(d) in third for d in BANDS)
    assert f"{BANDS[UNKNOWN_BAND - 1] + 1} to {BANDS[UNKNOWN_BAND]}" in third
    assert "pay" in fourth and "floor" in fourth
    assert "fit score" in fifth
    assert "hard gap" in sixth
    assert "must-have" in seventh
    assert "posting date" in eighth and "key" in eighth
    text = r.markdown()
    for number in (OLD_DAYS, STRONG_FIT):
        assert str(number) in text
    assert "weak role" in text.lower() and "busy" in text.lower()
    for heading in ("Not now", "An order, not a go"):
        assert heading in text
    for phrase in ("closed", "already applied", "same opening", "out of the queue", "on hold", "back in the queue",
                   "reason line", "nothing", "queued"):
        assert phrase in text.lower(), phrase


def test_the_account_follows_the_setting_and_the_constants(watchlist, monkeypatch):
    assert "30 days" in rules(with_window(watchlist, 30)).steps[0]
    assert "however long ago" in rules(with_window(watchlist, 0)).steps[0]
    monkeypatch.setattr("jobwatch.applynext.OLD_DAYS", 77)
    monkeypatch.setattr("jobwatch.applynext.BANDS", (2, 5, 9, 20, 77))
    r = rules(config.load(watchlist))
    assert "77 days" in r.markdown() and all(str(d) in r.steps[3] for d in (2, 5, 9, 20, 77))


def test_the_guide_says_exactly_what_the_code_says():
    """docs/guide/applying.md holds the account between two markers: `python -m jobwatch.applynext` prints it."""
    guide = (ROOT / "docs" / "guide" / "applying.md").read_text(encoding="utf-8")
    section = guide.split("<!-- apply-next-rules -->\n")[1].split("<!-- /apply-next-rules -->")[0]
    assert section == rules().markdown()
    assert "referral_days: 365" in guide


def test_the_guide_and_the_watchlist_template_document_the_setting():
    assert "# apply_next:\n#   referral_days: 365" in (ROOT / "jobwatch" / "config.py").read_text(encoding="utf-8")
    assert "referral_days" in (ROOT / "docs" / "guide" / "watchlist.md").read_text(encoding="utf-8")


def test_it_is_plain_words_a_numbered_list_and_no_tables(watchlist):
    r = rules(config.load(watchlist))
    text = r.markdown()
    assert "|" not in text and "score of" not in text.lower() and ">" not in text
    assert [line.split(".")[0] for line in text.splitlines() if line[:1].isdigit()] == [str(n) for n in range(1, 10)]
    d = r.to_dict()
    assert d["steps"] == r.steps and d["intro"] and [s["heading"] for s in d["sections"]]
