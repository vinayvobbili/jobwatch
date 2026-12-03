"""Where a job came from (jobwatch/origin.py): every way it was seen, kept with the job, and said by the page, the CLI
and the MCP tools beside when it was ingested. No network: the boards are canned. Every company and job is made up."""

import json
import sqlite3
import time

import pytest

from jobwatch import alerts, cli, comps, config, origin
from jobwatch.localday import local_when
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.watch import save_job

LI = "https://www.linkedin.com/jobs/view/{}/"


@pytest.fixture
def state(tmp_path):
    store = Store(tmp_path / "state.db")
    yield store
    store.close()


def board_job(n=1, title="Platform Engineer", source="greenhouse", company="umbrellacorp", **kw):
    return Job(source=source, company=company, id=str(n), title=title, company_name="Umbrella",
               url=f"https://job-boards.greenhouse.io/{company}/jobs/{n}", **kw)


def alert_job(title="Platform Engineer", company="Umbrella", place="Boulder, CO", via="linkedin-alert", n=4100000001):
    return alerts.email_job(alerts.Alert(title, company, place, url=LI.format(n), site="linkedin", via=via))


def labels(store, key):
    job, rec = store.find(key)
    return [s["label"] for s in origin.describe(job, rec)]


def test_a_job_a_board_read_lists_came_from_that_board(state):
    state.sync("greenhouse", "umbrellacorp", [board_job()])
    job, rec = state.find("greenhouse:umbrellacorp:1")
    (only,) = origin.describe(job, rec)
    assert (only["kind"], only["label"], only["at"]) == ("board", "Greenhouse board", rec["first_seen"])


def test_an_alert_job_then_the_board_listing_it_keeps_both_sources_in_order(state):
    state.keep(board_job(), came="linkedin-alert", url=LI.format(1))
    assert labels(state, "greenhouse:umbrellacorp:1") == ["LinkedIn alert"]
    time.sleep(0.01)
    state.sync("greenhouse", "umbrellacorp", [board_job()])
    state.sync("greenhouse", "umbrellacorp", [board_job()])  # listed again: still once
    job, rec = state.find("greenhouse:umbrellacorp:1")
    first, then = origin.describe(job, rec)
    assert (first["label"], first["url"], then["label"]) == ("LinkedIn alert", LI.format(1), "Greenhouse board")
    assert first["at"] == rec["first_seen"] < then["at"]


def test_a_board_job_an_alert_names_again_keeps_the_board_first(state):
    state.sync("greenhouse", "umbrellacorp", [board_job()])
    state.saw("greenhouse:umbrellacorp:1", "indeed-alert", url="https://www.indeed.com/viewjob?jk=abc123")
    state.saw("greenhouse:umbrellacorp:1", "indeed-alert", url="https://www.indeed.com/viewjob?jk=abc123")
    assert labels(state, "greenhouse:umbrellacorp:1") == ["Greenhouse board", "Indeed alert"]


@pytest.mark.parametrize("kw, said", [
    ({"url": LI.format(7), "description": "Build things."}, "Added by link"),
    ({"url": "https://careers.initech.example/roles/7"}, "Added by link"),
    ({"description": "Build things."}, "Pasted"),
    ({}, "Added by hand")])
def test_a_job_added_by_you_says_how(state, kw, said):
    job = state.add("Initech", "Platform Engineer", **kw)
    assert labels(state, job.key) == [said]


def test_a_board_posting_added_by_its_link_says_so_and_the_board_joins_when_it_lists_it(state, web, monkeypatch):
    posting = board_job(description="Build things.")
    monkeypatch.setattr("jobwatch.sources.posting", lambda *a, **kw: posting)
    job, read = save_job(state, posting.url)
    assert read and labels(state, job.key) == ["Added by link"]
    state.sync("greenhouse", "umbrellacorp", [board_job()])
    assert labels(state, job.key) == ["Added by link", "Greenhouse board"]


