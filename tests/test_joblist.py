"""import-list: the jobs on a LinkedIn or Indeed list page (read in the person's browser) counted against what's
tracked, the rest tracked from the company's own board, coverage kept per site. No network: boards are canned (the
`web` fixture), and linkedin.com and indeed.com are never asked for anything."""

import json
from dataclasses import replace
from datetime import UTC

import pytest

from jobwatch import cli, config, joblist, repostsites, suggest
from jobwatch.store import Store
from jobwatch.watch import fetch_all

from .conftest import TOKEN, request


def hooli_board(web, *titles):
    web.responses["https://boards-api.greenhouse.io/v1/boards/hooli/jobs?content=true"] = {"jobs": [
        {"id": 500 + i, "title": t, "company_name": "Hooli", "content": "&lt;p&gt;Build things.&lt;/p&gt;",
         "absolute_url": f"https://job-boards.greenhouse.io/hooli/jobs/{500 + i}",
         "location": {"name": "Remote, United States"}, "offices": [], "metadata": [], "departments": []}
        for i, t in enumerate(titles)]}


def rec(title, company, location="United States (Remote)", id="", source="linkedin", **kw):
    return {"source": source, "id": id, "title": title, "company": company, "location": location, **kw}


@pytest.fixture
def setup(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    fetch_all(cfg, store)  # the watched boards first: Acme's roles are tracked
    hooli_board(web, "Platform Engineer")
    yield cfg, store
    store.close()


LIST = [
    rec("Sr. Software Engineer - Platform (Verified job)", "Acme, Inc.", id="4100000001"),  # Acme's, as it names it
    rec("Platform Engineer", "Hooli", id="4100000002", pay="$120K/yr - $180K/yr"),
    rec("Detection Engineer", "Vandelay Industries", id="4100000003"),                     # no board anywhere
    rec("Data Analyst", "Hooli", "London, UK", id="4100000004"),                            # not on Hooli's board
]


def test_tracked_added_and_unplaced(setup):
    cfg, store = setup
    r = joblist.take(cfg, store, joblist.records(LIST))
    got = {s.record.id: s for s in r.seen}
    assert got["4100000001"].outcome == "tracked" and got["4100000001"].key == "greenhouse:acme:101"
    added = got["4100000002"]
    assert added.outcome == "added" and added.key == "greenhouse:hooli:500" and added.board == "greenhouse:hooli"
    _, record = store.find(added.key)
    assert record["status"] == "new" and record["via"] == "linkedin-list"
    assert "From a LinkedIn job list: https://www.linkedin.com/jobs/view/4100000002/" in record["note"]
    assert got["4100000003"].outcome == "unplaced" and got["4100000003"].why == "no board found under its name"
    assert got["4100000004"].outcome == "unplaced" and got["4100000004"].why == "not on its board"
    assert got["4100000004"].board == "greenhouse:hooli"
    # Unplaced jobs are tracked from the list, with their link on the site, for the backfill to find later
    kept, rec_ = store.find(got["4100000003"].key)
    assert kept.url == "https://www.linkedin.com/jobs/view/4100000003/" and rec_["via"] == "linkedin-list"
    assert got["4100000003"].key in {j.key for j, _ in store.textless_alert_jobs()}
    c = r.counts("linkedin")
    assert (c["seen"], c["tracked"], c["added"], c["unplaced"], c["coverage"]) == (4, 1, 1, 2, 0.25)
    text = joblist.summary(r)
    assert "LinkedIn: seen 4 job(s), 1 already tracked, 1 added" in text and "Coverage: 25%" in text
    assert "Vandelay Industries: Detection Engineer (United States (Remote))  no board found" in text


def test_with_two_boards_under_the_name_the_job_goes_on_the_one_that_lists_it(setup, web):
    """"Hooli" finds greenhouse:hooli and greenhouse:hoolisecurity: each job is placed on the board with its title,
    never on the first one found."""
    cfg, store = setup
    web.responses["https://boards-api.greenhouse.io/v1/boards/hoolisecurity/jobs?content=true"] = {"jobs": [
        {"id": 900, "title": "Security Engineer", "company_name": "Hooli Security", "content": "&lt;p&gt;x&lt;/p&gt;",
         "absolute_url": "https://job-boards.greenhouse.io/hoolisecurity/jobs/900", "location": {"name": "Remote"},
         "offices": [], "metadata": [], "departments": []}]}
    r = joblist.take(cfg, store, joblist.records([rec("Security Engineer", "Hooli", id="4100000011"),
                                                  rec("Platform Engineer", "Hooli", id="4100000012")]))
    assert [(s.outcome, s.key) for s in r.seen] == [("added", "greenhouse:hoolisecurity:900"),
                                                    ("added", "greenhouse:hooli:500")]


def test_the_filters_decide_the_digest_not_what_is_tracked(setup, web):
    cfg, store = setup
    hooli_board(web, "Contract Platform Engineer")  # the watchlist leaves contract roles out
    r = joblist.take(cfg, store, joblist.records([rec("Contract Platform Engineer", "Hooli", id="4100000009")]))
    assert r.seen[0].outcome == "added" and r.seen[0].filtered
    assert store.find(r.seen[0].key)[1]["status"] == "new"


def test_companies_seen_count_toward_watching_their_boards(setup):
    cfg, store = setup
    joblist.take(cfg, store, joblist.records(LIST))
    names = {row["company"] for row in store.unwatched()}
    assert {"hooli", "vandelayindustries"} <= names and "acme" not in names  # Acme's board is watched
    hooli = next(s for s in suggest.suggestions(cfg, store, limit=0) if s.company == "hooli")
    assert hooli.entry == "greenhouse:hooli" and hooli.found_by == "posting"


def test_a_list_seen_again_counts_earlier_imports_apart(setup):
    cfg, store = setup
    joblist.take(cfg, store, joblist.records(LIST))
    r = joblist.take(cfg, store, joblist.records(LIST))
    assert [s.outcome for s in r.seen] == ["tracked", "earlier", "earlier", "earlier"]
    # jobwatch's own share, not lifted by what the first import added: the same 1 of 4
    assert r.counts()["coverage"] == 0.25 and r.counts()["note"] == "Same list as before: nothing new"
    assert "Same list as before: nothing new." in joblist.summary(r)
    assert joblist.take(cfg, store, joblist.records(LIST[:1])).counts()["note"] is None
    runs = joblist.history(cfg)
    assert [h["coverage"] for h in runs[:2]] == [0.25, 0.25] and runs[0]["unplaced_jobs"][0]["company"] == \
        "Vandelay Industries"
    assert "LinkedIn, all runs: 33% of 9 job(s) were found by jobwatch itself" in joblist.history_text(runs)


@pytest.mark.parametrize("raw, clean", [
    ("Principal, Initech Automation - Remote: Selected, Principal, Initech Automation - Remote",
     "Principal, Initech Automation - Remote"),
    ("Platform Engineer: Selected, Platform Engineer with verification", "Platform Engineer"),
    ("Selected, Platform Engineer", "Platform Engineer"),
    ("Platform Engineer Platform Engineer", "Platform Engineer"),
    ("Platform Engineer: Platform Engineer (Verified job)", "Platform Engineer"),
    ("Platform Engineer with verification", "Platform Engineer"),
    ("Senior Data Engineer, Data Platform", "Senior Data Engineer, Data Platform"),
])
def test_clean_title_drops_linkedins_screen_reader_text(raw, clean):
    assert joblist.clean_title(raw) == clean
    assert joblist.records([rec(raw, "Initech")])[0].title == clean


def test_a_selected_cards_title_still_matches_the_tracked_job(setup):
    cfg, store = setup
    junk = "Sr. Software Engineer - Platform: Selected, Sr. Software Engineer - Platform"
    r = joblist.take(cfg, store, joblist.records([rec(junk, "Acme, Inc.", id="4100000001")]))
    assert [(s.outcome, s.key) for s in r.seen] == [("tracked", "greenhouse:acme:101")]


def test_a_job_kept_as_listed_moves_onto_its_board_when_a_later_import_finds_it(setup, web):
    """"Data Analyst" isn't on Hooli's board the first time; once it is (or the matching is looser), importing the
    list again gives the tracked entry the board's posting, without a second entry."""
    cfg, store = setup
    first = joblist.take(cfg, store, joblist.records(LIST))
    key = next(s.key for s in first.seen if s.record.id == "4100000004")
    assert not store.find(key)[0].description
    hooli_board(web, "Platform Engineer", "Data Analyst")
    dry = joblist.take(cfg, store, joblist.records(LIST), dry_run=True)
    assert dry.counts()["upgraded"] == 1 and not store.find(key)[0].description
    assert "1 job(s) an earlier import kept as listed would be moved" in joblist.summary(dry)
    before = len(list(store.jobs(include_closed=True)))
    r = joblist.take(cfg, store, joblist.records(LIST))
    mine = next(s for s in r.seen if s.record.id == "4100000004")
    assert mine.outcome == "earlier" and mine.upgraded and mine.board == "greenhouse:hooli"
    kept, record = store.find(key)
    assert kept.description == "Build things." and "greenhouse" in kept.url and record["via"] == "linkedin-list"
    assert len(list(store.jobs(include_closed=True))) == before
    # the one with no board anywhere is still said to be unplaced
    assert "Vandelay Industries: Detection Engineer  no board found" in joblist.summary(r)


def test_a_dry_run_records_nothing(setup):
    cfg, store = setup
    r = joblist.take(cfg, store, joblist.records(LIST), dry_run=True)
    assert r.counts()["added"] == 1 and "would be added" in joblist.summary(r)
    assert not store.has("greenhouse:hooli:500") and joblist.history(cfg) == []


def test_coverage_is_per_site(setup):
    cfg, store = setup
    r = joblist.take(cfg, store, joblist.records([
        LIST[0], rec("Platform Engineer", "Hooli", "Remote", id="a1b2c3d4e5f60001", source="indeed")]))
    assert r.counts("linkedin")["coverage"] == 1.0 and r.counts("indeed")["coverage"] == 0.0  # no earlier import
    assert set(r.to_dict()["by_source"]) == {"linkedin", "indeed"}
    assert store.find("greenhouse:hooli:500")[1]["via"] == "indeed-list"
    assert [h["source"] for h in joblist.history(cfg)] == ["linkedin", "indeed"]
    assert [h["source"] for h in joblist.history(cfg, "indeed")] == ["indeed"]
    text = joblist.history_text(joblist.history(cfg))
    assert "LinkedIn, all runs: 100% of 1 job(s)" in text and "Indeed, all runs: 0% of 1 job(s)" in text


def test_an_indeed_job_is_never_read_from_indeed(setup, web):
    cfg, store = setup
    r = joblist.take(cfg, store, joblist.records([rec("Detection Engineer", "Vandelay", id="a1b2c3d4e5f60002",
                                                      source="indeed")]))
    assert r.seen[0].outcome == "unplaced"
    assert store.find(r.seen[0].key)[0].url == "https://www.indeed.com/viewjob?jk=a1b2c3d4e5f60002"
    assert not [u for u in web.calls if "indeed.com" in u or "linkedin.com" in u]


LADDERS = "https://www.theladders.com/job/{}_{}"


def ladders(title, company, id, slug, **kw):
    return rec(title, company, id=id, source="ladders", url=LADDERS.format(slug, id), **kw)


def test_a_ladders_job_is_found_on_the_companys_board_and_ladders_is_only_a_note(setup, web):
    cfg, store = setup
    r = joblist.take(cfg, store, joblist.records([
        ladders("Platform Engineer", "Hooli", "90000002", "platform-engineer-hooli-remote", pay="$150K — $190K")]))
    s = r.seen[0]
    assert s.outcome == "added" and s.key == "greenhouse:hooli:500"
    job, record = store.find(s.key)
    assert job.url == "https://job-boards.greenhouse.io/hooli/jobs/500"  # the company's own posting, not Ladders'
    assert record["via"] == "ladders-list"
    assert f"{LADDERS.format('platform-engineer-hooli-remote', '90000002')} (a reference only)" in record["note"]
    assert "Apply on the company's own board posting" in record["note"]
    assert "never through the aggregator" in record["note"]
    assert not [u for u in web.calls if "theladders.com" in u]
    assert "Ladders: seen 1 job(s)" in joblist.summary(r)


def test_a_ladders_job_not_found_on_a_board_has_no_ladders_link_and_says_to_apply_on_the_companys_site(setup):
    cfg, store = setup
    got = joblist.records([ladders("Detection Engineer", "Vandelay Industries", "90000003", "detection-engineer-vandel",
                                   pay="$130K — $180K", location="United States (Remote in United States)")])
    r = joblist.take(cfg, store, got)
    s = r.seen[0]
    assert s.outcome == "unplaced" and s.why == "no board found under its name"
    job, record = store.find(s.key)
    assert job.url == "" and job.remote and record["via"] == "ladders-list"
    assert job.salary_min is None  # Ladders' pay is its own estimate: in the note, not the job's pay
    assert "Apply on the company's own site" in record["note"] and "never through the aggregator" in record["note"]
    assert "Its pay estimate (not the employer's): $130K — $180K." in record["note"]
    assert LADDERS.format("detection-engineer-vandel", "90000003") in record["note"]
    assert s.key in {j.key for j, _ in store.textless_alert_jobs()}  # the backfill keeps looking on its board
    # The card's title still has an address to open: the list page, read back from the note
    from jobwatch import boardfirst
    assert boardfirst.alert_link(record) == LADDERS.format("detection-engineer-vandel", "90000003")
    # Read again: the same job by its company and title, not a second one
    again = joblist.take(cfg, store, got)
    assert [s.outcome for s in again.seen] == ["earlier"] and again.seen[0].key == s.key
    assert joblist.history(cfg, "ladders")[0]["unplaced"] == 1


def test_a_job_sites_name_as_the_company_is_a_repost_with_no_board_looked_for(setup, web, monkeypatch):
    cfg, store = setup
    cfg = replace(cfg, llm=replace(cfg.llm, order=("claude",)))
    asked = []
    monkeypatch.setattr(repostsites, "ask", lambda cfg, prompt: asked.append(prompt) or '{"sites": [1]}')
    got = joblist.records([rec("Detection Engineer", "Umbrella Job Board", id="1"),  # the model's to tell
                           rec("Security Engineer", "Jobgether", id="2"),            # known
                           rec("Data Engineer", "Vandelay Industries", id="3")])
    r = joblist.take(cfg, store, got)
    assert [s.outcome for s in r.seen] == ["repost", "repost", "unplaced"]
    assert "Jobgether" not in asked[0] and not [u for u in web.calls if "jobgether" in u or "umbrella" in u.lower()]
    assert "Reposted by Jobgether" in store.find(r.seen[1].key)[1]["note"]
    assert [j["company"] for j in joblist.unplaced(cfg, store)] == ["Vandelay Industries"]
    offered = suggest.suggestions(cfg, store, look=True)
    assert not {s.name for s in offered} & {"Jobgether", "Umbrella Job Board"}
    assert not [u for u in web.calls if "jobgether" in u or "umbrella" in u.lower()]
    again = joblist.take(cfg, store, got)  # each name is judged once, and no board is looked for on a second read
    assert [s.outcome for s in again.seen] == ["earlier"] * 3 and len(asked) == 1


def test_ladders_jobs_with_no_link_are_told_apart_by_company_and_title(setup):
    cfg, store = setup
    r = joblist.take(cfg, store, joblist.records([
        rec("Detection Engineer", "Vandelay", id="90000003", source="ladders"),
        rec("Security Engineer", "Globex", id="90000004", source="ladders"),
        rec("Detection Engineer", "Vandelay", id="90000009", source="ladders")]))
    assert [s.outcome for s in r.seen] == ["unplaced", "unplaced", "repeated"]
    note = store.find(r.seen[0].key)[1]["note"]
    assert "(a reference only)" in note and "theladders" not in note


def test_a_ladders_record_keeps_only_a_ladders_job_page_without_its_query():
    got = joblist.records([
        {"source": "ladders", "id": "9", "title": "A", "company": "B", "url": LADDERS.format("a-b", "9") + "?ref=x"},
        {"source": "ladders", "id": "8", "title": "A", "company": "B", "url": "https://evil.example/job/a_8"},
        {"source": "indeed", "id": "7", "title": "A", "company": "B", "url": LADDERS.format("a-b", "7")}])
    assert [r.link for r in got] == [LADDERS.format("a-b", "9"), "", ""]
    assert got[0].url == LADDERS.format("a-b", "9") and got[1].url == "" and got[2].url.startswith("https://www.indeed")
    assert got[0].to_dict()["url"] == got[0].link and "url" not in got[1].to_dict()


def test_records_from_the_extractor():
    got = joblist.records(json.dumps({"records": [
        {"linkedin_id": "4100000001", "title": "Platform Engineer  (Verified job)", "company": " Initech "},
        {"linkedin_id": "4100000001", "title": "Platform Engineer", "company": "Initech"},  # twice on the page
        {"source": "indeed", "id": "a1b2c3", "title": "Analyst", "company": "Globex", "pay": "$60 an hour"},
        {"title": "No company"}, "not a record"]}))
    assert [(r.source, r.id, r.title, r.company) for r in got] == [
        ("linkedin", "4100000001", "Platform Engineer", "Initech"), ("indeed", "a1b2c3", "Analyst", "Globex")]
    assert got[1].url == "https://www.indeed.com/viewjob?jk=a1b2c3"
    with pytest.raises(ValueError, match="list of job records"):
        joblist.records('{"x": 1}')
    with pytest.raises(ValueError, match="source"):
        joblist.records([{"source": "https://evil", "title": "A", "company": "B"}])


def test_the_cli(setup, watchlist, tmp_path, capsys):
    cli.main(["import-list", "--script"])
    assert "JWList" in capsys.readouterr().out
    path = tmp_path / "list.json"
    path.write_text(json.dumps(LIST))
    cli.main(["-c", str(watchlist), "import-list", str(path)])
    assert "Coverage: 25%" in capsys.readouterr().out
    cli.main(["-c", str(watchlist), "import-list", "--history"])
    assert "LinkedIn, last 7 days: 25% of 4 job(s)" in capsys.readouterr().out


def test_the_extension_imports_a_list_with_its_token(server, web):
    hooli_board(web, "Platform Engineer")
    token = json.loads(request(server, "GET", "/api/extension", headers={"X-Jobwatch-Token": TOKEN})[1])["token"]
    ok = {"X-Jobwatch-Extension": token}
    features = json.loads(request(server, "GET", "/ext/ping", headers=ok)[1])["features"]
    assert "import-list" in features and "list-ladders" in features  # the Ladders button needs the second
    body = {"records": LIST[1:3]}
    assert request(server, "POST", "/ext/import-list", body)[0] == 403
    status, data = request(server, "POST", "/ext/import-list", body, headers=ok)
    got = json.loads(data)
    assert status == 200 and got["by_source"]["linkedin"]["added"] == 1
    assert [j["company"] for j in got["unplaced"]] == ["Vandelay Industries"] and "Coverage: 0%" in got["summary"]
    status, data = request(server, "POST", "/ext/import-list", {"records": "nope"}, headers=ok)
    assert status == 400


def test_history_shows_local_time_and_reads_old_rows(monkeypatch):
    import time
    from datetime import datetime
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        row = {"source": "linkedin", "seen": 3, "tracked": 2, "earlier": 0, "added": 1, "unplaced": 0,
               "coverage": 0.67}
        runs = [{"at": "2026-11-12T22:35:10+00:00", **row}, {"at": "2026-11-12T22:35:10", **row}]
        text = joblist.history_text(runs, now=datetime(2026, 11, 13, tzinfo=UTC))
        assert text.count("2026-11-12 17:35") == 2 and "22:35" not in text
    finally:
        monkeypatch.undo()
        time.tzset()


def test_two_lists_import_at_once_from_two_tabs(setup):
    """The extension reads a LinkedIn list and an Indeed list in two tabs at once: each request has its own store
    connection, and both finish with the shared job tracked once and a history line each."""
    from concurrent.futures import ThreadPoolExecutor
    cfg, _ = setup
    linkedin = joblist.records([rec("Platform Engineer", "Hooli", id="4100000002"),
                                rec("Detection Engineer", "Vandelay Industries", id="4100000003")])
    indeed = joblist.records([rec("Platform Engineer", "Hooli", id="a1b2c3d4e5f60002", source="indeed"),
                              rec("Data Analyst", "Initech", id="a1b2c3d4e5f60005", source="indeed")])

    def run(recs):
        store = Store(cfg.state)
        try:
            return joblist.take(cfg, store, recs)
        finally:
            store.close()

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(run, [linkedin, indeed]))
    assert all(len(r.seen) == 2 for r in results)
    assert {h["source"] for h in joblist.history(cfg)} == {"linkedin", "indeed"}
    store = Store(cfg.state)
    try:
        assert len([j for j, _ in store.jobs() if j.company == "hooli" and j.title == "Platform Engineer"]) == 1
    finally:
        store.close()


