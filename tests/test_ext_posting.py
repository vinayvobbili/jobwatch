"""POST /ext/posting: the posting the person has open on LinkedIn (or on the company's site) fills in the job
jobwatch has from an alert, or adds one."""

import json
import threading
import time

import pytest

from jobwatch import autofill, config, linkedin, sources
from jobwatch.store import Store, closed_state
from jobwatch.web import App

from .conftest import TOKEN, request

LI = "https://www.linkedin.com/jobs/view/4000000001/"
LEVER_POSTING = "https://jobs.lever.co/globex/aaaa-1111"


@pytest.fixture
def app(watchlist, web):
    return App(watchlist)


def _job(app, key):
    store = Store(config.load(app.path).state)
    try:
        return store.find(key)
    finally:
        store.close()


def _alert_job(app, company="Globex", title="Machine Learning Engineer", url=LI):
    """A job as an alert email leaves it: title, company and the LinkedIn link, no text (kept as is, not matched to
    the company's board as adding it by hand would)."""
    store = Store(config.load(app.path).state)
    try:
        return store.add(company, title, url=url, status="queued", note="From a LinkedIn job alert").key
    finally:
        store.close()


def test_the_company_posting_fills_in_the_job_from_its_linkedin_id(app):
    key = _alert_job(app)
    got = app.ext_posting({"linkedin": "https://www.linkedin.com/jobs/view/machine-learning-engineer-at-globex-4000000001/",
                           "company": "Globex", "title": "Machine Learning Engineer",
                           "page_url": LEVER_POSTING + "?utm_source=linkedin", "text": "ignored"})
    assert got["key"] == key and not got["added"] and got["has_text"] and got["where"] == "queue"
    assert got["said"] == "Filled in from Lever; scoring now"
    job, rec = _job(app, key)
    assert "Train machine learning models" in job.description and job.url == LEVER_POSTING
    assert rec["status"] == "queued" and "From a LinkedIn job alert" in rec["note"]
    assert f"Found on LinkedIn: {LI}" in rec["note"]
    # The LinkedIn job is still found by its id (its link is the company's now), and isn't read twice.
    again = app.ext_posting({"linkedin": "4000000001", "company": "Globex", "title": "ML Engineer", "text": "x"})
    assert again["key"] == key and "already has" in again["said"] and "scoring" not in again["said"]


def test_the_linkedin_id_and_the_companys_address_are_enough(app):
    """What the extension sends after Apply opens the company's tab: nothing taken from LinkedIn but the job's id."""
    key = _alert_job(app)
    got = app.ext_posting({"linkedin": LI, "page_url": LEVER_POSTING})
    assert got["key"] == key and got["said"] == "Filled in from Lever; scoring now"


def test_an_easy_apply_job_takes_the_text_from_the_page(app):
    key = _alert_job(app, "Umbrella", "Platform Engineer", LI.replace("1/", "2/"))
    got = app.ext_posting({"linkedin": "https://www.linkedin.com/jobs/view/4000000002/", "company": "Umbrella",
                           "title": "Platform Engineer", "text": "  Run our Kubernetes fleet.  "})
    assert got["said"] == "Filled in from the page's text; scoring now"
    job, rec = _job(app, key)
    assert job.description == "Run our Kubernetes fleet." and job.url.endswith("4000000002/")
    assert "browser extension" in rec["note"]


def test_an_indeed_job_is_found_by_its_key_and_gets_the_text_the_extension_read(app):
    """Read posting on an Indeed page: the job's key (jk) finds the job from its alert link, whatever the page's
    title says, and a closed LinkedIn page's note comes along when the site says so."""
    indeed = "https://www.indeed.com/viewjob?jk=9cf96221e712e37e"
    key = _alert_job(app, "Initech", "Cyber Platform Lead", indeed)
    got = app.ext_posting({"indeed": indeed + "&from=serp", "company": "Initech Federal", "title": "Lead",
                           "text": "Run the cyber platform for Initech.", "closed": True})
    assert got["key"] == key and not got["added"] and got["has_text"] and got["where"] == "queue"
    job, rec = _job(app, key)
    assert job.description == "Run the cyber platform for Initech." and job.url == indeed
    assert "not accepting applications" in rec["note"]
    again = app.ext_posting({"indeed": "9cf96221e712e37e", "text": "x"})
    assert again["key"] == key and "already has" in again["said"]
    new = app.ext_posting({"indeed": "ab12cd34ef56ab78", "company": "Globex", "title": "SRE", "text": "Run Globex."})
    assert new["added"] and "ab12cd34ef56ab78" in _job(app, new["key"])[0].url


