import json
import sys
import types

import pytest

from jobwatch import chat
from jobwatch.web import App

from .conftest import TOKEN, request


@pytest.fixture
def fake_model(monkeypatch):
    """Stands in for Claude or the local model: records what it was sent, answers in two pieces."""
    seen = {}

    def reply(backend, system, messages, model="", max_tokens=0, say=""):
        seen.update(backend=backend, system=system, messages=messages, model=model, max_tokens=max_tokens, say=say)
        yield {"status": "Waiting for a fit score to finish"}
        yield "Hello"
        yield ", there."
        yield {"input_tokens": 900, "output_tokens": 4}
    monkeypatch.setattr(chat, "check", lambda backend, keychain="", key_command="": None)
    monkeypatch.setattr(chat, "reply", reply)
    return seen


def test_clean_keeps_a_well_formed_conversation():
    msgs = [{"role": "assistant", "content": "hi"}, {"role": "user", "content": " a "},
            {"role": "user", "content": "b"}, {"role": "assistant", "content": ""}]
    with pytest.raises(ValueError, match="last message"):
        chat.clean(msgs[:1])
    assert chat.clean(msgs) == [{"role": "user", "content": "a\n\nb"}]
    for bad in (None, [], [{"role": "system", "content": "x"}], [{"role": "user", "content": 3}]):
        with pytest.raises(ValueError):
            chat.clean(bad)


