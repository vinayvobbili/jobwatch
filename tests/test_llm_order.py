"""llm.order (llmorder.py): which AI answers, what is never sent to a cloud one, and what Claude costs. Every model
is a fake; all names and numbers are made up."""

import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

from jobwatch import agytext, ai, chat, config, followup, llmorder, neversend, scorestats, watch, writers
from jobwatch.models import Job
from jobwatch.store import Store

from .conftest import TOKEN, request

ORDER = 'llm:\n  order: [claude, "agy:claude-sonnet-5-5-high", local]\n'
CREDIT = ('scoring:\n  backend: agy\n  fallback: ["claude:claude-sonnet-5-5 until 2099-01-01"]\n'
          "  credit: {daily_usd: 5, total_usd: 50}\n")
# Made up, each shaped like the real thing
KEY = "sk-ant-api03-" + "x" * 30
SSN = "123-45-6789"
SECRETS = [KEY, SSN, "hunter2sesame", "4111 1111 1111 1111", "000123456789", "Project Bluefin"]
NOTE = ("2026-11-01: recruiter said the team ships weekly\n"
        "2026-11-02: portal password: hunter2sesame\n"
        f"2026-11-03: they asked for my SSN {SSN} and card 4111 1111 1111 1111\n"
        f"2026-11-04: bank account number 000123456789; my key {KEY}\n"
        "2026-11-05: could move over from Project Bluefin next spring")


def ordered(tmp_path, extra=ORDER, never=True):
    (tmp_path / "never.txt").write_text("# made-up internal names\nproject bluefin\n")
    path = tmp_path / "jobwatch.yaml"
    path.write_text(f"state: {tmp_path / 'state.db'}\ncompanies: []\n{CREDIT}{extra}"
                    + (f"  never_send: {tmp_path / 'never.txt'}\n" if never else ""))
    return config.load(path)


class Fakes:
    """Stands in for Claude, agy and the local server: what each was sent, and which of them fail."""

    def __init__(self, monkeypatch, claude=None, agy=None):
        self.sent, self.claude, self.agy = {}, claude, agy

        def claude_reply(system, messages, model, max_tokens, used=None):
            self.sent["claude"] = system + json.dumps(messages)
            if self.claude:
                raise self.claude
            yield "From Claude."
            used(types.SimpleNamespace(input_tokens=1_000_000, output_tokens=100_000, cache_creation_input_tokens=0,
                                       cache_read_input_tokens=0), 12)
            yield {"input_tokens": 1_000_000, "output_tokens": 100_000}

        def agy_reply(prompt, model, timeout=0):
            self.sent["agy"] = prompt
            if self.agy:
                raise self.agy
            return "From agy."

        def local_reply(backend, system, messages, model="", max_tokens=0, say=""):
            self.sent["local"] = system + json.dumps(messages)
            yield "From here."
        monkeypatch.setattr(chat, "check", lambda *a, **k: None)
        monkeypatch.setattr(chat, "_claude", claude_reply)
        monkeypatch.setattr(chat, "reply", local_reply)
        monkeypatch.setattr(agytext, "complete", agy_reply)


def ask(cfg, text="Where do my applications stand?"):
    store = Store(cfg.state)
    try:
        info, pieces = chat.start(cfg, store, [{"role": "user", "content": text}])
    finally:
        store.close()
    got = list(pieces)
    answered = next(p for p in got if isinstance(p, dict) and "answered" in p)
    return info, "".join(p for p in got if isinstance(p, str)), answered


def tracked(cfg):
    store = Store(cfg.state)
    key = store.add("Initech", "Platform Engineer", "https://jobs.example.com/1", note=NOTE).key
    store.package(key).write(answers=[{"question": "Why here?", "answer": "The platform work."}],
                             note=f"Dear team, my passport number is X12345678. {KEY}")
    store.close()
    return key


