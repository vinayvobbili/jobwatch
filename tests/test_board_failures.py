"""Boards that fail (failures.py): a failed read is classified and said in plain words, a timeout or a server error is
asked again with a short jittered wait, a board that is gone is paused after a few checks and asked again once a week,
a malformed or blocked sitemap is read leniently or reported as blocked, and Activity says each failure once. No
network, no sleeping: urlopen, the clock's sleep and the jitter are replaced."""

import gzip
import http.client
import io
import json
import socket
import urllib.error
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from jobwatch import config, failures, sources, watch
from jobwatch.store import Store

from .conftest import TOKEN, FakeWeb, request

FIXTURES = Path(__file__).parent / "fixtures"
MALFORMED = (FIXTURES / "avature_sitemap_malformed.xml").read_text(encoding="utf-8")
CHALLENGE = (FIXTURES / "avature_challenge.html").read_text(encoding="utf-8")
INDEX = (FIXTURES / "avature_sitemap_index.xml").read_text(encoding="utf-8")
GLOBEX = "https://api.lever.co/v0/postings/globex?mode=json"
NOW = datetime(2026, 11, 28, 9, 0, tzinfo=UTC)
LEVER = "lever:globex"


# -- words: every failure kind in plain words

@pytest.mark.parametrize("error, kind, plain", [
    (sources.NotFound("https://api.lever.co/v0/postings/globex?mode=json: HTTP 404"), "not_found",
     "Not found (404): this board no longer exists at that address"),
    (sources.NotFound("https://careers.globex.example/x: HTTP 410"), "not_found",
     "Not found (410): this board no longer exists at that address"),
    (sources.Slow("https://x.test/jobs: The read operation timed out"), "slow", "Slow: timed out"),
    ("https://x.test/jobs: The read operation timed out", "slow", "Slow: timed out"),
    (sources.ServerError("https://x.test/jobs: HTTP 502"), "server",
     "Server error (502): the site had a problem on its side"),
    ("https://x.test/jobs: HTTP 503", "server", "Server error (503): the site had a problem on its side"),
    (sources.Busy("https://x.test/jobs: HTTP 429"), "busy", "Busy (429): the site asked jobwatch to slow down"),
    (sources.Refused("https://x.test/jobs: HTTP 403"), "blocked", "Blocked (403): the site refuses jobwatch"),
    ("https://x.test/s.xml: the site asks visitors to prove they are human (a bot challenge), so jobwatch can't "
     "read it", "blocked",
     "Blocked: the site asks visitors to prove they are human, so jobwatch can't read its job list"),
    ("https://x.test/s.xml: mismatched tag: line 21, column 2", "unreadable",
     "Unreadable: the site's job list is malformed"),
    (sources.Unreadable("https://x.test/jobs: Expecting value: line 1 column 1 (char 0)"), "unreadable",
     "Unreadable: the site's job list is malformed"),
    (sources.Unreachable("https://x.test/jobs: <urlopen error [Errno 61] Connection refused>"), "network",
     "No connection: jobwatch couldn't reach the site"),
    (sources.Unavailable("https://x.test/jobs: the page is titled 'Maintenance'"), "unavailable",
     "Unavailable: the site is down for maintenance or sent a different page"),
    (config.UNKNOWN_SOURCE, "unsupported",
     "Unknown source: this version of jobwatch can't read it: update jobwatch or remove the board"),
    ("an Avature board is a careers site's host and portal, like jobs.acme.com/careers, got 'x'", "invalid",
     "Wrong address: the board's name isn't in the form this source expects"),
    ("something nobody planned for", "error", "Failed: something nobody planned for"),
])
def test_a_failure_is_classified_and_said_in_plain_words(error, kind, plain):
    assert failures.classify(error) == kind
    assert failures.plain(kind, str(error)) == plain


# -- retries: transient failures are asked again, polite and jittered; a gone board is not

