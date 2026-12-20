"""The filter pass (jobpass.py): every tab that starts from "which jobs pass the filters" shares one run of it, and
gets what the per-tab passes it replaced gave."""

import threading
import time
from dataclasses import replace
from datetime import timedelta

import pytest
import yaml

from jobwatch import config, jobpass, leftback, referrals, watch
from jobwatch.filters import KINDS, reject_reason, rejection, relevance
from jobwatch.models import Job
from jobwatch.store import Store

from .conftest import NOW, TODAY

FIT = {"score": 40, "must_haves_met": 1, "must_haves_total": 3, "gaps": [], "summary": ""}


def job(i, title="Platform Engineer", company="initech", days=2, **more):
    return Job(source="greenhouse", company=company, id=str(i), title=title, url=f"https://example.com/{company}/{i}",
               company_name=company.title(), locations=more.pop("locations", ["Remote"]),
               posted=NOW - timedelta(days=days), description=more.pop("description", "Python and RAG work"), **more)


@pytest.fixture
def setup(tmp_path):
    (tmp_path / "cv.md").write_text("Python, RAG")
    (tmp_path / "people.csv").write_text(
        "First Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
        "Jane,Doe,https://www.example.com/in/jane-doe,,Globex,Staff Engineer,01 Jan 2024\n")
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": ["greenhouse:initech"], "state": "state.db", "cache": "cache", "resume": "cv.md",
        "connections": "people.csv",
        "filters": {"locations": ["remote"], "exclude_titles": ["manager"], "exclude_companies": ["Umbrella"],
                    "titles": ["engineer", "analyst", "manager"], "max_age_days": 30, "min_fit": 50},
        "keywords": {"Python": 2, "RAG": 3}}))
    cfg = config.load(path)
    store = Store(cfg.state)
    jobs = [job(1), job(2, "Data Engineer", days=3), job(3, "Engineering Manager"), job(4, "Chef"),
            job(5, "Platform Engineer", days=90), job(6, "Platform Engineer", locations=["Paris"]),
            job(7, "ML Engineer", "umbrella"), job(8, "Security Engineer", "globex"), job(9, "Analyst", "globex"),
            job(10, "SRE", "globex"), job(11, "Platform Engineer", days=2, salary_min=1000, salary_max=2000)]
    store.sync("greenhouse", "initech", [j for j in jobs if j.company == "initech"])
    store.sync("greenhouse", "umbrella", [j for j in jobs if j.company == "umbrella"])
    store.sync("greenhouse", "globex", [j for j in jobs if j.company == "globex"])
    store.set_status(["greenhouse:initech:2"], "shown")
    store.set_status(["greenhouse:globex:8"], "queued")
    from jobwatch.score import resume_id
    store.save_score("greenhouse:initech:1", resume_id(cfg.resume, cfg.prompts), FIT)  # under min_fit
    yield cfg, store, path
    store.close()


def old_matching(cfg, store, statuses, redo_passes=False):
    """_matching as it was before the pass was remembered: every job judged on every call."""
    from jobwatch import dupes
    from jobwatch.filters import focus_hits
    from jobwatch.score import brief, resume_id
    rejected, entries = {}, []
    rid = resume_id(cfg.resume, cfg.prompts) if cfg.resume and cfg.resume.is_file() else None
    fits = watch._fits(store, rid) if rid else {}
    index = dupes.Index(store)
    for j, record in store.iter_jobs(statuses):
        fit = fits.get(j.key)
        f = cfg.filters_for(j)
        judged = None if redo_passes and fit and (fit.get("fallback") or fit.get("stale")) else fit
        reason, same = reject_reason(j, f, judged), None
        if reason and reason.startswith("posted") and (same := index.match(j, record)) and same.back:
            reason = reject_reason(j, replace(f, max_age_days=None), judged)
        if reason:
            rejected[reason.split()[0]] = rejected.get(reason.split()[0], 0) + 1
            continue
        same = same or index.match(j, record)
        rel, hits = relevance(j, cfg.keywords)
        entries.append(watch.Entry(j, record, rel, hits, fit=brief(fits.get(j.key)), duplicate=same,
                                   focus=focus_hits(j, cfg.focus)))
    return entries, rejected


