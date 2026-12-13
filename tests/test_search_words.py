"""A board's own search words (search_words on its watchlist entry): the board's search is asked for each, merged
with what the filters already ask for, so a matching role past a cut read is still found. A word-limited or cut read
never closes a role it didn't list. On made-up boards."""

import json

import pytest

from jobwatch import cli, config, filters, report, searchwords, sources, watch, whynot
from jobwatch.models import Job
from jobwatch.store import Store

from .conftest import FakeWeb

API = "https://initech.wd5.myworkdayjobs.com/wday/cxs/initech/External"
SITE = "https://initech.wd5.myworkdayjobs.com/External"
BOARD = "initech.wd5/External"
ENTRY = f"workday:{BOARD}"


def posting(n, title):
    return {"title": title, "externalPath": f"/job/Remote/{title.replace(' ', '-')}_R{n}", "locationsText": "Remote",
            "postedOn": "Posted Today"}


def clerks(count):
    return [posting(n, f"Store Clerk {n}") for n in range(count)]


# past the newest 1,000: what a read of the whole board never reaches
DEEP = [posting(7000, "Robotics Engineer"), posting(7001, "Compiler Engineer"), posting(7002, "Compiler Intern")]


def board(listed):
    """A made-up board of `listed` whose search keeps the roles whose title has every word searched for."""
    def search(body):
        words = body["searchText"].lower().split()
        found = [p for p in listed if all(w in p["title"].lower() for w in words)]
        return {"total": len(found) if body["offset"] == 0 else 0,
                "jobPostings": found[body["offset"]:body["offset"] + body["limit"]]}
    responses = {f"{API}/jobs": search}
    for p in listed:
        if "Clerk" not in p["title"]:
            responses[API + p["externalPath"]] = {"jobPostingInfo": {
                "title": p["title"], "location": "Remote", "remoteType": "Remote", "startDate": "2026-09-01",
                "externalUrl": SITE + p["externalPath"], "jobDescription": "<p>Pay range: $180,000 - $250,000</p>"}}
    return FakeWeb(responses)


BIG = clerks(sources.SEARCH_CAP + 5) + DEEP

WATCHLIST = """\
# my boards
companies:
  - {source: workday, board: initech.wd5/External, name: Initech@WORDS@}  # big
  - greenhouse:globex
filters:
  titles: ['@TITLE@']
  exclude_titles: [intern]
  locations: [remote]
state: state.db
cache: cache
"""


def write(tmp_path, words=(), title=r"\bengineer\b"):
    path = tmp_path / "watchlist.yaml"
    extra = f", search_words: [{', '.join(words)}]" if words else ""
    path.write_text(WATCHLIST.replace("@WORDS@", extra).replace("@TITLE@", title), encoding="utf-8")
    return path


@pytest.fixture
def opened(tmp_path, monkeypatch):
    monkeypatch.setattr(watch, "check_daily", lambda *a, **k: [])  # the fetch's own listing is what's tested
    stores = []

    def make(words=(), title=r"\bengineer\b"):
        path = write(tmp_path, words, title)
        cfg = config.load(path)
        cfg.boards = cfg.boards[:1]  # Initech's board alone
        stores.append(store := Store(cfg.state))
        return cfg, store
    yield make
    for s in stores:
        s.close()


def old(n="R9000"):
    return Job(source="workday", company=BOARD, id=n, title="Platform Engineer", url="u", description="x")


# -- the setting


def test_search_words_are_read_from_a_boards_entry(tmp_path):
    cfg = config.load(write(tmp_path, ["robotics", "compiler engineer", "Robotics"]))
    assert cfg.boards[0].search_words == ("robotics", "compiler engineer")  # said once, whatever the case
    assert cfg.boards[1].search_words == ()


def test_one_word_can_be_written_alone(tmp_path):
    path = write(tmp_path)
    path.write_text(path.read_text().replace("name: Initech", "name: Initech, search_words: robotics"))
    assert config.load(path).boards[0].search_words == ("robotics",)