class Clock:
    """urlopen's replies in order (an exception is raised, anything else is the body), with no real waiting."""

    def __init__(self, monkeypatch, replies, jitter=1.0):
        self.replies, self.waits, self.calls = list(replies), [], 0
        monkeypatch.setattr(sources, "_urlopen", self.urlopen)
        monkeypatch.setattr(sources.time, "sleep", self.waits.append)
        monkeypatch.setattr(sources.random, "uniform", lambda a, b: jitter)

    def urlopen(self, req, timeout):
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def http_error(code, retry_after=None):
    import email.message
    headers = email.message.Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError("https://x.test/api", code, "no", headers, None)


def test_a_timeout_is_asked_again_twice_with_a_growing_wait(monkeypatch):
    clock = Clock(monkeypatch, [TimeoutError("The read operation timed out")] * 2 + [io.BytesIO(b'{"ok": true}')])
    assert sources.get_json("https://x.test/api") == {"ok": True}
    assert clock.calls == 3 and clock.waits == [sources.HICCUP_WAIT, sources.HICCUP_WAIT * 2]


def test_the_wait_is_jittered_so_boards_that_failed_together_ask_again_apart(monkeypatch):
    clock = Clock(monkeypatch, [ConnectionResetError("reset"), io.BytesIO(b"{}")], jitter=1.25)
    sources.get_json("https://x.test/api")
    assert clock.waits == [sources.HICCUP_WAIT * 1.25]
    seen = []
    monkeypatch.setattr(sources.random, "uniform", lambda a, b: seen.append((a, b)) or 1.0)
    sources._hiccup_wait(None, 0)
    assert seen == [(0.75, 1.25)]


def test_a_board_that_keeps_timing_out_fails_as_slow_after_three_tries(monkeypatch):
    clock = Clock(monkeypatch, [TimeoutError("The read operation timed out")] * 5)
    with pytest.raises(sources.Slow, match="timed out"):
        sources.get_json("https://x.test/api")
    assert clock.calls == 1 + sources.TRANSIENT_RETRIES and len(clock.waits) == sources.TRANSIENT_RETRIES


def test_a_dropped_connection_and_a_server_error_are_asked_again(monkeypatch):
    clock = Clock(monkeypatch, [http.client.RemoteDisconnected("closed"), http_error(502), http_error(500),
                                io.BytesIO(b"[1]")])
    with pytest.raises(sources.ServerError, match="HTTP 500"):  # three asks only: the third error is the answer
        sources.get_json("https://x.test/api")
    assert clock.calls == 3
    Clock(monkeypatch, [http_error(504), io.BytesIO(b"[1]")])
    assert sources.get_json("https://x.test/api") == [1]


def test_retry_after_is_honoured_up_to_the_most_waited(monkeypatch):
    clock = Clock(monkeypatch, [http_error(502, "7"), http_error(502, "9999"), io.BytesIO(b"{}")])
    sources.get_json("https://x.test/api")
    assert clock.waits == [7.0, sources.MAX_WAIT]


@pytest.mark.parametrize("code, error", [(404, sources.NotFound), (410, sources.NotFound), (403, sources.Refused),
                                         (401, sources.Refused)])
def test_a_board_that_is_gone_or_refuses_is_not_asked_again(monkeypatch, code, error):
    clock = Clock(monkeypatch, [http_error(code), io.BytesIO(b"{}")])
    with pytest.raises(error):
        sources.get_json("https://x.test/api")
    assert clock.calls == 1 and clock.waits == []


