"""The extension's re-check of LinkedIn and Indeed jobs for a closed posting (jobwatch/autoread.py): which jobs it is
handed, in what order, how a job's answer is recorded and what does not change (the saved text, the score). The server
half of automatic reading's second errand; the extension's half is tests/test_auto_read.py and test_read_posting.py.
Every company, job and address is made up."""

import json
from datetime import UTC, datetime, timedelta

import pytest
import yaml

from jobwatch import autoread, closed_notice, config
from jobwatch.score import resume_id
from jobwatch.store import Store, closed_state
from jobwatch.web import App

from .conftest import TOKEN, request
from .test_autoread import TEXT, add


@pytest.fixture
def state(watchlist):
    store = Store(config.load(watchlist).state)
    yield store
    store.close()


def turn_on(watchlist):
    """Reading on, and a resume (the fit scores that rank Today's jobs belong to it)."""
    (watchlist.parent / "cv.md").write_text("Python, LLMs, RAG")
    raw = yaml.safe_load(watchlist.read_text())
    raw["autoread"] = {"enabled": True}
    raw["resume"] = "cv.md"
    watchlist.write_text(yaml.safe_dump(raw))


def score(watchlist, store, key, points):
    cfg = config.load(watchlist)
    store.save_score(key, resume_id(cfg.resume, cfg.prompts),
                     {"score": points, "must_haves_met": 1, "must_haves_total": 1, "gaps": [], "summary": ""})


def read_job(store, title, status=None, **kwargs):
    """A job from an alert whose posting has been read already (it has its text)."""
    key = add(store, title, **kwargs)
    store.set_description(key, TEXT)
    if status:
        store.set_status([key], status)
    return key


def line(watchlist, store, **kwargs):
    """[(key, kind)] of what the extension is handed, as an extension that asks for re-checks."""
    got = autoread.queue(config.load(watchlist), store, recheck=True, limit=99, **kwargs)
    return [(j["key"], j["kind"]) for j in got["jobs"]]


def rechecks(watchlist, store, **kwargs):
    yours, today = autoread.recheck_candidates(config.load(watchlist), store, **kwargs)
    return [j.key for j in yours], [j.key for j in today]


# --- which jobs, and in what order ------------------------------------------------------------------------------------


def test_applications_first_then_queued_then_jobs_to_read_then_todays_best(watchlist, state):
    turn_on(watchlist)
    today = read_job(state, "Platform Engineer")
    score(watchlist, state, today, 80)
    to_read = add(state, "Data Engineer")                                  # no text yet: a read, not a re-check
    queued = read_job(state, "Backend Engineer", "queued")
    applied = read_job(state, "Python Engineer", "applied")
    assert line(watchlist, state) == [(applied, "recheck"), (queued, "recheck"), (to_read, "read"), (today, "recheck")]


def test_applications_are_looked_at_in_the_order_of_their_last_look_and_queued_ones_follow(watchlist, state):
    turn_on(watchlist)
    first, second = read_job(state, "Platform Engineer", "applied"), read_job(state, "Data Engineer", "screening")
    queued = read_job(state, "Backend Engineer", "queued")
    state.set_posting_checked(first)  # looked at already, a day and an hour ago
    later = datetime.now(UTC) + timedelta(hours=25)
    assert rechecks(watchlist, state, now=later) == ([second, first, queued], [])  # never looked at first


def test_todays_jobs_with_a_fit_of_70_or_more_come_first_best_first_then_the_rest_newest_first(watchlist, state):
    turn_on(watchlist)
    middling = read_job(state, "Platform Engineer")
    score(watchlist, state, middling, 55)
    strong = read_job(state, "Data Engineer")
    score(watchlist, state, strong, 72)
    best = read_job(state, "Backend Engineer")
    score(watchlist, state, best, 90)
    unscored = read_job(state, "Python Engineer")  # the newest of the rest
    assert rechecks(watchlist, state)[1] == [best, strong, unscored, middling]


def test_a_job_still_to_be_read_is_not_also_re_checked(watchlist, state):
    turn_on(watchlist)
    unread = add(state, "Platform Engineer")
    state.set_status([unread], "queued")
    assert line(watchlist, state) == [(unread, "read")]


def test_an_extension_that_does_not_ask_is_handed_reads_only(watchlist, state):
    turn_on(watchlist)
    read_job(state, "Platform Engineer", "applied")
    to_read = add(state, "Data Engineer")
    got = autoread.queue(config.load(watchlist), state, limit=99)
    assert [(j["key"], j["kind"]) for j in got["jobs"]] == [(to_read, "read")]


