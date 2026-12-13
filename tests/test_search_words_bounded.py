"""A board's reads are held to a time limit and say how far they are (sources.Meter, searchwords): a dry run of search
words keeps what it found when it runs out, an interrupt or a kill included, and stops asking a board that keeps saying
slow down; a check does the same for a board with search words. On made-up boards, with a made-up clock."""

import io
import itertools
import signal
import urllib.error
from concurrent.futures import ThreadPoolExecutor

import pytest

from jobwatch import cli, config, searchwords, sources, watch
from jobwatch.store import Store

from .conftest import FakeWeb
from .test_search_words import API, BIG, DEEP, ENTRY, board, clerks, old, write

EIGHT = "https://initech.eightfold.ai/api/pcsx"


class Clock:
    """time.monotonic and time.sleep, made up: only sleeping and requests move it."""

    def __init__(self):
        self.now, self.slept = 1000.0, []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    made = Clock()
    for module in (sources, searchwords):
        monkeypatch.setattr(module, "time", made)
    # a board's pages and postings are asked for one at a time, so the made-up clock moves the same way every run
    monkeypatch.setattr(sources, "ThreadPoolExecutor", lambda max_workers=1: ThreadPoolExecutor(max_workers=1))
    return made


def slow(web, clock, seconds=1.0):
    """`web`, each of whose requests takes `seconds` of the made-up clock."""
    def get(url, *args, **kwargs):
        clock.now += seconds
        return web(url, *args, **kwargs)
    return get


@pytest.fixture
def cfg(tmp_path):
    made = config.load(write(tmp_path))
    made.boards = made.boards[:1]  # Initech's board alone
    return made


def eightfold(count):
    """A made-up Eightfold board of `count` engineers, which only a search for 'engineer' lists."""
    posts = [{"id": n, "name": f"Platform Engineer {n}", "locations": "['Remote']", "workLocationOption": "remote"}
             for n in range(count)]

    def get(url, *args, **kwargs):
        if "/search?" in url:
            found = posts if "query=engineer" in url else []
            start = int(url.split("start=")[1].split("&")[0])
            return {"data": {"count": len(found), "positions": found[start:start + 10]}}
        return {"data": {"name": "Platform Engineer", "jobDescription": "<p>Build it.</p>"}}
    return get


# -- a Meter


def test_a_meter_out_of_time_asks_nothing(clock):
    web = FakeWeb({"a": {}})
    meter = sources.Meter(web, 5)
    meter("a")
    clock.now += 5
    with pytest.raises(sources.OutOfTime, match="5-second time limit"):
        meter("a")
    assert web.calls == ["a"] and meter.requests == 1 and "time limit" in meter.spent


def test_a_meter_stops_asking_a_board_that_keeps_saying_slow_down(clock):
    web = FakeWeb({"a": sources.Busy("a: HTTP 429"), "b": {}})
    meter = sources.Meter(web, 1000)
    for _ in range(sources.BUSY_STOP - 1):
        with pytest.raises(sources.Busy):
            meter("a")
    meter("b")  # an answer in between: the count starts over
    for _ in range(sources.BUSY_STOP - 1):
        with pytest.raises(sources.Busy):
            meter("a")
    with pytest.raises(sources.OutOfTime, match="slow down"):
        meter("a")
    with pytest.raises(sources.OutOfTime):
        meter("b")
    assert len(web.calls) == 2 * sources.BUSY_STOP


def test_no_new_try_is_waited_for_past_the_limit(clock, monkeypatch):
    timeouts = []

    def refuse(request, timeout):
        timeouts.append(timeout)
        raise urllib.error.HTTPError(request.full_url, 429, "slow down", {}, io.BytesIO())
    monkeypatch.setattr(sources, "_urlopen", refuse)
    with pytest.raises(sources.Busy):
        sources.Meter(sources.get_json, 5)("https://jobs.initech.example/api")
    assert clock.slept == [2] and timeouts == [5, 3]  # the next wait, 4 s, would run past it; no timeout outlasts it
    clock.slept.clear()
    with pytest.raises(sources.Busy):
        sources.get_json("https://jobs.initech.example/api")  # without a limit, every try is waited for
    assert len(clock.slept) == sources.RETRIES


