"""A job whose posting is closed ("closed": found closed on two looks) or being checked ("checking": found closed
once) is not fit-scored by anything automatic: nobody can apply to it and every score is a paid call. Pressing Score
on that one job (or `jobwatch score KEY --force`) still scores it, and a job found open again scores as any other.
The scorer here is a recorder: a test that expects no call asserts it was never asked."""

import json
import re
import shutil
import subprocess
import threading
from datetime import date
from importlib import resources

import pytest
import yaml

from jobwatch import autofill, cli, closed_phrases, config, scorestats, sources, watch
from jobwatch.store import Store, closed_state
from jobwatch.web import ApiError, App

from .test_page_js import page_const, page_function

FIT = {"score": 70, "must_haves_met": 2, "must_haves_total": 3, "gaps": [], "summary": "", "scored_by": "local:stub"}
INITECH, GLOBEX, ACME = "ashby:initech:c1", "lever:globex:aaaa-1111", "greenhouse:acme:101"
LI = "https://www.linkedin.com/jobs/view/4000000001/"
POSTING = "https://jobs.lever.co/globex/aaaa-1111"


@pytest.fixture
def env(watchlist, web):
    (watchlist.parent / "cv.md").write_text("Python, LLMs, RAG")
    raw = yaml.safe_load(watchlist.read_text())
    watchlist.write_text(yaml.safe_dump({**raw, "resume": "cv.md"}))
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    yield cfg, store
    store.close()


@pytest.fixture
def asked(monkeypatch):
    """Stand in for shortlist-ai: the job keys it was asked to score, in order."""
    keys = []

    def fake(jobs, resume, backend, cache_dir, workers=1, progress=None, prompts=None, model="", keychain="",
             batch=False, key_command="", provider=None):
        keys.extend(j.key for j in jobs)
        return {j.key: FIT for j in jobs}, {}

    monkeypatch.setattr(watch, "score_jobs", fake)
    return keys


def close(store, key, twice=True):
    """The posting found closed: once ('checking'), or on a second look too ('closed')."""
    store.set_closed(key, True)
    if twice:
        store.confirm_closed([key])
    return store.find(key)[1]


def entry(cfg, store, key):
    return watch.Entry(*store.find(key), 0.0, [])


# -- what a closed record says

def test_closed_and_checking_each_have_a_code_a_card_line_and_a_clause(env):
    _, store = env
    assert watch.closed_why(store.find(INITECH)[1]) is None
    store.db.execute("UPDATE jobs SET closed=? WHERE key=?", ("2026-11-28T12:00:00+00:00", INITECH))
    store.db.commit()
    checking = watch.closed_why(store.find(INITECH)[1])
    assert checking["code"] == "checking"
    assert checking["text"] == "Found closed once (Nov 28), being checked: not scored. Press Score to score it anyway."
    store.confirm_closed([INITECH])
    closed = watch.closed_why(store.find(INITECH)[1])
    assert closed == {"code": "closed", "text": "Closed Nov 28: not scored. Press Score to score it anyway.",
                      "said": "the posting is closed (Nov 28), so it was not scored"}


# -- every way of scoring leaves a closed job alone

@pytest.mark.parametrize("twice", [True, False], ids=["closed", "checking"])
def test_the_background_line_and_every_listing_leave_it_out(env, asked, twice):
    cfg, store = env
    assert INITECH in [e.job.key for e in watch.unscored(cfg, store)]
    close(store, INITECH, twice)
    assert INITECH not in [e.job.key for e in watch.unscored(cfg, store)]
    assert INITECH not in [e.job.key for e in watch.unscored(cfg, store, again={INITECH})]
    assert INITECH not in watch.unscored_reasons(cfg, store)  # not in line: its own reason below
    assert asked == []


