"""One entry for one opening (jobwatch/boardmerge.py): a job tracked from an alert's words alone and the same posting
read later from the company's board become one, on the board's key, keeping what you did with either. Only on strong
evidence. No network: the boards are canned (the `web` fixture). Every company, board and job is made up."""

import pytest
import yaml

from jobwatch import alerts, boardmerge, cli, config, cover, origin
from jobwatch.models import Job
from jobwatch.package import Package
from jobwatch.store import Store
from jobwatch.watch import fetch_all, read_text

LI = "https://www.linkedin.com/jobs/view/{}/"
TEXT = "&lt;p&gt;Build services for the platform team. Pay $150,000 &amp;mdash; $190,000 USD&lt;/p&gt;"
GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/umbrellacorp/jobs?content=true"
BOARD = "greenhouse:umbrellacorp:{}"
TITLE = "Senior Platform Engineer (Remote)"


def posting(job_id=7, title=TITLE, place="HEADQUARTERS, BOULDER - 4200", posted=None, text=TEXT):
    return {"id": job_id, "title": title, "company_name": "Umbrella", "content": text,
            "absolute_url": f"https://job-boards.greenhouse.io/umbrellacorp/jobs/{job_id}",
            "location": {"name": place}, "offices": [], "metadata": [], "departments": [],
            **({"first_published": posted} if posted else {})}


def board(web, *jobs):
    web.responses[GREENHOUSE] = {"jobs": list(jobs)}


@pytest.fixture
def watchlist(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": [{"board": "greenhouse:umbrellacorp", "name": "Umbrella"}],
        "filters": {"locations": ["remote", "Boulder"]}, "state": "state.db", "cache": "cache"}))
    return path


@pytest.fixture
def state(watchlist):
    store = Store(config.load(watchlist).state)
    yield store
    store.close()


def alert(store, title=TITLE, company="Umbrella", place="Boulder, CO (Remote)", via="linkedin-alert"):
    """A job tracked from a job-alert email's words alone: its title, company, place and a LinkedIn link."""
    n = len(store.manual_jobs()) + 1
    a = alerts.Alert(title, company, place, url=LI.format(4100000000 + n), site="linkedin", via=via)
    job = alerts.email_job(a)
    store.keep(job, came=via, url=a.url)
    store.set_via(job.key, via)
    return job.key


def check(watchlist, store):
    return fetch_all(config.load(watchlist), store)


def keys(store):
    return sorted(j.key for j, _ in store.jobs(include_closed=True))


def test_a_board_read_merges_the_alert_entry_into_its_posting(web, watchlist, state):
    old = alert(state)
    state.set_status([old], "shown")
    state.add_note(old, "Ask Dana about the team.")
    before = state.find(old)[1]
    board(web, posting())
    report = check(watchlist, state)
    assert not report.warnings
    assert keys(state) == [BOARD.format(7)]
    job, rec = state.find(old)  # the old key still finds it
    assert job.key == BOARD.format(7) and "platform team" in job.description
    assert (rec["status"], rec["via"], rec["first_seen"]) == ("shown", "linkedin-alert", before["first_seen"])
    assert rec["alert_url"] == LI.format(4100000001)
    assert [s["label"] for s in origin.describe(job, rec)] == ["LinkedIn alert", "Greenhouse board"]
    assert "Ask Dana about the team." in rec["note"] and "Merged" in rec["note"]
    assert BOARD.format(7) not in report.new
    said = [a for a in state.activity() if a["text"].startswith("Merged")]
    assert [j["key"] for j in said[0]["jobs"]] == [BOARD.format(7)]
    check(watchlist, state)  # nothing more to do the next time
    assert keys(state) == [BOARD.format(7)] and state.find(old)[1]["note"] == rec["note"]


def test_what_you_did_with_the_alert_entry_moves_to_the_board_job(web, watchlist, state):
    board(web, posting(1, "Sales Lead"))
    check(watchlist, state)
    old = alert(state)
    state.set_status([old], "applied", on="2026-11-20")
    state.track(old, next_step="Recruiter call", follow_up="2026-12-20")
    state.add_note(old, "Referred by Sam.")
    state.add_round(old, kind="recruiter_screen", state="done", day="2026-11-25")
    state.save_score(old, "resume-1", {"score": 81})
    state.set_comp(old, base="$196K")
    Package(state.packages, old).write(answers=[{"question": "Notice period?", "answer": "Two weeks"}])
    letters = cover.folder_of(state, old)
    letters.mkdir(parents=True)
    (letters / "v1.md").write_text("Dear Umbrella team,\n")
    board(web, posting(1, "Sales Lead"), posting())
    check(watchlist, state)
    job, rec = state.find(old)
    assert job.key == BOARD.format(7)
    assert cover.latest(state, job.key)["version"] == 1
    assert (rec["status"], rec["applied_at"], rec["next_step"], rec["follow_up"]) == (
        "applied", "2026-11-20", "Recruiter call", "2026-12-20")
    assert "Referred by Sam." in rec["note"]
    assert [r["kind"] for r in state.rounds_for([job.key])[job.key]] == ["recruiter_screen"]
    assert state.score(job.key, "resume-1")["score"] == 81
    assert state.comp(job.key)["base"] == "$196K"
    assert state.package(job.key).data()["answers"][0]["answer"] == "Two weeks"
    assert [h["status"] for h in state.status_history([job.key])[job.key]][-1] == "applied"


