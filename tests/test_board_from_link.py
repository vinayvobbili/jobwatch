"""A company's board that isn't found from its name (Workday, Oracle, Jibe, Avature and the like have an address the
name doesn't give) is found from a link the person pastes, in the page, not from the command line: the name lookup
fails with a plain message and a code the page keys on, a link finds the board with sample job titles to check it by,
adding it writes the watchlist (comments kept) and can be undone, and a job added from a link offers its company's
board. No network: the boards are canned (the `web` fixture). Companies are made up."""

import json

import pytest

from jobwatch import cli, config, suggest
from jobwatch.store import Store
from jobwatch.watch import save_job
from jobwatch.web import App

from .conftest import TOKEN, request
from .test_suggest import umbrella_board

OK = {"X-Jobwatch-Token": TOKEN}
UMBRELLA_JOB = "https://job-boards.greenhouse.io/umbrella/jobs/501"
OWN_SITE_JOB = "https://careers.globex-example.test/us/en/job/R-1042/field-engineer"
HAND_WRITTEN = (
    "# My watchlist: companies first, then what I filter on\n"
    "companies:\n  - greenhouse:acme  # the one I applied to\n  - lever:globex\n"
    "filters:\n  locations: [remote, Denver]  # Denver is home\n"
    "state: state.db\ncache: cache\n"
)


def post(server, path, body):
    status, data = request(server, "POST", path, body, headers=OK)
    return status, json.loads(data)


def test_a_name_with_no_board_says_so_in_plain_words_with_a_code(server, web):
    status, got = post(server, "/api/suggestions/add", {"company": "Wayne Enterprises"})
    assert status == 400 and got["code"] == "board_not_found_by_name"
    assert got["error"] == ("I couldn't find Wayne Enterprises's job board from its name. Many companies' boards can "
                            "only be found from a link: paste a link to the company's careers page or to any one "
                            "of its jobs.")
    assert "`" not in got["error"] and "jobwatch find" not in got["error"]  # no command line advice in the page


def test_a_company_watched_under_another_spelling_adds_nothing_and_says_as_what(server, web, watchlist):
    config.add_board(watchlist, "lever:tug", "The Umbrella Garden")
    before = watchlist.read_text()
    status, got = post(server, "/api/suggestions/add", {"company": "Umbrella Garden / TUG"})
    assert status == 200 and got["already"] is True
    assert (got["added"], got["watched_as"]) == ("lever:tug", "The Umbrella Garden")
    assert watchlist.read_text() == before


def test_other_errors_carry_no_code(server):
    status, got = post(server, "/api/suggestions/add", {"company": ""})
    assert status == 400 and "code" not in got and got["error"] == "Say which company."
    status, got = post(server, "/api/suggestions/dismiss", {"company": "Nobody"})
    assert status == 404 and "jobwatch" not in got["error"]