@pytest.mark.parametrize("source, company, via, said", [
    ("lever", "initech", None, "Lever board"),
    ("icims", "initech", None, "iCIMS board"),
    ("hn", "whoishiring", None, "Hacker News"),
    ("vc", "jobs.acme.example", None, "VC portfolio board"),
    ("google", "google", None, "Google Careers"),
    ("sitemap", "careers.initech.example", None, "Careers site"),
    ("manual", "initech", "linkedin-alert", "LinkedIn alert"),
    ("manual", "initech", "indeed-alert", "Indeed alert"),
    ("manual", "initech", "builtin-alert", "Built In alert"),
    ("manual", "initech", "indeed-list", "Indeed list"),
    ("manual", "initech", "ladders-list", "Ladders list"),
    ("manual", "initech", "mygreenhouse-list", "MyGreenhouse list"),
    ("manual", "initech", "some-board-alert", "Some Board alert"),
    ("manual", "initech", None, "Added by you")])
def test_an_older_job_says_only_what_was_kept_about_it(source, company, via, said):
    job = Job(source=source, company=company, id="9", title="Engineer", url="")
    found = origin.describe(job, {"first_seen": "2026-09-01T10:00:00+00:00", "via": via})
    assert found[0]["label"] == said and found[0]["at"] == "2026-09-01T10:00:00+00:00"


def test_an_older_board_job_an_alert_brought_names_the_board_with_no_made_up_time():
    rec = {"first_seen": "2026-09-01T10:00:00+00:00", "via": "linkedin-alert", "alert_url": LI.format(3)}
    first, then = origin.describe(board_job(), rec)
    assert (first["label"], first["url"]) == ("LinkedIn alert", LI.format(3))
    assert (then["label"], then["at"]) == ("Greenhouse board", None)


def test_an_older_alert_job_given_the_company_link_names_that_board_too():
    job = Job(source="manual", company="umbrella", id="engineer", title="Engineer",
              url="https://job-boards.greenhouse.io/umbrellacorp/jobs/3")
    rec = {"first_seen": "2026-09-01T10:00:00+00:00", "via": "linkedin-alert", "alert_url": LI.format(3)}
    assert [s["label"] for s in origin.describe(job, rec)] == ["LinkedIn alert", "Greenhouse board"]


def test_a_state_file_opened_read_only_without_the_new_column_still_says_where_jobs_came_from(tmp_path, state):
    state.sync("greenhouse", "umbrellacorp", [board_job()])
    state.db.execute("ALTER TABLE jobs DROP COLUMN seen_from")
    state.db.execute("DROP TABLE merged_keys")
    state.db.commit()
    old = Store(tmp_path / "state.db", read_only=True)
    try:
        assert labels(old, "greenhouse:umbrellacorp:1") == ["Greenhouse board"]
        with pytest.raises(KeyError):
            old.find("manual:umbrella:nothing")
    finally:
        old.close()
    assert "seen_from" not in {r[1] for r in sqlite3.connect(tmp_path / "state.db").execute("PRAGMA table_info(jobs)")}


def test_the_line_names_every_source_and_when_it_came_in(state):
    state.keep(board_job(), came="linkedin-alert")
    state.sync("greenhouse", "umbrellacorp", [board_job()])
    job, rec = state.find("greenhouse:umbrellacorp:1")
    assert origin.line(job, rec) == "LinkedIn alert, also Greenhouse board"
    fields = origin.fields(job, rec)
    assert fields["ingested"] == rec["first_seen"] and [s["kind"] for s in fields["sources"]] == ["alert", "board"]