def test_what_you_did_with_the_board_job_is_kept(web, watchlist, state):
    board(web, posting())
    check(watchlist, state)
    state.set_status([BOARD.format(7)], "queued", "From the board.")
    old = alert(state)
    check(watchlist, state)
    job, rec = state.find(old)
    assert job.key == BOARD.format(7) and rec["status"] == "queued" and "From the board." in rec["note"]
    assert [s["label"] for s in origin.describe(job, rec)] == ["Greenhouse board", "LinkedIn alert"]


def test_two_entries_you_have_both_acted_on_stay_apart(web, watchlist, state):
    board(web, posting())
    check(watchlist, state)
    state.set_status([BOARD.format(7)], "skipped")
    old = alert(state)
    state.set_status([old], "applied")
    check(watchlist, state)
    assert keys(state) == sorted([BOARD.format(7), old])


@pytest.mark.parametrize("listed, mine", [
    ([posting(7), posting(8)], {}),                                                 # two postings of the title
    ([posting(place="Denver, CO")], {}),                                            # another city
    ([posting(title="Platform Engineer (Red Team)", place="Boulder, CO")],
     {"title": "Platform Engineer (Blue Team)"}),                                   # the brackets tell them apart
    ([posting(title="Platform Engineer", place="Boulder, CO")], {}),                # another seniority
    ([posting(title="Engineer", place="Boulder, CO")], {"title": "Engineer"}),      # a title anybody has
    ([posting(posted="2099-01-01T00:00:00Z")], {}),                                 # posted long after: a repost
    ([posting(title=f"{TITLE} (R-55501)")], {"title": f"{TITLE} (R-77702)"}),       # two requisitions
    ([posting(place="Remote, United States")], {}),                                 # a city against none
])
def test_weak_evidence_never_merges(web, watchlist, state, listed, mine):
    old = alert(state, **mine)
    board(web, *listed)
    check(watchlist, state)
    assert state.find(old)[0].key == old and len(keys(state)) == len(listed) + 1


@pytest.mark.parametrize("mine, theirs, merged", [
    ("Boulder, CO (Remote)", "HEADQUARTERS, BOULDER - 4200", True),
    ("Boulder, Colorado", "Boulder, CO", True),
    ("New York, NY", "New York, New York", True),
    ("United States (Remote)", "Remote, United States", True),
    ("Boulder, CO", "London, United Kingdom", False),
    ("Leeds, United Kingdom", "London, United Kingdom", False),
    ("Boulder, CO", "Remote, United States", False),
    ("Denver, CO", "Aurora, CO", False),
    ("Salem, OR", "Winston-Salem, NC", False),
])
def test_the_places_must_name_the_same_city_or_none(web, watchlist, state, mine, theirs, merged):
    old = alert(state, place=mine)
    board(web, posting(place=theirs))
    check(watchlist, state)
    assert (state.find(old)[0].key == BOARD.format(7)) is merged


def test_the_same_link_is_enough_whatever_the_place(web, watchlist, state):
    old = alert(state, place="")
    state.set_url(old, "https://job-boards.greenhouse.io/umbrellacorp/jobs/7")
    board(web, posting(place="Denver, CO"))
    check(watchlist, state)
    assert state.find(old)[0].key == BOARD.format(7)


@pytest.mark.parametrize("mine, theirs, merged", [
    ("REMOTE - Senior Platform Engineer", "Senior Platform Engineer", True),
    ("Senior Database Platform Engineer", "Senior Platform Engineer", False),  # a link given by a title only like it
    ("Senior Platform Engineer", "Senior Platform Engineer (UK)", False),
])
def test_the_same_link_under_another_title_is_left_as_two(web, watchlist, state, mine, theirs, merged):
    old = alert(state, mine)
    state.set_url(old, "https://job-boards.greenhouse.io/umbrellacorp/jobs/7")
    board(web, posting(title=theirs, place="Denver, CO"))
    check(watchlist, state)
    assert (state.find(old)[0].key == BOARD.format(7)) is merged


def test_the_requisition_id_in_the_title_is_enough(web, watchlist, state):
    old = alert(state, "Senior Platform Engineer (Job 4455501)")
    board(web, posting(4455501, "Senior Platform Engineer", "Denver, CO"))
    check(watchlist, state)
    assert state.find(old)[0].key == BOARD.format(4455501)