def test_a_page_read_again_fills_the_pay_its_header_shows_and_keeps_the_text(app):
    """A job read from Indeed before the reader kept the header's pay: its text says "competitive compensation" and
    no figure. Read again, the page's "Pay:" line sets the posted pay; the saved text stays, a pay never changes."""
    indeed = "https://www.indeed.com/viewjob?jk=9cf96221e712e37e"
    key = _alert_job(app, "Initech", "Security Operations Engineer", indeed)
    first = "Run detections for Initech. Initech offers competitive compensation and benefits."
    app.ext_posting({"indeed": indeed, "text": first})
    assert _job(app, key)[0].pay() == ""
    again = app.ext_posting({"indeed": indeed, "text": f"Pay: $150,000 - $160,000 a year\n\n{first}"})
    job, rec = _job(app, key)
    assert job.pay() == "$150K–$160K" and job.description == first
    assert "posted pay set to $150K–$160K" in again["said"]
    assert "Posted pay $150K–$160K read from the page" in rec["note"]
    app.ext_posting({"indeed": indeed, "text": f"Pay: $90,000 - $95,000 a year\n\n{first}"})
    assert _job(app, key)[0].pay() == "$150K–$160K"  # a pay that is there is never changed


def test_a_job_without_the_linkedin_link_is_found_by_company_and_title(app):
    key = app.post_add({"company": "Umbrella, Inc.", "title": "Platform Engineer (Remote)", "status": "queued"})["key"]
    got = app.ext_posting({"linkedin": "4000000003", "company": "Umbrella", "title": "Platform Engineer",
                           "page_url": "https://careers.umbrella.example/jobs/42", "text": "Run things."})
    assert got["key"] == key
    job, _ = _job(app, key)
    assert job.url == "https://careers.umbrella.example/jobs/42" and job.description == "Run things."


def test_the_companys_own_page_is_saved_as_the_posting(app):
    key = _alert_job(app, "Umbrella", "Platform Engineer", LI.replace("1/", "2/"))
    got = app.ext_posting({"company": "Umbrella", "title": "Platform Engineer", "text": "Run things.",
                           "page_url": "https://careers.umbrella.example/jobs/42?src=li"})
    assert got["key"] == key
    assert _job(app, key)[0].url == "https://careers.umbrella.example/jobs/42?src=li"


def test_a_posting_jobwatch_doesnt_have_is_added(app):
    got = app.ext_posting({"linkedin": "4000000009", "company": "Initech", "title": "Data Scientist",
                           "text": "Models for Initech."})
    assert got["added"] and got["has_text"] and got["said"].startswith("Added. ")
    job, rec = _job(app, got["key"])
    assert job.description == "Models for Initech." and "4000000009" in job.url and rec["status"] == "queued"
    read = app.ext_posting({"company": "Globex", "title": "Staff Machine Learning Engineer",
                            "page_url": LEVER_POSTING})
    assert read["added"] and read["said"] == "Added. Filled in from Lever; scoring now"
    assert _job(app, read["key"])[0].key == "lever:globex:aaaa-1111"


def test_a_job_saved_to_tailor_a_resume_for_is_not_added_without_a_description(app):
    """Fill this application saves an untracked job to build its resume: with no text, nothing is added unasked."""
    body = {"company": "Umbrella", "title": "Site Reliability Engineer", "page_url": "https://careers.umbrella.example/jobs/77",
            "only_with_text": True}
    with pytest.raises(ValueError, match="no job description"):
        app.ext_posting(body)
    assert app.ext_context(body["page_url"])["job"] is None
    got = app.ext_posting({**body, "text": "Keep Umbrella's services up."})
    assert got["added"] and got["has_text"] and _job(app, got["key"])[1]["status"] == "queued"


def test_nothing_to_fill_it_with_says_what_to_do(app):
    _alert_job(app)
    with pytest.raises(ValueError, match="Save this posting to jobwatch"):
        app.ext_posting({"linkedin": "4000000001", "company": "Globex", "title": "Machine Learning Engineer",
                         "page_url": "https://careers.globex.example/apply/7"})
    with pytest.raises(ValueError, match="company and title"):
        app.ext_posting({})


