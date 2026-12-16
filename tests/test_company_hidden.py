"""A company's page lists the open roles your filters pass and counts the rest (left_out); hidden_roles pages through
those it hides: each with the filter that hid it and why, best fit first then by title, with a title search, in pages
that never hold more than a page's worth. The companies and jobs are made up."""

import json

import pytest

from jobwatch import company, config, filters
from jobwatch.score import resume_id
from jobwatch.store import Store

from .conftest import TOKEN, request
from .test_company import board_job
from .test_staying_card import FIT

OK = {"X-Jobwatch-Token": TOKEN}
GLOBEX = "globex"


@pytest.fixture
def cfg(watchlist):
    cv = watchlist.parent / "cv.md"
    cv.write_text("# Jane Doe")
    watchlist.write_text(watchlist.read_text().replace("filters:\n", "filters:\n  titles: [engineer]\n  min_fit: 60\n")
                         + f"resume: {cv}\n")
    return config.load(watchlist)


@pytest.fixture
def store(cfg):
    s = Store(cfg.state)
    yield s
    s.close()


def fit(cfg, store, key, score):
    store.save_score(key, resume_id(cfg.resume, cfg.prompts, cfg.context_id), {**FIT, "score": score, "flags": []})


@pytest.fixture
def globex(cfg, store):
    """Globex: two engineers who pass, two scored under the fit filter, one in another place, and four tellers (the
    title filter); one more teller skipped, one with a note (both shown on the page, not hidden)."""
    store.sync("lever", GLOBEX, [
        board_job("p1", "Staff Engineer"), board_job("p2", "Data Engineer"),
        board_job("f1", "Platform Engineer"), board_job("f2", "Backend Engineer"),
        board_job("o1", "Network Engineer", locations=["Omaha, NE"]),
        board_job("t1", "Teller"), board_job("t2", "Teller II"), board_job("t3", "Senior Teller"),
        board_job("t4", "Teller Lead"), board_job("t5", "Teller Trainee"), board_job("t6", "Teller Aide")])
    fit(cfg, store, "lever:globex:p1", 82)
    fit(cfg, store, "lever:globex:f1", 38)
    fit(cfg, store, "lever:globex:f2", 45)
    fit(cfg, store, "lever:globex:t1", 20)  # scored, but the title filter comes first
    store.set_status(["lever:globex:t5"], "skipped")
    store.track("lever:globex:t6", next_step="hear back from the referrer")
    return cfg


def titles(v):
    return [j["title"] for j in v["jobs"]]


def test_the_count_and_the_reasons_match_what_the_page_counts_as_left_out(globex, store):
    v = company.view(globex, store, GLOBEX)
    h = company.hidden_roles(globex, store, v["key"])
    assert h["total"] == v["left_out"] == 7 and h["by"] == v["left_out_by"] == {"title": 4, "place": 1, "fit": 2}
    assert h["company"] == "Globex" and h["key"] == v["key"]


def test_hidden_roles_are_best_fit_first_then_by_title_and_say_why(globex, store):
    h = company.hidden_roles(globex, store, company.view(globex, store, GLOBEX)["key"])
    assert titles(h) == ["Backend Engineer", "Platform Engineer", "Teller", "Network Engineer", "Senior Teller",
                         "Teller II", "Teller Lead"]
    first, third = h["jobs"][0], h["jobs"][2]
    assert first["hidden"] == {"kind": "fit", "why": "fit 45/100", "short": "fit 45/100",
                               "line": "Hidden from Today by your fit filter: fit 45/100",
                               "label": "fit", "detail": "45/100, below your cut-off of 60"}
    assert (third["hidden"]["kind"], third["hidden"]["short"]) == ("title", "title")  # the title comes before the fit
    assert (third["hidden"]["label"], third["hidden"]["detail"]) == ("title filter", "none of your job titles match it")
    assert third["hidden"]["line"] == ("Hidden from Today by your title filter: the title matches none of "
                                       "your titles")
    assert h["jobs"][3]["hidden"]["short"] == "place" and h["jobs"][3]["status"] == "new"