def old_hidden(cfg, store, kind=""):
    from jobwatch.score import resume_id
    fits = watch._fits(store, resume_id(cfg.resume, cfg.prompts)) if cfg.resume and cfg.resume.is_file() else {}
    by, companies, jobs = {}, dict.fromkeys(cfg.filters.exclude_companies, 0), []
    for j, _ in store.iter_jobs(("new", "shown")):
        f = cfg.filters_for(j)
        if r := rejection(j, f, fits.get(j.key)):
            by[r[0]] = by.get(r[0], 0) + 1
            if r[0] == "company" and not rejection(j, replace(f, exclude_companies=[]), fits.get(j.key)):
                from jobwatch.filters import excluded_company
                name = excluded_company(j, f.exclude_companies)
                companies[name] = companies.get(name, 0) + 1
            if r[0] == kind:
                jobs.append({"key": j.key, "title": j.title, "company": j.display_company, "url": j.url,
                             "locations": j.places, "pay": j.pay(), "age_days": j.age_days(), "kind": r[0],
                             "why": r[1]})
    jobs.sort(key=lambda x: x["age_days"] if x["age_days"] is not None else 10_000)
    return {"total": sum(by.values()), "by": {k: by[k] for k in KINDS if k in by}, "kind": kind or None,
            "jobs": jobs[:100], "more": max(0, len(jobs) - 100), "companies": companies}


def shape(entries):
    return [(e.job.key, e.record["status"], e.relevance, e.keywords, e.fit, e.warnings) for e in entries]


@pytest.fixture
def judgings(monkeypatch):
    """How many times the filters were run over the whole table."""
    calls = []
    real = jobpass.judge
    monkeypatch.setattr(jobpass, "judge", lambda *a: calls.append(1) or real(*a))
    jobpass.forget()
    return calls


def test_the_pass_gives_what_the_separate_passes_gave(setup):
    cfg, store, _ = setup
    jobpass.forget()
    for statuses, redo in ((("new", "shown"), False), (("new",), False), (("new", "shown"), True)):
        got, rejected = watch._matching(cfg, store, statuses, redo)
        old, old_rejected = old_matching(cfg, store, statuses, redo)
        assert shape(got) == shape(old) and rejected == old_rejected
    assert rejected  # the made-up jobs hit several filters
    for kind in ("", *KINDS):
        assert watch.hidden(cfg, store, kind) == old_hidden(cfg, store, kind)
    assert watch.hidden(cfg, store)["by"] and watch.hidden(cfg, store)["companies"] == {"Umbrella": 1}


def test_taking_a_company_off_the_leave_out_list_is_previewed_without_writing(setup):
    cfg, store, path = setup
    jobpass.forget()
    before = path.read_text()
    got = leftback.preview(cfg, store, ["Umbrella", "Hooli"])
    assert got["companies"] == [{"name": "Umbrella", "listed": True, "back": 1, "scored": 0, "to_score": 1},
                                {"name": "Hooli", "listed": False, "back": 0, "scored": 0, "to_score": 0}]
    assert got["to_score"] == 1 and "1 to score" in leftback.text(got)
    assert path.read_text() == before and cfg.filters.exclude_companies == ["Umbrella"]


def test_redo_passes_still_lets_a_stale_score_under_min_fit_through(setup):
    cfg, store, _ = setup
    jobpass.forget()
    assert "greenhouse:initech:1" not in [e.job.key for e in watch._matching(cfg, store, ("new", "shown"))[0]]
    from jobwatch.score import resume_id
    store.save_score("greenhouse:initech:1", resume_id(cfg.resume, cfg.prompts), {**FIT, "fallback": True})
    assert "greenhouse:initech:1" in [e.job.key for e in watch._matching(cfg, store, ("new", "shown"), True)[0]]
    assert "greenhouse:initech:1" not in [e.job.key for e in watch._matching(cfg, store, ("new", "shown"))[0]]


def old_referrals(cfg, store):
    """referrals.view as it was: every new or shown job through the filters."""
    from jobwatch.store import closed_state
    known = watch.load_contacts(cfg)
    found = {}
    for j, rec in store.jobs(referrals.OPEN, include_closed=True):
        if closed_state(rec) == "closed" and rec["status"] in ("new", "shown", "queued"):
            continue
        if rec["status"] in ("new", "shown") and reject_reason(j, cfg.filters_for(j)):
            continue
        names = (j.display_company, j.company)
        for p in known.at(*names) + known.left_out(*names):
            row = found.setdefault(p["key"], {**p, "jobs": []})
            if j.key not in {x["key"] for x in row["jobs"]}:
                row["jobs"].append({"key": j.key, "title": j.title, "company": j.display_company,
                                    "status": rec["status"]})
    return list(found.values())