# -- a searched board's list, stopped partway


@pytest.mark.parametrize("source, name, answer", [
    ("amazon", "amazon", lambda url: {"hits": 500, "jobs": [
        {"id_icims": f"{url.split('offset=')[1].split('&')[0]}{n}", "title": "Engineer"} for n in range(3)]}),
    ("oracle", "initech.fa.us2/CX_1", lambda url: {"items": [{"TotalJobsCount": 500, "requisitionList": [
        {"Id": f"{url.split('offset=')[1].split(',')[0]}{n}", "Title": "Engineer"} for n in range(3)]}]}),
    ("smartrecruiters", "Initech", lambda url: "".join(
        f'<a href="https://jobs.smartrecruiters.com/Initech/{url.rsplit("=", 1)[1]}{n}-x"><h4>Engineer</h4></a>'
        for n in range(3))),
])
def test_a_list_stopped_partway_keeps_what_it_read(clock, source, name, answer):
    def get(url, *args, **kwargs):
        clock.now += 1
        return answer(url)
    with pytest.raises(sources.Partial, match="kept the 6 roles read") as stopped:
        sources.fetch(source, name, sources.Meter(get, 2), wanted=lambda t: False)
    assert len(stopped.value.jobs) == 6


def test_a_list_that_never_answered_is_an_error_not_a_partial_read(clock):
    meter = sources.Meter(FakeWeb({}), 0)
    with pytest.raises(sources.OutOfTime):
        sources.fetch("workday", "initech.wd5/External", meter)


# -- a dry run


def test_a_dry_run_out_of_time_keeps_what_it_found(clock, cfg):
    words = ["robotics", "compiler", "clerk", "compiler engineer"]
    said = []
    # the plain read is 50 requests, the first two words 2 each: 'clerk' gets 6 of its 50 pages
    got = searchwords.try_words(cfg, None, cfg.boards[0], words, get=slow(board(BIG), clock), limit=60,
                                progress=said.append)
    tried = [(w["word"], w["tried"], bool(w["partial"])) for w in got["words"]]
    assert tried == [("robotics", True, False), ("compiler", True, False), ("clerk", True, True),
                     ("compiler engineer", False, False)]
    assert got["missed"] == 2 and "60-second time limit" in got["stopped"] and got["requests"] == 60
    assert got["words"][2]["read"] == 6 * sources.WORKDAY_PAGE
    # the words' listing time alone: the request that asks how many each lists is no part of a check
    assert got["plain"]["seconds"] == 50 and got["added_seconds"] == 8 and not got["interrupted"]
    text = searchwords.try_text(got)
    assert "(partly read)" in text and "'compiler engineer': not tried" in text and "Stopped early" in text
    assert "Time: plain read 50 s; the words add 8 s" in text
    assert said[0].startswith("plain read") and any(line.startswith("'robotics': 1 read, 1 the plain read misses")
                                                    for line in said)


def test_an_interrupted_plain_read_says_how_long_it_ran(clock, cfg):
    web = slow(board(BIG), clock)

    def get(url, *args, **kwargs):
        if clock.now >= 1003:
            raise KeyboardInterrupt
        return web(url, *args, **kwargs)
    got = searchwords.try_words(cfg, None, cfg.boards[0], ["robotics"], get=get)
    assert got["interrupted"] and got["plain"]["partial"] == "you interrupted it"
    # three pages answered; how many more were started before the interrupt reached the pool varies
    assert got["plain"]["seconds"] == 3 and got["plain"]["requests"] >= 4
    assert not got["words"][0]["tried"]


def test_words_are_not_tried_against_a_plain_read_that_did_not_finish(clock, cfg):
    web = board(BIG)
    got = searchwords.try_cut(cfg, None, ["robotics"], get=slow(web, clock), limit=10)
    row = got["boards"][0]
    assert row["plain"]["partial"] and (row["missed"], row["suggested"]) == (0, [])
    assert not row["words"][0]["tried"]
    assert f"Initech  ({ENTRY}): not compared, the plain read didn't finish" in searchwords.cut_text(got)


