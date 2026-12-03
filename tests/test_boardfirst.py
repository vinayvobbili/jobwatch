"""The company's own board first (jobwatch/boardfirst.py, alerts.backfill): a LinkedIn or Indeed job with no posting
text is matched to the company's own posting before the extension reads it from LinkedIn or Indeed. No network: the
boards are canned (the `web` fixture). Every company, board and job is made up."""

from datetime import UTC, datetime, timedelta

import pytest
import yaml

from jobwatch import alerts, autoread, boardfirst, cli, config, linkedin
from jobwatch.store import Store
from jobwatch.watch import fetch_all

LI = "https://www.linkedin.com/jobs/view/{}/"
TEXT = ("&lt;p&gt;Build &lt;b&gt;Rust&lt;/b&gt; services for the platform team. "
        "Pay $150,000 &amp;mdash; $190,000 USD&lt;/p&gt;")
GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true"


def posting(board, job_id, title, place="Remote, United States"):
    return {"id": job_id, "title": title, "company_name": board.title(), "content": TEXT,
            "absolute_url": f"https://job-boards.greenhouse.io/{board}/jobs/{job_id}",
            "location": {"name": place}, "offices": [], "metadata": [], "departments": []}


def board(web, name, *jobs):
    web.responses[GREENHOUSE.format(name)] = {"jobs": list(jobs)}


@pytest.fixture
def watchlist(tmp_path):
    """Umbrella's board is watched; Vandelay, Hooli and the rest aren't. Reading postings automatically is on."""
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": [{"board": "greenhouse:umbrellacorp", "name": "Umbrella"}],
        "filters": {"locations": ["remote", "Boulder"], "max_age_days": 30},
        "autoread": {"enabled": True}, "state": "state.db", "cache": "cache"}))
    return path


@pytest.fixture
def state(watchlist):
    store = Store(config.load(watchlist).state)
    yield store
    store.close()


def alert(store, title, company, place="Remote, United States", via="linkedin-alert"):
    """A job from a LinkedIn alert: its title, company and place, and a link to LinkedIn."""
    n = len(store.manual_jobs()) + 1
    job = alerts.email_job(alerts.Alert(title, company, place, url=LI.format(4100000000 + n), site="linkedin",
                                        via=via))
    store.keep(job)
    store.set_via(job.key, via)
    return job.key


def read_queue(watchlist, store):
    return [j["key"] for j in autoread.queue(config.load(watchlist), store, recheck=True, limit=99)["jobs"]]


def greenhouse_calls(web, name):
    return sum(c == GREENHOUSE.format(name) for c in web.calls)


# --- a watched board: matched by title -------------------------------------------------------------------------------


def test_a_job_at_a_watched_company_is_matched_to_the_board_by_title(web, watchlist, state):
    board(web, "umbrellacorp", posting("umbrellacorp", 7, "Senior Platform Engineer"),
          posting("umbrellacorp", 8, "Sales Lead"))
    key = alert(state, "Sr. Platform Engineer", "Umbrella Corp")
    fetch_all(config.load(watchlist), state)  # the board's read takes the entry in (boardmerge.py): the board first
    job, rec = state.find(key)  # the alert's key still finds it
    assert job.key == "greenhouse:umbrellacorp:7" and "Rust services" in job.description
    assert job.url == "https://job-boards.greenhouse.io/umbrellacorp/jobs/7"
    assert "linkedin.com/jobs/view/" in rec["alert_url"]  # the LinkedIn link is kept, as a pointer
    assert boardfirst.company_posting(job, rec) == job.url  # the card's chip
    assert job.key not in read_queue(watchlist, state)
    yours, today = autoread.recheck_candidates(config.load(watchlist), state)
    assert job.key not in [j.key for j in yours + today]  # the board's check covers it now
    said = [a for a in state.activity() if a["text"].startswith("Merged")]
    assert said[0]["text"] == "Merged 1 job from alerts with the same posting on the company's board"
    assert [j["key"] for j in said[0]["jobs"]] == [job.key]


def test_the_kept_board_is_matched_every_run_without_asking_it(web, watchlist, state):
    """A watched board's jobs are kept: a job tried before (and not found then) is matched at once when its posting
    shows up there, without waiting for its next try or asking the board again."""
    board(web, "umbrellacorp", posting("umbrellacorp", 7, "Platform Engineer"))
    cfg = config.load(watchlist)
    fetch_all(cfg, state)
    key = alert(state, "Platform Engineer", "Umbrella")
    state.set_backfill_tried(key)  # looked for an hour ago: the live look waits a day
    asked = greenhouse_calls(web, "umbrellacorp")
    r = alerts.backfill(cfg, state)
    assert r.keys == [key] and greenhouse_calls(web, "umbrellacorp") == asked
    assert state.find(key)[0].description