def test_referrals_use_the_same_people_and_jobs_as_before(setup):
    cfg, store, _ = setup
    # jobs a board marked closed: one still to be confirmed (it may be open: listed), one confirmed (not), one that
    # fails the filters (not), and one at a company nobody is known at (not listed: no one to ask)
    store.sync("greenhouse", "globex", [job(14, "Staff Engineer", "globex"), job(15, "Staff Analyst", "globex"),
                                        job(16, "Chef", "globex")])
    store.sync("greenhouse", "hooli", [job(17, "Staff Engineer", "hooli")])
    for key in ("greenhouse:globex:14", "greenhouse:globex:15", "greenhouse:globex:16", "greenhouse:hooli:17"):
        store.set_closed(key, True)
    store.confirm_closed(["greenhouse:globex:15"])
    jobpass.forget()
    got = referrals.view(cfg, store)
    assert "greenhouse:globex:14" in [j["key"] for j in got["people"][0]["jobs"]]
    assert not {"greenhouse:globex:15", "greenhouse:globex:16"} & {j["key"] for j in got["people"][0]["jobs"]}
    assert [p["jobs"] for p in got["people"]] == [p["jobs"] for p in old_referrals(cfg, store)]
    # Security Engineer (queued), Analyst and the closed-unconfirmed Staff Engineer pass; SRE fails the titles filter
    assert {j["key"] for j in got["people"][0]["jobs"]} == {"greenhouse:globex:8", "greenhouse:globex:9",
                                                            "greenhouse:globex:14"}


@pytest.mark.usefixtures("held_day")  # "seen" is the day the job was stored: TODAY
def test_referrals_carry_each_jobs_fit_place_pay_and_day_once_by_key(setup):
    """The page shows a person's best few jobs by fit: it needs each listed job's score, place, pay and day, sent
    once per job (not once per person) with filters.min_fit, and the jobs a person lists stay as they were."""
    from jobwatch.score import resume_id
    cfg, store, _ = setup
    store.sync("greenhouse", "globex", [job(8, "Security Engineer", "globex", locations=["Remote", "Paris", "Oslo"],
                                            salary_min=150000, salary_max=190000),
                                        job(9, "Analyst", "globex"), job(10, "SRE", "globex"),
                                        job(20, "Chef", "globex")])
    store.set_status(["greenhouse:globex:20"], "queued")  # queued by hand: listed though the title filters turn it down
    store.save_score("greenhouse:globex:9", resume_id(cfg.resume, cfg.prompts), {**FIT, "score": 77.4})
    jobpass.forget()
    got = referrals.view(cfg, store)
    assert got["min_fit"] == 50 and got["min_fit_set"]
    assert {j["key"] for p in got["people"] for j in p["jobs"]} == set(got["details"])
    nine, eight = got["details"]["greenhouse:globex:9"], got["details"]["greenhouse:globex:8"]
    assert nine["fit"] == 77 and nine["place"] == "Remote" and nine["pay"] == ""
    assert nine["seen"] == TODAY.isoformat()  # the day on this computer: after 7 PM Eastern UTC is tomorrow
    assert eight["fit"] is None and eight["place"] == "Remote; Paris +1" and eight["pay"].startswith("$150K")
    assert not nine["off"] and not eight["off"] and got["details"]["greenhouse:globex:20"]["off"]
    assert set(got["people"][0]["jobs"][0]) == {"key", "title", "company", "status"}
    # an application in progress stays listed when its posting closes, and says so (the page can hide a company)
    assert not nine["closed"] and not eight["closed"]
    store.set_status(["greenhouse:globex:9"], "applied")
    store.set_closed("greenhouse:globex:9", True)
    store.confirm_closed(["greenhouse:globex:9"])
    jobpass.forget()
    got = referrals.view(cfg, store)
    assert got["details"]["greenhouse:globex:9"]["closed"] and not got["details"]["greenhouse:globex:8"]["closed"]