def test_an_alert_naming_a_tracked_job_again_adds_its_sender_once(state, tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies: [greenhouse:umbrellacorp]\nstate: state.db\ncache: cache\n")
    state.sync("greenhouse", "umbrellacorp", [board_job()])
    taker = alerts.Taker(config.load(path), state, alerts.Intake(), follow=False)
    named = alerts.Alert("Platform Engineer", "Umbrella", "Boulder, CO", url=LI.format(55), site="linkedin",
                         via="linkedin-alert")
    for _ in range(2):  # the same job in two emails of one run
        taker.take(named)
    alerts.Taker(config.load(path), state, alerts.Intake(), follow=False).take(named)  # and in a later run
    assert labels(state, "greenhouse:umbrellacorp:1") == ["Greenhouse board", "LinkedIn alert"]


def test_a_dry_run_of_an_alert_records_no_source(state, tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies: [greenhouse:umbrellacorp]\nstate: state.db\ncache: cache\n")
    state.sync("greenhouse", "umbrellacorp", [board_job()])
    taker = alerts.Taker(config.load(path), state, alerts.Intake(), follow=False, dry_run=True)
    taker.take(alerts.Alert("Platform Engineer", "Umbrella", url=LI.format(56), site="linkedin",
                            via="linkedin-alert"))
    assert labels(state, "greenhouse:umbrellacorp:1") == ["Greenhouse board"]


def test_a_job_tracked_from_an_alert_names_the_board_once_its_posting_is_found_there(state):
    kept = alert_job()
    state.keep(kept, came="linkedin-alert", url=LI.format(4100000001))
    alerts.fill_from_board(state, kept, board_job(description="Build things."))
    assert labels(state, kept.key) == ["LinkedIn alert", "Greenhouse board"]


def test_a_company_page_and_the_mcp_tools_carry_sources_and_ingested(tmp_path, monkeypatch):
    mcp_server = pytest.importorskip("jobwatch.mcp_server")
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies: [greenhouse:umbrellacorp]\nstate: state.db\ncache: cache\n")
    store = Store(config.load(path).state)
    store.keep(board_job(), came="linkedin-alert")
    seen = store.find("greenhouse:umbrellacorp:1")[1]["first_seen"]
    store.set_status(["greenhouse:umbrellacorp:1"], "queued")
    store.close()
    monkeypatch.setattr(mcp_server, "_config", lambda: config.load(path))
    for row in (mcp_server.get_job("greenhouse:umbrellacorp:1"), *mcp_server.list_jobs(None),
                *mcp_server.list_queued_jobs()):
        assert row["ingested"] == seen and [s["label"] for s in row["sources"]] == ["LinkedIn alert"]
        assert "seen_from" not in row


def test_a_comparison_row_says_where_its_job_came_from(tmp_path, state):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies: [greenhouse:umbrellacorp]\nstate: state.db\ncache: cache\n")
    state.keep(board_job(), came="linkedin-alert")
    state.set_status(["greenhouse:umbrellacorp:1"], "interviewing")
    [row] = comps.view(config.load(path), state)["opportunities"]
    assert [s["label"] for s in row["sources"]] == ["LinkedIn alert"]
    assert row["ingested"] == state.find("greenhouse:umbrellacorp:1")[1]["first_seen"]


def test_local_when_is_the_day_and_time_on_this_computer():
    stamp = "2026-11-26T15:13:00+00:00"
    from datetime import datetime
    assert local_when(stamp) == datetime.fromisoformat(stamp).astimezone().strftime("%Y-%m-%d %H:%M")
    assert local_when(None) == "" and local_when("2026-11-26") == "2026-11-26" and local_when("junk") == ""


def test_show_and_list_say_the_source_and_when_it_was_ingested(tmp_path, capsys):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies: [greenhouse:umbrellacorp]\nstate: state.db\ncache: cache\n")
    store = Store(config.load(path).state)
    store.keep(board_job(), came="linkedin-alert")
    seen = store.find("greenhouse:umbrellacorp:1")[1]["first_seen"]
    store.set_status(["greenhouse:umbrellacorp:1"], "queued")
    store.close()
    cli.main(["--config", str(path), "show", "greenhouse:umbrellacorp:1"])
    out = capsys.readouterr().out
    assert f"Seen from: LinkedIn alert · ingested {local_when(seen)}" in out
    cli.main(["--config", str(path), "list"])
    assert f"LinkedIn alert, ingested {local_when(seen)}" in capsys.readouterr().out
    cli.main(["--config", str(path), "company", "Umbrella", "--format", "json"])
    (row,) = json.loads(capsys.readouterr().out)["jobs"]
    assert row["ingested"] == seen and row["sources"][0]["label"] == "LinkedIn alert"
    cli.main(["--config", str(path), "search", "Platform", "--format", "json"])
    assert '"LinkedIn alert"' in capsys.readouterr().out