@pytest.mark.parametrize("entry, error", [
    ("{board: 'greenhouse:globex', search_words: [robotics]}", "greenhouse:globex: search_words is for a board"),
    ("{board: 'workday:initech.wd5/External', search_words: [on]}", "search_words holds text"),
    ("{board: 'workday:initech.wd5/External', search_words: ['  ']}", "search_words are words"),
    ("{board: 'workday:initech.wd5/External', search_words: {a: 1}}", "search_words are words"),
    ("{board: 'workday:initech.wd5/External', search_words: [a, b, c, d, e, f, g, h, i, j, k]}", "at most 10"),
])
def test_bad_search_words_are_refused_by_name(tmp_path, entry, error):
    path = tmp_path / "watchlist.yaml"
    path.write_text(f"companies:\n  - {entry}\nstate: state.db\n", encoding="utf-8")
    with pytest.raises(config.ConfigError, match=error):
        config.load(path)


def test_setting_and_clearing_words_keeps_the_rest_of_the_file(tmp_path):
    path = write(tmp_path)
    cfg = config.set_search_words(path, ENTRY, ["robotics", "compiler engineer"])
    assert cfg.boards[0].search_words == ("robotics", "compiler engineer") and cfg.boards[0].name == "Initech"
    assert "# my boards" in path.read_text() and "greenhouse:globex" in path.read_text()
    config.add_board(path, ENTRY, name="Initech Labs")  # a rename keeps them
    assert config.load(path).boards[0].search_words == ("robotics", "compiler engineer")
    assert config.set_search_words(path, ENTRY, []).boards[0].search_words == ()
    assert "search_words" not in path.read_text()
    with pytest.raises(config.ConfigError, match="isn't on the watchlist"):
        config.set_search_words(path, "workday:umbrella.wd1/Jobs", ["robotics"])
    with pytest.raises(config.ConfigError, match="search_words is for a board"):
        config.set_search_words(path, "greenhouse:globex", ["robotics"])


def test_a_board_can_be_added_with_words(tmp_path):
    path = write(tmp_path)
    cfg = config.add_board(path, "workday:umbrella.wd1/Jobs", search_words=["robotics"])
    assert cfg.boards[-1].search_words == ("robotics",)


@pytest.mark.parametrize("title, words, asked", [
    (r"\bengineer\b", (), []),
    (r"\bengineer\b", ("robotics",), ["", "robotics"]),  # the newest of the whole board is still read
    ("engineer", ("robotics", "Engineer"), ["engineer", "robotics"]),  # added to the filters' plain words, once
])
def test_the_words_are_added_to_what_the_filters_ask_for(tmp_path, title, words, asked):
    cfg = config.load(write(tmp_path, words, title))
    assert filters.board_reads(cfg.boards[0], cfg.filters_of(cfg.boards[0]))["search"] == asked


# -- a check


def test_words_find_roles_past_the_cut_merged_and_once_each(opened):
    cfg, store = opened(["robotics", "compiler", "engineer"])
    web = board(BIG)
    got = watch.fetch_all(cfg, store, get=web)
    found = {j.title for j, _ in store.jobs()}
    assert {"Robotics Engineer", "Compiler Engineer", "Compiler Intern"} <= found
    assert got.jobs == sources.SEARCH_CAP + 3  # a role two words find is one job
    assert [u for u in web.calls if "Compiler-Engineer" in u] == [API + DEEP[1]["externalPath"]]  # read once
    assert not [u for u in web.calls if "Intern" in u or "Clerk" in u]  # the title filters still decide


def test_without_words_the_roles_past_the_cut_are_not_found(opened):
    cfg, store = opened()
    watch.fetch_all(cfg, store, get=board(BIG))
    assert "Robotics Engineer" not in {j.title for j, _ in store.jobs()}


def test_a_word_limited_read_closes_nothing_it_did_not_list(opened):
    cfg, store = opened(["robotics"], title="engineer")  # asks "engineer" and "robotics", never the whole board
    store.sync("workday", BOARD, [old()])
    got = watch.fetch_all(cfg, store, get=board(clerks(5) + DEEP))
    assert store.find(old().key)[1]["closed"] is None and not got.cut