def test_a_board_lookup_that_never_answers_doesnt_hold_the_import_forever(setup, monkeypatch):
    """The lookups have a budget: companies still being looked for when it runs out are tracked from the list
    ("lookup ran out of time"), the import finishes, and its summary says so (11/17: a 250-job import sat for
    minutes with nothing to show for it)."""
    import threading

    from jobwatch import alerts
    cfg, store = setup
    release = threading.Event()
    real = alerts._Resolver.company_boards

    def stuck(self, company):
        if company == "Vandelay Industries" and threading.current_thread() is not threading.main_thread():
            release.wait(30)  # in the lookup pool only: it must not be asked again, one by one, afterwards
        return real(self, company)
    monkeypatch.setattr(alerts._Resolver, "company_boards", stuck)
    try:
        # 3s, not less: Hooli's lookup shares the budget, and a loaded CI runner once took over 0.3s for it
        r = joblist.take(cfg, store, joblist.records(LIST), budget=3)
    finally:
        release.set()
    got = {s.record.id: s for s in r.seen}
    assert got["4100000002"].outcome == "added"  # Hooli's board was found in time
    assert got["4100000003"].outcome == "unplaced" and got["4100000003"].why == "lookup ran out of time"
    assert r.cut == 1 and "1 company's board lookup ran out of time" in joblist.summary(r)