@pytest.mark.parametrize("twice", [True, False], ids=["closed", "checking"])
def test_the_digest_scoring_and_rescore_leave_it_out(env, asked, twice):
    cfg, store = env
    rid = watch.resume_id(cfg.resume, cfg.prompts)
    store.save_score(INITECH, rid, {**FIT, "scored_by": "agy:other"})  # scored by another model: --rescore's job
    close(store, INITECH, twice)
    assert watch.rescore_line(cfg, store) == []
    digest = watch.build_digest(cfg, store, include_seen=True, score_top=10)
    assert INITECH not in asked and INITECH not in [e.job.key for e in digest.entries]


@pytest.mark.parametrize("twice", [True, False], ids=["closed", "checking"])
def test_score_entries_never_calls_the_scorer_for_it(env, asked, twice):
    """The one place every score goes through: a closed job handed to it anyway (lined up before it closed, say) is
    dropped, counted, and no error."""
    cfg, store = env
    stale = entry(cfg, store, INITECH)  # read while open: its record says so
    close(store, INITECH, twice)
    skipped = {}
    assert watch.score_entries(cfg, store, [stale], progress=lambda m: None, background=True, by="background",
                               skipped=skipped) == (0, {})
    assert asked == [] and skipped[INITECH]["code"] == ("closed" if twice else "checking")
    assert store.score(INITECH, watch.resume_id(cfg.resume, cfg.prompts)) is None
    assert store.scores_skipped() == {("closed" if twice else "checking"): 1}
    assert store.company_usage() == {}  # a skipped job counts toward no cap


def test_a_job_lined_up_open_and_closed_before_its_turn_is_dropped_at_dequeue(env, asked):
    cfg, store = env
    group = watch.unscored(cfg, store)[:2]
    assert group[0].job.key == INITECH
    close(store, INITECH)  # found closed after it was in line, before the scorer took it
    scored, errors = watch.score_entries(cfg, store, group, progress=lambda m: None, background=True)
    assert (scored, errors) == (1, {}) and asked == [group[1].job.key]


def test_the_page_scorer_drops_a_job_closed_while_it_waited(env, asked, monkeypatch):
    cfg, _ = env
    app = App(cfg.path, background=True)
    real = watch.unscored

    def line(*args, **kwargs):
        got = real(*args, **kwargs)
        other = Store(cfg.state)  # the scorer's thread has its own connection, and so does the closing
        close(other, INITECH)  # closes between the line being read and the scorer's turn
        other.close()
        return got
    monkeypatch.setattr("jobwatch.web.unscored", line)
    app.post_fetch({})
    app.scorer.wait(10)
    assert INITECH not in asked and {GLOBEX, ACME} <= set(asked)


def test_force_scores_one_closed_job_and_a_press_of_score_does_too(env, asked):
    cfg, store = env
    close(store, INITECH)
    assert watch.score_entries(cfg, store, [entry(cfg, store, INITECH)], progress=lambda m: None,
                               force=True) == (1, {})
    assert asked == [INITECH]
    close(store, GLOBEX, twice=False)
    got = App(cfg.path).post_score({"key": GLOBEX})  # the Score button
    assert got["score"] == 70 and asked == [INITECH, GLOBEX]
    assert store.scores_skipped() == {}  # a press is no skip


def test_a_rescore_from_the_dialog_is_the_persons_choice_too(env, asked, monkeypatch):
    cfg, store = env
    close(store, INITECH)
    app = App(cfg.path)
    monkeypatch.setattr(App, "_choices", lambda self, cfg, store: [{"backend": "local", "model": "stub", "ready": True,
                                                                    "paused": ""}])
    app.post_rescore({"key": INITECH, "backend": "local", "model": "stub"})
    join("jobwatch-rescore")
    assert asked == [INITECH]


def join(name):
    """Wait for the background thread with this name (a score asked for in the page) to finish."""
    for t in threading.enumerate():
        if t.name == name:
            t.join(10)


# -- a job found open again is scoreable again