def test_a_cut_read_with_words_closes_nothing_either(opened):
    cfg, store = opened(["robotics"])
    store.sync("workday", BOARD, [old()])
    watch.fetch_all(cfg, store, get=board(BIG))
    assert store.find(old().key)[1]["closed"] is None


def test_a_board_read_whole_still_closes_with_words(opened):
    cfg, store = opened(["robotics"])  # no plain title word: the whole board is asked for too, and fits
    store.sync("workday", BOARD, [old()])
    watch.fetch_all(cfg, store, get=board(clerks(5) + DEEP))
    assert store.find(old().key)[1]["closed"] is not None


# -- saying the read was cut


def test_a_check_says_a_read_was_cut_and_that_words_would_help(opened):
    cfg, store = opened()
    got = watch.fetch_all(cfg, store, get=board(BIG))
    assert got.cut == {ENTRY: "read cut at 1,000 results (the whole board): the rest weren't read, and no role is "
                              "marked closed for missing from it. Search words would help: "
                              "jobwatch search-words workday:initech.wd5/External WORD --dry-run"}
    assert f"  cut {ENTRY}: read cut at 1,000 results" in report.fetch_summary(got)
    entry = next(e for e in store.activity() if e["text"].startswith("Checked"))
    assert any(line.startswith(f"Cut: {ENTRY}: read cut") for line in entry["detail"])


def test_with_words_the_cut_of_the_newest_read_goes_unsaid(opened):
    cfg, store = opened(["robotics"])
    assert watch.fetch_all(cfg, store, get=board(BIG)).cut == {}


def test_a_word_that_is_itself_cut_is_named(opened):
    cfg, store = opened(["clerk"])
    got = watch.fetch_all(cfg, store, get=board(BIG))
    assert got.cut == {ENTRY: "search word 'clerk' matched more than 1,000 results: only the first 1,000 were read. "
                              "A narrower word would reach the rest"}


def test_a_read_that_fits_says_nothing(opened):
    cfg, store = opened()
    assert watch.fetch_all(cfg, store, get=board(clerks(30))).cut == {}


def test_a_source_with_no_search_is_not_told_to_add_words():
    b = config.Board("jibe", "careers.initech.example")
    line = searchwords.cut_line(b, sources.Listed([], cut=True))
    assert line == ("read cut at 1,000 results: the rest weren't read, and no role is marked closed for missing "
                    "from it")


@pytest.mark.parametrize("source", ["workday", "eightfold", "oracle", "amazon", "smartrecruiters"])
def test_the_searching_sources_take_words(source):
    assert sources.SOURCES[source].word_search


def test_a_cut_read_names_the_terms_that_were_cut():
    got = sources.fetch("workday", BOARD, board(BIG), search=["", "robotics", "clerk"], wanted=lambda t: False)
    assert got.cut_terms == ("", "clerk")


def test_a_posting_check_does_not_call_a_role_gone_from_a_cut_search(monkeypatch):
    job = Job(source="jibe", company="initech", id="1", title="Engineer", url="u")  # read by its board's listing
    monkeypatch.setattr(sources, "fetch", lambda *a, **k: sources.Listed([], cut=True))
    assert watch.still_open(job, get=lambda *a, **k: {}) is None
    monkeypatch.setattr(sources, "fetch", lambda *a, **k: sources.Listed([]))
    assert watch.still_open(job, get=lambda *a, **k: {}) is False


# -- jobwatch why

LINK = SITE + DEEP[0]["externalPath"]


def test_why_suggests_words_for_a_role_past_the_cut(opened):
    cfg, store = opened()
    said = whynot.text(whynot.explain(cfg, store, LINK, board(BIG)))
    assert "this posting is NOT among them" in said
    assert "Search words would help: jobwatch search-words workday:initech.wd5/External WORD --dry-run" in said