def test_a_job_looked_at_in_the_last_24_hours_waits_and_is_due_after(watchlist, state):
    turn_on(watchlist)
    key = read_job(state, "Platform Engineer", "applied")
    assert rechecks(watchlist, state)[0] == [key]
    state.set_posting_checked(key)
    assert rechecks(watchlist, state)[0] == []
    assert rechecks(watchlist, state, now=datetime.now(UTC) + timedelta(hours=23))[0] == []
    assert rechecks(watchlist, state, now=datetime.now(UTC) + timedelta(hours=25))[0] == [key]


def test_a_posting_read_by_the_extension_counts_as_a_look(watchlist, state, web):
    turn_on(watchlist)
    key = add(state, "Platform Engineer")
    state.set_status([key], "queued")
    app = App(watchlist)
    app.score_posted_in_background = lambda *a, **k: False
    app.ext_posting({"linkedin": "4000000001", "company": "Umbrella", "title": "Platform Engineer", "text": TEXT,
                     "closed": False, "auto": True})
    assert key in state.posting_checked() and rechecks(watchlist, state) == ([], [])


def test_a_job_confirmed_closed_is_never_re_checked_but_one_marked_once_is(watchlist, state):
    turn_on(watchlist)
    sure = read_job(state, "Platform Engineer", "applied")
    maybe = read_job(state, "Data Engineer", "applied")
    for key in (sure, maybe):
        state.set_closed(key, True)
    state.confirm_closed([sure])
    assert closed_state(state.find(sure)[1]) == "closed" and closed_state(state.find(maybe)[1]) == "checking"
    assert rechecks(watchlist, state)[0] == [maybe]


def test_only_linkedin_and_indeed_jobs_are_re_checked(watchlist, state):
    turn_on(watchlist)
    mine = read_job(state, "Platform Engineer", "applied", site="indeed")
    read_job(state, "Data Engineer", "applied", url="https://umbrella.example/careers/data-engineer")
    assert rechecks(watchlist, state)[0] == [mine]


def test_a_try_that_could_not_tell_is_not_repeated_today_but_is_tomorrow(watchlist, state):
    turn_on(watchlist)
    key = read_job(state, "Platform Engineer", "applied")
    autoread.report(state, {"kind": "recheck", "outcome": "no_text", "key": key, "site": "linkedin", "reason": "x"})
    assert rechecks(watchlist, state)[0] == []
    assert rechecks(watchlist, state, now=datetime.now(UTC) + timedelta(days=1, hours=1))[0] == [key]


def test_one_budget_for_reads_and_re_checks_a_site_with_no_pages_left_gets_none(watchlist, state):
    turn_on(watchlist)
    on_linkedin = read_job(state, "Platform Engineer", "applied")
    on_indeed = read_job(state, "Data Engineer", "applied", site="indeed")
    assert line(watchlist, state, left={"linkedin": 0, "indeed": 4}) == [(on_indeed, "recheck")]
    assert line(watchlist, state, left={"linkedin": 4, "indeed": 0}) == [(on_linkedin, "recheck")]
    assert line(watchlist, state, left={"linkedin": 0, "indeed": 0}) == []


def test_it_is_handed_nothing_while_the_setting_is_off(watchlist, state):
    read_job(state, "Platform Engineer", "applied")
    assert line(watchlist, state) == []


# --- what an answer does ---------------------------------------------------------------------------------------


def said(store):
    return [e for e in store.activity(kind="boards") if e["text"].startswith("Re-checked")]


def test_a_closed_queued_job_is_marked_confirmed_and_becomes_a_notice_with_its_text_untouched(watchlist, state):
    turn_on(watchlist)
    key = read_job(state, "Platform Engineer", "queued")
    autoread.report(state, {"checked": True, "closed": True, "closed_text": "No longer accepting applications",
                            "key": key, "site": "linkedin"})
    job, rec = state.find(key)
    assert closed_state(rec) == "closed" and job.description == TEXT.strip()
    assert [n["key"] for n in closed_notice.unseen(state)] == [key]
    assert key in state.posting_checked() and state.score(key, "x") is None
    [entry] = said(state)
    assert entry["text"] == "Re-checked 1 LinkedIn/Indeed posting: 1 closed" and entry["notable"] is True
    assert entry["detail"] == ["Umbrella: Platform Engineer (No longer accepting applications)"]
    assert [j["key"] for j in entry["jobs"]] == [key]
    assert rechecks(watchlist, state, now=datetime.now(UTC) + timedelta(days=3)) == ([], [])  # closed for good


def test_a_closed_job_on_todays_list_is_marked_but_makes_no_notice(watchlist, state):
    turn_on(watchlist)
    key = read_job(state, "Platform Engineer")
    autoread.report(state, {"checked": True, "closed": True, "closed_text": "", "key": key, "site": "linkedin"})
    assert closed_state(state.find(key)[1]) == "closed" and closed_notice.unseen(state) == []