def test_a_reopened_job_scores_again(env, asked):
    cfg, store = env
    close(store, INITECH)
    assert INITECH not in [e.job.key for e in watch.unscored(cfg, store)]
    assert store.set_closed(INITECH, False)
    assert closed_state(store.find(INITECH)[1]) is None and watch.closed_why(store.find(INITECH)[1]) is None
    line = watch.unscored(cfg, store)
    assert line[0].job.key == INITECH
    assert watch.score_entries(cfg, store, line[:1], progress=lambda m: None, background=True) == (1, {})
    assert asked == [INITECH]
    close(store, GLOBEX, twice=False)  # found closed once, then found open by the next look: no sticky mark
    store.set_closed(GLOBEX, False)
    assert GLOBEX in [e.job.key for e in watch.unscored(cfg, store)]


# -- the reason shown to the user

def test_a_closed_job_says_why_it_is_not_scored(env):
    cfg, store = env
    job, rec = store.find(INITECH)
    assert watch.unscored_reason(cfg, store, job, record=rec)["code"] == "queued"  # open: in line
    store.set_status([INITECH], "queued")
    for twice, code in ((False, "checking"), (True, "closed")):
        rec = close(store, INITECH, twice)
        why = watch.unscored_reason(cfg, store, job)
        assert why["code"] == code and why["text"].endswith("not scored. Press Score to score it anyway.")
        assert watch.unscored_reason(cfg, store, job, record=rec) == why
        assert next(j for j in App(cfg.path).get_queue({}) if j["key"] == INITECH)["unscored"]["code"] == code


# -- Read posting

def alert_job(store):
    return store.add("Globex", "Machine Learning Engineer", url=LI, status="queued",
                     note="From a LinkedIn job alert").key


def read(app, **more):
    return app.ext_posting({"linkedin": "4000000001", "company": "Globex", "title": "Machine Learning Engineer",
                            "text": "Train machine learning models for Globex. " * 8, **more})


def test_read_posting_on_a_closed_page_reads_it_and_does_not_score(env, asked):
    cfg, store = env
    key = alert_job(store)
    app = App(cfg.path)
    got = read(app, closed=True)
    assert got["closed"] and got["has_text"] and got["scoring"] is False
    assert got["not_scored"]["code"] == "closed"
    assert re.search(r"the posting is closed \([A-Z][a-z]{2} \d{1,2}\), so it was not scored$", got["said"])
    assert "scoring now" not in got["said"]
    assert store.find(key)[0].description  # the text was kept
    assert asked == [] and not app.rescoring
    assert watch.unscored_reason(cfg, store, store.find(key)[0])["code"] == "closed"
    assert store.scores_skipped() == {"closed": 1}  # the score this read would have asked for


@pytest.mark.parametrize("phrase", closed_phrases.SAMPLES)
def test_a_read_whose_text_holds_a_closed_notice_is_closed_and_not_scored(env, asked, phrase):
    """The extension sent no `closed` (an older one, or a top card it could not see) but the text has the notice on a
    line of its own: every wording the sites use closes the job, keeps the text and scores nothing."""
    cfg, store = env
    key = alert_job(store)
    app = App(cfg.path)
    got = app.ext_posting({"linkedin": "4000000001", "company": "Globex", "title": "Machine Learning Engineer",
                           "text": f"{phrase}.\n\n" + "Train machine learning models for Globex. " * 8})
    assert got["closed"] is True and got["not_scored"]["code"] == "closed" and got["scoring"] is False, phrase
    assert phrase in got["said"] and "scoring now" not in got["said"]
    assert store.find(key)[0].description and closed_state(store.find(key)[1]) == "closed"
    assert asked == [] and not app.rescoring


def test_the_extension_reporting_closed_with_its_notice_closes_the_job_and_says_the_words(env, asked):
    cfg, store = env
    key = alert_job(store)
    got = read(App(cfg.path), closed=True, closed_text="No longer accepting applications")
    assert got["closed"] and "(No longer accepting applications)" in got["said"] and got["scoring"] is False
    assert closed_state(store.find(key)[1]) == "closed" and asked == []


def test_a_read_with_no_notice_scores_as_before(env, asked):
    cfg, store = env
    key = alert_job(store)
    app = App(cfg.path)
    got = read(app, closed=False, closed_text="")
    assert "closed" not in got and "not_scored" not in got and got["scoring"] is True
    join("jobwatch-score-posted")
    assert asked == [key]