def test_a_429_with_a_bot_challenge_is_blocked_at_once_and_paused_for_a_week(monkeypatch):
    challenge = http_error(429)
    challenge.headers["cf-mitigated"] = "challenge"
    clock = Clock(monkeypatch, [challenge, io.BytesIO(b"{}")])
    with pytest.raises(sources.BotChecked) as caught:
        sources.get_json("https://careers.globex.test/api")
    assert clock.calls == 1 and clock.waits == []  # not asked five times
    kind = failures.classify(caught.value)
    assert kind == "bot_check" == failures.classify(str(caught.value))  # the kind survives being kept as text
    assert failures.label(kind, str(caught.value)) == "Blocked by the site's bot check"
    c = {"fail_kind": kind, "fail_streak": 1, "fail_since": NOW.isoformat()}
    assert failures.should_pause(c, NOW)  # the first check, not the third
    paused = {**c, "paused_at": NOW.isoformat()}
    assert not failures.retry_due(paused, NOW + timedelta(days=6))
    assert failures.retry_due(paused, NOW + timedelta(days=7))
    # a plain 429 is still "Busy" and asked again
    clock = Clock(monkeypatch, [http_error(429), io.BytesIO(b"{}")])
    sources.get_json("https://careers.globex.test/api")
    assert clock.calls == 2 and failures.label("busy", "HTTP 429") == "Busy (429)"


def test_a_name_that_does_not_exist_is_not_asked_again(monkeypatch):
    gone = urllib.error.URLError(socket.gaierror(socket.EAI_NONAME, "Name or service not known"))
    clock = Clock(monkeypatch, [gone, io.BytesIO(b"{}")])
    with pytest.raises(sources.Unreachable):
        sources.get_json("https://no-such-host.test/api")
    assert clock.calls == 1


def test_a_lookup_by_guessed_name_does_not_ask_a_slow_guess_again(monkeypatch):
    clock = Clock(monkeypatch, [TimeoutError("The read operation timed out")] * 3)
    with pytest.raises(sources.Slow):
        sources._impatient(lambda: sources.get_json("https://x.test/api"))()
    assert clock.calls == 1 and clock.waits == []


# -- a sitemap: malformed XML is read leniently, a challenge page is "blocked", gzip is unzipped

def test_a_malformed_sitemap_still_gives_its_postings():
    locs = sources._sitemap_locs(MALFORMED, "https://careers.initech.example/en_US/careers/sitemap.xml")
    ids = [sources._avature_id(loc) for loc in locs]
    assert [i for i in ids if i] == ["14142", "16180", "27182", "29979", "31415"]  # the cut-off last entry isn't one
    assert "https://careers.initech.example/en_US/careers/JobDetail/Senior-Firmware-Engineer/16180?source=feed" \
           "&campaign=fall" in locs  # an unescaped & is kept, a CDATA link is unwrapped
    assert "https://careers.initech.example/en_US/careers/JobDetail/Director-Platform-Engineering/29979" in locs


def test_an_avature_board_with_a_malformed_sitemap_lists_its_postings():
    base = "careers.initech.example/careers"
    web = FakeWeb({f"https://{base}/sitemap_index.xml": INDEX,
                   "https://careers.initech.example/en_US/careers/sitemap.xml": MALFORMED})
    found = sources._avature_sitemap(f"https://{base}", web)
    assert [sources._avature_id(loc) for loc in found] == ["14142", "16180", "27182", "29979", "31415"]


def test_a_bot_challenge_page_where_a_sitemap_should_be_is_blocked_not_an_xml_error():
    url = "https://careers.initech.example/en_US/careers/sitemap.xml"
    with pytest.raises(sources.Refused, match="bot challenge") as e:
        sources._sitemap_locs(CHALLENGE, url)
    assert failures.classify(e.value) == "blocked"
    assert "prove they are human" in failures.plain("blocked", str(e.value))
    web = FakeWeb({"https://careers.initech.example/careers/sitemap_index.xml": INDEX, url: CHALLENGE})
    with pytest.raises(sources.Refused, match="bot challenge"):  # from the board's own reader
        sources._avature_sitemap("https://careers.initech.example/careers", web)


def test_another_web_page_where_a_sitemap_should_be_is_unreadable():
    page = "<!DOCTYPE html><html><head><title>Oops</title></head><body><p>Our site is lost.</p></body></html>"
    with pytest.raises(sources.Unreadable, match="a web page came back, not a sitemap"):
        sources._sitemap_locs(page, "https://careers.initech.example/sitemap.xml")
    with pytest.raises(sources.Unreadable, match="isn't readable"):  # not a page, not XML, no <loc> in it
        sources._sitemap_locs("{not: a sitemap", "https://careers.initech.example/sitemap.xml")