def test_the_extension_posts_it_with_its_token(server):
    token = json.loads(request(server, "GET", "/api/extension", headers={"X-Jobwatch-Token": TOKEN})[1])["token"]
    ok = {"X-Jobwatch-Extension": token}
    body = {"linkedin": "4000000004", "company": "Initech", "title": "Data Scientist", "text": "Models."}
    assert request(server, "POST", "/ext/posting", body)[0] == 403
    status, data = request(server, "POST", "/ext/posting", body, headers=ok)
    assert status == 200 and json.loads(data)["added"]
    status, data = request(server, "POST", "/ext/posting", {}, headers=ok)
    assert status == 400 and "company and title" in json.loads(data)["error"]


CLOSED = {"linkedin": "4000000001", "company": "Globex", "title": "Machine Learning Engineer",
          "text": "Train machine learning models for Globex.", "closed": True}


def test_a_closed_page_marks_a_job_that_already_has_its_text(app):
    """LinkedIn's "No longer accepting applications" must show even when jobwatch had the text already (a job read
    or saved before): the job is marked closed, with a note, and the answer says so."""
    key = _alert_job(app)
    app.ext_posting({"linkedin": "4000000001", "company": "Globex", "title": "Machine Learning Engineer",
                     "text": "Train machine learning models for Globex."})
    assert not _job(app, key)[1]["closed"]
    got = app.ext_posting(CLOSED)
    assert got["key"] == key and got["closed"] is True and "LinkedIn says this posting is closed" in got["said"]
    rec = _job(app, key)[1]
    assert rec["closed"] and closed_state(rec) == "closed"
    assert "LinkedIn says it is not accepting applications any more" in rec["note"]
    again = app.ext_posting(CLOSED)  # a second read adds nothing new, and doesn't add the job twice
    assert again["key"] == key and again["closed"] is True
    assert _job(app, key)[1]["note"].count("not accepting applications") == 1


def test_a_closed_page_marks_a_job_still_without_text_and_a_skipped_one(app):
    key = _alert_job(app)
    store = Store(config.load(app.path).state)
    store.set_status([key], "skipped")
    store.close()
    got = app.ext_posting(CLOSED)
    assert got["key"] == key and got["closed"] and got["has_text"] and got["where"] == "applied"
    job, rec = _job(app, key)
    assert rec["status"] == "skipped" and closed_state(rec) == "closed" and job.description.startswith("Train")


def test_a_closed_page_for_a_job_jobwatch_hasnt_got_adds_it_closed(app):
    got = app.ext_posting({**CLOSED, "linkedin": "4000000077", "company": "Initech"})
    assert got["added"] and got["closed"] and "LinkedIn says this posting is closed" in got["said"]
    assert closed_state(_job(app, got["key"])[1]) == "closed"


def test_an_indeed_closed_page_says_indeed(app):
    got = app.ext_posting({"indeed": "ab12cd34ef56ab78", "company": "Globex", "title": "SRE", "text": "Run Globex.",
                           "closed": True})
    assert "Indeed says this posting is closed" in got["said"]
    assert "Indeed says it is not accepting" in _job(app, got["key"])[1]["note"]


def test_an_open_page_marks_nothing(app):
    key = _alert_job(app)
    got = app.ext_posting({**CLOSED, "closed": False})
    assert not got.get("closed") and "closed" not in got["said"] and not _job(app, key)[1]["closed"]


def test_the_jobs_own_page_open_again_reopens_it(app):
    """Read posting on a job marked closed finds its page taking applications (no closed banner): the mark goes, with
    a note, and the answer says so. A second open read changes nothing more."""
    key = _alert_job(app)
    app.ext_posting(CLOSED)
    got = app.ext_posting({**CLOSED, "linkedin": LI, "closed": False})
    assert got["key"] == key and got["reopened"] and "no longer marked closed" in got["said"]
    rec = _job(app, key)[1]
    assert not rec["closed"] and closed_state(rec) is None
    assert "LinkedIn shows it taking applications again" in rec["note"]
    again = app.ext_posting({**CLOSED, "closed": False})
    assert not again.get("reopened") and _job(app, key)[1]["note"].count("taking applications again") == 1


def test_another_postings_open_page_or_no_closed_word_never_reopens(app):
    """Only the job's own page reopens it: an open posting with the same company and title under another id is
    another opening (added on its own), and a save that says nothing about closed (the popup's) leaves the mark."""
    key = _alert_job(app)
    app.ext_posting(CLOSED)
    other = app.ext_posting({**CLOSED, "linkedin": "4000000055", "closed": False})
    assert other["key"] != key and not other.get("reopened")
    assert closed_state(_job(app, key)[1]) == "closed"
    said = app.ext_posting({k: v for k, v in CLOSED.items() if k != "closed"})
    assert said["key"] == key and not said.get("reopened") and closed_state(_job(app, key)[1]) == "closed"