def test_referrals_carry_what_is_kept_of_each_companys_health_by_the_name_its_jobs_carry(setup):
    cfg, store, _ = setup
    jobpass.forget()
    name = referrals.view(cfg, store)["people"][0]["jobs"][0]["company"]
    assert referrals.view(cfg, store)["health"] == {}  # nothing kept: nothing sent
    store.set_health(name, raised="$40M Series B", headcount="about 300", layoffs=None)
    got = referrals.view(cfg, store)["health"]
    assert list(got) == [name] and got[name]["raised"] == "$40M Series B" and got[name]["headcount"] == "about 300"
    assert "layoffs" not in got[name] and "name" not in got[name]  # the empty fields and the name are left out


def test_a_companys_careers_link_is_its_board_then_its_jobs_site_then_its_logos_site_then_a_search(setup):
    from jobwatch import company, logos
    from jobwatch.config import Board
    cfg, store, _ = setup
    own = lambda i, name, url, source="greenhouse": Job(  # noqa: E731
        source=source, company=name, id=str(i), title="Engineer", url=url, company_name=name.title())
    cfg = replace(cfg, boards=[*cfg.boards, Board("hn", "initrode", "", "https://initrode.example/careers")])
    store.save_logo(logos.key("Pied Piper"), "piedpiper.example", "image/png", b"x")

    def careers(job):
        return company.careers(cfg, store, job.display_company, [job])

    # a watched board: its own page, not the posting
    assert careers(own(1, "globex", "https://boards.example.com/globex/jobs/1")) == {
        "url": "https://job-boards.greenhouse.io/globex", "kind": "board"}
    # a shared board (HN): the origin of the company's own site its jobs link to, not one posting
    assert careers(own(2, "hooli", "https://careers.hooli.example/openings/2?x=1", source="hn")) == {
        "url": "https://careers.hooli.example/", "kind": "jobs"}
    # no link: the careers site the watchlist gives its board, else the website its logo came from
    assert careers(own(3, "initrode", "", source="hn")) == {"url": "https://initrode.example/careers", "kind": "site"}
    assert careers(own(4, "pied piper", "", source="hn")) == {"url": "https://piedpiper.example/", "kind": "site"}
    # nothing known, or only an aggregator's link: a web search with the company's name and nothing else
    assert careers(own(5, "umbrella corp", "", source="hn")) == {
        "url": "https://www.google.com/search?q=Umbrella+Corp+careers", "kind": "search"}
    assert careers(own(6, "stark", "https://www.linkedin.com/jobs/view/6", source="hn")) == {
        "url": "https://www.google.com/search?q=Stark+careers", "kind": "search"}
    # the Company tab gets it with the company; the Referrals payload carries none
    assert company.view(cfg, store, "initech")["careers"] == {
        "url": "https://job-boards.greenhouse.io/initech", "kind": "board"}
    jobpass.forget()
    assert "careers" not in referrals.view(cfg, store)


def test_a_good_fit_is_the_watchlists_minimum_else_todays_fit_chip_else_a_default(setup):
    cfg, _, _ = setup
    assert referrals.good_fit(cfg) == 50
    assert referrals.good_fit(replace(cfg, filters=replace(cfg.filters, min_fit=0), today_fit=80)) == 80
    assert referrals.good_fit(replace(cfg, filters=replace(cfg.filters, min_fit=0))) == referrals.GOOD_FIT == 60


def test_digest_hidden_line_and_referrals_judge_the_table_once(setup, judgings):
    cfg, store, _ = setup
    watch.build_digest(cfg, store, include_seen=True, score_top=0)
    watch.hidden(cfg, store)
    watch.scoring_line(cfg, store)
    referrals.view(cfg, store)
    watch.build_digest(cfg, store, include_seen=True, score_top=0)
    assert judgings == [1]


def test_a_new_job_is_judged_at_once(setup, judgings):
    cfg, store, _ = setup
    assert "greenhouse:initech:12" not in [e.job.key for e in watch.build_digest(cfg, store, True, 0).entries]
    store.sync("greenhouse", "initech", [*(j for j, _ in store.jobs(include_closed=True)
                                           if j.company == "initech"), job(12, "Staff Engineer")])
    assert "greenhouse:initech:12" in [e.job.key for e in watch.build_digest(cfg, store, True, 0).entries]
    assert len(judgings) == 1   # only the new job was judged, not the whole table again