def test_the_roles_come_in_pages_with_the_count_of_the_rest(globex, store):
    key = company.view(globex, store, GLOBEX)["key"]
    one = company.hidden_roles(globex, store, key, 0, 3)
    two = company.hidden_roles(globex, store, key, 3, 3)
    last = company.hidden_roles(globex, store, key, 6, 3)
    assert (titles(one), one["more"], one["offset"]) == (["Backend Engineer", "Platform Engineer", "Teller"], 4, 0)
    assert titles(two) == ["Network Engineer", "Senior Teller", "Teller II"] and two["more"] == 1
    assert titles(last) == ["Teller Lead"] and last["more"] == 0
    assert company.hidden_roles(globex, store, key, 50, 3)["jobs"] == []


def test_a_title_search_narrows_the_list_not_the_totals(globex, store):
    key = company.view(globex, store, GLOBEX)["key"]
    h = company.hidden_roles(globex, store, key, search="  TELLER  ")
    assert titles(h) == ["Teller", "Senior Teller", "Teller II", "Teller Lead"] and h["matching"] == 4
    assert h["total"] == 7 and h["by"] == {"title": 4, "place": 1, "fit": 2}
    assert titles(company.hidden_roles(globex, store, key, search="lead teller")) == ["Teller Lead"]
    assert company.hidden_roles(globex, store, key, search="nothing like it")["jobs"] == []


def test_a_page_is_never_bigger_than_the_cap(globex, store, monkeypatch):
    key = company.view(globex, store, GLOBEX)["key"]
    monkeypatch.setattr(company, "HIDDEN_MOST", 2)
    assert len(company.hidden_roles(globex, store, key, 0, 500)["jobs"]) == 2
    assert len(company.hidden_roles(globex, store, key, 0, 0)["jobs"]) == 1  # at least one


def test_no_roles_hidden_gives_an_empty_page_and_an_unknown_company_gives_none(cfg, store):
    store.sync("lever", "initech", [board_job("i1", "Staff Engineer", board="initech")])
    key = company.view(cfg, store, "initech")["key"]
    h = company.hidden_roles(cfg, store, key)
    assert (h["total"], h["jobs"], h["by"], h["more"]) == (0, [], {}, 0)
    assert company.hidden_roles(cfg, store, "no such company") is None


def test_the_line_the_cli_prints_is_the_one_the_card_says():
    assert filters.hidden_line("place", "location") == (
        "Hidden from Today by your place filter: the location matches none of your places")
    assert filters.hidden_line("pay", "pay $90K") == "Hidden from Today by your pay filter: pay $90K"
    assert filters.hidden_short("place", "location") == "place"
    assert filters.hidden_short("pay", "pay $90K") == "pay $90K"


def test_the_endpoint_pages_the_hidden_roles_with_their_cards(globex, server, store):
    key = company.view(globex, store, GLOBEX)["key"]
    status, body = request(server, "GET", f"/api/company/hidden?key={key}&limit=2&offset=1", headers=OK)
    d = json.loads(body)
    assert status == 200 and titles(d) == ["Platform Engineer", "Teller"] and d["more"] == 4
    assert d["jobs"][0]["hidden"]["kind"] == "fit" and d["jobs"][0]["fit"]["score"] == 38  # a card, as on the page
    assert {"keywords", "locations", "can_tailor"} <= d["jobs"][0].keys()
    status, body = request(server, "GET", f"/api/company/hidden?key={key}&search=lead", headers=OK)
    assert titles(json.loads(body)) == ["Teller Lead"]
    status, body = request(server, "GET", f"/api/company/hidden?key={key}&limit=x", headers=OK)
    assert status == 400 and "limit" in json.loads(body)["error"]
    assert request(server, "GET", "/api/company/hidden?key=nobody", headers=OK)[0] == 404
    assert request(server, "GET", f"/api/company/hidden?key={key}")[0] in (401, 403)