def test_a_slow_import_doesnt_block_a_save_or_a_check(server, web, monkeypatch):
    """The import takes no app-wide lock: while one is mid-lookup, a check and a settings read still go through."""
    import threading

    from jobwatch import alerts
    token = json.loads(request(server, "GET", "/api/extension", headers={"X-Jobwatch-Token": TOKEN})[1])["token"]
    ok = {"X-Jobwatch-Extension": token}
    started, release = threading.Event(), threading.Event()
    real = alerts._Resolver.company_boards

    def stuck(self, company):
        started.set()
        release.wait(20)
        return real(self, company)
    monkeypatch.setattr(alerts._Resolver, "company_boards", stuck)
    done, results = [], []
    t = threading.Thread(target=lambda: done.append(
        request(server, "POST", "/ext/import-list", {"records": LIST[2:3]}, headers=ok)))
    t.start()
    try:
        assert started.wait(10)
        for method, path, body in (("POST", "/api/fetch", {}), ("GET", "/api/settings", None)):
            th = threading.Thread(target=lambda m=method, p=path, b=body: results.append(
                request(server, m, p, b, headers={"X-Jobwatch-Token": TOKEN})[0]))
            th.start()
            th.join(15)
            assert not th.is_alive(), f"{path} waited on the import"
        assert results == [200, 200]
    finally:
        release.set()
        t.join(15)
    assert done and done[0][0] == 200