def test_a_closed_notice_inside_a_sentence_of_the_description_is_not_the_notice(env, asked):
    cfg, store = env
    key = alert_job(store)
    text = ("We stay open: applications closed in March are reopened each quarter, and "
            "the position is not accepting applications from agencies. ") * 4
    got = App(cfg.path).ext_posting({"linkedin": "4000000001", "company": "Globex",
                                     "title": "Machine Learning Engineer", "text": text})
    assert "not_scored" not in got and not closed_state(store.find(key)[1])
    join("jobwatch-score-posted")
    assert asked == [key]


def test_the_read_then_score_path_holds_for_a_job_closed_before_the_read(env, asked):
    """Read posting on a job already marked closed whose page said nothing (the gate sits in the read-then-score path
    itself, not only in the line): nothing is asked of the scorer; `force` (the Score button) still scores it."""
    cfg, store = env
    key = alert_job(store)
    close(store, key)
    app = App(cfg.path)
    assert read(app)["scoring"] is False and app.score_posted_in_background(key, replaced=True) is False
    assert asked == []
    done, _ = watch.score_entries(cfg, store, [entry(cfg, store, key)], force=True)
    assert done and asked == [key]  # the person's own press


def test_the_server_tells_every_page_when_a_read_ends_with_no_score_coming(env, asked):
    """read-finished: the page stops the card's "scoring" spinner and shows why. A read that did start scoring says
    nothing here: its score (or score-failed) event ends it."""
    cfg, store = env
    alert_job(store)
    app = App(cfg.path)
    heard = app.events.subscribe()
    got = read(app, closed=True)
    kind, data = heard.get(timeout=2)
    assert kind == "read-finished" and data["key"] == got["key"] and data["closed"] is True and data["scored"] is False
    assert data["code"] == "closed" and "so it was not scored" in data["said"] and heard.empty()
    app2 = App(cfg.path)
    heard2 = app2.events.subscribe()
    store.add("Globex", "Staff Engineer", url="https://www.linkedin.com/jobs/view/4000000002/", status="queued")
    assert app2.ext_posting({"linkedin": "4000000002", "company": "Globex", "title": "Staff Engineer",
                             "text": "Build the Globex platform. " * 10})["scoring"] is True
    join("jobwatch-score-posted")
    assert all(kind != "read-finished" for kind, _ in [heard2.get_nowait() for _ in range(heard2.qsize())])


def test_read_posting_on_a_job_already_marked_closed_does_not_score(env, asked):
    """The card says closed, Read posting is pressed and the page says nothing about it (an older extension): still
    closed, not scored."""
    cfg, store = env
    key = alert_job(store)
    close(store, key)
    got = read(App(cfg.path))
    assert got["not_scored"]["code"] == "closed" and got["scoring"] is False and asked == []
    assert store.scores_skipped() == {"closed": 1}


def test_read_posting_on_an_open_page_still_scores(env, asked):
    cfg, store = env
    key = alert_job(store)
    app = App(cfg.path)
    got = read(app, closed=False)
    assert "not_scored" not in got and got["scoring"] is True and "scoring now" in got["said"]
    join("jobwatch-score-posted")
    assert asked == [key]


def test_read_posting_on_a_reopened_page_scores(env, asked):
    cfg, store = env
    key = alert_job(store)
    close(store, key)
    got = read(App(cfg.path), linkedin=LI, closed=False)  # the job's own page, taking applications again
    assert got["reopened"] and "not_scored" not in got and got["scoring"] is True