def test_an_open_answer_notes_the_look_and_changes_nothing_else(watchlist, state):
    turn_on(watchlist)
    key = read_job(state, "Platform Engineer", "applied")
    autoread.report(state, {"checked": True, "closed": False, "closed_text": "", "key": key, "site": "linkedin"})
    job, rec = state.find(key)
    assert rec["closed"] is None and job.description == TEXT.strip() and key in state.posting_checked()
    [entry] = said(state)
    assert entry["text"] == "Re-checked 1 LinkedIn/Indeed posting: 0 closed" and entry["detail"] == []
    assert entry["notable"] is False


def test_open_clears_a_mark_seen_once_as_a_second_look_would(watchlist, state):
    turn_on(watchlist)
    key = read_job(state, "Platform Engineer", "applied")
    state.set_closed(key, True)
    autoread.report(state, {"checked": True, "closed": False, "key": key, "site": "linkedin"})
    rec = state.find(key)[1]
    assert rec["closed"] is None and "reopened" in rec["note"]


def test_a_second_closed_look_confirms_a_mark_seen_once(watchlist, state):
    turn_on(watchlist)
    key = read_job(state, "Platform Engineer", "applied")
    state.set_closed(key, True)  # a fetch noticed it: not yet confirmed
    assert closed_state(state.find(key)[1]) == "checking"
    autoread.report(state, {"checked": True, "closed": True, "key": key, "site": "linkedin"})
    assert closed_state(state.find(key)[1]) == "closed"


def test_the_days_answers_are_one_activity_entry_that_counts_them(watchlist, state):
    turn_on(watchlist)
    a, b, c = (read_job(state, t, "applied") for t in ("Platform Engineer", "Data Engineer", "Backend Engineer"))
    autoread.report(state, {"checked": True, "closed": False, "key": a, "site": "linkedin"})
    autoread.report(state, {"checked": True, "closed": True, "closed_text": "Job expired", "key": b,
                            "site": "linkedin"})
    autoread.report(state, {"checked": True, "closed": True, "key": c, "site": "linkedin"})
    [entry] = said(state)
    assert entry["text"] == "Re-checked 3 LinkedIn/Indeed postings: 2 closed"
    assert entry["detail"] == ["Umbrella: Data Engineer (Job expired)", "Umbrella: Backend Engineer"]
    assert [j["key"] for j in entry["jobs"]] == [b, c] and entry["notable"] is True


@pytest.mark.parametrize("body", [
    {"kind": "recheck", "outcome": "no_text", "reason": "the page had no posting text"},
    {"kind": "recheck", "outcome": "trouble", "reason": "LinkedIn asked for a sign-in"},
    {"kind": "recheck", "outcome": "cancelled", "reason": "the tab was closed"},
    {"checked": True, "closed": None},
    {"checked": True},
    {"checked": True, "closed": "yes"},
])
def test_a_page_that_could_not_tell_is_never_taken_for_a_closed_one(watchlist, state, body):
    turn_on(watchlist)
    key = read_job(state, "Platform Engineer", "queued")
    autoread.report(state, {**body, "key": key, "site": "linkedin"})
    job, rec = state.find(key)
    assert rec["closed"] is None and job.description == TEXT.strip() and closed_notice.unseen(state) == []
    assert key not in state.posting_checked() and key not in state.read_tried()  # a read of it is not held off either
    assert "recheck:" + key in state.read_tried()
    assert said(state) == []
    entry = state.activity(kind="mail")[0]
    assert entry["text"].startswith("Couldn't re-check Platform Engineer at Umbrella on linkedin.com: ")
    assert entry["ok"] is False


# --- a page that says its posting is gone (removed, not found) --------------------------------------------------------

REMOVED = "Job id provided may not be valid or the job posting has been removed."


def gone(state, key, kind=None, words=REMOVED):
    return autoread.report(state, {"outcome": "gone", "key": key, "site": "linkedin", "reason": "the posting is gone",
                                   "gone_text": words, **({"kind": kind} if kind else {})})


def backdate_mark(state, key, hours):
    stamp = (datetime.now(UTC) - timedelta(hours=hours)).isoformat(timespec="microseconds")
    with state.db:
        state.db.execute("UPDATE jobs SET closed=? WHERE key=?", (stamp, key))


@pytest.mark.parametrize("kind", [None, "recheck"])
def test_a_removed_posting_is_marked_may_have_closed_and_leaves_today_and_the_read_queue(watchlist, state, kind):
    turn_on(watchlist)
    key = add(state, "Platform Engineer")  # no text yet: a job to read
    assert line(watchlist, state) == [(key, "read")]
    assert gone(state, key, kind) == {"ok": True, "closed": "checking"}
    rec = state.find(key)[1]
    assert closed_state(rec) == "checking" and "says the posting was removed" in rec["note"] and REMOVED in rec["note"]
    # an answer about the job, not a try in vain
    assert key in state.posting_checked() and key not in state.read_tried()
    assert line(watchlist, state) == [] and closed_notice.unseen(state) == []
    entry = state.activity(kind="mail")[0]
    assert entry["text"].startswith("LinkedIn no longer has Platform Engineer at Umbrella")
    assert "may have closed" in entry["text"]
    assert entry["ok"] is True and entry["notable"] is False and [j["key"] for j in entry["jobs"]] == [key]