def test_backends_say_what_is_missing(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    # Whether or not the SDK is installed here: first as if it were, then as if it weren't.
    monkeypatch.setitem(sys.modules, "anthropic", types.ModuleType("anthropic"))
    with pytest.raises(chat.ChatUnavailable, match=r"API key.*Settings"):
        chat.check("claude")
    monkeypatch.setitem(sys.modules, "anthropic", None)
    with pytest.raises(chat.ChatUnavailable, match=r"jobwatch\[score\]"):
        chat.check("claude")
    with pytest.raises(chat.ChatUnavailable, match="unknown"):
        chat.check("gpt")
    assert chat.where("claude")["local"] is False and chat.where("local")["local"] is True


def test_claude_chat_caches_the_conversation_and_counts_cached_input(monkeypatch):
    sent, clock = {}, [0.0]
    monkeypatch.setattr(chat.time, "monotonic", lambda: clock[0])
    event = types.SimpleNamespace

    class Stream:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        @property
        def text_stream(self):  # the response is open: 14 seconds of hidden thinking, then 6 of visible words
            clock[0] = 14.0
            yield "Hi"
            clock[0] = 20.0

        def get_final_message(self):
            return event(model="claude-test-1", usage=event(
                input_tokens=20, output_tokens=2400, cache_creation_input_tokens=100, cache_read_input_tokens=800))

    class Messages:
        def stream(self, **kwargs):
            sent.update(kwargs)
            return Stream()

    fake = types.ModuleType("anthropic")
    fake.Anthropic = lambda: types.SimpleNamespace(messages=Messages())
    monkeypatch.setitem(sys.modules, "anthropic", fake)
    out = list(chat._claude("sys", [{"role": "user", "content": "q"}], "claude-test", 100))
    assert sent["cache_control"] == {"type": "ephemeral"}
    assert sent["max_tokens"] == 100 + chat.THINKING_ROOM  # thinking counts too: a short cap left no answer
    assert out == ["Hi", {"backend": "claude", "model": "claude-test-1", "input_tokens": 920,  # the cached input too
                          "output_tokens": 2400, "tokens_per_sec": 120.0}]  # over all 20 s, not the 6 after "Hi"


def test_home_chat_sees_todays_jobs_and_applications(watchlist, web, fake_model):
    app = App(watchlist)
    app.post_fetch({})
    app.post_track({"key": "c1", "status": "applied", "follow_up": "2000-01-01", "next_step": "ping the recruiter"})
    app.post_rounds({"key": "c1", "action": "add", "fields": {"kind": "recruiter_screen", "state": "done",
                                                              "day": "1999-12-30"}})  # a call on record: not cold
    info, pieces = app.chat({"messages": [{"role": "user", "content": "What should I do first?"}]})
    assert "".join(p for p in pieces if isinstance(p, str)) == "Hello, there."
    assert info["backend"] == fake_model["backend"]
    system = fake_model["system"]
    assert "Today's matching jobs" in system and "Staff Data Engineer: applied" in system
    assert "follow up 2000-01-01 (due)" in system and "ping the recruiter" in system
    assert "Never invent experience" in system and "Not added yet" in system  # no resume in this watchlist
    assert fake_model["messages"] == [{"role": "user", "content": "What should I do first?"}]


def test_the_chat_on_other_tabs_sees_the_queue_and_the_company_shown(watchlist, web, fake_model):
    app = App(watchlist)  # what its suggested questions on Queue and a company's page ask about
    app.post_fetch({})
    app.post_mark({"keys": ["c1"], "status": "queued", "note": "referral first"})
    list(app.chat({"company": "Acme", "messages": [{"role": "user", "content": "?"}]})[1])
    system = fake_model["system"]
    queue = system.split("## The user's queue (1,")[1].split("##")[0]
    assert "Staff Data Engineer" in queue and "note: referral first" in queue
    assert "## The company whose page the user is on: Acme (" in system


def test_the_model_on_this_computer_gets_only_what_the_question_is_about_and_writes_less(watchlist, web, fake_model):
    watchlist.write_text(watchlist.read_text() + "\nchat: {backend: local}\n")
    app = App(watchlist)  # a prompt of every job and every note ran the local model out of room and minutes
    app.post_fetch({})
    app.post_track({"key": "c1", "status": "applied", "note": "x" * 5000})
    ask = {"messages": [{"role": "user", "content": "What follow-ups are due this week?"}]}
    list(app.chat(ask)[1])
    system = fake_model["system"]
    assert "Staff Data Engineer: applied" in system and len(system) < 4000  # the long note is cut short
    assert "## Today's matching jobs" in system and "- (not listed for this question)" in system
    assert fake_model["max_tokens"] == chat.LOCAL_REPLY_TOKENS and "words of your data" in fake_model["say"]
    watchlist.write_text(watchlist.read_text().replace("backend: local}", "backend: claude}"))
    list(app.chat(ask)[1])
    assert "x" * 5000 in fake_model["system"] and fake_model["max_tokens"] == 1500  # Claude gets it all


def test_job_chat_sees_the_posting_as_data(watchlist, web, fake_model):
    app = App(watchlist)
    app.post_fetch({})
    (watchlist.parent / "cv.md").write_text("Built RAG systems.")
    app.post_settings({"resume": "cv.md"})
    info, pieces = app.chat({"key": "c1", "messages": [{"role": "user", "content": "Do I fit?"}]})
    list(pieces)
    system = fake_model["system"]
    assert info["links"] and info["links"][0] in system  # the job's own link: one a reply may make clickable
    assert "<posting>\n# Staff Data Engineer" in system and "Today's matching jobs" not in system
    assert "<resume>\nBuilt RAG systems.\n</resume>" in system and "Not scored" in system
    with pytest.raises(KeyError):
        app.chat({"key": "nope", "messages": [{"role": "user", "content": "?"}]})


def lines(data: bytes) -> list[dict]:
    return [json.loads(line) for line in data.decode().splitlines()]


def test_chat_streams_lines(server, fake_model):
    ok = {"X-Jobwatch-Token": TOKEN}
    request(server, "POST", "/api/fetch", {}, headers=ok)
    status, data = request(server, "POST", "/api/chat", {"messages": [{"role": "user", "content": "hi"}]}, headers=ok)
    out = lines(data)
    assert status == 200 and "info" in out[0] and out[2]["text"] == "Hello"
    assert [o for o in out if "text" in o] == [{"text": "Hello"}, {"text": ", there."}]
    assert out[1] == {"status": "Waiting for a fit score to finish"}
    stats = out[-1]["stats"]
    assert out[-1]["done"] and (stats["input_tokens"], stats["output_tokens"]) == (900, 4)
    assert stats["model"] and stats["seconds"] >= stats["first_seconds"] >= 0 and "tokens_per_sec" in stats
    assert request(server, "POST", "/api/chat", {"messages": []}, headers=ok)[0] == 400
    assert request(server, "POST", "/api/chat", {"messages": [{"role": "user", "content": "hi"}]})[0] == 403
    status, data = request(server, "GET", "/api/chat", headers=ok)
    assert status == 200 and "label" in json.loads(data)


def test_the_chat_says_when_it_cannot_answer(server, monkeypatch):
    """With no key the page must not show the chat as ready: it says why, and whether there is a resume to read."""
    def no_key(backend, keychain="", key_command=""):
        raise chat.ChatUnavailable("Pip needs an Anthropic API key to chat")
    monkeypatch.setattr(chat, "check", no_key)
    got = json.loads(request(server, "GET", "/api/chat", headers={"X-Jobwatch-Token": TOKEN})[1])
    assert got["ready"] is False and "API key" in got["problem"] and isinstance(got["resume"], bool)

    def no_server(backend, keychain="", key_command=""):
        raise chat.ChatUnavailable("no local model server at http://127.0.0.1:8010/v1 (or set LOCAL_LLM_URL)")
    monkeypatch.setattr(chat, "check", no_server)
    got = json.loads(request(server, "GET", "/api/chat", headers={"X-Jobwatch-Token": TOKEN})[1])
    assert "LOCAL_LLM_URL" not in got["problem"] and "Settings" in got["problem"]  # the page's words, no env var


def test_a_failed_reply_ends_with_an_error_line(server, monkeypatch):
    def broken(backend, system, messages, **kw):
        yield "Partial"
        raise RuntimeError("model fell over")
    monkeypatch.setattr(chat, "check", lambda backend, keychain="", key_command="": None)
    monkeypatch.setattr(chat, "reply", broken)
    status, data = request(server, "POST", "/api/chat", {"messages": [{"role": "user", "content": "hi"}]},
                           headers={"X-Jobwatch-Token": TOKEN})
    assert status == 200 and lines(data)[-1] == {"error": "RuntimeError: model fell over"}


def test_ask_from_the_command_line(watchlist, web, fake_model, capsys, monkeypatch):
    from jobwatch import cli

    cli.main(["-c", str(watchlist), "fetch"])
    cli.main(["-c", str(watchlist), "ask", "Do", "I", "fit?", "--job", "c1"])
    out = capsys.readouterr()
    assert out.out.endswith("Hello, there.\n") and "<posting>" in fake_model["system"]
    assert "(Waiting for a fit score to finish…)" in out.err and "4 tokens out · 900 in" in out.err
    assert fake_model["messages"] == [{"role": "user", "content": "Do I fit?"}]
    monkeypatch.setattr(chat, "check", lambda *a: (_ for _ in ()).throw(chat.ChatUnavailable("no model")))
    with pytest.raises(SystemExit, match="no model"):
        cli.main(["-c", str(watchlist), "ask", "hi"])
