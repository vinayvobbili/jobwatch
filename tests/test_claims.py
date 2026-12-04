"""Claim tracing for cover letters (claims.py): each claim sentence against the resume and story lines behind it, by
the code and by the local model (faked here: these tests never call one). The people and companies are made up."""

import json

import pytest
import yaml

from jobwatch import chat, claims, cli, config, cover, stories
from jobwatch.store import Store

RESUME = """Jordan Rivera
jordan@example.com | Boulder, CO

Experience
Principal Engineer | Globex, Boulder, CO                                Mar 2021 – Present
 • Lead the data platform for fraud operations: set its architecture and roadmap; integrates 15+ tools across
   the payments stack
 • Designed a fraud-review agent system, a multi-agent design in which one local model plays five reviewer
   roles over a message queue
 • Won the claims team over to AI triage: a backtest on the 9,000+ labeled case set won leadership, and
   reviewers approve every action
 • Scope automation work with internal customers: with the support team, and with the vendor risk team, for whom
   I built an app that handles their supplier onboarding
"""
BANK = [stories.Story(id="queue-latency", title="Faster review queue", did="Split the queue by risk tier.",
                      hard="Two teams owned the queue.", result="Median wait fell from 30 minutes to 4.")]


def flags_of(sentence: str) -> list[str]:
    return claims.trace(sentence, claims.Index(claims.facts(RESUME, BANK)))["flags"]


def test_resume_bullets_are_one_line_each_however_they_wrap():
    lines = claims.facts(RESUME, BANK)
    assert any(x.startswith("Designed a fraud-review agent system") and x.endswith("over a message queue")
               for x in lines)
    assert "Principal Engineer | Globex, Boulder, CO Mar 2021 – Present" in lines   # a heading stays apart
    assert "Faster review queue: Median wait fell from 30 minutes to 4." in lines


def test_only_claims_are_traced_not_the_greeting_the_close_or_what_comes_next():
    letter = ("Hello Initech team,\n\nI designed a fraud-review agent system at Globex. I would like to bring that to "
              "Initech. Your posting asks for agents.\n\nThank you for your time.\n\nSincerely,")
    assert claims.sentences(letter) == ["I designed a fraud-review agent system at Globex."]


def test_a_claim_as_strong_as_its_line_has_no_flags():
    assert flags_of("I designed a fraud-review agent system in which one local model plays five reviewer roles.") == []
    assert flags_of("I lead the data platform for fraud operations and set its architecture.") == []


def test_designed_becoming_deployed_or_in_production_is_flagged():
    got = flags_of("I deployed a fraud-review agent system in production, where one local model plays five "
                   "reviewer roles.")
    assert any("deployed, in production" in f for f in got), got


def test_another_teams_app_is_flagged():
    got = flags_of("I built an app for the fraud operations team that handles supplier onboarding.")
    assert any("names the fraud operations team" in f for f in got), got
    assert flags_of("I built an app for the vendor risk team that handles their supplier onboarding.") == []


def test_a_number_from_one_line_put_on_another_lines_work_is_flagged():
    got = flags_of("My fraud-review agent system, in which one local model plays five reviewer roles, was "
                   "backtested on 9,000+ labeled cases.")
    assert any("puts 9000 on work" in f or "joins separate lines" in f for f in got), got


def test_a_claim_with_nothing_behind_it_is_flagged():
    assert flags_of("I hold three patents on quantum routing hardware.") == [
        "It doesn't trace to a line of your resume or stories."]


def test_the_local_model_pass_runs_locally_and_its_verdicts_join_the_code_flags(monkeypatch, tmp_path):
    sent = {}

    def fake(backend, system, messages, model="", max_tokens=0):
        sent.update(backend=backend, prompt=messages[-1]["content"])
        yield "<think>reading</think>" + json.dumps([
            {"n": 1, "verdict": "ok", "why": ""},
            {"n": 2, "verdict": "merged", "why": "The backtest belongs to the AI triage line, not the agent system."}])

    monkeypatch.setattr(chat, "check", lambda *a: None)
    monkeypatch.setattr(chat, "reply", fake)
    cfg = _cfg(tmp_path, reply_backend="chat")
    letter = ("Hello,\n\nI designed a fraud-review agent system in which one local model plays five reviewer roles. "
              "I proved that agent system on a backtest that won leadership.")
    got = claims.check(cfg, letter, RESUME, BANK)
    assert sent["backend"] == "local"                   # the chat backend setting never sends a letter elsewhere
    assert "1. Sentence: I designed a fraud-review" in sent["prompt"] and "<letter>" in sent["prompt"]
    assert got["verified"] and got["claims"][0]["model"] == {"verdict": "ok", "why": ""}
    assert got["claims"][1]["model"]["verdict"] == "merged"
    assert len(got["warnings"]) == 1 and "The local model calls it merged: The backtest belongs" in got["warnings"][0]
    assert got["warnings"][0].startswith("Check “I proved that agent system")