@pytest.mark.smoke
def test_unset_changes_nothing_and_a_bad_order_is_refused(tmp_path):
    cfg = ordered(tmp_path, extra="", never=False)
    assert cfg.llm.order == () and cfg.llm.never_send is None
    for bad in ("[gpt]", "[claude, claude]", "['local:big']", "['agy:--flag']", "['claude until 2099-01-01']", "agy"):
        with pytest.raises(config.ConfigError, match=r"llm\.order"):
            ordered(tmp_path, extra=f"llm:\n  order: {bad}\n", never=False)


def test_claude_answers_first_with_the_full_notes_but_never_a_secret_and_the_cost_is_recorded(tmp_path, monkeypatch):
    cfg = ordered(tmp_path)
    tracked(cfg)
    fakes = Fakes(monkeypatch)
    info, text, answered = ask(cfg)
    assert info["backend"] == "order" and info["local"] is False and "agy" in info["model"]
    assert text == "From Claude." and answered["backend"] == "claude" and answered["skipped"] == []
    sent = fakes.sent["claude"]
    assert "the team ships weekly" in sent and answered["removed"] >= 4  # the whole note, not a shortened one
    assert [s for s in SECRETS if s in sent] == []
    store = Store(cfg.state)
    assert store.credit_spent(llmorder.credit.today_eastern())[1] == pytest.approx(2.0 + 1.0)  # $2 in, $10/M out
    store.close()


def test_a_step_that_cannot_answer_is_passed_on_with_why_and_local_comes_last(tmp_path, monkeypatch):
    cfg = ordered(tmp_path)
    key = tracked(cfg)
    fakes = Fakes(monkeypatch, claude=RuntimeError("Your credit balance is too low"))
    _, text, answered = ask(cfg)
    assert text == "From agy." and "no credit left" in answered["skipped"][0] and "local" not in fakes.sent
    assert [s for s in SECRETS if s in fakes.sent["agy"]] == []

    # Today's cap spent: Claude isn't called at all; agy out of quota: only then the model here, with everything
    store = Store(cfg.state)
    llmorder.credit.record(store, {"model": "claude-sonnet-5-5", "input_tokens": 3_000_000})
    fakes = Fakes(monkeypatch, agy=agytext.AgyFailed("agy's quota or rate limit (exit 1): later"))
    _, pieces = chat.start(cfg, store, [{"role": "user", "content": "What did I send?"}], key)
    store.close()
    got = list(pieces)
    answered = next(p for p in got if isinstance(p, dict) and "answered" in p)
    assert "claude" not in fakes.sent and "From here." in got and answered["local"] is True
    assert "daily cap" in answered["skipped"][0] and "quota" in answered["skipped"][1]
    assert "Project Bluefin" in fakes.sent["local"] and "passport number is [removed]" in fakes.sent["agy"]
    assert "X12345678" not in fakes.sent["agy"] and KEY not in fakes.sent["agy"]


def test_a_never_send_file_that_cannot_be_read_keeps_everything_here(tmp_path, monkeypatch):
    cfg = ordered(tmp_path)
    (tmp_path / "never.txt").unlink()
    fakes = Fakes(monkeypatch)
    _, text, answered = ask(cfg)
    assert text == "From here." and set(fakes.sent) == {"local"}
    assert all("never-send file" in why for why in answered["skipped"])


def test_a_saved_password_or_number_never_reaches_the_chat_context(tmp_path):
    cfg = ordered(tmp_path)
    key = tracked(cfg)
    store = Store(cfg.state)
    package = store.package(key)
    manifest = package._manifest()  # as an older version saved them, before such answers were dropped
    manifest["answers"] += [{"question": "Create a password", "answer": "opensesame99"},
                            {"question": "Social Security Number", "answer": "078051120"}]
    package._save(manifest)
    context = chat.job_context(cfg, store, key)
    store.close()
    assert "The platform work." in context and "opensesame99" not in context and "078051120" not in context