def test_a_challenge_in_the_headers_is_blocked_even_with_a_200(monkeypatch):
    class Answer(io.BytesIO):
        def __init__(self, body):
            super().__init__(body)
            self.headers = {"x-amzn-waf-action": "challenge"}

    Clock(monkeypatch, [Answer(b"")])
    with pytest.raises(sources.Refused, match="bot challenge"):
        sources.get_text("https://careers.initech.example/en_US/careers/sitemap.xml")
    Clock(monkeypatch, [io.BytesIO(CHALLENGE.encode())])  # the same page with no header: the markup gives it away
    with pytest.raises(sources.Refused, match="bot challenge"):
        sources.get_text("https://careers.initech.example/en_US/careers/sitemap.xml")


def test_a_gzipped_sitemap_is_unzipped_and_a_cut_short_one_gives_what_it_has(monkeypatch):
    packed = gzip.compress(MALFORMED.encode())
    Clock(monkeypatch, [io.BytesIO(packed)])
    assert sources.get_text("https://x.test/sitemap.xml.gz").startswith("<?xml")
    many = "<urlset>" + "".join(f"<url><loc>https://x.test/en_US/careers/JobDetail/Role-{n}/{1000 + n}</loc></url>\n"
                                for n in range(400)) + "</urlset>"
    cut = gzip.compress(many.encode())
    Clock(monkeypatch, [io.BytesIO(cut[:len(cut) * 3 // 4])])  # the download stopped three quarters through
    text = sources.get_text("https://x.test/sitemap.xml.gz")
    assert 100 < len(sources._sitemap_locs(text, "https://x.test/sitemap.xml.gz")) < 400
    Clock(monkeypatch, [io.BytesIO(b"\x1f\x8b\x08\x00garbage")])
    with pytest.raises(sources.Unreadable):
        sources.get_text("https://x.test/sitemap.xml.gz")


def test_icims_lists_are_read_with_a_longer_timeout(monkeypatch):
    seen = []
    monkeypatch.setattr(sources, "get_text", lambda url, timeout=30: seen.append(timeout) or "")
    sources.fetch_icims("initech")
    assert seen == [sources.ICIMS_TIMEOUT] and sources.ICIMS_TIMEOUT > 30


# -- the rules: when a board is paused, when it is asked again, how a flaky one is shown

def counts(**fields):
    base = {"read_at": None, "seconds": 0, "quiet": 0, "told": False, "fail_kind": None, "fail_raw": "",
            "fail_since": None, "fail_streak": 0, "fail_told": None, "history": [], "paused_at": None,
            "paused_kind": None, "retried_at": None}
    return {**base, **fields}


def failing(kind="not_found", streak=3, days=3, **fields):
    return counts(fail_kind=kind, fail_streak=streak, fail_since=(NOW - timedelta(days=days)).isoformat(), **fields)


def test_a_board_that_is_gone_for_three_checks_over_two_days_is_paused():
    assert failures.should_pause(failing(), NOW)
    assert failures.should_pause(failing("blocked", streak=5, days=2), NOW)
    assert not failures.should_pause(failing(streak=2), NOW)  # two checks aren't three
    assert not failures.should_pause(failing(days=1), NOW)  # three checks in one day are one bad day
    assert not failures.should_pause(failing(paused_at=NOW.isoformat()), NOW)  # already
    assert not failures.should_pause(counts(), NOW)


@pytest.mark.parametrize("kind", ["slow", "server", "busy", "network", "unavailable", "unreadable", "error"])
def test_a_board_that_is_slow_or_erroring_is_never_paused(kind):
    assert not failures.should_pause(failing(kind, streak=40, days=30), NOW)


def test_a_paused_board_is_asked_again_a_week_after_it_was_paused_or_last_asked():
    assert not failures.retry_due(counts(paused_at=(NOW - timedelta(days=6)).isoformat()), NOW)
    assert failures.retry_due(counts(paused_at=(NOW - timedelta(days=7)).isoformat()), NOW)
    asked = counts(paused_at=(NOW - timedelta(days=30)).isoformat(), retried_at=(NOW - timedelta(days=2)).isoformat())
    assert not failures.retry_due(asked, NOW)
    assert not failures.retry_due(counts(), NOW)


def test_a_flaky_board_shows_how_often_it_failed_lately_not_a_pause():
    c = counts(history=["ok", "slow", "ok", "slow", "ok", "ok"], fail_kind=None)
    assert failures.history_note(c) == "slow 2 of last 5 checks"  # the last five checks, not all six
    assert failures.history_note(counts(history=["ok", "slow", "ok", "slow", "slow"])) == "slow 3 of last 5 checks"
    assert failures.history_note(counts(history=["ok", "ok"])) == ""
    assert failures.history_note(counts(history=["not_found", "not_found"])) == ""  # that one is a pause, not weather


def test_a_single_slow_check_needs_no_attention_but_a_missing_board_does_at_once():
    assert failures.status(LEVER, "Globex", failing("slow", streak=1, days=0)) is None
    two = failures.status(LEVER, "Globex", failing("slow", streak=2, days=0, history=["slow", "slow"]))
    assert (two["state"], two["plain"], two["history"]) == ("failing", "Slow: timed out", "slow 2 of last 2 checks")
    gone = failures.status(LEVER, "Globex", failing("not_found", streak=1, days=0, fail_raw=f"{GLOBEX}: HTTP 404"))
    assert gone["plain"] == "Not found (404): this board no longer exists at that address"
    assert gone["raw"] == f"{GLOBEX}: HTTP 404" and gone["next_try"] is None


# -- the check: each failure said once, a dead board paused and skipped, asked again weekly, resumed when it answers

def gone_board(web):
    web.responses[GLOBEX] = sources.NotFound(f"{GLOBEX}: HTTP 404")


def back_in_time(store, entry, days, column="fail_since"):
    with store.db:
        store.db.execute(f"UPDATE board_checks SET {column}=? WHERE entry=?",
                         ((datetime.now(UTC) - timedelta(days=days)).isoformat(), entry))


def paused_by_checks(cfg, store):
    """Checks until the missing board is paused: three in a row, then one three days later."""
    for _ in range(3):
        watch.fetch_all(cfg, store)
    back_in_time(store, LEVER, 3)
    return watch.fetch_all(cfg, store)


def test_a_failure_is_said_in_plain_words_once_and_not_at_every_check(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    gone_board(web)
    r = watch.fetch_all(cfg, store)
    assert r.kinds[LEVER] == "not_found" and LEVER in r.errors
    first = store.activity(kind="boards")[0]
    assert first["text"].startswith("Checked 2 boards: ") and first["text"].endswith(", 1 failed")
    line = next(d for d in first["detail"] if d.startswith("Failed: "))
    assert line == f"Failed: {LEVER}: Not found (404): this board no longer exists at that address " \
                   f"(details: {GLOBEX}: HTTP 404)"
    watch.fetch_all(cfg, store)
    second = store.activity(kind="boards")[0]
    assert not [d for d in second["detail"] if d.startswith("Failed: ")]
    assert any(d.startswith("1 board still failing the same way as before: lever:globex") for d in second["detail"])
    assert second["text"].endswith(", 1 failed")  # still counted: it still fails
    store.close()


def test_a_failure_that_changes_is_said_again(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    web.responses[GLOBEX] = sources.Slow(f"{GLOBEX}: The read operation timed out")
    watch.fetch_all(cfg, store)
    web.responses[GLOBEX] = sources.ServerError(f"{GLOBEX}: HTTP 502")
    watch.fetch_all(cfg, store)
    lines = [d for d in store.activity(kind="boards")[0]["detail"] if d.startswith("Failed: ")]
    assert lines == [f"Failed: {LEVER}: Server error (502): the site had a problem on its side "
                     f"(details: {GLOBEX}: HTTP 502)"]
    store.close()


def test_with_no_network_every_failure_is_listed_and_none_is_remembered(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    web.responses.clear()
    for _ in range(2):
        watch.fetch_all(cfg, store)
        assert len([d for d in store.activity(kind="boards")[0]["detail"] if d.startswith("Failed: ")]) == 3
    assert all(not c["fail_kind"] for c in store.board_checks().values())
    store.close()


def test_a_board_gone_for_three_checks_over_two_days_is_paused_once_and_then_skipped(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    gone_board(web)
    for _ in range(3):  # three checks in one day: not enough
        r = watch.fetch_all(cfg, store)
    assert r.paused == [] and store.board_checks()[LEVER]["fail_streak"] == 3
    back_in_time(store, LEVER, 3)
    r = watch.fetch_all(cfg, store)
    assert r.paused == [LEVER]
    paused = next(e for e in store.activity(kind="boards") if e["text"].startswith("Paused "))
    assert paused["text"] == "Paused lever:globex: not found for 4 checks. Resume or Remove it under Boards needing " \
                             "attention."
    assert paused["notable"] and not paused["ok"]
    assert paused["detail"][0] == "Not found (404): this board no longer exists at that address"
    assert "Details" in paused["detail"][1] and "asked again once a week" in paused["detail"][2]
    # from now on it isn't read, so it doesn't fail: no "Failed" line, no count, no second "Paused"
    web.calls.clear()
    r = watch.fetch_all(cfg, store)
    assert GLOBEX not in web.calls and LEVER not in r.errors and r.paused == [] and r.not_due == []
    assert r.boards == 2 and store.activity(kind="boards")[0]["text"] == "Checked 2 boards: nothing new for you"
    assert len([e for e in store.activity(kind="boards") if e["text"].startswith("Paused ")]) == 1
    assert [b.entry for b in config.load(watchlist).boards].count(LEVER) == 1  # the watchlist is untouched
    store.close()


def test_a_slow_board_is_never_paused_however_long_it_is_slow(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    web.responses[GLOBEX] = sources.Slow(f"{GLOBEX}: The read operation timed out")
    for _ in range(6):
        r = watch.fetch_all(cfg, store)
        back_in_time(store, LEVER, 5)  # each check a few days after the last
        assert r.paused == [] and LEVER in r.errors
    c = store.board_checks()[LEVER]
    assert c["paused_at"] is None and c["fail_streak"] == 6
    assert failures.history_note(c) == "slow 5 of last 5 checks"
    web.responses[GLOBEX] = []  # it answers (with no jobs) again
    watch.fetch_all(cfg, store)
    c = store.board_checks()[LEVER]
    assert c["history"][-1] == "ok" and not c["fail_kind"]
    assert failures.history_note(c) == "slow 4 of last 5 checks"
    store.close()


def test_a_paused_board_is_asked_again_a_week_later_and_stays_paused_while_it_fails(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    gone_board(web)
    paused_by_checks(cfg, store)
    assert store.board_checks()[LEVER]["paused_at"]
    web.calls.clear()
    back_in_time(store, LEVER, 6, "paused_at")
    watch.fetch_all(cfg, store)
    assert GLOBEX not in web.calls  # six days: not yet
    back_in_time(store, LEVER, 8, "paused_at")
    r = watch.fetch_all(cfg, store)
    assert GLOBEX in web.calls and r.errors[LEVER] and r.paused == [] and r.not_due == []
    detail = store.activity(kind="boards")[0]["detail"]
    assert any(d.startswith(f"Still failing at its weekly retry: {LEVER}: Not found (404)") for d in detail)
    c = store.board_checks()[LEVER]
    assert c["paused_at"] and datetime.fromisoformat(c["retried_at"]) > datetime.now(UTC) - timedelta(minutes=1)
    web.calls.clear()
    watch.fetch_all(cfg, store)
    assert GLOBEX not in web.calls  # asked again, so not again for another week
    store.close()


def test_a_paused_board_that_answers_again_at_its_weekly_retry_is_resumed(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    gone_board(web)
    paused_by_checks(cfg, store)
    back_in_time(store, LEVER, 8, "paused_at")
    web.responses[GLOBEX] = [{"id": "l1", "text": "Staff Engineer", "hostedUrl": "https://jobs.lever.co/globex/l1",
                              "categories": {"location": "Remote"}, "workplaceType": "remote",
                              "createdAt": 1767000000000, "descriptionPlain": "Build Python services."}]
    r = watch.fetch_all(cfg, store)
    assert r.resumed == [LEVER] and LEVER not in r.errors
    c = store.board_checks()[LEVER]
    assert not c["paused_at"] and not c["fail_kind"] and c["fail_streak"] == 0
    assert any(e["text"] == "Resumed lever:globex: it answers again" for e in store.activity(kind="boards"))
    store.close()


def test_retry_now_reads_one_board_only_even_when_paused(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    gone_board(web)
    paused_by_checks(cfg, store)
    web.calls.clear()
    r = watch.fetch_all(cfg, store, only=LEVER, by="page")
    assert web.calls == [GLOBEX] and r.boards == 0 and LEVER in r.errors
    e = store.activity(kind="boards")[0]
    assert e["text"] == "Retried lever:globex: still failing" and not e["ok"] and not e["notable"]
    assert store.board_checks()[LEVER]["paused_at"]  # still paused: it still fails
    web.responses[GLOBEX] = []
    web.calls.clear()
    r = watch.fetch_all(cfg, store, only="globex")  # by its board name, too
    assert web.calls == [GLOBEX] and r.boards == 1 and r.resumed == [LEVER]
    assert not store.board_checks()[LEVER]["paused_at"]
    with pytest.raises(ValueError, match="no watched board named hooli"):
        watch.fetch_all(cfg, store, only="hooli")
    store.close()


def test_the_summary_for_the_command_line_says_it_in_plain_words(web, watchlist):
    from jobwatch import report
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    gone_board(web)
    out = report.fetch_summary(watch.fetch_all(cfg, store))
    assert f"failed {LEVER}: Not found (404): this board no longer exists at that address ({GLOBEX}: HTTP 404)" in out
    store.close()


def test_an_old_state_file_gains_the_new_columns(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE board_checks (entry TEXT PRIMARY KEY, read_at TEXT, seconds REAL NOT NULL DEFAULT 0, "
               "quiet INTEGER NOT NULL DEFAULT 0, told INTEGER NOT NULL DEFAULT 0)")
    db.execute("INSERT INTO board_checks (entry, quiet) VALUES ('lever:globex', 2)")
    db.commit()
    db.close()
    store = Store(path)
    c = store.board_checks()["lever:globex"]
    assert c["quiet"] == 2 and c["history"] == [] and c["paused_at"] is None and c["fail_streak"] == 0
    store.save_board_failure("lever:globex", "not_found", "x: HTTP 404")
    assert store.board_checks()["lever:globex"]["fail_kind"] == "not_found"
    store.close()


# -- the page's calls: Retry now, Resume (and Undo), Remove (and Undo), and the list Activity shows

HEADERS = {"X-Jobwatch-Token": TOKEN}


def call(server, path, body=None):
    status, data = request(server, "POST" if body is not None else "GET", path, body, headers=HEADERS)
    return status, json.loads(data)


def pause_through_checks(watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    paused_by_checks(cfg, store)
    store.close()


def test_activity_lists_the_boards_needing_attention_once(server, web, watchlist):
    gone_board(web)
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    watch.fetch_all(cfg, store)
    store.close()
    status, body = call(server, "/api/activity?kind=boards")
    assert status == 200 and len(body["attention"]) == 1
    [row] = body["attention"]
    assert (row["entry"], row["state"], row["kind"], row["label"]) == (LEVER, "failing", "not_found", "Not found (404)")
    assert row["plain"] == "Not found (404): this board no longer exists at that address"
    assert row["raw"] == f"{GLOBEX}: HTTP 404" and row["streak"] == 2


def test_settings_carry_each_failing_boards_status(server, web, watchlist):
    gone_board(web)
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    store.close()
    companies = call(server, "/api/settings")[1]["companies"]
    health = {c["board"]: c.get("health") for c in companies}
    assert health["acme"] is None and health["globex"]["plain"].startswith("Not found (404)")


def test_retry_now_reads_the_one_board_and_says_how_it_went(server, web, watchlist):
    gone_board(web)
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    store.close()
    web.calls.clear()
    status, r = call(server, "/api/board/retry", {"entry": LEVER})
    assert status == 200 and web.calls == [GLOBEX] and r["ok"] is False
    assert r["error"] == "Not found (404): this board no longer exists at that address"
    assert r["status"]["state"] == "failing" and r["seconds"] >= 0
    web.responses[GLOBEX] = []
    status, r = call(server, "/api/board/retry", {"entry": LEVER})
    assert r["ok"] is True and r["status"] is None
    assert call(server, "/api/board/retry", {"entry": "lever:hooli"})[0] == 404


def test_resume_puts_a_paused_board_back_and_its_undo_pauses_it_again(server, web, watchlist):
    gone_board(web)
    pause_through_checks(watchlist)
    [row] = call(server, "/api/activity?kind=boards")[1]["attention"]
    assert row["state"] == "paused" and row["next_try"] and row["kind"] == "not_found"
    assert call(server, "/api/board/resume", {"entry": LEVER})[1] == {"resumed": LEVER}
    assert call(server, "/api/activity?kind=boards")[1]["attention"] == []
    web.calls.clear()
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    assert watch.fetch_all(cfg, store).errors.keys() == {LEVER}  # read again at the next check
    store.close()
    # Undo: paused again, with the error it had
    assert call(server, "/api/board/pause", {"entry": LEVER, "kind": row["kind"], "raw": row["raw"]})[0] == 200
    [again] = call(server, "/api/activity?kind=boards")[1]["attention"]
    assert again["state"] == "paused" and again["kind"] == "not_found" and again["raw"] == row["raw"]


def test_remove_takes_the_board_off_the_watchlist_and_undo_puts_it_back_where_it_was(server, web, watchlist):
    gone_board(web)
    pause_through_checks(watchlist)
    before = config.load(watchlist).boards
    status, gone = call(server, "/api/board/remove", {"entry": LEVER})
    assert status == 200 and gone["removed"] == LEVER and gone["at"] == 1 and gone["file_version"]
    assert gone["state"]["paused_at"] and gone["state"]["fail_kind"] == "not_found"
    assert [b.entry for b in config.load(watchlist).boards] == ["greenhouse:acme", "ashby:initech"]
    assert call(server, "/api/activity?kind=boards")[1]["attention"] == []  # gone from the list, and its counts too
    status, back = call(server, "/api/board/restore", {"board": gone["board"], "at": gone["at"],
                                                      "state": gone["state"]})
    assert status == 200 and back["restored"] == LEVER
    assert config.load(watchlist).boards == before  # as it was, in its place
    [row] = call(server, "/api/activity?kind=boards")[1]["attention"]
    assert row["entry"] == LEVER and row["state"] == "paused"  # and still paused
    assert call(server, "/api/board/restore", {"board": gone["board"], "at": gone["at"]})[0] == 200  # not twice
    assert [b.entry for b in config.load(watchlist).boards].count(LEVER) == 1
    assert call(server, "/api/board/restore", {"board": 5, "at": "x"})[0] == 400