def test_a_write_from_another_connection_is_seen(setup, judgings):
    cfg, store, _ = setup
    first = watch.hidden(cfg, store)["total"]
    other = Store(cfg.state)  # another process's connection, as a fetch's would be
    other.keep(job(13, "Chef"))
    other.close()
    assert watch.hidden(cfg, store)["total"] == first + 1 and len(judgings) == 1


def test_a_changed_filter_is_judged_again(setup, judgings):
    cfg, store, path = setup
    assert "greenhouse:initech:3" not in [e.job.key for e in watch.build_digest(cfg, store, True, 0).entries]
    raw = yaml.safe_load(path.read_text())
    raw["filters"]["exclude_titles"] = []
    path.write_text(yaml.safe_dump(raw))
    entries = watch.build_digest(config.load(path), store, True, 0).entries
    assert "greenhouse:initech:3" in [e.job.key for e in entries] and len(judgings) == 2
    # a Config changed in memory (no file touched) counts too
    cfg = config.load(path)
    narrower = replace(cfg, filters=replace(cfg.filters, exclude_titles=["engineer"]))
    assert "greenhouse:initech:1" not in [e.job.key for e in watch.build_digest(narrower, store, True, 0).entries]
    assert len(judgings) == 3


def test_a_new_score_is_seen(setup, judgings):
    cfg, store, _ = setup
    from jobwatch.score import resume_id
    assert "greenhouse:initech:1" not in [e.job.key for e in watch.build_digest(cfg, store, True, 0).entries]
    store.save_score("greenhouse:initech:1", resume_id(cfg.resume, cfg.prompts), {**FIT, "score": 90})
    assert "greenhouse:initech:1" in [e.job.key for e in watch.build_digest(cfg, store, True, 0).entries]


def test_the_stamp_changes_with_every_write_and_not_with_reads(setup):
    _, store, _ = setup
    one = store.stamp()
    assert Store(store.path).stamp() == one == store.stamp()  # opening again writes nothing
    store.add_note("greenhouse:initech:1", "hello")
    assert store.stamp() != one


def test_the_stamp_is_the_same_for_every_request_that_opens_the_file_afresh(setup):
    """The page opens the state file for each request and closes it after: SQLite then deletes and makes the log
    again, and that mustn't look like a write (the filter pass would never be reused)."""
    cfg, store, _ = setup
    store.close()
    stamps = []
    for _ in range(3):
        again = Store(cfg.state)
        stamps.append(again.stamp())
        again.close()
    assert stamps[0] == stamps[1] == stamps[2]
    again = Store(cfg.state)
    again.add_note("greenhouse:initech:1", "a write")
    after = again.stamp()
    again.close()
    assert after != stamps[0]
    again = Store(cfg.state)
    later = again.stamp()  # the write was checkpointed into the file when the last connection closed
    again.close()
    again = Store(cfg.state)
    assert again.stamp() == later != stamps[0]
    again.close()


def test_the_pass_is_reused_across_requests_that_each_open_the_store(setup, judgings):
    cfg, store, _ = setup
    store.close()
    for _ in range(3):
        fresh = Store(cfg.state)
        watch.hidden(cfg, fresh)
        referrals.view(cfg, fresh)
        fresh.close()
    assert judgings == [1]


def test_a_result_made_while_a_write_lands_is_made_again(setup):
    _, store, _ = setup
    jobpass.forget()
    runs = []

    def make():
        runs.append(1)
        if len(runs) == 1:
            store.add_note("greenhouse:initech:1", "written during the run")
        return len(runs)
    assert jobpass.remembered(store, "x", (), make) == 1
    assert jobpass.remembered(store, "x", (), make) == 2  # the first was made from an older file: not served
    assert jobpass.remembered(store, "x", (), make) == 2


def test_calls_waiting_while_writes_keep_landing_share_the_next_run(setup):
    """During a check of the boards every call found the last result older than the file and made its own, one
    after another: Today took minutes."""
    cfg, store, _ = setup
    jobpass.forget()
    runs, running, release, got = [], threading.Event(), threading.Event(), []

    def make():
        runs.append(1)
        if len(runs) == 1:
            running.set()
            release.wait(10)
        return len(runs)

    def ask():
        mine = Store(cfg.state)
        got.append(jobpass.remembered(mine, "x", (), make))
        mine.close()

    first = threading.Thread(target=ask)
    first.start()
    assert running.wait(10)
    store.add_note("greenhouse:initech:1", "written during the first run")
    waiting = [threading.Thread(target=ask) for _ in range(3)]
    for t in waiting:
        t.start()
    time.sleep(0.2)  # (let them ask while the first run is still going)
    release.set()
    for t in [first, *waiting]:
        t.join(10)
    assert sorted(got) == [1, 2, 2, 2]  # one more run for all three, which holds the write


