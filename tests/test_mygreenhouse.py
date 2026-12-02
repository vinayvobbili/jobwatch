"""MyGreenhouse's Applications page (read in the person's browser) set against what jobwatch tracks: which
applications jobwatch is missing or has under another status, and adding the missing ones as applied (the day applied
worked out from the page's relative "Last week", said to be approximate). Made-up companies; no network."""

import json
from datetime import date, timedelta

import pytest

from jobwatch import cli, config, joblist, mygreenhouse
from jobwatch.store import Store

from .conftest import TOKEN, request

TODAY = date(2026, 12, 1)


def app(title, company, when="Last week", id="", **kw):
    return {"source": "mygreenhouse", "kind": "application", "id": id, "title": title, "company": company,
            "status": "Applied", "applied": when, **kw}


@pytest.fixture
def setup(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    store.add("Initech", "Staff Security Engineer", status="applied", applied="2026-11-20")
    store.add("Globex Corporation", "Detection Engineer", status="queued")
    store.add("Umbrella", "Platform Engineer", status="rejected", applied="2026-10-01")
    yield cfg, store
    store.close()


@pytest.mark.parametrize("said, day, approximate", [
    ("12 minutes ago", TODAY, False),
    ("just now", TODAY, False),
    ("1 hour ago", TODAY, False),
    ("1 day ago", TODAY - timedelta(days=1), False),
    ("Yesterday", TODAY - timedelta(days=1), False),
    ("5 days ago", TODAY - timedelta(days=5), False),
    ("Last week", TODAY - timedelta(days=7), True),
    ("2 weeks ago", TODAY - timedelta(days=14), True),
    ("Last month", TODAY - timedelta(days=30), True),
    ("1 month ago", TODAY - timedelta(days=30), True),
    ("4 months ago", TODAY - timedelta(days=120), True),
    ("1 year ago", TODAY - timedelta(days=365), True),
    ("sometime", None, True),
    ("", None, True),
])
def test_the_day_applied_from_what_the_page_says(said, day, approximate):
    got = mygreenhouse.applied_day(said, TODAY)
    assert got == ((day.isoformat() if day else None), approximate)


PAGE_TEXT = """Applications
2 active applications
Active
Inactive

Staff Security Engineer [Remote-US]

Initech

Applied · 1 day ago

Detection Engineer

Globex Corporation

Applied · Last week

Something else, not a card
"""


def test_the_pages_text_alone_reads_as_the_applications():
    """An assistant that can only read the page's text (not run the extractor) gives it to --applications-text."""
    got = mygreenhouse.records_from_text(PAGE_TEXT)
    assert got == [
        {"source": "mygreenhouse", "kind": "application", "id": "", "title": "Staff Security Engineer [Remote-US]",
         "company": "Initech", "status": "Applied", "applied": "1 day ago", "active": True, "dream": False},
        {"source": "mygreenhouse", "kind": "application", "id": "", "title": "Detection Engineer",
         "company": "Globex Corporation", "status": "Applied", "applied": "Last week", "active": True, "dream": False}]
    assert mygreenhouse.records_from_text("nothing here") == []


def test_applications_read_from_text_have_no_ids_and_none_is_dropped(setup):
    cfg, store = setup
    recs = joblist.records(mygreenhouse.records_from_text(PAGE_TEXT))
    assert len(recs) == 2
    r = mygreenhouse.reconcile(cfg, store, recs, TODAY)
    assert [row.outcome for row in r.rows] == ["same", "other"]


def test_records_keep_the_applications_apart_from_the_jobs():
    got = joblist.records([
        app("Staff Engineer", "Initech", id="104", dream=True),
        app("Staff Engineer", "Initech", id="104"),  # listed twice by the page's lazy loading
        {"source": "mygreenhouse", "id": "700", "board": "globex", "title": "Analyst", "company": "Globex"}])
    assert [(r.kind, r.id) for r in got] == [("application", "104"), ("", "700")]
    assert got[0].status == "Applied" and got[0].applied == "Last week" and got[0].dream
    assert got[1].url == "https://job-boards.greenhouse.io/globex/jobs/700"  # a job is the board's own posting


def test_each_application_is_the_same_other_missing_or_a_repeat(setup):
    cfg, store = setup
    apps = joblist.records([
        app("Staff Security Engineer", "Initech", "2 weeks ago"),                 # tracked, applied
        app("Detection Engineer", "Globex Corporation"),                          # tracked, only queued
        app("Platform Engineer", "Umbrella"),                                     # tracked, but rejected here
        app("Principal Engineer", "Hooli", "1 month ago", id="31"),               # not tracked
        app("Principal Engineer", "Hooli", "1 month ago", id="32"),               # the same role again
    ])
    r = mygreenhouse.reconcile(cfg, store, apps, TODAY)
    assert [row.outcome for row in r.rows] == ["same", "other", "other", "missing", "repeated"]
    same, queued, rejected, missing, again = r.rows
    assert same.key.startswith("manual:initech") and same.status == "applied" and same.jobwatch_day == "2026-11-20"
    assert (queued.status, rejected.status) == ("queued", "rejected")
    assert missing.key == "" and missing.applied_on == "2026-11-01" and missing.approximate
    assert again.key == ""  # counted with the first, not a second missing one
    c = r.counts()
    assert (c["seen"], c["same"], c["other"], c["missing"], c["added"], c["repeated"]) == (5, 1, 2, 1, 0, 1)
    # a report only: nothing was added or changed
    assert store.find(queued.key)[1]["status"] == "queued"
    assert len(list(store.iter_jobs())) == 3


def test_the_missing_ones_are_added_as_applied_with_an_approximate_day_and_said_so(setup):
    cfg, store = setup
    apps = joblist.records([app("Principal Engineer", "Hooli", "1 month ago", id="31"),
                            app("Staff Engineer", "Soylent", "12 minutes ago", id="32"),
                            app("Senior Engineer", "Vandelay", "a while", id="33")])
    r = mygreenhouse.reconcile(cfg, store, apps, TODAY, add=True)
    hooli, soylent, vandelay = r.rows
    assert [row.outcome for row in r.rows] == ["added", "added", "missing"]
    job, rec = store.find(hooli.key)
    assert (job.display_company, job.title, rec["status"], rec["applied_at"]) == (
        "Hooli", "Principal Engineer", "applied", "2026-11-01")
    assert rec["via"] == "mygreenhouse-applications"
    assert "Applied · 1 month ago" in rec["note"] and "approximate" in rec["note"]
    assert "https://my.greenhouse.io/applications/31" in rec["note"]
    exact = store.find(soylent.key)[1]
    assert exact["applied_at"] == "2026-12-01" and "approximate" not in exact["note"]
    # no day to put: it isn't added (a status of applied would be dated today, which it was not)
    assert vandelay.key == "" and "no day" in vandelay.why
    assert r.counts()["added"] == 2 and r.counts()["missing"] == 1
    # read again: now the same
    again = mygreenhouse.reconcile(cfg, store, joblist.records([app("Principal Engineer", "Hooli", id="31")]), TODAY)
    assert again.rows[0].outcome == "same"


def test_an_inactive_application_is_the_same_when_jobwatch_has_it_over(setup):
    cfg, store = setup
    apps = joblist.records([app("Platform Engineer", "Umbrella", status="Not selected", active=False),
                            app("Staff Security Engineer", "Initech", status="Not selected", active=False)])
    r = mygreenhouse.reconcile(cfg, store, apps, TODAY)
    assert [row.outcome for row in r.rows] == ["same", "other"]  # Initech is still applied here


def test_the_text_lists_what_is_missing_and_what_has_another_status(setup):
    cfg, store = setup
    r = mygreenhouse.reconcile(cfg, store, joblist.records([
        app("Detection Engineer", "Globex Corporation", "Last week"),
        app("Principal Engineer", "Hooli", "1 month ago")]), TODAY)
    text = "\n".join(mygreenhouse.summary(r))
    assert "MyGreenhouse applications: 2 on the page, 0 same in jobwatch, 1 with another status, 1 missing" in text
    assert "Missing from jobwatch (--add-applications adds them as applied):" in text
    assert "Hooli: Principal Engineer (applied 1 month ago, about 2026-11-01)" in text
    assert "Another status in jobwatch:" in text
    assert "Globex Corporation: Detection Engineer (applied Last week; jobwatch: queued)" in text


def test_the_command_reports_the_applications_and_adds_them_on_request(setup, watchlist, tmp_path, capsys):
    _, store = setup
    store.close()
    path = tmp_path / "apps.json"
    path.write_text(json.dumps([app("Principal Engineer", "Hooli", "1 month ago", id="31")]))
    cli.main(["-c", str(watchlist), "import-list", str(path)])
    out = capsys.readouterr().out
    assert "1 missing" in out and "Hooli: Principal Engineer" in out and "No jobs in the list" not in out
    cli.main(["-c", str(watchlist), "import-list", str(path), "--add-applications"])
    assert "1 added as applied" in capsys.readouterr().out
    cli.main(["-c", str(watchlist), "import-list", str(path), "--add-applications"])
    assert "1 on the page, 1 same" in capsys.readouterr().out
    cli.main(["-c", str(watchlist), "import-list", str(path), "--dry-run", "--add-applications"])
    assert "nothing recorded" in capsys.readouterr().out.lower()
    store2 = Store(config.load(watchlist).state)
    try:
        assert len([j for j, _ in store2.iter_jobs() if j.company == "hooli"]) == 1
    finally:
        store2.close()


def test_the_assistants_tool_reports_the_applications_and_adds_them_only_when_asked(setup, monkeypatch):
    from jobwatch import mcp_server

    cfg, store = setup
    monkeypatch.setattr(mcp_server, "_open", lambda: (cfg, store))
    monkeypatch.setattr(store, "close", lambda: None)
    records = [app("Principal Engineer", "Hooli", "2 weeks ago", id="31")]
    got = mcp_server.import_job_list(records)
    assert got["applications"]["counts"]["missing"] == 1 and got["applications"]["added"] == []
    got = mcp_server.import_job_list(records, add_applications=True)
    assert got["applications"]["counts"]["added"] == 1 and got["applications"]["added"][0]["key"]


def test_the_extension_reads_the_applications_and_adds_the_missing_ones_on_a_click(server):
    token = json.loads(request(server, "GET", "/api/extension", headers={"X-Jobwatch-Token": TOKEN})[1])["token"]
    ok = {"X-Jobwatch-Extension": token}
    features = json.loads(request(server, "GET", "/ext/ping", headers=ok)[1])["features"]
    assert "list-mygreenhouse" in features
    status, data = request(server, "POST", "/ext/import-list",
                           {"records": [app("Principal Engineer", "Hooli", "1 month ago", id="31")]}, headers=ok)
    got = json.loads(data)
    assert status == 200 and got["applications"]["counts"]["missing"] == 1
    missing = got["applications"]["missing"]
    assert missing[0]["company"] == "Hooli" and missing[0]["applied_on"] and missing[0]["approximate"]
    assert request(server, "POST", "/ext/add-applications", {"applications": missing})[0] == 403
    status, data = request(server, "POST", "/ext/add-applications", {"applications": missing}, headers=ok)
    added = json.loads(data)
    assert status == 200 and [a["company"] for a in added["added"]] == ["Hooli"]
    status, data = request(server, "POST", "/ext/add-applications", {"applications": missing}, headers=ok)
    again = json.loads(data)  # a second click adds nothing: it is tracked now
    assert again["added"] == [] and len(again["skipped"]) == 1
    assert request(server, "POST", "/ext/add-applications", {"applications": "nope"}, headers=ok)[0] == 400


def test_a_longer_company_name_is_the_same_company_for_an_application_with_the_same_title(setup):
    """MyGreenhouse's card says "Initech United" for the company tracked as Initech: not a second application."""
    cfg, store = setup
    apps = joblist.records([
        app("Staff Security Engineer", "Initech United", "31 minutes ago"),  # Initech, under its longer name
        app("Detection Engineer", "Globex", "Last week"),                    # Globex Corporation, under a shorter one
        app("Platform Engineer", "Umbrella Pharma", "Last week"),            # Umbrella, rejected there
        app("Chief Engineer", "Initech United", "Last week"),                # another title: still missing
        app("Staff Security Engineer", "Hooli United", "Last week")])        # another company: still missing
    r = mygreenhouse.reconcile(cfg, store, apps, TODAY)
    assert [row.outcome for row in r.rows] == ["same", "other", "other", "missing", "missing"]
    assert r.rows[0].key.startswith("manual:initech:") and r.rows[1].key.startswith("manual:globex")
    assert r.rows[3].key == "" and "2 missing" in "\n".join(mygreenhouse.summary(r))


def test_an_application_under_a_longer_company_name_is_not_added_a_second_time(setup):
    cfg, store = setup
    before = len(list(store.iter_jobs()))
    r = mygreenhouse.reconcile(cfg, store, joblist.records([app("Staff Security Engineer", "Initech United")]),
                               TODAY, add=True)
    assert r.rows[0].outcome == "same" and len(list(store.iter_jobs())) == before
    got = mygreenhouse.add_missing(cfg, store, [{"company": "Initech United", "title": "Staff Security Engineer",
                                                 "applied_on": "2026-12-01"}], TODAY)
    assert got["added"] == [] and "already tracked" in got["skipped"][0]["why"]
