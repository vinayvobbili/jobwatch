"""Why a job has no fit score yet: in the scorer's line, no posting text, failed, the same role scored
before, a Hacker News post listing several roles (never scored); and a job added by hand that gets its posting
read once a link to it is added."""

import json

import pytest
import yaml

from jobwatch import cli, config, report, sources, watch
from jobwatch.mcp_server import get_job, mark_job
from jobwatch.models import Job
from jobwatch.score import resume_id
from jobwatch.store import Store
from jobwatch.web import ApiError, App

FIT = {"score": 70, "must_haves_met": 2, "must_haves_total": 3, "gaps": ["Go"], "summary": ""}
POSTING = "https://job-boards.greenhouse.io/acme/jobs/101"


@pytest.fixture
def resume_watchlist(watchlist, web):
    (watchlist.parent / "cv.md").write_text("Python, LLMs, RAG")
    raw = yaml.safe_load(watchlist.read_text())
    watchlist.write_text(yaml.safe_dump({**raw, "resume": "cv.md"}))
    return watchlist


@pytest.fixture
def scored(monkeypatch):
    fail = set()

    def fake(jobs, resume, backend, cache_dir, workers=1, progress=None, prompts=None, model="", keychain="",
             batch=False, key_command=""):
        return ({j.key: FIT for j in jobs if j.key not in fail},
                {j.key: "model said no" for j in jobs if j.key in fail})

    monkeypatch.setattr(watch, "score_jobs", fake)
    return fail


def _fetched(path):
    cfg = config.load(path)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    return cfg, store


def test_jobs_in_line_say_where_they_stand(resume_watchlist, scored):
    cfg, store = _fetched(resume_watchlist)
    why = watch.unscored_reasons(cfg, store)
    assert {k: w["text"] for k, w in why.items()} == {
        "ashby:initech:c1": "In line to score · 1st of 3",
        "greenhouse:acme:101": "In line to score · 2nd of 3",  # posted more recently than Globex's
        "lever:globex:aaaa-1111": "In line to score · 3rd of 3"}
    # what the page's scorer knows: one is being scored, one failed
    why = watch.unscored_reasons(cfg, store, failed={"lever:globex:aaaa-1111": "model said no"},
                                 current="ashby:initech:c1")
    assert why["ashby:initech:c1"]["code"] == "scoring"
    assert why["lever:globex:aaaa-1111"] == {"code": "failed", "text": "Scoring failed: model said no"}
    assert why["greenhouse:acme:101"]["text"] == "In line to score · 1st of 1"
    assert watch.unscored_reasons(cfg, store, stopped="the model isn't running")["greenhouse:acme:101"] == \
        {"code": "stopped", "text": "Background scoring stopped: the model isn't running"}
    watch.score_entries(cfg, store, watch.unscored(cfg, store)[:1], progress=lambda m: None)
    assert "ashby:initech:c1" not in watch.unscored_reasons(cfg, store)
    store.close()


def test_queued_jobs_are_scored_first(resume_watchlist, scored):
    # The least relevant of Today's jobs, once queued, goes to the front: it's the one about to be applied to.
    cfg, store = _fetched(resume_watchlist)
    store.set_status(["greenhouse:acme:101"], "queued")
    assert [e.job.key for e in watch.unscored(cfg, store)] == \
        ["greenhouse:acme:101", "ashby:initech:c1", "lever:globex:aaaa-1111"]
    assert watch.unscored_reasons(cfg, store)["greenhouse:acme:101"]["text"] == "In line to score · 1st of 3"
    job, _ = store.find("greenhouse:acme:101")
    assert watch.unscored_reason(cfg, store, job)["code"] == "queued"
    store.set_status(["greenhouse:acme:101"], "applied")  # applied: still in the line, after the queued ones
    assert next(e.job.key for e in watch.unscored(cfg, store)) == "greenhouse:acme:101"
    store.set_status(["greenhouse:acme:101"], "rejected")  # ended: out of the line
    assert "greenhouse:acme:101" not in [e.job.key for e in watch.unscored(cfg, store)]
    assert watch.unscored_reason(cfg, store, job)["text"] == \
        "Only queued, open and Today's jobs are scored in the background: press Score"
    store.close()


