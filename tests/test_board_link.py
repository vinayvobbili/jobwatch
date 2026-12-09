"""A job's title opens the company's own posting (the source of truth), and LinkedIn or Indeed is the fallback: the
LinkedIn link a job came in by is kept as a second link (alert_url), a job whose text is already kept is given the
company's posting as its link when a watched board's kept postings have it (boardfirst.relink, asking no board), and
the cards and tables get both links. No network: the boards are canned (the `web` fixture). Every company, board and
job is made up."""

import pytest
import yaml

from jobwatch import alerts, boardfirst, config, report
from jobwatch import web as webmod
from jobwatch.store import Store
from jobwatch.watch import fetch_all, queue, save_job

LI = "https://www.linkedin.com/jobs/view/{}/"
TEXT = "&lt;p&gt;Build &lt;b&gt;Rust&lt;/b&gt; services for the platform team. Pay $150,000 - $190,000 USD&lt;/p&gt;"
GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true"
BOARD_URL = "https://job-boards.greenhouse.io/umbrellacorp/jobs/{}"


def posting(job_id, title, place="Remote, United States"):
    return {"id": job_id, "title": title, "company_name": "Umbrella", "content": TEXT,
            "absolute_url": BOARD_URL.format(job_id), "location": {"name": place}, "offices": [], "metadata": [],
            "departments": []}


@pytest.fixture
def watchlist(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": [{"board": "greenhouse:umbrellacorp", "name": "Umbrella"}],
        "filters": {"locations": ["remote", "Boulder"], "max_age_days": 30}, "state": "state.db", "cache": "cache"}))
    return path


@pytest.fixture
def state(watchlist):
    store = Store(config.load(watchlist).state)
    yield store
    store.close()


def linkedin_job(store, title, company="Umbrella", place="Remote, United States", text="Read from LinkedIn. " * 20,
                 n=1, status="queued"):
    """A job the browser extension read from its LinkedIn page: its link is LinkedIn's, and it has its text."""
    job = store.add(company, title, url=LI.format(4100000000 + n), status=status, location=place, description=text)
    return job.key


def kept_board(web, watchlist, state, *postings):
    web.responses[GREENHOUSE.format("umbrellacorp")] = {"jobs": list(postings)}
    fetch_all(config.load(watchlist), state)


def test_a_linkedin_job_with_text_gets_the_board_posting_as_its_link(web, watchlist, state):
    kept_board(web, watchlist, state, posting(7, "Senior Platform Engineer"), posting(8, "Sales Lead"))
    key = linkedin_job(state, "Sr. Platform Engineer")
    moved = boardfirst.relink(state, config.load(watchlist).boards)
    assert [(j.key, f.url) for j, f in moved] == [(key, BOARD_URL.format(7))]
    job, rec = state.find(key)
    assert job.url == BOARD_URL.format(7)
    assert rec["alert_url"] == LI.format(4100000001)
    assert boardfirst.alert_link(rec) == LI.format(4100000001)
    assert "Read from LinkedIn" in job.description  # its text stays: only the link moves
    assert "the alert's link was " + LI.format(4100000001) in rec["note"]
    assert boardfirst.company_posting(job, rec) == job.url  # a job added by hand has no via: the alert link counts
    assert boardfirst.relink(state, config.load(watchlist).boards) == []  # done: nothing left to move


def test_the_check_links_them_and_says_so_in_activity(web, watchlist, state):
    """A new job below a good fit isn't one the text backfill (test_board_text.py) looks for: this step links it."""
    key = linkedin_job(state, "Platform Engineer", status="new")
    kept_board(web, watchlist, state, posting(7, "Platform Engineer"))
    assert state.find(key)[0].url == BOARD_URL.format(7)
    said = [a for a in state.activity() if a["text"].startswith("Linked")]
    assert said[0]["text"] == "Linked 1 LinkedIn/Indeed job to the company's own posting"
    assert [j["key"] for j in said[0]["jobs"]] == [key]


@pytest.mark.parametrize("postings, title, place", [
    ([posting(7, "Platform Engineer", "Boulder, CO"), posting(9, "Platform Engineer", "Denver, CO")],
     "Platform Engineer", "United States"),                                   # two that could be it: none
    ([posting(7, "Platform Engineer", "London, UK")], "Platform Engineer", "Boulder, CO"),  # another country
    ([posting(8, "Sales Lead")], "Platform Engineer", "Remote, United States"),             # not on the board
])
def test_an_unsure_match_leaves_the_linkedin_link(web, watchlist, state, postings, title, place):
    kept_board(web, watchlist, state, *postings)
    key = linkedin_job(state, title, place=place)
    assert boardfirst.relink(state, config.load(watchlist).boards) == []
    job, rec = state.find(key)
    assert job.url == LI.format(4100000001) and not rec["alert_url"]


def test_another_company_is_left_alone(web, watchlist, state):
    kept_board(web, watchlist, state, posting(7, "Platform Engineer"))
    a = linkedin_job(state, "Platform Engineer", company="Globex")
    assert boardfirst.relink(state, config.load(watchlist).boards) == []
    assert state.find(a)[0].url == LI.format(4100000001)


def test_a_dry_run_changes_nothing(web, watchlist, state):
    kept_board(web, watchlist, state, posting(7, "Platform Engineer"))
    key = linkedin_job(state, "Platform Engineer")
    assert len(boardfirst.relink(state, config.load(watchlist).boards, dry_run=True)) == 1
    assert state.find(key)[0].url == LI.format(4100000001)