@pytest.mark.smoke
def test_redaction_takes_secrets_by_shape_and_leaves_ordinary_text():
    dirty = (f"token: abc123\nuse {KEY} now\nghp_{'a' * 36}\n-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n"
             "-----END RSA PRIVATE KEY-----\npostgres://admin:s3cretpw@db.example.com/x\nrouting number: 021000021\n"
             "Q: Please enter your social security number\nA: 078051120")
    clean, count = neversend.redact(dirty)
    for secret in ("abc123", KEY, "ghp_", "MIIabc", "s3cretpw", "021000021", "078051120"):
        assert secret not in clean
    assert count >= 7
    fine = ("Pay $180,000 - $220,000 since 2019. Job 4012345678 at https://jobs.example.com/8123456789012\n"
            "5 years with account management; token-based auth experience; call 555-0142.")
    assert neversend.redact(fine) == (fine, 0)


def test_the_page_and_settings_say_the_order(watchlist, server, monkeypatch):
    watchlist.write_text(watchlist.read_text() + CREDIT + ORDER)
    cfg = config.load(watchlist)
    Fakes(monkeypatch, claude=RuntimeError("down"))
    ok = {"X-Jobwatch-Token": TOKEN}
    where = json.loads(request(server, "GET", "/api/chat", headers=ok)[1])
    assert where["backend"] == "order" and where["label"] == "Claude, agy, this computer"
    body = request(server, "POST", "/api/chat", {"messages": [{"role": "user", "content": "hi"}]}, headers=ok)[1]
    lines = [json.loads(x) for x in body.decode().splitlines()]
    stats = lines[-1]["stats"]
    assert stats["answered"] == "agy (claude-sonnet-5-5-high)" and stats["skipped"][0].startswith("Claude (")
    store = Store(cfg.state)
    row = next(t for t in writers.overview(cfg, store)["tasks"] if t["id"] == "chat")
    store.close()
    assert [s["kind"] for s in row["steps"]] == ["claude", "agy", "local"] and "llm.order" in row["setting"]


def test_a_follow_up_is_written_from_the_whole_note_without_the_secrets_and_says_so(tmp_path, monkeypatch):
    cfg = ordered(tmp_path)
    key = tracked(cfg)
    fakes = Fakes(monkeypatch)
    store = Store(cfg.state)
    got = followup.draft(cfg, store, key)
    spent = store.credit_spent(llmorder.credit.today_eastern())[1]
    store.close()
    assert got["drafted"] and not got["local"] and "From Claude." in got["body"]
    assert "the team ships weekly" in fakes.sent["claude"] and [s for s in SECRETS if s in fakes.sent["claude"]] == []
    assert any("left out of what was sent" in w for w in got["warnings"]) and spent > 0


def scorer(monkeypatch, fail=()):
    """Stands in for shortlist-ai's scorer: records what each backend was handed; those in `fail` can't score."""
    sent = {}

    def fake(jobs, resume, backend, cache_dir, **kwargs):
        sent[backend] = resume.read_text() + "".join(j.description for j in jobs)
        if backend in fail:
            raise watch.ScoringUnavailable(f"{backend} is down")
        return {j.key: {"score": 70, "scored_by": backend} for j in jobs}, {}
    monkeypatch.setattr(watch, "score_jobs", fake)
    return sent


def postings(tmp_path, cfg):
    cfg.resume = tmp_path / "cv.md"
    cfg.resume.write_text(f"Platform engineer.\nSSN {SSN}\nLed Project Bluefin.\n")
    return [Job("greenhouse", "initech", "1", "Platform Engineer", "https://jobs.example.com/1",
                description=f"Ship weekly.\napi_key: {KEY}")]


def test_fit_scores_follow_the_order_and_hand_a_cloud_scorer_no_secret(tmp_path, monkeypatch):
    cfg = ordered(tmp_path)
    assert (cfg.backend, cfg.score_model) == ("agy", "claude-sonnet-5-5-high")
    assert cfg.score_fallback == ("claude:claude-sonnet-5-5 until 2099-01-01", "local")
    jobs = postings(tmp_path, cfg)
    sent = scorer(monkeypatch, fail=("claude", "agy"))
    store = Store(cfg.state)
    results, errors = watch.score_with_fallback(cfg, store, jobs)
    store.close()
    assert list(sent) == ["claude", "agy", "local"] and results and not errors
    assert [s for s in SECRETS if s in sent["claude"] + sent["agy"]] == []
    assert "Ship weekly" in sent["agy"] and SSN in sent["local"]  # nothing leaves from there