def test_a_job_with_only_a_title_needs_its_posting(resume_watchlist, scored):
    cfg, store = _fetched(resume_watchlist)
    job = store.add("Umbrella", "Staff Python Engineer", status="new", location="Remote")
    assert watch.unscored_reasons(cfg, store)[job.key]["code"] == "no_text"
    assert job.key not in [e.job.key for e in watch.unscored(cfg, store)]  # not in the scorer's line
    assert watch.unscored_reason(cfg, store, job)["code"] == "no_text"
    store.close()


def test_off_or_without_a_resume(watchlist, resume_watchlist):
    raw = yaml.safe_load(resume_watchlist.read_text())
    resume_watchlist.write_text(yaml.safe_dump({**raw, "scoring": {"auto": False}}))
    cfg, store = _fetched(resume_watchlist)
    assert {w["code"] for w in watch.unscored_reasons(cfg, store).values()} == {"manual"}
    store.close()
    del raw["resume"]
    resume_watchlist.write_text(yaml.safe_dump(raw))
    cfg = config.load(resume_watchlist)
    store = Store(cfg.state)
    assert {w["code"] for w in watch.unscored_reasons(cfg, store).values()} == {"no_resume"}
    store.close()


def test_a_posting_of_a_role_scored_before_it_came(resume_watchlist, scored):
    cfg, store = _fetched(resume_watchlist)
    watch.score_entries(cfg, store, watch.unscored(cfg, store), progress=lambda m: None)
    first, _ = store.find("greenhouse:acme:101")
    later = first.__class__(**{**first.__dict__, "id": "102", "url": first.url.replace("101", "102")})
    store.keep(later)
    store.set_status([later.key], "new")
    assert watch.unscored_reasons(cfg, store)[later.key]["code"] == "same_role"
    store.close()


def test_a_queued_job_is_scored_on_request_when_background_scoring_is_off(resume_watchlist, scored):
    raw = yaml.safe_load(resume_watchlist.read_text())
    resume_watchlist.write_text(yaml.safe_dump({**raw, "scoring": {"auto": False}}))
    cfg, store = _fetched(resume_watchlist)
    store.set_status(["greenhouse:acme:101"], "queued")
    job, _ = store.find("greenhouse:acme:101")
    assert watch.unscored_reason(cfg, store, job) == \
        {"code": "manual", "text": "Background scoring is off: press Score"}
    store.close()


def test_queuing_a_job_on_the_page_starts_the_scorer(resume_watchlist, scored, monkeypatch):
    app = App(resume_watchlist, background=True)
    kicked = []
    monkeypatch.setattr(app.scorer, "kick", lambda: kicked.append(1))
    _, store = _fetched(resume_watchlist)
    store.close()
    app.post_mark({"status": "queued", "keys": ["greenhouse:acme:101"]})
    assert kicked
    kicked.clear()
    app.post_mark({"status": "skipped", "keys": ["lever:globex:aaaa-1111"]})
    assert not kicked


def test_the_page_shows_why_and_failures_from_its_scorer(resume_watchlist, scored):
    scored.add("lever:globex:aaaa-1111")
    app = App(resume_watchlist, background=True)
    app.post_fetch({})
    app.scorer.wait(10)
    jobs = {j["key"]: j for j in app.get_digest({})["jobs"]}
    assert jobs["ashby:initech:c1"]["unscored"] is None
    assert jobs["lever:globex:aaaa-1111"]["unscored"]["text"] == "Scoring failed: model said no"


def test_a_link_added_later_reads_the_posting(resume_watchlist, web):
    cfg, store = _fetched(resume_watchlist)
    job = store.add("Acme", "Staff Python Engineer", status="new", location="Remote")
    assert watch.set_link(store, job.key, POSTING, web) == "link saved; posting read from it"
    got, _ = store.find(job.key)
    assert got.key == job.key and got.url == POSTING and "Python" in got.description
    assert watch.unscored_reasons(cfg, store)[job.key]["code"] == "queued"
    # text it has already is kept; a link jobwatch can't read is kept all the same
    assert watch.set_link(store, job.key, "https://acme.example/careers/1", web) == "link saved"
    other = store.add("Umbrella", "Data Engineer", status="new")
    assert "can't read postings on that site" in watch.set_link(store, other.key, "https://umbrella.example/1", web)
    assert store.find(other.key)[0].url == "https://umbrella.example/1"
    store.close()