def test_two_postings_that_could_be_it_are_left_to_the_extension(web, watchlist, state):
    board(web, "umbrellacorp", posting("umbrellacorp", 7, "Platform Engineer", "Boulder, CO"),
          posting("umbrellacorp", 9, "Platform Engineer", "Denver, CO"))
    cfg = config.load(watchlist)
    fetch_all(cfg, state)
    key = alert(state, "Platform Engineer", "Umbrella", place="United States")
    assert alerts.kept_match(state, [("greenhouse", "umbrellacorp", "Umbrella")], state.find(key)[0])[0] == \
        "ambiguous"
    r = alerts.backfill(cfg, state)
    assert r.filled == [] and r.tried == 1 and not state.find(key)[0].description


def test_the_same_title_in_another_country_is_not_matched(web, watchlist, state):
    board(web, "umbrellacorp", posting("umbrellacorp", 7, "Platform Engineer", "London, UK"))
    cfg = config.load(watchlist)
    fetch_all(cfg, state)
    key = alert(state, "Platform Engineer", "Umbrella", place="Boulder, CO")
    assert alerts.backfill(cfg, state).filled == [] and not state.find(key)[0].description


def test_places_agree_unless_both_name_places_that_share_nothing():
    assert linkedin.places_agree(["Boulder, CO"], ["Remote - United States"])
    assert linkedin.places_agree([], ["London, UK"])
    assert linkedin.places_agree(["Boulder, CO"], ["Boulder, Colorado"])
    assert not linkedin.places_agree(["Boulder, CO"], ["London, UK"])


# --- a company with no watched board: a board found by looking ------------------------------------------------------


def test_an_unwatched_company_gets_a_board_found_and_suggested(web, watchlist, state):
    board(web, "vandelay", posting("vandelay", 3, "Senior Platform Engineer, Infrastructure"))
    cfg = config.load(watchlist)
    key = alert(state, "Senior Platform Engineer, Infrastructure", "Vandelay")
    r = alerts.backfill(cfg, state)
    assert r.keys == [key] and r.new_board == 1
    assert alerts.backfill_line(r) == "Matched 1 LinkedIn/Indeed job to the company's own board (1 found a new board)"
    job = state.find(key)[0]
    assert job.url == "https://job-boards.greenhouse.io/vandelay/jobs/3" and "Rust services" in job.description
    row = next(u for u in state.unwatched() if u["company"] == "vandelay")
    assert (row["entry"], row["found_by"]) == ("greenhouse:vandelay", "posting")  # a suggestion, with its job on it
    assert config.load(watchlist).boards == cfg.boards  # never added to the watchlist here (auto_watch decides)


def test_a_board_only_guessed_from_the_name_needs_a_long_title_word_for_word(web, watchlist, state):
    board(web, "vandelay", posting("vandelay", 3, "Platform Engineer"),
          posting("vandelay", 4, "Staff Platform Engineer Data Pipelines"))
    cfg = config.load(watchlist)
    short = alert(state, "Platform Engineer", "Vandelay")  # "Software Engineer" is on anybody's board
    loose = alert(state, "Staff Platform Engineer, Data Pipelines Team", "Vandelay")  # a word more: not word for word
    assert alerts.backfill(cfg, state).filled == []
    assert not state.find(short)[0].description and not state.find(loose)[0].description


def test_none_found_is_kept_so_a_company_is_not_looked_up_daily(web, watchlist, state):
    cfg = config.load(watchlist)
    alert(state, "Platform Engineer", "Hooli")
    alerts.backfill(cfg, state)
    asked = greenhouse_calls(web, "hooli")
    assert asked == 1  # looked up under its name: nothing there
    row = next(u for u in state.unwatched() if u["company"] == "hooli")
    assert row["entry"] == "" and row["found_at"]
    with state.db:  # a day later: the job is tried again, its company isn't looked up again
        state.db.execute("UPDATE backfill_tried SET tried_at='2020-01-01T00:00:00+00:00'")
    assert alerts.backfill(cfg, state).tried == 1 and greenhouse_calls(web, "hooli") == asked
    week = (datetime.now(UTC) - alerts.LOOKUP_AGAIN - timedelta(hours=1)).isoformat()
    with state.db:  # a week on: looked up again, and the time moves on
        state.db.execute("UPDATE backfill_tried SET tried_at='2020-01-01T00:00:00+00:00'")
        state.db.execute("UPDATE unwatched SET found_at=? WHERE company='hooli'", (week,))
    alerts.backfill(cfg, state)
    assert greenhouse_calls(web, "hooli") == asked + 1
    assert next(u for u in state.unwatched() if u["company"] == "hooli")["found_at"] > week


def test_only_a_few_companies_are_looked_up_a_run(web, watchlist, state):
    cfg = config.load(watchlist)
    keys = [alert(state, "Platform Engineer", name) for name in ("Hooli", "Pied Piper", "Aviato")]
    r = alerts.backfill(cfg, state, lookups=1)
    assert (r.tried, r.waiting) == (1, 2)
    tried = {k for k, _ in state.db.execute("SELECT key, tried_at FROM backfill_tried")}
    assert len(tried & set(keys)) == 1  # the other two aren't marked tried: next run they come first
    assert alerts.backfill(cfg, state, lookups=1).tried == 1