def test_a_posting_that_answers_404_is_closed_and_not_scored(env, asked):
    """The company's own posting page answers not found (404 or 410): positive evidence the job is gone, a first look
    ('checking') that already keeps it from being scored."""
    cfg, store = env
    key = alert_job(store)

    def gone(url, *args, **kwargs):
        raise sources.NotFound(f"{url}: HTTP 410")
    got = autofill.posting(cfg, store, {"linkedin": "4000000001", "company": "Globex",
                                        "title": "Machine Learning Engineer", "page_url": POSTING,
                                        "text": "Train machine learning models for Globex. " * 8}, get=gone)
    assert got["not_scored"]["code"] == "checking" and "404 or 410" in got["said"]
    assert "so it looks closed" in store.find(key)[1]["note"]
    assert closed_state(store.find(key)[1]) == "checking"


def test_a_short_page_saying_it_is_closed_marks_the_job_for_a_check(env):
    cfg, store = env
    alert_job(store)
    filled = "Globex Machine Learning Engineer. This position has been filled. " * 4
    got = autofill.posting(cfg, store, {"linkedin": "4000000001", "company": "Globex",
                                        "title": "Machine Learning Engineer", "text": filled})
    assert got["not_scored"]["code"] == "checking" and "position has been filled" in got["said"]


def test_a_page_that_is_open_marks_nothing(env):
    cfg, store = env
    key = alert_job(store)
    got = autofill.posting(cfg, store, {"linkedin": "4000000001", "company": "Globex",
                                        "title": "Machine Learning Engineer",
                                        "text": "Train machine learning models for Globex. " * 8})
    assert "not_scored" not in got and closed_state(store.find(key)[1]) is None


# -- a board job's Read posting (a fund's portfolio board lists the job with its link alone)

BOARD_PAGE = "https://globex.example/job-detail/4711/"
BOARD_TEXT = "Build detection pipelines in Python. You have 5+ years of experience. " * 4


def board_job(store):
    from jobwatch.models import Job
    job = Job(source="vc", company="fund.example/jobs/portfolio-jobs/", id="globex-77", title="Staff Python Engineer",
              url="https://jobs.fund.example/companies/globex/jobs/77", company_name="Globex")
    store.keep(job)
    return job.key


def board_job_two(store):
    from jobwatch.models import Job
    job = Job(source="vc", company="fund.example/jobs/portfolio-jobs/", id="initech-12", title="Platform Engineer",
              url="https://jobs.fund.example/companies/initech/jobs/12", company_name="Initech")
    store.keep(job)
    close(store, job.key)
    return job.key


@pytest.fixture
def served(monkeypatch):
    """The company's own posting page, as JobPosting markup; any other address is a 404."""
    ld = json.dumps({"@type": "JobPosting", "title": "Staff Python Engineer", "description": BOARD_TEXT,
                     "hiringOrganization": {"name": "Globex"}})
    pages = {BOARD_PAGE: f'<html><head><script type="application/ld+json">{ld}</script></head><body>hi</body></html>'}

    def get(url, timeout=30):
        if url.endswith("/robots.txt"):
            return ""
        if url not in pages:
            raise sources.NotFound(url)
        return pages[url]

    monkeypatch.setattr(sources, "get_text", get)
    return pages


def test_read_posting_on_a_closed_board_job_keeps_the_text_and_does_not_score(env, asked, served):
    cfg, store = env
    key = board_job(store)
    close(store, key)
    app = App(cfg.path)
    got = app.post_posting({"key": key, "url": BOARD_PAGE})
    assert got["has_text"] and got["not_scored"]["code"] == "closed" and got["scoring"] is False
    assert got["said"].endswith("so it was not scored") and store.find(key)[0].description
    assert asked == [] and not app.rescoring
    other = board_job_two(store)  # pasted text goes the same way
    pasted = app.post_posting({"key": other, "text": BOARD_TEXT})
    assert pasted["not_scored"]["code"] == "closed" and pasted["scoring"] is False


def test_read_posting_on_an_open_board_job_still_scores(env, asked, served):
    cfg, store = env
    key = board_job(store)
    got = App(cfg.path).post_posting({"key": key, "url": BOARD_PAGE})
    assert "not_scored" not in got and got["scoring"] is True
    join("jobwatch-score-posted")
    assert asked == [key]