def test_a_link_that_cant_be_read_is_a_note_not_an_error(resume_watchlist, monkeypatch):
    _, store = _fetched(resume_watchlist)
    job = store.add("Acme", "Staff Python Engineer", status="new")

    def gone(url, get=None):
        raise sources.SourceError("that posting is gone")

    monkeypatch.setattr(sources, "posting", gone)
    assert watch.set_link(store, job.key, POSTING) == \
        "link saved; couldn't read the posting there: that posting is gone"
    assert store.find(job.key)[0].url == POSTING
    store.close()


def test_the_page_adds_a_posting(resume_watchlist, web):
    app = App(resume_watchlist)
    app.post_fetch({})
    key = app.post_add({"company": "Umbrella", "title": "Staff Python Engineer", "status": "queued"})["key"]
    got = app.get_job({"key": [key]})
    assert got["unscored"]["code"] == "no_text" and got["manual"] is True
    r = app.post_posting({"key": key, "text": "Build agents in Python. 5+ years."})
    assert r == {"key": key, "said": "text saved", "has_text": True}
    assert app.get_job({"key": [key]})["unscored"]["code"] == "queued"  # queued: in the scorer's line, first


def test_cli_and_mcp(resume_watchlist, web, capsys, monkeypatch):
    _, store = _fetched(resume_watchlist)
    job = store.add("Acme", "Staff Python Engineer", status="new", location="Remote")
    store.close()
    cli.main(["--config", str(resume_watchlist), "unscored"])
    out = capsys.readouterr().out
    assert "Acme: Staff Python Engineer\n  No posting text" in out and "4 without a score: 3 queued, 1 no text" in out
    cli.main(["--config", str(resume_watchlist), "unscored", "--no-text"])
    out = capsys.readouterr().out
    assert "Acme: Staff Python Engineer\n  No posting text" in out and "1 without a score: 1 no text" in out
    assert "queued" not in out
    monkeypatch.setenv("JOBWATCH_CONFIG", str(resume_watchlist))
    assert get_job(job.key)["unscored_reason"]["code"] == "no_text"
    assert mark_job(job.key, url=POSTING).endswith("(link saved; posting read from it)")
    assert get_job(job.key)["unscored_reason"]["code"] == "queued"


def test_no_text_lists_each_job_with_its_link(resume_watchlist, web, capsys):
    _, store = _fetched(resume_watchlist)
    job = store.add("Initech", "Staff Python Engineer", status="new", location="Remote",
                    url="https://jobs.example.com/view/101")
    store.close()
    cli.main(["--config", str(resume_watchlist), "unscored", "--no-text"])
    assert f"{job.key}\n  https://jobs.example.com/view/101\n" in capsys.readouterr().out


def test_no_text_says_when_none_are_waiting(resume_watchlist, web, capsys):
    _fetched(resume_watchlist)[1].close()
    cli.main(["--config", str(resume_watchlist), "unscored", "--no-text"])
    assert capsys.readouterr().out.strip() == "No job on Today is waiting for its posting's text."


# -- a Hacker News post: one job per company's post, often listing several roles, places and links

NOTE = "Not scored: a post listing several roles; watch the company's board to score each one."


def _post(store) -> Job:
    job = Job("hn", "whoishiring", "9000201", "Product Engineer, Data Platform Engineer",
              "https://job-boards.greenhouse.io/acmerobotics/jobs/5001", company_name="Acme Robotics",
              locations=["United States (Remote)", "SF (Hybrid)"], remote=True,
              description="Acme Robotics | Product Engineer | NAMER, EMEA, APJ (Remote) or SF (Hybrid)\n"
                          "Data Platform Engineer | United States (Remote)\nWe build robots with Python and LLMs.",
              boards=["greenhouse:acmerobotics"])
    store.sync("hn", "whoishiring", [job])
    return job


def test_a_post_listing_several_roles_isnt_scored(resume_watchlist, monkeypatch):
    asked = []

    def fake(jobs, resume, backend, cache_dir, workers=1, progress=None, prompts=None, model="", keychain="",
             batch=False, key_command=""):
        asked.extend(j.key for j in jobs)
        return {j.key: FIT for j in jobs}, {}

    monkeypatch.setattr(watch, "score_jobs", fake)
    cfg, store = _fetched(resume_watchlist)
    post = _post(store)
    assert post.key not in [e.job.key for e in watch.unscored(cfg, store)]  # not in the background scorer's line
    d = watch.build_digest(cfg, store, score_top=10)
    assert post.key not in asked and "greenhouse:acme:101" in asked  # a board's job is still scored
    assert next(e for e in d.entries if e.job.key == post.key).fit is None
    assert watch.unscored_reasons(cfg, store)[post.key] == {"code": "many_roles", "text": NOTE[:-1]}
    store.set_status([post.key], "queued")
    assert watch.unscored_reason(cfg, store, post)["code"] == "many_roles"
    store.close()