def test_a_long_list_is_answered_at_once_and_followed_and_never_taken_in_twice(server, web, monkeypatch):
    """Looking for each job's board outlasted the extension's wait, which then said the import had failed: the answer
    is now the run, asked after until it is done. The same list sent again meanwhile joins that run."""
    import threading

    from jobwatch import alerts
    token = json.loads(request(server, "GET", "/api/extension", headers={"X-Jobwatch-Token": TOKEN})[1])["token"]
    ok = {"X-Jobwatch-Extension": token}
    release = threading.Event()
    real = alerts._Resolver.company_boards

    def stuck(self, company):
        release.wait(30)
        return real(self, company)
    monkeypatch.setattr(alerts._Resolver, "company_boards", stuck)

    def send(records):
        status, data = request(server, "POST", "/ext/import-list", {"records": records, "background": True}, headers=ok)
        assert status == 200
        return json.loads(data)

    def ask(run):
        return json.loads(request(server, "GET", f"/ext/import-status?run={run}", headers=ok)[1])
    try:
        first = send(LIST)  # answered while every lookup is stuck
        assert first["state"] == "running"
        assert send(LIST)["run"] == first["run"] and send(LIST[2:])["run"] == first["run"]
        assert ask(first["run"])["state"] == "running"
    finally:
        release.set()
    waited = json.loads(request(server, "POST", "/ext/import-list", {"records": LIST}, headers=ok)[1])
    assert waited["seen"] == 4  # an older extension's call still waits for the result itself
    done = ask(first["run"])
    assert done["state"] == "done" and done["result"]["seen"] == 4 and done["result"]["added"]
    assert "jobwatch restarted" in ask("gone")["error"]
    assert request(server, "GET", f"/ext/import-status?run={first['run']}")[0] == 403