def test_one_requests_reads_take_each_result_once_though_a_write_lands(setup):
    _, store, _ = setup
    jobpass.forget()
    runs = []

    def make():
        runs.append(1)
        return len(runs)
    with jobpass.one_view():
        assert jobpass.remembered(store, "x", (), make) == 1
        store.add_note("greenhouse:initech:1", "written between the reads")
        assert jobpass.remembered(store, "x", (), make) == 1
        # what is made from a result already older than the file is made again by the next request
        assert jobpass.remembered(store, "y", (), lambda: jobpass.remembered(store, "x", (), make)) == 1
    assert jobpass.remembered(store, "y", (), lambda: "afresh") == "afresh"
    assert jobpass.remembered(store, "x", (), make) == 2


def test_todays_seen_marks_do_not_make_the_next_calls_judge_the_table_again(setup, judgings):
    """Today's list moves its new jobs to shown, a write; the page's next calls (the extra part, hidden, Referrals)
    used to judge all 63,000 jobs again because of it."""
    from jobwatch.web import App
    _, store, path = setup
    app = App(path, background=False)
    first = app.get_digest({"part": ["list"]})
    listed = {k for j in first["jobs"] if j["status"] == "new" for k in j["keys"]}
    assert listed and not listed & {j.key for j, _ in store.jobs(("new",))}   # the jobs it listed are marked seen
    app.get_digest({"part": ["extra"], "token": [first["token"]]})
    app.get_hidden({})
    app.get_referrals({})
    assert len(app.get_digest({"part": ["list"]})["jobs"]) == len(first["jobs"])
    assert judgings == [1]


def test_the_pass_kept_through_the_seen_marks_is_the_pass_judged_afresh(setup, judgings):
    cfg, store, path = setup
    from jobwatch.web import App
    App(path, background=False).get_digest({"part": ["list"]})
    kept = watch.judged_pass(cfg, store)
    assert len(judgings) == 1
    jobpass.forget()
    assert watch.judged_pass(cfg, store) == kept and len(judgings) == 2


def test_a_write_by_another_connection_during_the_seen_marks_is_judged_too(setup, judgings):
    cfg, store, _ = setup
    watch.judged_pass(cfg, store)
    other = Store(cfg.state)
    other.keep(job(13, "Staff Engineer"))
    other.close()
    jobpass.set_status(store, ["greenhouse:initech:1"], "shown")
    assert "greenhouse:initech:13" in [v.key for v in watch.judged_pass(cfg, store).verdicts]
    assert len(judgings) == 1   # the new job and the marked one only


class CountingFits(dict):
    """The stored fit scores, counting each read: reading one works out its gaps and tiers (about a millisecond)."""

    def __init__(self, *a):
        super().__init__(*a)
        self.reads = []

    def get(self, key, default=None):
        self.reads.append(key)
        return super().get(key, default)


def test_a_fit_is_read_only_for_a_job_nothing_else_turns_away(setup):
    """min_fit is the filters' last rule: most of the table is rejected before it, so its scores aren't worked out."""
    cfg, store, _ = setup
    fits = CountingFits({"greenhouse:initech:1": FIT})
    verdicts = {v.key: v for v in jobpass.judge_rows(cfg, fits, store.iter_jobs(("new", "shown")))}
    assert verdicts["greenhouse:initech:1"].kind == "fit"          # still turned away by it
    others = [k for k, v in verdicts.items() if v.kind in (None, "fit") or v.alone]   # alone: only its company's rule
    assert sorted(set(fits.reads)) == sorted(others) and len(fits.reads) == len(others)
    assert len(verdicts) > len(others)                               # and some were turned away without a read


def test_the_data_version_moves_for_another_connections_write_and_not_for_its_own(setup):
    _, store, _ = setup
    before = store.data_version()
    store.add_note("greenhouse:initech:1", "mine")
    assert store.data_version() == before
    other = Store(store.path)
    other.add_note("greenhouse:initech:1", "theirs")
    other.close()
    assert store.data_version() != before