@pytest.mark.parametrize("title", ["Platform Engineer", "Site Reliability Engineer (L5)", "Mobile Developer, iOS",
                                   "Senior and Staff Data Engineers", "Senior or Lead Data Engineer",
                                   "Lead Engineer", "Engineering Manager", "Head of Engineering"])
def test_a_title_naming_one_role(title):
    assert watch.names_one_role(title)


@pytest.mark.parametrize("title", ["Platform Engineer; Data Scientist", "Designer + iOS Developer",
                                   "Software Engineer & Data Scientist", "Engineering & Product",
                                   "Software Engineering", "Multiple roles", "Open roles (see the post)"])
def test_a_title_naming_several_roles_or_none(title):
    assert not watch.names_one_role(title)


def test_a_post_for_one_role_is_scored(resume_watchlist, monkeypatch):
    asked = []

    def fake(jobs, resume, backend, cache_dir, workers=1, progress=None, prompts=None, model="", keychain="",
             batch=False, key_command=""):
        asked.extend(j.key for j in jobs)
        return {j.key: FIT for j in jobs}, {}

    monkeypatch.setattr(watch, "score_jobs", fake)
    cfg, store = _fetched(resume_watchlist)
    post = Job("hn", "whoishiring", "9000202", "Platform Engineer", "https://acmerobotics.example/careers",
               company_name="Acme Robotics", locations=["United States (Remote)"], remote=True,
               description="Acme Robotics | Platform Engineer | United States (Remote)\nWe run robots on Python.")
    store.sync("hn", "whoishiring", [post])
    assert post.key in [e.job.key for e in watch.unscored(cfg, store)]
    watch.build_digest(cfg, store, score_top=10)
    assert post.key in asked
    store.close()


def test_a_score_saved_for_a_post_before_is_left_out(resume_watchlist, scored):
    cfg, store = _fetched(resume_watchlist)
    post = _post(store)
    rid = resume_id(cfg.resume)
    store.save_score(post.key, rid, {**FIT, "score": 4})  # scored as one posting by an older version
    store.save_score("greenhouse:acme:101", rid, FIT)
    assert store.score(post.key, rid) is None and set(store.scores(rid)) == {"greenhouse:acme:101"}
    cfg.filters.min_fit = 50  # its low score doesn't hide it: a job with no score still shows
    keys = [e.job.key for e in watch.build_digest(cfg, store, score_top=0).entries]
    assert keys.index("greenhouse:acme:101") < keys.index(post.key)
    store.close()


def test_the_note_shows_instead_of_a_score(resume_watchlist, scored, capsys, monkeypatch):
    cfg, store = _fetched(resume_watchlist)
    post = _post(store)
    store.save_score(post.key, resume_id(cfg.resume), {**FIT, "score": 4})
    d = watch.build_digest(cfg, store, score_top=0)
    store.close()
    md = report.to_markdown(d)
    assert NOTE in md and "Fit 4/100" not in md
    jobs = {(j["source"], j["id"]): j for j in json.loads(report.to_json(d))["jobs"]}
    assert jobs[("hn", "9000201")]["not_scored"] == NOTE[:-1] and jobs[("greenhouse", "101")]["not_scored"] is None
    cli.main(["--config", str(resume_watchlist), "show", post.key])
    out = capsys.readouterr().out
    assert NOTE in out and "Fit 4/100" not in out
    # the page: the note where the score would be, and no Score button
    app = App(resume_watchlist)
    got = app.get_job({"key": [post.key]})
    assert got["fit"] is None and got["can_score"] is False and got["unscored"]["code"] == "many_roles"
    today = {j["key"]: j for j in app.get_digest({})["jobs"]}
    assert today[post.key]["unscored"] == {"code": "many_roles", "text": NOTE[:-1]}
    with pytest.raises(ApiError, match="Not scored"):
        app.post_score({"key": post.key})
    monkeypatch.setenv("JOBWATCH_CONFIG", str(resume_watchlist))
    assert get_job(post.key)["fit"] is None and get_job(post.key)["unscored_reason"]["code"] == "many_roles"