def test_a_list_import_that_fails_says_why(server, web, monkeypatch):
    import threading
    token = json.loads(request(server, "GET", "/api/extension", headers={"X-Jobwatch-Token": TOKEN})[1])["token"]
    ok = {"X-Jobwatch-Extension": token}

    def broken(*a, **kw):
        raise OSError("the disk is full")
    monkeypatch.setattr(joblist, "take", broken)
    run = json.loads(request(server, "POST", "/ext/import-list", {"records": LIST, "background": True}, headers=ok)[1])
    for t in threading.enumerate():
        if t.name == "jobwatch-list-import":
            t.join(10)
    got = json.loads(request(server, "GET", f"/ext/import-status?run={run['run']}", headers=ok)[1])
    assert got["state"] == "error" and "the disk is full" in got["error"]


def mygreenhouse(title, company, board, id, **kw):
    return rec(title, company, "Remote; Boulder, CO", id=id, source="mygreenhouse", board=board,
               posted="2 weeks ago", **kw)


def test_a_mygreenhouse_job_is_the_boards_own_posting_and_an_unwatched_board_is_offered(setup, web):
    """MyGreenhouse lists the jobs of every Greenhouse board, each linked as /jobs/<board>/<id>: the job is read from
    that posting, watched board or not; a board that isn't watched becomes a suggestion, and the result names it."""
    cfg, store = setup
    r = joblist.take(cfg, store, joblist.records([
        mygreenhouse("Senior Software Engineer, Platform", "Acme", "acme", "101"),        # a watched board's job
        mygreenhouse("Platform Engineer", "Hooli", "hooli", "500", pay="$180,000 - $270,000"),  # not watched
        mygreenhouse("Analyst", "Hooli", "hooli", "999")]))                               # no longer on the board
    got = {s.record.id: s for s in r.seen}
    assert got["101"].outcome == "tracked" and got["101"].key == "greenhouse:acme:101"
    added = got["500"]
    assert added.outcome == "added" and added.key == "greenhouse:hooli:500" and added.board == "greenhouse:hooli"
    job, record = store.find(added.key)
    assert record["status"] == "new" and record["via"] == "mygreenhouse-list"
    assert job.url == "https://job-boards.greenhouse.io/hooli/jobs/500"
    assert got["999"].outcome == "unplaced" and got["999"].why == "not on its board"
    assert store.find(got["999"].key)[0].url == "https://job-boards.greenhouse.io/hooli/jobs/999"
    # the company is noted for the suggested-boards list, with the board the posting is on
    hooli = next(s for s in suggest.suggestions(cfg, store, limit=0) if s.company == "hooli")
    assert hooli.entry == "greenhouse:hooli" and hooli.found_by == "posting"
    assert r.unwatched == [{"company": "Hooli", "entry": "greenhouse:hooli", "jobs": 2}]
    text = joblist.summary(r)
    assert "MyGreenhouse: seen 3 job(s), 1 already tracked, 1 added" in text
    assert "Boards not on your watchlist:" in text and "Hooli (greenhouse:hooli): 2 job(s)" in text
    assert "jobwatch suggest --add greenhouse:hooli" in text
    assert not [u for u in web.calls if "my.greenhouse.io" in u]  # MyGreenhouse itself is never fetched


def test_a_mygreenhouse_board_added_to_the_watchlist_drops_from_the_unwatched(setup):
    cfg, store = setup
    first = joblist.take(cfg, store, joblist.records([mygreenhouse("Platform Engineer", "Hooli", "hooli", "500")]))
    assert first.unwatched
    cfg.boards.append(config.Board("greenhouse", "hooli", "Hooli"))
    again = joblist.take(cfg, store, joblist.records([mygreenhouse("Platform Engineer", "Hooli", "hooli", "500")]))
    assert again.unwatched == [] and again.seen[0].outcome == "earlier"


def test_a_mygreenhouse_link_is_read_whichever_way_the_extractor_gave_it():
    got = joblist.records([
        {"source": "mygreenhouse", "id": "7", "title": "A", "company": "B", "url": "https://my.greenhouse.io/jobs/globex/7"},
        {"source": "mygreenhouse", "id": "8", "title": "A", "company": "C", "board": "../x y"},
        {"source": "mygreenhouse", "id": "9", "title": "A", "company": "D", "board": "initech"}])
    assert [r.url for r in got] == ["https://job-boards.greenhouse.io/globex/jobs/7", "",
                                    "https://job-boards.greenhouse.io/initech/jobs/9"]