def test_the_command_line_keeps_its_own_wording(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        save_job(store, company="Wayne Enterprises", title="Field Engineer", status="queued", boards=cfg.boards)
    finally:
        store.close()
    with pytest.raises(SystemExit, match="Run `jobwatch find` with that link"):
        cli.main(["-c", str(watchlist), "suggest", "--add", "Wayne Enterprises"])
    store = Store(cfg.state)
    try:
        with pytest.raises(suggest.BoardNotFound) as raised:
            suggest.accept(cfg, store, "Wayne Enterprises", create=True)
        assert raised.value.code == "board_not_found_by_name" and raised.value.company == "Wayne Enterprises"
    finally:
        store.close()
    with pytest.raises(SystemExit, match=r"no suggested company matches 'Nobody': see `jobwatch suggest`"):
        cli.main(["-c", str(watchlist), "suggest", "--add", "Nobody"])


def test_a_link_finds_the_board_with_sample_titles_to_check_it_by(web, watchlist):
    umbrella_board(web)
    app = App(watchlist)
    (hit,) = app.post_find({"company": UMBRELLA_JOB})
    assert hit["entry"] == "greenhouse:umbrella" and hit["what"] == "Greenhouse board"
    assert hit["open_roles"] == "1" and hit["sample_titles"] == ["Field Engineer"]
    assert hit["careers"] == "https://job-boards.greenhouse.io/umbrella"
    assert suggest.board_words("workday") == "Workday board" and suggest.board_words("sitemap") == "careers site"


def test_watching_the_board_found_writes_the_entry_and_keeps_the_comments(web, watchlist):
    watchlist.write_text(HAND_WRITTEN)
    umbrella_board(web)
    app = App(watchlist)
    got = app.post_board_watch({"entry": "greenhouse:umbrella", "name": "Umbrella"})
    assert got == {"added": True, "entry": "greenhouse:umbrella", "name": "Umbrella", "companies": 3}
    text = watchlist.read_text()
    assert "# My watchlist: companies first" in text and "# the one I applied to" in text and "# Denver is home" in text
    assert (watchlist.parent / "jobwatch.yaml.bak").read_text() == HAND_WRITTEN
    assert [(b.entry, b.name) for b in config.load(watchlist).boards][-1] == ("greenhouse:umbrella", "Umbrella")
    # Watched already: nothing added (the page offers no Undo, so Undo can't remove one it didn't add)
    assert app.post_board_watch({"entry": "greenhouse:umbrella", "name": "Umbrella"})["added"] is False


def test_undo_takes_the_board_off_again(web, watchlist):
    watchlist.write_text(HAND_WRITTEN)
    app = App(watchlist)
    app.post_board_watch({"entry": "greenhouse:umbrella", "name": "Umbrella"})
    assert app.post_board_unwatch({"entry": "greenhouse:umbrella"}) == {"entry": "greenhouse:umbrella",
                                                                        "companies": 2}
    assert "umbrella" not in watchlist.read_text() and "# the one I applied to" in watchlist.read_text()
    from jobwatch.web import ApiError
    with pytest.raises(ApiError, match="isn't on your watchlist any more"):
        app.post_board_unwatch({"entry": "greenhouse:umbrella"})
    with pytest.raises(ApiError, match="Pick a board"):
        app.post_board_watch({"entry": " "})


def test_a_board_that_cant_be_added_says_why_in_words(server):
    status, got = post(server, "/api/boards/watch", {"entry": "nosuchsource:umbrella", "name": "Umbrella"})
    assert status == 400 and "`" not in got["error"]


def test_a_job_added_from_a_board_link_offers_that_board_in_one_click(web, watchlist):
    umbrella_board(web)
    app = App(watchlist)
    got = app.post_add({"url": UMBRELLA_JOB, "status": "queued"})
    assert got["read"] is True
    assert got["board_offer"] == {"company": "Umbrella", "link": UMBRELLA_JOB, "entry": "greenhouse:umbrella"}


def test_a_job_added_from_the_companys_own_site_offers_to_find_its_board_from_the_link(web, watchlist):
    app = App(watchlist)
    got = app.post_add({"url": OWN_SITE_JOB, "company": "Globex Careers", "title": "Field Engineer",
                        "status": "queued"})
    assert got["board_offer"] == {"company": "Globex Careers", "link": OWN_SITE_JOB, "entry": None}


def test_a_job_without_a_board_link_offers_a_look_by_name_never_for_a_watched_or_declined_company(web, watchlist):
    app = App(watchlist)
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        job = save_job(store, company="Hooli", title="Platform Engineer", status="queued", boards=cfg.boards)[0]
        watched = save_job(store, company="Initech", title="Field Engineer", status="queued", boards=cfg.boards)[0]
    finally:
        store.close()
    # no link, or a listing site's: the board is looked for by the company's name
    for link in ("", None, "   ", "https://www.linkedin.com/jobs/view/4000000001/", "https://www.indeed.com/viewjob?jk=1",
                 "https://www.ziprecruiter.com/jobs/hooli-1", "https://jobs.theladders.com/job/1"):
        assert suggest.watch_offer(cfg, job, link) == {"company": "Hooli", "link": "", "entry": None}
        assert suggest.watch_offer(cfg, job, link, by_name=False) is None
    assert suggest.watch_offer(cfg, watched, OWN_SITE_JOB) is None  # Initech's board is on the list
    assert suggest.watch_offer(cfg, watched, "") is None
    assert suggest.watch_offer(cfg, job, OWN_SITE_JOB)["entry"] is None
    got = app.post_add({"company": "Hooli", "title": "Staff Engineer", "status": "queued"})
    assert got["board_offer"]["link"] == ""
    # No thanks is remembered: the company isn't offered again
    assert app.post_board_decline({"company": "Hooli"})["declined"]
    assert "board_offer" not in app.post_add({"company": "Hooli", "title": "SRE", "status": "queued"})
    assert "board_offer" not in app.post_add({"url": "https://hooli.example/careers/1", "company": "Hooli",
                                               "title": "Data Engineer", "status": "queued"})


def test_a_pasted_link_finds_its_board_and_an_unreadable_one_can_be_kept_to_add_jobs_by_link(server, web, watchlist):
    umbrella_board(web)
    status, hits = post(server, "/api/find", {"company": UMBRELLA_JOB})
    assert status == 200 and [h["entry"] for h in hits] == ["greenhouse:umbrella"]
    # a link that doesn't open: said in words, with a code the page offers to keep the company on
    status, got = post(server, "/api/find", {"company": OWN_SITE_JOB})
    assert status == 400 and got["code"] == "link_unreadable" and OWN_SITE_JOB not in got["error"]
    boards = config.load(watchlist).boards
    status, got = post(server, "/api/companies/keep", {"company": "Globex Careers"})
    assert status == 200 and got["kept"] == ["Globex Careers"]
    assert post(server, "/api/companies/keep", {"company": "globex careers"})[1]["kept"] == ["Globex Careers"]
    assert config.load(watchlist).suggest.watch_always == ("Globex Careers",)
    assert config.load(watchlist).boards == boards  # kept to look for, not watched: no board was added
    assert post(server, "/api/companies/keep", {"company": " "})[0] == 400


def test_a_link_given_to_a_job_added_by_hand_offers_the_board_too(web, watchlist):
    umbrella_board(web)
    app = App(watchlist)
    key = app.post_add({"company": "Umbrella", "title": "Field Engineer", "status": "queued"})["key"]
    got = app.post_posting({"key": key, "url": UMBRELLA_JOB})
    assert got["board_offer"] == {"company": "Umbrella", "link": UMBRELLA_JOB, "entry": "greenhouse:umbrella"}
    # Pasted text alone gives no link, so nothing to offer
    other = app.post_add({"company": "Hooli", "title": "Staff Engineer", "status": "queued"})["key"]
    assert "board_offer" not in app.post_posting({"key": other, "text": "Build things."})
