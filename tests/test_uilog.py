"""The UI log: a time on every line, one line for each draft request (endpoint, backend, time, outcome, and for an
error its class), a short line instead of a traceback when the caller hangs up, and never a word of what was asked or
answered."""

import json
import socket
import struct
import threading
from datetime import datetime

import pytest

from jobwatch import chat, uilog

from .conftest import TOKEN, request

QUESTION = "Why do you want to join Initech's platform team?"
ANSWER = "I enjoy platform work and the Initech team I met."


@pytest.fixture
def lines(monkeypatch):
    """What the server writes to its log: (text, ...) in order, with an Event set at each ext line."""
    class Lines(list):
        def __init__(self):
            super().__init__()
            self.seen = threading.Event()

    got = Lines()

    def say(text, now=None):
        got.append(text)
        if text.startswith("jobwatch ui: ext "):
            got.seen.set()

    monkeypatch.setattr(uilog, "say", say)
    return got


@pytest.fixture
def model(monkeypatch):
    """A fake model: answers with ANSWER, or raises `fail`, or waits for `release` first."""
    state = {"fail": None, "release": None}

    def fake(backend, system, messages, model="", max_tokens=0):
        if state["release"]:
            assert state["release"].wait(30)
        if state["fail"]:
            raise state["fail"]
        yield ANSWER
        yield {"output_tokens": 9}

    monkeypatch.setattr(chat, "check", lambda *a: None)
    monkeypatch.setattr(chat, "reply", fake)
    return state


@pytest.fixture
def ext(server, watchlist):
    (watchlist.parent / "resume.txt").write_text("Jordan Rivera. Platform engineer.")  # something to draft from
    watchlist.write_text(watchlist.read_text() + "resume: resume.txt\n")
    token = json.loads(request(server, "GET", "/api/extension", headers={"X-Jobwatch-Token": TOKEN})[1])["token"]
    return {"X-Jobwatch-Extension": token}


def test_say_starts_with_a_local_time(capsys):
    uilog.say("jobwatch ui: something", now=datetime(2026, 12, 2, 9, 5, 7))
    assert capsys.readouterr().err == "2026-12-02T09:05:07 jobwatch ui: something\n"


def test_a_line_round_trips_and_its_error_message_is_one_line_and_short():
    text = uilog.ext_line("/ext/draft", "local", 27500, "error", "ConnectionError", "boom\n" + "x" * 500)
    got = uilog.parse_ext(text)
    assert got["endpoint"] == "/ext/draft" and got["ms"] == 27500 and got["outcome"] == "error"
    assert got["error"] == "ConnectionError" and "\n" not in text and len(got["msg"]) <= uilog.MAX_MESSAGE
    assert uilog.parse_ext("jobwatch ui: extension: ValueError: x") is None


@pytest.mark.parametrize("error, shown", [
    (ValueError("The model couldn't answer: APITimeoutError: Request timed out."),
     ("APITimeoutError", "Request timed out")),
    (ValueError("no local model server at http://127.0.0.1:8010/v1 (start one)"),
     ("ChatUnavailable", "no local model server at http://127.0.0.1:8010/v1 (start one)")),
    (ValueError("Initech: Staff Engineer has no posting text to write to"), ("ValueError", "")),  # names a job
    (KeyError("no resume: add one in Settings"), ("KeyError", "")),
    (OSError("disk is full"), ("OSError", "disk is full")),
])
def test_what_an_error_says_in_the_log(error, shown):
    assert uilog.failure(error) == shown


def test_a_draft_leaves_one_line_without_the_question_or_the_answer(server, ext, model, lines):
    status, data = request(server, "POST", "/ext/draft", {"url": "https://jobs.initech.example/1", "question": QUESTION,
                                                          "company": "Initech", "title": "Platform Engineer"},
                           headers=ext)
    assert status == 200 and ANSWER in data.decode()
    assert lines.seen.wait(10)
    [line] = [t for t in lines if t.startswith("jobwatch ui: ext ")]
    got = uilog.parse_ext(line)
    assert got["endpoint"] == "/ext/draft" and got["outcome"] == "ok" and got["backend"] == "local"
    assert "Initech" not in "".join(lines) and "platform" not in "".join(lines).lower()


def test_a_failed_draft_says_the_class_and_the_models_words_only(server, ext, model, lines):
    model["fail"] = ConnectionError("model server reset the connection")
    status, _ = request(server, "POST", "/ext/draft", {"url": "https://jobs.initech.example/1", "question": QUESTION,
                                                       "company": "Initech", "title": "Platform Engineer"},
                        headers=ext)
    assert status == 400
    assert lines.seen.wait(10)
    got = uilog.parse_ext(next(t for t in lines if t.startswith("jobwatch ui: ext ")))
    assert (got["outcome"], got["error"]) == ("error", "ConnectionError")
    assert got["msg"] == "model server reset the connection"
    assert QUESTION not in "".join(lines) and "Initech" not in "".join(lines)


def test_a_reply_that_could_not_be_drafted_is_an_error_line(server, ext, monkeypatch, lines):
    monkeypatch.setattr(chat, "check", lambda *a: (_ for _ in ()).throw(chat.ChatUnavailable(
        "no local model server at http://127.0.0.1:8010/v1 (start one)")))
    status, data = request(server, "POST", "/ext/reply", {"thread": "Hi, are you free Monday?", "sender": "Dana"},
                           headers=ext)
    assert status == 200 and json.loads(data)["drafted"] is False
    assert lines.seen.wait(10)
    got = uilog.parse_ext(next(t for t in lines if t.startswith("jobwatch ui: ext ")))
    assert (got["endpoint"], got["outcome"], got["error"]) == ("/ext/reply", "error", "ChatUnavailable")
    assert "free Monday" not in "".join(lines) and "Dana" not in "".join(lines)


def test_other_extension_calls_leave_no_draft_line(server, ext, lines):
    assert request(server, "GET", "/ext/ping", headers=ext)[0] == 200
    assert not [t for t in lines if t.startswith("jobwatch ui: ext ")]


def test_a_caller_that_hung_up_is_one_short_line_not_a_traceback(server, ext, model, lines, capsys):
    model["release"] = release = threading.Event()
    body = json.dumps({"url": "https://jobs.initech.example/1", "question": QUESTION}).encode()
    sock = socket.create_connection(("127.0.0.1", server), timeout=10)
    sock.sendall(b"POST /ext/draft HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Type: application/json\r\n"
                 b"X-Jobwatch-Extension: %s\r\nContent-Length: %d\r\n\r\n" % (server, ext["X-Jobwatch-Extension"]
                                                                              .encode(), len(body)) + body)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    sock.close()  # a reset: the extension gave up waiting
    release.set()  # the model answers now, to nobody
    assert lines.seen.wait(10)
    [line] = [t for t in lines if t.startswith("jobwatch ui: ext ")]
    assert uilog.parse_ext(line)["outcome"] == "client-gone"
    assert not [t for t in lines if "client gone" in t]  # the draft's own line says it
    assert "Traceback" not in capsys.readouterr().err