@pytest.mark.parametrize("said", ["no JSON here", "[{\"n\": 1, \"verdict\": \"perhaps\"}]", "[]"])
def test_a_model_answer_that_cant_be_read_leaves_the_code_checks(monkeypatch, tmp_path, said):
    monkeypatch.setattr(chat, "check", lambda *a: None)
    monkeypatch.setattr(chat, "reply", lambda *a, **k: iter([said]))
    got = claims.check(_cfg(tmp_path), "Hello,\n\nI deployed the fraud-review agent system.", RESUME, BANK)
    assert not got["verified"] and got["claims"][0]["model"] is None and "deployed" in got["warnings"][0]


def _cfg(tmp_path, reply_backend="local"):
    (tmp_path / "resume.txt").write_text(RESUME)
    (tmp_path / "stories.yaml").write_text(yaml.safe_dump([BANK[0].to_dict()]))
    (tmp_path / "jobwatch.yaml").write_text("companies: []\nresume: resume.txt\nstories: stories.yaml\n"
                                            f"state: state.db\nreply:\n  backend: {reply_backend}\n")
    return config.load(tmp_path / "jobwatch.yaml")


@pytest.fixture
def setup(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    store = Store(cfg.state)
    job = store.add("Initech", "Staff Engineer", status="queued",
                    description="Initech wants agent systems and fraud tooling.")
    seen = {"verdicts": "[]", "letter": ""}

    def fake(backend, system, messages, model="", max_tokens=0):
        if messages[-1]["content"].startswith("You check a cover letter"):
            yield seen["verdicts"]
        else:
            yield seen["letter"]

    monkeypatch.setattr(chat, "check", lambda *a: None)
    monkeypatch.setattr(chat, "reply", fake)
    yield cfg, store, job, seen
    store.close()


WRONG = ("Hello Initech team,\n\nI deployed a fraud-review agent system in which one local model plays five reviewer "
         "roles. I also built an app for the fraud operations team that handles supplier onboarding. "
         + "Plain words fill the length. " * 30 + "\n\nI would like to talk about the role at Initech.")


def test_a_draft_keeps_its_claim_flags_with_its_version_for_the_card(setup):
    cfg, store, job, seen = setup
    seen["letter"] = WRONG
    seen["verdicts"] = json.dumps([{"n": 1, "verdict": "overstated", "why": "The line says designed."},
                                   {"n": 2, "verdict": "overstated", "why": "The app is the vendor risk team's."}])
    got = cover.draft(cfg, store, job.key)
    assert got["verified"] and got["flags"] == 2
    assert sum("Check “" in w for w in got["warnings"]) == 2
    saved = cover.versions(store, job.key)[-1]
    assert saved["flags"] == 2 and saved["warnings"] == got["warnings"] and saved["claims"][0]["facts"]
    assert cover.latest(store, job.key)["flags"] == 2
    assert "2 claims to check" in cover.render_versions(cover.versions(store, job.key))


def test_an_unanswered_model_check_says_only_the_code_checked(setup):
    cfg, store, job, seen = setup
    seen["letter"], seen["verdicts"] = WRONG, "sorry"
    got = cover.draft(cfg, store, job.key, keep=False)
    assert not got["verified"] and "only the code's checks ran" in got["warnings"][-1]
    assert "only the code's checks ran" not in " ".join(cover.draft(cfg, store, job.key, keep=False,
                                                                    verify=False)["warnings"])


def test_the_command_checks_a_saved_version_or_a_file_and_saves_nothing(setup, tmp_path, capsys):
    cfg, store, job, seen = setup
    seen["letter"] = WRONG
    cover.draft(cfg, store, job.key, verify=False)
    base = ["-c", str(cfg.path), "cover", job.key]
    cli.main([*base, "--check", "--no-verify"])
    out = capsys.readouterr().out
    assert out.startswith("Initech: Staff Engineer  (v1): 2 claim sentences, 2 to check, code checks only")
    assert "names the fraud operations team" in out
    sent = tmp_path / "sent.md"
    sent.write_text("Hello,\n\nI designed a fraud-review agent system in which one local model plays five reviewer "
                    "roles at Globex, for Initech.")
    cli.main([*base, "--check", str(sent), "--no-verify", "--format", "json"])
    got = json.loads(capsys.readouterr().out)
    assert got["version"] is None and got["flags"] == 0 and len(got["claims"]) == 1
    assert len(cover.versions(store, job.key)) == 1
    with pytest.raises(SystemExit, match="No such file"):
        cli.main([*base, "--check", str(tmp_path / "missing.md")])
    bare = store.add("Globex", "Analyst", status="queued", description="Text.")
    with pytest.raises(SystemExit, match="has no saved letter"):
        cli.main(["-c", str(cfg.path), "cover", bare.key, "--check"])