def test_two_alert_entries_matching_one_posting_stay_apart(web, watchlist, state):
    first, second = alert(state), alert(state, "Sr. Platform Engineer (Remote)", via="indeed-alert",
                                        place="Boulder, CO")
    assert first != second
    board(web, posting())
    check(watchlist, state)
    assert keys(state) == sorted([BOARD.format(7), first, second])


CAREERS = "https://www.umbrellacorp.example/job-detail/?gh_jid=1234567"
FUND = "jobs.fund.example"


def copy(url=CAREERS + "&gh_src=abc123"):
    """A fund's portfolio board listing the same posting: its link, no text, under the fund's own id."""
    return Job("vc", FUND, "umbrella-1234567", "Platform Engineer", url, company_name="Umbrella")


def embedded_board(web):
    board(web, {**posting(1234567), "absolute_url": CAREERS}, posting(8, "Data Engineer"))


def test_a_portfolio_copy_with_the_posting_id_in_its_link_is_the_board_job(web, watchlist, state):
    embedded_board(web)
    check(watchlist, state)
    key = BOARD.format(1234567)
    state.set_status([BOARD.format(8)], "queued")
    state.set_status([key], "snoozed")
    state.sync("vc", FUND, [copy()])
    check(watchlist, state)
    assert keys(state) == sorted([key, BOARD.format(8)])
    job, rec = state.find(copy().key)
    assert job.key == key and rec["status"] == "snoozed" and job.description
    assert state.sync("vc", FUND, [copy()]) == []  # the fund lists it again: still the one entry
    assert keys(state) == sorted([key, BOARD.format(8)])


def test_reading_a_careers_link_with_the_posting_id_asks_the_job_system(web, watchlist, state):
    embedded_board(web)
    state.sync("vc", FUND, [copy()])
    read_text(state, copy().key, CAREERS)
    assert "platform team" in state.find(copy().key)[0].description


def test_a_hand_added_application_folds_into_the_posting_with_its_requisition(web, watchlist, state):
    mine = state.add("Umbrella", "Data Engineer", applied="2026-11-20", note="Req R1234567.").key
    listed = Job("workday", "umbrella.wd5/Careers", "R1234567-1", "Data Engineer",
                 "https://umbrella.wd5.myworkdayjobs.com/Careers/job/Boulder-CO/Data-Engineer_R1234567-1",
                 company_name="Umbrella", description="Build the data platform.")
    state.sync("workday", "umbrella.wd5/Careers", [listed])
    boardmerge.run(config.load(watchlist), state)
    assert keys(state) == [listed.key]
    job, rec = state.find(mine)
    assert (job.key, rec["status"], rec["applied_at"]) == (listed.key, "applied", "2026-11-20")
    assert job.description == listed.description and job.url == listed.url and "Req R1234567." in rec["note"]


def test_a_job_you_added_by_hand_is_left_as_it_is(web, watchlist, state):
    mine = state.add("Umbrella", TITLE, status="queued", location="Boulder, CO").key
    board(web, posting())
    check(watchlist, state)
    assert state.find(mine)[0].key == mine


def test_an_alert_after_the_merge_is_known_and_the_old_key_is_not_used_again(web, watchlist, state):
    old = alert(state)
    board(web, posting())
    check(watchlist, state)
    cfg = config.load(watchlist)
    taker = alerts.Taker(cfg, state, alerts.Intake(), follow=False)
    found = taker.take(alerts.Alert(TITLE, "Umbrella", "Boulder, CO", url=LI.format(4100000001), site="linkedin",
                                    via="linkedin-alert"))
    assert (found.result, found.job.key) == ("known", BOARD.format(7))
    assert state.add("Umbrella", TITLE).key != old


def test_dupes_merge_says_what_it_would_do_and_changes_nothing(web, watchlist, state, capsys):
    board(web, posting(), posting(9, "Data Engineer", "Boulder, CO"), posting(10, "Data Engineer", "Boulder, CO"))
    check(watchlist, state)
    old = alert(state)
    twice = alert(state, "Data Engineer", place="Boulder, CO")
    state.close()
    cli.main(["--config", str(watchlist), "dupes", "--merge"])
    out = capsys.readouterr().out
    assert "Would merge 1" in out and old in out and BOARD.format(7) in out
    assert twice in out and "2 open postings" in out
    after = Store(config.load(watchlist).state)
    try:
        assert old in keys(after)
        after.close()
        cli.main(["--config", str(watchlist), "dupes", "--merge", "--apply"])
        assert "Merged 1" in capsys.readouterr().out
        after = Store(config.load(watchlist).state)
        assert old not in keys(after) and after.find(old)[0].key == BOARD.format(7)
    finally:
        after.close()
