"""A company's board taken from the links saved with its jobs (suggestlinks.py), before anyone is asked for one.
No network: the boards are canned (the `web` fixture), and every name is made up."""

import pytest

from jobwatch import config, sources, suggest
from jobwatch.store import Store
from jobwatch.watch import save_job

from .conftest import FakeWeb, iso
from .test_oracle import API, BOARD, DETAIL, SITE, detail_url
from .test_suggest import added, umbrella_board

TITLE = DETAIL["items"][0]["Title"]
JOB_URL = f"{SITE}/job/342776"
INDEED = "https://www.indeed.com/viewjob?jk=abc123"
UMBRELLA_JOB = "https://job-boards.greenhouse.io/umbrella/jobs/501"


def tracked(watchlist, company="Hooli",title=TITLE, text="", status="applied"):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    job, _ = save_job(store, link=INDEED, company=company, title=title, text=text, status=status, boards=cfg.boards)
    return cfg, store, job


def oracle_posting(web):
    web.responses[detail_url("342776")] = DETAIL


def test_a_link_in_the_posting_text_names_the_board(web, watchlist):
    oracle_posting(web)
    cfg, store, _ = tracked(watchlist, text=f"We build things. Apply at {JOB_URL}.")
    [s] = suggest.suggestions(cfg, store, look=True)
    assert (s.entry, s.found_by) == (f"oracle:{BOARD}", "posting")
    assert web.calls and all(u.startswith(API) for u in web.calls)  # no name guessed, Indeed never read


def test_a_none_found_earlier_is_looked_for_again_once_links_are_there(web, watchlist):
    oracle_posting(web)
    cfg, store, job = tracked(watchlist, text=f"Apply at {JOB_URL}")
    store.note_unwatched("hooli", "Hooli", job.key)
    store.set_unwatched_board("hooli", "")  # looked for before saved links were read
    [s] = suggest.suggestions(cfg, store)
    assert s.entry is None and not s.to_dict()["looked_up"]  # so the page asks for the look
    cfg, s = suggest.accept(cfg, store, "Hooli")
    assert s.entry == f"oracle:{BOARD}" and s.entry in {b.entry for b in cfg.boards}


def test_the_second_link_is_read_too(web, watchlist):
    oracle_posting(web)
    cfg, store, job = tracked(watchlist)
    store.set_alert_url(job.key, JOB_URL)
    [s] = suggest.suggestions(cfg, store, look=True)
    assert s.entry == f"oracle:{BOARD}"


def test_another_companys_board_is_not_taken_and_its_link_not_read_twice(web, watchlist):
    umbrella_board(web)  # its one role is a Field Engineer, and it names itself the employer
    cfg, store, _ = tracked(watchlist, title="Senior Platform Engineer", text=f"Our client: {UMBRELLA_JOB}")
    [s] = suggest.suggestions(cfg, store, look=True)
    assert s.entry == ""
    web.calls.clear()
    [s] = suggest.suggestions(cfg, store)
    assert s.entry == "" and s.to_dict()["looked_up"]
    with pytest.raises(suggest.BoardNotFound):
        suggest.accept(cfg, store, "Hooli")


def test_a_board_that_names_the_company_as_employer_is_taken(web, watchlist):
    umbrella_board(web)
    cfg, store, _ = tracked(watchlist, company="Umbrella", title="Data Engineer", text=f"See {UMBRELLA_JOB}")
    [s] = suggest.suggestions(cfg, store, look=True)
    assert (s.entry, s.found_by) == ("greenhouse:umbrella", "posting")


def test_a_taken_down_posting_still_leads_to_a_board_with_the_title(web, watchlist):
    web.responses["https://api.lever.co/v0/postings/globex-hiring?mode=json"] = [{
        "id": "g-2", "text": "Cloud Platform Reliability Engineer","hostedUrl": "https://jobs.lever.co/globex-hiring/g-2",
        "categories": {"location": "Remote"}, "createdAt": iso(2), "descriptionPlain": "Python.", "lists": []}]
    cfg, store, _ = tracked(watchlist, title="Cloud Platform Reliability Engineer",
                            text="Apply: https://jobs.lever.co/globex-hiring/g-1")
    [s] = suggest.suggestions(cfg, store, look=True)
    assert s.entry == "lever:globex-hiring"


def test_robots_txt_is_kept_to(web, watchlist, monkeypatch):
    oracle_posting(web)
    host = "https://eeho.fa.us2.oraclecloud.com"
    monkeypatch.setattr(sources, "get_text", FakeWeb({f"{host}/robots.txt": "User-agent: *\nDisallow: /"}))
    cfg, store, _ = tracked(watchlist, text=f"Apply at {JOB_URL}")
    [s] = suggest.suggestions(cfg, store, look=True)
    assert s.entry == "" and not any("oraclecloud" in u for u in web.calls)


def test_a_check_watches_the_board_a_saved_link_names(web, watchlist):
    oracle_posting(web)
    watchlist.write_text(watchlist.read_text() + "suggestions:\n  auto_watch: true\n")
    cfg, store, _ = tracked(watchlist, text=f"Apply at {JOB_URL}")
    cfg, found = suggest.auto_watch(cfg, store)
    assert [s.entry for s in found] == [f"oracle:{BOARD}"]
    added(cfg, store, "Hooli", "Another Role")  # watched now: nothing more to suggest
    assert suggest.suggestions(cfg, store) == []