def test_why_with_words_lists_what_is_asked_and_finds_the_role(opened):
    cfg, store = opened(["robotics"])
    v = whynot.explain(cfg, store, LINK, board(BIG))
    assert (v["listing"]["terms"], v["listing"]["has_it"]) == (["", "robotics"], True)
    said = whynot.text(v)
    assert "A check asks for: the whole board, and searches for 'robotics' (its search words: robotics)" in said
    assert "The board lists: the whole board 1,008 · 'robotics' 1" in said
    assert "The list is cut at 1,000 a search (the whole board)" in said and "would help" not in said


# -- trying words, and which boards are cut


def test_a_dry_run_counts_what_the_words_add(opened):
    cfg, store = opened()
    got = searchwords.try_words(cfg, store, cfg.boards[0], ["robotics", "compiler", "clerk"], get=board(BIG))
    assert {k: got["plain"][k] for k in ("terms", "read", "cut", "partial")} == {"terms": [], "read": 1000,
                                                                                 "cut": True, "partial": ""}
    assert [(w["word"], w["total"], w["read"], w["cut"], w["matching"], w["missed"]) for w in got["words"]] == [
        ("robotics", 1, 1, False, 1, 1), ("compiler", 2, 2, False, 1, 1), ("clerk", 1005, 1000, True, 0, 0)]
    assert (got["missed"], got["untracked"], got["passing"]) == (2, 2, None)
    assert [j["title"] for j in got["found"]] == ["Robotics Engineer", "Compiler Engineer"]
    assert not store.jobs()  # nothing saved
    said = searchwords.try_text(got)
    assert "2 roles your title filters keep that the plain read misses (2 not tracked yet)" in said


def test_a_dry_run_can_read_them_and_apply_every_filter(opened, tmp_path):
    cfg, store = opened()
    cfg.filters.min_salary = 300_000
    got = searchwords.try_words(cfg, store, cfg.boards[0], ["robotics"], get=board(BIG), read=True)
    assert (got["missed"], got["passing"]) == (1, 0) and got["found"][0]["hidden"].startswith("pay")
    cfg.filters.min_salary = 0
    got = searchwords.try_words(cfg, store, cfg.boards[0], ["robotics"], get=board(BIG), read=True)
    assert got["passing"] == 1 and "1 passes all your filters" in searchwords.try_text(got)


def test_the_survey_finds_the_boards_whose_reads_are_cut(opened):
    cfg, _ = opened()
    web = board(BIG)
    got = searchwords.survey(cfg, get=web)
    assert [(r["entry"], r["cut"], r["totals"]) for r in got["boards"]] == [(ENTRY, [""], {"": 1008})]
    assert len(web.calls) == 1  # one request a search term, no list paged through
    assert "workday:initech.wd5/External  Initech: the whole board lists 1,008" in searchwords.survey_text(got)


def test_the_survey_says_a_board_that_could_not_be_asked(opened):
    cfg, _ = opened()
    got = searchwords.survey(cfg, get=FakeWeb({}))
    assert got["boards"] == [] and ENTRY in got["errors"]


@pytest.mark.parametrize("source, name, url, answer", [
    ("eightfold", "initech", "https://initech.eightfold.ai/api/pcsx/search",
     {"data": {"count": 4200, "positions": []}}),
    ("oracle", "initech.fa.us2/CX_1", "https://initech.fa.us2.oraclecloud.com/",
     {"items": [{"TotalJobsCount": 4200, "requisitionList": []}]}),
    ("amazon", "amazon", "https://www.amazon.jobs/en/search.json", {"hits": 4200, "jobs": []}),
    ("jibe", "careers.initech.example", "https://careers.initech.example/api/jobs", {"totalCount": 4200, "jobs": []}),
])
def test_other_boards_say_how_many_they_list(source, name, url, answer):
    asked = []

    def get(u, body=None):
        asked.append(u)
        return answer
    assert sources.search_totals(source, name, [""], get) == {"": 4200}
    assert len(asked) == 1 and asked[0].startswith(url)


# -- the command