def test_the_postings_of_an_eightfold_board_are_read_paced(clock, tmp_path):
    cfg = config.load(write(tmp_path))
    cfg.boards = [config.Board("eightfold", "initech")]
    get = eightfold(5)
    times = []

    def timed(url, *args, **kwargs):
        if "position_details" in url:
            times.append(clock.now)
        return get(url, *args, **kwargs)
    got = searchwords.try_words(cfg, None, cfg.boards[0], ["engineer"], get=timed, read=True)
    assert got["read"] == 5 and len(times) == 5
    # one a second: back to back, an Eightfold board answered HTTP 429 and every posting was waited on for a minute
    assert all(b - a >= sources.EIGHTFOLD_GAP for a, b in itertools.pairwise(times))


@pytest.mark.parametrize("source, gap, apart", [("workday", 0, 0), ("workday", 3, 3), ("eightfold", 0, 1),
                                                ("eightfold", 5, 5)])
def test_a_dry_runs_requests_are_spaced_as_asked_and_never_closer_than_a_site_minds(clock, source, gap, apart):
    times = []
    meter = sources.metered(source, lambda url: times.append(clock.now), 100, gap)
    for _ in range(3):
        meter("a")
    assert [b - a for a, b in itertools.pairwise(times)] == [apart, apart]


def test_reading_in_full_gives_up_on_a_board_that_keeps_saying_slow_down(clock, tmp_path):
    cfg = config.load(write(tmp_path))
    cfg.boards = [config.Board("eightfold", "initech")]
    get = eightfold(40)
    refused = []

    def limited(url, *args, **kwargs):
        if "position_details" in url:
            refused.append(url)
            raise sources.Busy(f"{url}: HTTP 429")
        return get(url, *args, **kwargs)
    got = searchwords.try_words(cfg, None, cfg.boards[0], ["engineer"], get=limited, read=True)
    assert len(refused) == sources.BUSY_STOP and (got["missed"], got["read"], got["passing"]) == (40, 0, 0)
    assert "slow down" in got["stopped"]
    assert sum(clock.slept) < 10  # and no turn is waited for once it has stopped asking
    assert "(40 not read)" in searchwords.try_text(got)


# -- every cut board at once


def two_boards(tmp_path):
    path = write(tmp_path)
    path.write_text(path.read_text().replace(
        "  - greenhouse:globex", "  - {source: workday, board: umbrella.wd1/Jobs, name: Umbrella}"))
    return path


class Both:
    """Initech's and Umbrella's boards, both made up; `stop` is raised at Umbrella's word search."""

    def __init__(self, stop=None):
        self.initech, self.umbrella, self.stop = board(BIG), board(BIG), stop
        self.calls = []

    def __call__(self, url, timeout=30, body=None):
        self.calls.append(url)
        if "umbrella" not in url:
            return self.initech(url, timeout, body)
        if self.stop and body and body["searchText"]:
            raise self.stop
        return self.umbrella(url.replace("umbrella.wd1.myworkdayjobs.com/wday/cxs/umbrella/Jobs",
                                         API.removeprefix("https://")), timeout, body)


def test_each_boards_lines_are_shown_as_it_is_done(tmp_path):
    cfg = config.load(two_boards(tmp_path))
    web, shown, said = Both(), [], []
    got = searchwords.try_cut(cfg, None, ["robotics"], get=web, progress=said.append,
                              show=lambda text: shown.append((text, len(web.calls))))
    assert [r["name"] for r in got["boards"]] == ["Initech", "Umbrella"]
    head, first, second, tail = shown
    assert head[0] == "Trying 'robotics' on 2 cut boards that take search words. Nothing saved."
    assert first[0].startswith("Initech  (") and first[1] < second[1]  # said before the next board was read
    assert "All told: " in tail[0]
    assert "Asked 1 of 2 how much they list" in said[0] and "Asked 2 of 2" in said[1]
    assert "Trying 1 of 2: Initech" in said and "Trying 2 of 2: Umbrella" in said
    assert any(line.startswith("  Initech: plain read: 1,000 roles") for line in said)


