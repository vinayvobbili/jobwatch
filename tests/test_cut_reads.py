"""A searched board with more results than a read takes: a role missing from the cut list isn't closed, and
`jobwatch why <link>` says whether a role seen elsewhere is among what a check reads. On a made-up board."""

import json

import pytest

from jobwatch import cli, config, sources, watch, whynot
from jobwatch.models import Job
from jobwatch.store import Store

from .conftest import FakeWeb

API = "https://initech.wd5.myworkdayjobs.com/wday/cxs/initech/External"
SITE = "https://initech.wd5.myworkdayjobs.com/External"


def posting(n, title):
    return {"title": title, "externalPath": f"/job/Remote/{title.replace(' ', '-')}_R{n}", "locationsText": "Remote",
            "postedOn": "Posted Today"}


def board(count, extra=()):
    """A searched board of `count` unwanted roles, then `extra`, a page at a time; each posting readable."""
    listed = [posting(n, f"Store Clerk {n}") for n in range(count)] + list(extra)

    def search(body):
        page = listed[body["offset"]:body["offset"] + body["limit"]]
        return {"total": len(listed) if body["offset"] == 0 else 0, "jobPostings": page}
    responses = {f"{API}/jobs": search}
    for p in extra:
        responses[API + p["externalPath"]] = {"jobPostingInfo": {
            "title": p["title"], "location": "Remote", "remoteType": "Remote", "startDate": "2026-09-01",
            "externalUrl": SITE + p["externalPath"], "jobDescription": "<p>Pay range: $180,000 - $250,000</p>"}}
    return FakeWeb(responses)


@pytest.fixture
def watched(tmp_path, monkeypatch):
    path = tmp_path / "watchlist.yaml"
    path.write_text("companies:\n  - {source: workday, board: initech.wd5/External, name: Initech}\n"
                    "filters:\n  titles: ['\\bengineer\\b']\n  locations: [remote]\nstate: state.db\ncache: cache\n",
                    encoding="utf-8")
    monkeypatch.setattr(watch, "check_daily", lambda *a, **k: [])  # the fetch's own listing is what's tested
    cfg = config.load(path)
    store = Store(cfg.state)
    yield path, cfg, store
    store.close()


OLDER = Job(source="workday", company="initech.wd5/External", id="R9000", title="Platform Engineer", url="u",
            description="x")


@pytest.mark.parametrize("count, cut", [(30, False), (sources.SEARCH_CAP, False), (sources.SEARCH_CAP + 1, True)])
def test_a_search_says_when_its_list_was_cut(count, cut):
    got = sources.fetch("workday", "initech.wd5/External", board(count), wanted=lambda t: False)
    assert (len(got), got.cut) == (min(count, sources.SEARCH_CAP), cut)


def test_a_role_missing_from_a_cut_list_is_not_closed(watched):
    _, cfg, store = watched
    store.sync("workday", "initech.wd5/External", [OLDER])
    watch.fetch_all(cfg, store, get=board(sources.SEARCH_CAP + 5))
    assert store.find(OLDER.key)[1]["closed"] is None


def test_a_role_missing_from_a_whole_list_is_still_closed(watched):
    _, cfg, store = watched
    store.sync("workday", "initech.wd5/External", [OLDER])
    watch.fetch_all(cfg, store, get=board(30))
    assert store.find(OLDER.key)[1]["closed"] is not None


def test_every_capped_search_passes_the_cut_on():
    got = sources._search_all(lambda offset: (list(range(offset, offset + 10)), 25), 10, cap=20)
    assert (list(got), got.cut) == (list(range(20)), True)
    assert not sources._search_all(lambda offset: (list(range(offset, min(offset + 10, 20))), 20), 10, cap=20).cut


WANTED = posting(7000, "Security Engineer")
LINK = SITE + WANTED["externalPath"]


def test_why_says_a_role_past_the_cut_is_not_read(watched):
    _, cfg, store = watched
    v = whynot.explain(cfg, store, LINK, board(sources.SEARCH_CAP + 5, [WANTED]))
    assert (v["tracked"], v["hidden"], v["watched"]) == (None, None, "Initech")
    assert v["listing"]["totals"] == {"": sources.SEARCH_CAP + 6}
    assert (v["listing"]["has_it"], v["listing"]["cut"], v["listing"]["terms"]) == (False, True, [])
    said = whynot.text(v)
    assert "Tracked: no\nYour filters: keep it\n" in said and "watched as Initech, never read" in said
    assert "the whole board (no title filter is a plain word to search for)" in said
    assert "A check reads: 1,000 of 1,006 the board lists; this posting is NOT among them" in said
    assert "The list is cut at 1,000 a search; the oldest role read was posted " in said
    assert not store.has(v["key"])  # read-only: nothing saved


def test_why_says_where_a_role_is_in_the_read_and_what_hides_it(watched):
    path, _, store = watched
    stricter = path.read_text(encoding="utf-8").replace("state: state.db", "  min_salary: 300000\nstate: state.db")
    path.write_text(stricter, encoding="utf-8")
    store.sync("workday", "initech.wd5/External", [OLDER])
    v = whynot.explain(config.load(path), store, LINK, board(3, [WANTED]))
    assert v["hidden"]["filter"] == "pay" and v["listing"]["place"] == 4 and not v["listing"]["cut"]
    assert "this posting is among them (#4 as listed)" in whynot.text(v)


def test_why_on_a_board_that_is_not_watched(watched):
    _, cfg, store = watched
    cfg.boards.clear()
    v = whynot.explain(cfg, store, LINK, board(0, [WANTED]))
    assert whynot.text(v).endswith("Board: workday:initech.wd5/External is not on your watchlist")


def test_why_from_the_command_line(watched, capsys, monkeypatch):
    path, _, _ = watched
    monkeypatch.setattr(sources, "get_json", board(3, [WANTED]))
    cli.main(["-c", str(path), "why", LINK, "--format", "json"])
    assert json.loads(capsys.readouterr().out)["key"] == "workday:initech.wd5/External:R7000"
    with pytest.raises(SystemExit, match="not a link to one posting"):
        cli.main(["-c", str(path), "why", SITE])