def run(capsys, path, *argv):
    cli.main(["-c", str(path), "search-words", *argv])
    return capsys.readouterr().out


def test_the_command_shows_sets_and_clears_words(tmp_path, capsys):
    path = write(tmp_path)
    assert "No board has search words" in run(capsys, path)
    assert "Initech now also searches for 'robotics', 'compiler engineer'" in \
        run(capsys, path, "Initech", "robotics", "compiler engineer")
    assert config.load(path).boards[0].search_words == ("robotics", "compiler engineer")
    assert f"{ENTRY}  Initech: robotics, compiler engineer" in run(capsys, path)
    assert "robotics, compiler engineer" in run(capsys, path, ENTRY)
    run(capsys, path, ENTRY, "--clear")
    assert config.load(path).boards[0].search_words == ()
    with pytest.raises(SystemExit, match="no watched board named"):
        run(capsys, path, "Umbrella", "robotics")
    with pytest.raises(SystemExit, match="search_words is for a board"):
        run(capsys, path, "greenhouse:globex", "robotics")


def test_the_command_tries_words_without_saving(tmp_path, capsys, monkeypatch):
    path = write(tmp_path)
    before = path.read_text()
    monkeypatch.setattr(sources, "get_json", board(BIG))
    out = run(capsys, path, "Initech", "robotics", "--dry-run", "--format", "json")
    assert json.loads(out)["missed"] == 1 and path.read_text() == before
    assert not (tmp_path / "state.db").exists()
    assert "Robotics Engineer" in run(capsys, path, "Initech", "robotics", "--dry-run")


def test_words_can_be_tried_on_every_cut_board_at_once(opened):
    cfg, store = opened()
    words = ["clerk", "robotics", "compiler", "robotics engineer"]
    got = searchwords.try_cut(cfg, store, words, get=board(BIG))
    row = got["boards"][0]
    assert (row["entry"], row["missed"], row["untracked"], row["passing"]) == (ENTRY, 2, 2, None)
    assert [(w["word"], w["missed"]) for w in row["words"]] == [("clerk", 0), ("robotics", 1), ("compiler", 1),
                                                                ("robotics engineer", 1)]
    assert row["suggested"] == ["robotics", "compiler"]  # the words that add nothing more are left out
    said = searchwords.cut_text(got)
    assert "2 roles your title filters keep that the plain read misses (2 not tracked yet)" in said
    assert f"jobwatch search-words {ENTRY} robotics compiler" in said
    assert not store.jobs()


def test_read_in_full_suggests_only_words_whose_roles_pass(opened):
    cfg, store = opened()
    cfg.filters.min_salary = 300_000
    got = searchwords.try_cut(cfg, store, ["robotics"], get=board(BIG), read=True)
    assert (got["boards"][0]["passing"], got["boards"][0]["suggested"]) == (0, [])
    assert "no word adds a role that passes all your filters" in searchwords.cut_text(got)


def test_the_command_tries_words_on_every_cut_board(tmp_path, capsys, monkeypatch):
    path = write(tmp_path)
    before = path.read_text()
    monkeypatch.setattr(sources, "get_json", board(BIG))
    out = run(capsys, path, "--cut", "--dry-run", "robotics", "compiler engineer", "--format", "json")
    assert json.loads(out)["boards"][0]["suggested"] == ["robotics", "compiler engineer"]
    assert path.read_text() == before
    with pytest.raises(SystemExit, match="name the words"):
        run(capsys, path, "--cut", "--dry-run")
    with pytest.raises(SystemExit, match="--dry-run"):
        run(capsys, path, "--cut", "robotics")


def test_the_command_lists_the_cut_boards(tmp_path, capsys, monkeypatch):
    path = write(tmp_path)
    monkeypatch.setattr(sources, "get_json", board(BIG))
    assert ENTRY in run(capsys, path, "--cut")


def test_a_dry_run_needs_a_board_and_words(tmp_path, capsys):
    path = write(tmp_path)
    with pytest.raises(SystemExit, match="name a board and the words"):
        run(capsys, path, "Initech", "--dry-run")