# -- the answer doesn't wait for slow work

def test_a_job_found_by_its_id_reads_no_other_job(app, monkeypatch):
    """The slowness behind 'jobwatch took too long to answer': every job (a hundred thousand, with their postings'
    text) was read and parsed to find the one the page is for, twice for a page that isn't closed."""
    key = _alert_job(app)

    def never(*a, **k):
        raise AssertionError("every job was read to find one")
    monkeypatch.setattr(Store, "iter_jobs", never)
    got = app.ext_posting({"linkedin": "4000000001", "company": "Globex", "title": "Machine Learning Engineer",
                           "text": "Train models for Globex.", "closed": False})
    assert got["key"] == key and got["has_text"] and not got["added"] and got["where"] == "queue"
    assert app.ext_posting({"linkedin": "4000000001", "closed": True, "text": "x", "company": "Globex",
                            "title": "Machine Learning Engineer"})["closed"]


def test_a_job_told_by_its_company_and_title_is_found_without_reading_every_job(app, monkeypatch):
    key = _alert_job(app)
    monkeypatch.setattr(Store, "iter_jobs", lambda *a, **k: (_ for _ in ()).throw(AssertionError("read every job")))
    got = app.ext_posting({"company": "Globex Inc.", "title": "Machine Learning Engineer", "text": "Models."})
    assert got["key"] == key and not got["added"]


@pytest.fixture
def lookups(app, monkeypatch):
    """The app with its background work on, scoring stubbed out, as `jobwatch ui` runs it."""
    app.background = True
    monkeypatch.setattr(app.scorer, "kick", lambda: None)
    return app


def test_a_slow_board_lookup_never_holds_the_answer(lookups, monkeypatch):
    """A job jobwatch hasn't got is kept with the text the page showed at once; looking for it on the company's own
    board (network reads) goes on behind the answer, and only then replaces the text."""
    started, release = threading.Event(), threading.Event()
    real = linkedin.on_board

    def slow(p, watched=(), get=None, page=None):
        started.set()
        assert release.wait(10)
        return real(p, watched, get, page)
    monkeypatch.setattr(linkedin, "on_board", slow)

    took = time.perf_counter()
    got = lookups.ext_posting({"linkedin": "4000000009", "company": "Globex", "title": "Machine Learning Engineer",
                               "text": "Text from the page."})
    assert time.perf_counter() - took < 5
    assert got["added"] and got["has_text"] and "find_on_board" not in got
    job, rec = _job(lookups, got["key"])
    assert job.description == "Text from the page." and "4000000009" in job.url and rec["status"] == "queued"

    assert started.wait(10)  # the lookup is running, and the page's text is what the job has meanwhile
    assert _job(lookups, got["key"])[0].description == "Text from the page."
    release.set()
    for t in lookups.lookups:
        t.join(10)
    job, rec = _job(lookups, got["key"])
    assert job.key == got["key"] and job.url == LEVER_POSTING and "Train machine learning models" in job.description
    assert rec["status"] == "queued" and "4000000009" in rec["note"]


def test_a_lookup_that_fails_leaves_the_pages_text(lookups, monkeypatch):
    def broken(*a, **k):
        raise sources.SourceError("the board is down")
    monkeypatch.setattr(linkedin, "on_board", broken)
    got = lookups.ext_posting({"linkedin": "4000000010", "company": "Initech", "title": "Data Scientist",
                               "text": "Models for Initech."})
    for t in lookups.lookups:
        t.join(10)
    assert _job(lookups, got["key"])[0].description == "Models for Initech."


def test_find_on_board_gives_the_job_the_companys_posting_and_keeps_its_key(app):
    key = _alert_job(app, "Globex", "Machine Learning Engineer", LI.replace("1/", "7/"))
    store = Store(config.load(app.path).state)
    try:
        store.set_description(key, "Text from the page.")
        said = autofill.find_on_board(config.load(app.path), store, key)
        job, rec = store.find(key)
        assert said.startswith("found on the company's own board") and job.url == LEVER_POSTING
        assert "Train machine learning models" in job.description and rec["status"] == "queued"
    finally:
        store.close()


def test_find_on_board_says_nothing_when_the_company_has_no_such_posting(app):
    key = _alert_job(app, "Globex", "Chief Gardener", LI.replace("1/", "8/"))
    store = Store(config.load(app.path).state)
    try:
        assert autofill.find_on_board(config.load(app.path), store, key) == ""
        assert store.find(key)[0].url == LI.replace("1/", "8/")
    finally:
        store.close()