def test_an_indeed_job_is_linked_too(web, watchlist, state):
    kept_board(web, watchlist, state, posting(7, "Platform Engineer"))
    job = state.add("Umbrella", "Platform Engineer", url="https://www.indeed.com/viewjob?jk=abc123def456",
                    status="queued", description="Read from Indeed. " * 20)
    assert len(boardfirst.relink(state, config.load(watchlist).boards)) == 1
    assert state.find(job.key)[1]["alert_url"] == "https://www.indeed.com/viewjob?jk=abc123def456"


def test_a_job_with_a_company_link_of_its_own_is_never_touched(web, watchlist, state):
    kept_board(web, watchlist, state, posting(7, "Platform Engineer"))
    job = state.add("Umbrella", "Platform Engineer", url="https://umbrella.example.com/careers/platform",
                    status="queued", description="Pasted. " * 30)
    assert boardfirst.relink(state, config.load(watchlist).boards) == []
    assert state.find(job.key)[0].url == "https://umbrella.example.com/careers/platform"


def test_filling_a_textless_alert_job_from_the_board_keeps_the_alert_link(web, watchlist, state):
    kept_board(web, watchlist, state, posting(7, "Platform Engineer"))
    job = alerts.email_job(alerts.Alert("Platform Engineer", "Umbrella", "Remote, United States",
                                        url=LI.format(4100000002), site="linkedin", via="linkedin-alert"))
    state.keep(job)
    state.set_via(job.key, "linkedin-alert")
    alerts.backfill(config.load(watchlist), state)
    found, rec = state.find(job.key)
    assert found.url == BOARD_URL.format(7) and rec["alert_url"] == LI.format(4100000002)


def test_a_linkedin_job_found_on_the_board_when_added_keeps_the_linkedin_link(web, watchlist, state):
    web.responses[GREENHOUSE.format("umbrellacorp")] = {"jobs": [posting(7, "Platform Engineer")]}
    cfg = config.load(watchlist)
    job, _ = save_job(state, link=LI.format(4100000003), company="Umbrella", title="Platform Engineer",
                      boards=cfg.boards)
    assert job.url == BOARD_URL.format(7)
    assert state.find(job.key)[1]["alert_url"] == LI.format(4100000003)
    fetch_all(cfg, state)  # a later fetch rewrites the board's job: the alert link is a column, not in its data
    assert boardfirst.alert_link(state.find(job.key)[1]) == LI.format(4100000003)


@pytest.mark.parametrize("note", [
    "2026-11-20: Posting found on the company's board; the alert's link was https://www.linkedin.com/jobs/view/5/",
    "queued. Found on LinkedIn: https://www.linkedin.com/jobs/view/5/",
    "2026-11-20: From a LinkedIn job alert: https://www.linkedin.com/jobs/view/5/ and more words",
])
def test_a_link_noted_before_it_had_a_place_of_its_own_is_still_found(note):
    assert boardfirst.alert_link({"note": note}) == "https://www.linkedin.com/jobs/view/5/"


def test_no_alert_link_without_one():
    assert boardfirst.alert_link({"note": "Spoke with Dana; the posting is on https://umbrella.example.com/"}) == ""
    assert boardfirst.alert_link({"note": None, "alert_url": None}) == ""
    assert boardfirst.alert_link({"alert_url": "https://www.indeed.com/viewjob?jk=1", "note": ""}) \
        == "https://www.indeed.com/viewjob?jk=1"


def test_the_digest_markdown_names_the_second_link(web, watchlist, state):
    kept_board(web, watchlist, state, posting(7, "Platform Engineer"))
    linkedin_job(state, "Platform Engineer")
    boardfirst.relink(state, config.load(watchlist).boards)
    text = report.queue_markdown(queue(config.load(watchlist), state))
    assert f"]({BOARD_URL.format(7)})" in text and f"Also on: {LI.format(4100000001)}" in text


def test_the_pages_job_entry_carries_the_second_link(web, watchlist, state):
    kept_board(web, watchlist, state, posting(7, "Platform Engineer"))
    key = linkedin_job(state, "Platform Engineer")
    boardfirst.relink(state, config.load(watchlist).boards)
    entry = next(e for e in queue(config.load(watchlist), state) if e.job.key == key)
    out = webmod.App._entry(config.load(watchlist), entry)
    assert out["url"] == BOARD_URL.format(7) and out["alert_url"] == LI.format(4100000001)
    assert out["company_posting"] == BOARD_URL.format(7)


def test_the_mcp_tools_carry_the_second_link_too(web, watchlist, state, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    kept_board(web, watchlist, state, posting(7, "Platform Engineer"))
    key = linkedin_job(state, "Platform Engineer")
    boardfirst.relink(state, config.load(watchlist).boards)
    (queued,) = [q for q in mcp.list_queued_jobs() if q["key"] == key]
    assert queued["url"] == BOARD_URL.format(7) and queued["alert_url"] == LI.format(4100000001)
    state.set_status([key], "applied")
    (applied,) = [a for a in mcp.list_applications() if a["key"] == key]
    assert applied["url"] == BOARD_URL.format(7) and applied["alert_url"] == LI.format(4100000001)


def test_a_job_with_no_second_link_says_none(web, watchlist, state, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    key = linkedin_job(state, "Sales Lead")
    (queued,) = [q for q in mcp.list_queued_jobs() if q["key"] == key]
    assert queued["url"] == LI.format(4100000001) and queued["alert_url"] is None