def test_a_recruiter_listing_that_names_no_client_is_left_alone(web, watchlist, state):
    cfg = config.load(watchlist)
    key = alert(state, "Senior Platform Engineer", "Initech Staffing")
    r = alerts.backfill(cfg, state)
    assert (r.agency, r.tried, r.filled) == (1, 0, [])
    assert not any("initech" in c for c in web.calls)  # never looked up
    assert key not in boardfirst.held(state)  # and not held from the extension: nothing else will place it


# --- the extension's read queue: the board first ---------------------------------------------------------------------


def test_a_job_not_looked_for_yet_waits_for_the_board_then_the_extension_reads_it(web, watchlist, state):
    cfg = config.load(watchlist)
    key = alert(state, "Platform Engineer", "Hooli")
    assert key in boardfirst.held(state) and key not in read_queue(watchlist, state)
    alerts.backfill(cfg, state)  # looked for, not found
    assert key not in boardfirst.held(state) and key in read_queue(watchlist, state)


def test_a_job_waits_for_the_board_two_days_at_most(watchlist, state):
    key = alert(state, "Platform Engineer", "Hooli")
    later = datetime.now(UTC) + boardfirst.HOLD + timedelta(minutes=1)
    assert key not in boardfirst.held(state, later)  # a backfill that can't run never keeps a job from being read


def test_a_job_on_a_found_board_leaves_the_read_queue(web, watchlist, state):
    board(web, "vandelay", posting("vandelay", 3, "Senior Platform Engineer, Infrastructure"))
    key = alert(state, "Senior Platform Engineer, Infrastructure", "Vandelay")
    alerts.backfill(config.load(watchlist), state)
    assert key not in read_queue(watchlist, state)
    yours, today = autoread.recheck_candidates(config.load(watchlist), state)
    assert key not in [j.key for j in yours + today]


def test_the_chip_shows_only_for_a_linkedin_or_indeed_job_on_a_board(state):
    key = alert(state, "Platform Engineer", "Hooli")
    job, rec = state.find(key)
    assert boardfirst.company_posting(job, rec) == ""  # still LinkedIn's link
    job.url = "https://job-boards.greenhouse.io/hooli/jobs/5"
    assert boardfirst.company_posting(job, rec) == job.url
    assert boardfirst.company_posting(job, {**rec, "via": "builtin-alert"}) == ""
    job.url = "https://hooli.example/careers/5"  # a page no board is behind
    assert boardfirst.company_posting(job, rec) == ""


# --- the report: jobwatch board-first ---------------------------------------------------------------------------------


def test_the_report_counts_the_jobs_by_what_is_known_of_their_board(web, watchlist, state, capsys):
    board(web, "umbrellacorp", posting("umbrellacorp", 7, "Platform Engineer"))
    cfg = config.load(watchlist)
    fetch_all(cfg, state)  # the board's jobs kept; the jobs below come in after the check
    listed = alert(state, "Platform Engineer", "Umbrella")
    alert(state, "Sales Lead", "Umbrella")
    alert(state, "Platform Engineer", "Hooli")
    state.set_board_lookup("piedpiper", "Pied Piper", "")
    alert(state, "Platform Engineer", "Pied Piper")
    state.set_board_lookup("vandelay", "Vandelay", "greenhouse:vandelay")
    alert(state, "Platform Engineer", "Vandelay")
    alert(state, "Platform Engineer", "Ladders")
    r = boardfirst.report(cfg, state)
    assert boardfirst.to_dict(r)["buckets"] == {"watched": 2, "known": 1, "none": 1, "unknown": 1, "agency": 1}
    assert {x.job.key: x.outcome for x in r.rows if x.bucket == "watched"}[listed] == "listed"
    assert r.count(bucket="watched", outcome="not listed") == 1
    cli.main(["--config", str(watchlist), "board-first"])
    out = capsys.readouterr().out
    assert "6 open LinkedIn/Indeed job(s) with no posting text" in out and "1 greenhouse" in out
    assert not state.find(listed)[0].description  # read-only


def test_the_report_probe_looks_live_and_writes_nothing(web, watchlist, state):
    board(web, "vandelay", posting("vandelay", 3, "Senior Platform Engineer, Infrastructure"),
          posting("vandelay", 4, "Platform Engineer"))
    cfg = config.load(watchlist)
    found = alert(state, "Senior Platform Engineer, Infrastructure", "Vandelay")
    short = alert(state, "Platform Engineer", "Vandelay")
    none = alert(state, "Platform Engineer", "Hooli")
    r = boardfirst.report(cfg, state, probe=5)
    live = {x.job.key: (x.live, x.found) for x in r.rows}
    assert live[found] == ("listed", "greenhouse:vandelay")
    assert live[short] == ("guess: short title", "greenhouse:vandelay")
    assert live[none] == ("no board", "")
    assert state.unwatched() == [] and not state.find(found)[0].description
    said = boardfirst.text(r)
    assert said.count("  not listed:") == 0 and "   1  listed:" in said and "   1  no board:" in said
    capped = boardfirst.report(cfg, state, probe=1)
    looked = {x.job.display_company for x in capped.rows if x.live != "past the cap"}
    assert capped.probed == 1 and len(looked) == 1