def test_a_mark_from_a_removed_posting_is_re_checked_once_it_is_old_enough_for_a_second_look(watchlist, state):
    turn_on(watchlist)
    key = add(state, "Platform Engineer")
    gone(state, key)
    assert rechecks(watchlist, state) == ([], [])  # looked at just now
    later = datetime.now(UTC) + timedelta(days=1, hours=1)
    assert rechecks(watchlist, state, now=later) == ([], [key])
    assert line(watchlist, state, now=later) == [(key, "recheck")]


def test_a_second_removed_page_a_while_later_confirms_it_and_a_queued_job_becomes_a_notice(watchlist, state):
    turn_on(watchlist)
    key = add(state, "Platform Engineer")
    state.set_status([key], "queued")
    gone(state, key)
    assert gone(state, key, "recheck")["closed"] == "checking"  # moments later: not a second, separate look
    backdate_mark(state, key, 7)
    assert gone(state, key, "recheck") == {"ok": True, "closed": "confirmed"}
    assert closed_state(state.find(key)[1]) == "closed"
    assert [n["key"] for n in closed_notice.unseen(state)] == [key]
    assert state.activity(kind="mail")[0]["text"].startswith("LinkedIn still has no page for Platform Engineer")
    assert gone(state, key, "recheck") == {"ok": True, "closed": "confirmed"}  # closed for good: nothing more is said
    assert len([e for e in state.activity(kind="mail") if "Platform Engineer" in e["text"]]) == 2


def test_a_removed_posting_that_shows_again_on_a_re_check_is_open_again(watchlist, state):
    turn_on(watchlist)
    key = add(state, "Platform Engineer")
    gone(state, key, words="We can’t find this page")
    autoread.report(state, {"checked": True, "closed": False, "key": key, "site": "linkedin"})
    rec = state.find(key)[1]
    assert rec["closed"] is None and "reopened" in rec["note"]


def test_a_removed_posting_of_a_job_jobwatch_does_not_have_is_ignored(watchlist, state):
    assert gone(state, "manual:nobody:nothing") == {"ok": True}
    assert state.activity(kind="mail") == []


def test_a_re_check_of_a_job_jobwatch_does_not_have_is_ignored(watchlist, state):
    assert autoread.report(state, {"checked": True, "closed": True, "key": "manual:nobody:nothing"}) == {"ok": True}
    assert said(state) == []


def test_a_wrong_outcome_is_still_refused(watchlist, state):
    with pytest.raises(ValueError, match="outcome is one of"):
        autoread.report(state, {"kind": "recheck", "outcome": "great"})


# --- over http, as the extension asks -------------------------------------------------------------------------------


def test_the_extension_asks_for_re_checks_and_answers_over_http(server, watchlist):
    turn_on(watchlist)
    store = Store(config.load(watchlist).state)
    try:
        key = read_job(store, "Platform Engineer", "queued")
    finally:
        store.close()
    token = json.loads(request(server, "GET", "/api/extension", headers={"X-Jobwatch-Token": TOKEN})[1])["token"]
    ok = {"X-Jobwatch-Extension": token}
    status, data = request(server, "GET", "/ext/read-queue?linkedin=5&indeed=5&limit=5&recheck=1", headers=ok)
    jobs = json.loads(data)["jobs"]
    assert status == 200 and [(j["key"], j["kind"]) for j in jobs] == [(key, "recheck")]
    assert json.loads(request(server, "GET", "/ext/read-queue?linkedin=5&indeed=5", headers=ok)[1])["jobs"] == []
    assert "auto-recheck" in json.loads(request(server, "GET", "/ext/ping", headers=ok)[1])["features"]
    status, data = request(server, "POST", "/ext/read-report",
                           {"checked": True, "closed": True, "closed_text": "No longer accepting applications",
                            "key": key, "site": "linkedin"}, headers=ok)
    assert status == 200 and json.loads(data) == {"ok": True}
    again = request(server, "GET", "/ext/read-queue?linkedin=5&indeed=5&recheck=1", headers=ok)
    assert json.loads(again[1])["jobs"] == []  # closed: not handed over again
    store = Store(config.load(watchlist).state)
    try:
        assert closed_state(store.find(key)[1]) == "closed" and [n["key"] for n in closed_notice.unseen(store)] == [key]
    finally:
        store.close()