def test_a_board_page_that_is_gone_marks_the_job_for_a_check_and_says_so(env, asked, served):
    cfg, store = env
    key = board_job(store)
    own = store.find(key)[0].url  # the job's own link answers 404: its posting is gone
    with pytest.raises(ApiError, match=r"404 or 410.*not scored. Paste its text here if it is still open"):
        App(cfg.path).post_posting({"key": key, "url": own})
    assert closed_state(store.find(key)[1]) == "checking" and asked == []


def test_a_typed_address_that_answers_404_says_nothing_about_the_job(env, asked, served):
    """A mistyped link is the person's slip, not evidence: the old message, and the job is not marked closed."""
    cfg, store = env
    key = board_job(store)
    with pytest.raises(ApiError, match=r"Paste its text here instead"):
        App(cfg.path).post_posting({"key": key, "url": "https://globex.example/gone/"})
    assert closed_state(store.find(key)[1]) is None


# -- the saving shows

def test_the_saving_is_counted_once_a_job_a_day_and_shown(env, asked, capsys):
    cfg, store = env
    close(store, INITECH)
    close(store, GLOBEX, twice=False)
    for _ in range(3):  # asked again and again: one skip a job a day
        watch.score_entries(cfg, store, [entry(cfg, store, INITECH), entry(cfg, store, GLOBEX)],
                            progress=lambda m: None, background=True)
    today = date.today()
    s = scorestats.closed_skipped(store, average=0.05, today=today)
    assert s == {"today": 2, "week": 2, "month": 2, "total": 2, "closed": 1, "checking": 1, "saved_usd": 0.1}
    assert scorestats.summary(cfg, store)["closed_skipped"]["total"] == 2
    cli.main(["-c", str(cfg.path), "scores", "--closed"])
    out = capsys.readouterr().out
    assert "2 today" in out and "2 in all (1 found closed twice, 1 found closed once" in out


def test_scores_closed_says_so_when_nothing_was_spared(env, capsys):
    cfg, _ = env
    cli.main(["-c", str(cfg.path), "scores", "--closed"])
    assert "No score has been skipped for a closed posting yet" in capsys.readouterr().out


# -- jobwatch score KEY [--force]

def test_score_key_skips_a_closed_job_and_force_scores_it(env, asked, capsys):
    cfg, store = env
    close(store, INITECH)
    cli.main(["-c", str(cfg.path), "score", INITECH])
    out = capsys.readouterr().out
    assert "the posting is closed" in out and f"jobwatch score {INITECH} --force" in out and asked == []
    cli.main(["-c", str(cfg.path), "score", INITECH, "--force"])
    assert "70/100" in capsys.readouterr().out and asked == [INITECH]
    assert store.score(INITECH, watch.resume_id(cfg.resume, cfg.prompts))["score"] == 70


def test_score_key_scores_an_open_job_and_force_alone_is_refused(env, asked, capsys):
    cfg, _ = env
    cli.main(["-c", str(cfg.path), "score", GLOBEX])
    assert "70/100" in capsys.readouterr().out and asked == [GLOBEX]
    cli.main(["-c", str(cfg.path), "score", GLOBEX])
    assert "already scored 70/100" in capsys.readouterr().out and asked == [GLOBEX]
    with pytest.raises(SystemExit):
        cli.main(["-c", str(cfg.path), "score", "--force"])


# -- the page