def test_an_interrupted_run_keeps_the_boards_it_finished(tmp_path):
    cfg = config.load(two_boards(tmp_path))
    cfg.boards.append(config.Board("workday", "hooli.wd1/Jobs", "Hooli"))
    web = Both(stop=KeyboardInterrupt())

    def get(url, timeout=30, body=None):
        if "hooli" in url:
            return {"total": 4000, "jobPostings": []}
        return web(url, timeout, body)
    shown = []
    got = searchwords.try_cut(cfg, None, ["robotics"], get=get, show=shown.append)
    assert got["interrupted"] and got["not_tried"] == ["workday:hooli.wd1/Jobs"]
    assert [(r["name"], r["missed"]) for r in got["boards"]] == [("Initech", 1), ("Umbrella", 0)]
    assert not got["boards"][1]["words"][0]["tried"]
    assert "Interrupted. Not tried: workday:hooli.wd1/Jobs" in shown[-1]


def test_a_kill_ends_a_dry_run_like_ctrl_c():
    before = signal.getsignal(signal.SIGTERM)
    try:
        cli._stop_on_sigterm()
        with pytest.raises(KeyboardInterrupt):
            signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
    finally:
        signal.signal(signal.SIGTERM, before)


def test_the_command_prints_each_board_and_its_progress(tmp_path, capsys, monkeypatch):
    path = write(tmp_path)
    monkeypatch.setattr(sources, "get_json", board(BIG))
    before = signal.getsignal(signal.SIGTERM)
    try:
        cli.main(["-c", str(path), "search-words", "--cut", "--dry-run", "robotics"])
    finally:
        signal.signal(signal.SIGTERM, before)
    out, err = capsys.readouterr()
    assert "Trying 'robotics' on 1 cut board that takes search words. Nothing saved." in out
    assert "Initech  (workday:initech.wd5/External): 1 role your title filters keep" in out
    assert "time: plain read " in out and "Trying 1 of 1: Initech" in err
    with pytest.raises(SystemExit, match="more than 0"):
        cli.main(["-c", str(path), "search-words", "--cut", "--max-seconds", "0"])
    with pytest.raises(SystemExit, match="0 or more"):
        cli.main(["-c", str(path), "search-words", "--cut", "--gap", "-1"])


# -- a check


@pytest.fixture
def checked(tmp_path, monkeypatch):
    monkeypatch.setattr(watch, "check_daily", lambda *a, **k: [])
    stores = []

    def make(words):
        cfg = config.load(write(tmp_path, words))
        cfg.boards = cfg.boards[:1]
        stores.append(store := Store(cfg.state))
        return cfg, store
    yield make
    for s in stores:
        s.close()


def test_a_check_holds_a_board_with_words_to_a_time_limit(clock, checked, monkeypatch):
    monkeypatch.setattr(searchwords, "CHECK_LIMIT", 30)
    cfg, store = checked(["robotics"])
    store.sync("workday", "initech.wd5/External", [old()])
    got = watch.fetch_all(cfg, store, get=slow(board(DEEP + clerks(sources.SEARCH_CAP)), clock))
    assert "read partway: " in got.warnings[ENTRY] and "30-second time limit" in got.warnings[ENTRY]
    assert not got.errors and 0 < got.jobs < sources.SEARCH_CAP
    assert store.find(old().key)[1]["closed"] is None  # not the whole board: nothing is closed


def test_a_check_out_of_time_on_postings_says_some_were_left_unread(clock, checked, monkeypatch):
    monkeypatch.setattr(searchwords, "CHECK_LIMIT", 3)
    cfg, store = checked(["robotics"])
    got = watch.fetch_all(cfg, store, get=slow(board(clerks(5) + DEEP), clock))
    # the list is 2 requests (the whole board, then 'robotics'); one posting of the two that pass is read in time
    assert "some new postings were left unread, for a later check" in got.warnings[ENTRY]
    # (the one left unread is read at once by the check's own fetch of postings with no text: textfetch.py)
    assert sorted(bool(j.description) for j, _ in store.jobs() if "Engineer" in j.title) == [True, True]


def test_a_check_does_not_limit_a_board_without_words(clock, checked, monkeypatch):
    monkeypatch.setattr(searchwords, "CHECK_LIMIT", 3)
    cfg, store = checked([])
    got = watch.fetch_all(cfg, store, get=slow(board(clerks(100) + DEEP), clock))
    assert not got.warnings and got.jobs == 103