def test_scoring_stays_here_without_the_never_send_file(tmp_path, monkeypatch):
    cfg = ordered(tmp_path)
    jobs = postings(tmp_path, cfg)
    (tmp_path / "never.txt").unlink()
    sent = scorer(monkeypatch)
    store = Store(cfg.state)
    results, _ = watch.score_with_fallback(cfg, store, jobs)
    store.close()
    assert list(sent) == ["local"] and results


def test_claude_scoring_without_a_credit_entry_stops_at_the_cap(tmp_path, monkeypatch):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(f"state: {tmp_path / 'state.db'}\ncompanies: []\n"
                    "scoring:\n  credit: {daily_usd: 5, total_usd: 50}\nllm:\n  order: [claude]\n")
    cfg = config.load(path)
    jobs = postings(tmp_path, cfg)
    sent = scorer(monkeypatch)
    store = Store(cfg.state)
    llmorder.credit.record(store, {"model": "claude-sonnet-5-5", "input_tokens": 3_000_000})
    with pytest.raises(watch.ScoringUnavailable, match="daily"):
        watch.score_with_fallback(cfg, store, jobs)
    store.close()
    assert sent == {}


def test_score_again_offers_the_order_and_holds_claude_to_the_caps(watchlist, server, monkeypatch):
    """What toolbelt's jw-rescore reads: the order as choices the page offers, Claude paused once the cap is spent."""
    watchlist.write_text(watchlist.read_text() + CREDIT + ORDER)
    cfg = config.load(watchlist)
    monkeypatch.setattr(ai, "status", lambda *a, **k: {b: {"ready": True} for b in cfg.backends})
    monkeypatch.setattr(scorestats, "default_model",
                        lambda b: {"claude": "claude-sonnet-5-5", "local": "local-model"}.get(b, ""))
    store = Store(cfg.state)
    key = store.add("Initech", "Platform Engineer", "https://jobs.example.com/1").key
    llmorder.credit.record(store, {"model": "claude-sonnet-5-5", "input_tokens": 3_000_000})
    store.close()
    got = json.loads(request(server, "GET", f"/api/rescore?key={key}", headers={"X-Jobwatch-Token": TOKEN})[1])
    assert [s["backend"] for s in got["order"]] == ["claude", "agy", "local"] and got["failed"] == ""
    offered = {(c["backend"], c["model"]): c for c in got["choices"]}
    assert all((s["backend"], s["model"]) in offered for s in got["order"])
    assert "daily cap" in offered["claude", got["order"][0]["model"]]["paused"]


def test_the_never_send_check_counts_patterns_and_shows_none(tmp_path):
    (tmp_path / "never.txt").write_text("# made up\nproject bluefin\nre:(unclosed\n")
    script = Path(__file__).parents[1] / "scripts" / "check_never_send.py"
    run = subprocess.run([sys.executable, str(script), str(tmp_path / "never.txt")], capture_output=True, text=True)
    assert run.returncode == 1 and "line 3" in run.stdout and "unclosed" not in run.stdout
    (tmp_path / "never.txt").write_text("project bluefin\n")
    run = subprocess.run([sys.executable, str(script), str(tmp_path / "never.txt")], capture_output=True, text=True)
    assert run.stdout.strip() == "Accepted: 1 pattern"


def test_a_claude_reply_cut_short_still_counts(monkeypatch):
    spent = []

    class Stream:
        text_stream = iter(["one ", "two"])
        current_message_snapshot = types.SimpleNamespace(usage=types.SimpleNamespace(input_tokens=50))

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    fake = types.ModuleType("anthropic")
    fake.Anthropic = lambda: types.SimpleNamespace(messages=types.SimpleNamespace(stream=lambda **k: Stream()))
    monkeypatch.setitem(sys.modules, "anthropic", fake)
    reply = chat._claude("s", [], "claude-sonnet-5-5", 10, used=lambda usage, wrote: spent.append((usage, wrote)))
    assert next(reply) == "one "
    reply.close()
    assert spent[0][0].input_tokens == 50 and spent[0][1] == 4