def page_text():
    return resources.files("jobwatch").joinpath("static/index.html").read_text(encoding="utf-8")


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_toast_and_the_card_say_a_closed_posting_was_not_scored(tmp_path):
    js = tmp_path / "read.js"
    js.write_text(page_const("readToast") + page_const("READ_FINISHED") + page_function("afterRead") + """
const closed = { has_text: true, said: "Filled in; scoring now",
  not_scored: { code: "closed", text: "Closed Nov 28: not scored. Press Score to score it anyway.",
                said: "the posting is closed (Nov 28), so it was not scored" } };
const open = { has_text: true, said: "Filled in from Lever; scoring now" };
const a = { key: "a" }, b = { key: "b" }, c = { key: "c" };
afterRead(a, closed); afterRead(b, open); afterRead(c, { has_text: false });
console.log(JSON.stringify({ closed: readToast(closed), open: readToast(open), a: a.unscored, b: b.unscored,
  c: c.unscored }));
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["closed"] == "Read it: the posting is closed (Nov 28), so it was not scored."
    assert out["a"] == {"code": "closed", "text": "Read: the posting is closed (Nov 28), so it was not scored"}
    assert out["open"] == "Filled in from Lever; scoring now" and out["b"]["code"] == "scoring" and "c" not in out


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_regression_a_read_that_ended_closed_never_leaves_a_scoring_card(tmp_path):
    """The 11/28 bug: an extension that reports `closed` but drops `not_scored` left the card at "Posting read:
    scoring it now…" (a spinner for minutes, "Score it first"). The page now reads a closed answer as not scored, and
    the server's read-finished event stands in when the answer says nothing."""
    js = tmp_path / "closed.js"
    js.write_text(page_const("readToast") + page_const("closedRead") + page_const("READ_FINISHED")
                  + page_function("afterRead") + """
const old = { has_text: true, closed: true, said: "Filled in; scoring now" };   // what 0.13.2's bridge sends
const a = { key: "a" }, b = { key: "b" }, c = { key: "c" };
const seen = closedRead(old);
afterRead(a, seen);
READ_FINISHED.set("b", { key: "b", code: "closed", said: "the posting is closed (Nov 28), so it was not scored",
  text: "Closed Nov 28: not scored.", at: Date.now() });
afterRead(b, { has_text: true, said: "Filled in; scoring now" });  // no closed flag at all: the event decides
afterRead(c, { has_text: true, scoring: false, said: "Saved" });   // saved, nothing lined up to score
console.log(JSON.stringify({ toast: readToast(seen), a: a.unscored.code, b: b.unscored, c: c.unscored.code }));
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert re.fullmatch(r"Read it: the posting is closed \([A-Z][a-z]{2} \d{1,2}\), so it was not scored\.",
                        out["toast"])
    assert out["a"] == "closed" and out["c"] == "unscored"
    assert out["b"] == {"code": "closed", "text": "Read: the posting is closed (Nov 28), so it was not scored"}


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_closed_card_keeps_its_score_button_and_shows_the_reason(tmp_path):
    """Score on a closed job's card is the way to score it anyway: the reason codes are not in NO_SCORE_BUTTON, and
    the note under the button is the server's text."""
    js = tmp_path / "card.js"
    js.write_text(page_const("NO_SCORE_BUTTON") + page_const("SCORING_WORD") + page_const("scoringNow")
                  + page_const("ACT") + page_const("actLabel") + page_function("actButton")
                  + page_function("unscoredNote") + page_function("scoreButton") + """
const h = (tag, attrs, ...kids) =>
  ({ tag, attrs: attrs || {}, kids: kids.flat(Infinity).filter(k => k != null && k !== false) });
const icon = name => ({ svg: name });
const closedState = () => "closed", openDetails = () => {}, api = async () => ({}), toast = () => {};
const words = kids => kids.map(k => typeof k === "string" ? k : k.kids ? words(k.kids) : "").join("");
const job = { key: "k", url: "https://example.com/j",
  unscored: { code: "closed", text: "Closed Nov 28: not scored. Press Score to score it anyway." } };
const out = scoreButton(job, true);
console.log(JSON.stringify({ n: out.length, button: out[0].tag, cls: out[0].attrs.class, note: words(out[1].kids) }));
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["button"] == "button" and "act-score" in out["cls"]
    assert out["note"] == "Closed Nov 28: not scored. Press Score to score it anyway."


def test_the_page_listens_for_a_skipped_score_and_settings_says_closed_jobs_are_not_scored():
    page = page_text()
    assert 'es.addEventListener("score-skipped"' in page and "Not scored: ${d.said}" in page
    assert "never scored on its own" in page and "closed_skipped" in page
    assert "function closedSavedNote" in page
    assert "function afterRead" in page and "toast(readToast(r))" in page
