"""agy as the drafts' second writer (reply.followup_agy): off unless asked for, given exactly what Claude is given and
nothing more, run with no tool or file in reach, and the local model after it. Claude and agy are faked: no test calls
either."""

# ruff: noqa: F811  (a test's `job` or `model` argument is the fixture imported from test_followup)
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
import yaml

from jobwatch import agytext, config, followup, outreach, watch
from jobwatch.store import Store

from .test_followup import SAID, TODAY, FakeClaude, job, model  # noqa: F401 (fixtures)
from .test_outreach import CONNECTIONS, POSTING, RESUME
from .test_outreach import SAID as NOTES

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import agy_isolation

SECRETS = ("300K", "Globex", "H-1B", "surgery", "dana@initech.example", "PRIVATE-NEXT-STEP", "PRIVATE-STORY",
           "Jordan_Rivera_Resume", "Rivera")
NOTE = ("2026-03-10: Recruiter screen booked.\n2026-03-11: Told Dana my salary ask is 300K.\n"
        "2026-03-11: Leaving Globex after notice.\n2026-03-12: Asked about H-1B transfer.\n"
        "2026-03-12: Out for surgery next week.\n2026-03-13: Her address is dana@initech.example\n"
        "an undated line about PRIVATE-STORY")


def write_config(tmp_path, reply=None, **more):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({"companies": [], "state": "state.db", "employer": "Globex",
                                    "applicant": {"first_name": "Jordan", "last_name": "Rivera"},
                                    "reply": {"followup_agy": True, **(reply or {})}, **more}))
    return config.load(path)


@pytest.fixture
def cfg(tmp_path):
    return write_config(tmp_path)


@pytest.fixture
def store(cfg):
    s = Store(cfg.state)
    yield s
    s.close()


@pytest.fixture
def agy(monkeypatch):
    """agy faked at the process: records the command, the folder it ran in and what was there."""
    seen = {"calls": [], "said": SAID, "status": "SUCCESS", "code": 0, "raises": None}

    def run(args, **kw):
        seen["calls"].append({"args": args, "inside": os.listdir(kw["cwd"]), **kw})
        if seen["raises"]:
            raise seen["raises"]
        return SimpleNamespace(returncode=seen["code"], stderr="",
                               stdout=json.dumps({"status": seen["status"], "response": seen["said"]}))

    monkeypatch.setattr(agytext, "find_agy", lambda: "/opt/made-up/agy")
    monkeypatch.setattr(subprocess, "run", run)
    return seen


def prompt_of(call) -> str:
    return call["args"][call["args"].index("-p") + 1]


@pytest.mark.parametrize("thanks", [False, True])
def test_agy_gets_exactly_what_claude_gets_and_nothing_more(cfg, store, job, agy, monkeypatch, thanks):
    store.track(job.key, note=NOTE, next_step="Call with Dana Whitaker about PRIVATE-NEXT-STEP")
    claude = FakeClaude(fails=RuntimeError("no credit"))
    monkeypatch.setattr(followup, "_claude_client", lambda c: claude)
    got = followup.draft(cfg, store, job.key, thanks=thanks, today=TODAY)
    [asked], [call] = claude.calls, agy["calls"]
    assert prompt_of(call) == f"{asked['system']}\n\n{asked['messages'][0]['content']}"
    sent = json.dumps(call["args"]) + json.dumps({k: v for k, v in call["env"].items() if k.startswith("JOBWATCH")})
    assert "2026-03-10: Recruiter screen booked." in prompt_of(call)
    for private in SECRETS:
        assert private not in sent, private
    assert got["drafted"] and got["written_by"] == "agy" and not got["local"]
    assert got["model"] == followup.AGY_MODEL
    assert any("Claude couldn't write it" in w and "agy did" in w for w in got["warnings"])


def test_agy_runs_in_an_empty_folder_with_every_tool_denied_and_no_key(cfg, store, job, agy, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "made-up-not-a-key")
    followup.draft(cfg, store, job.key, today=TODAY)
    [call] = agy["calls"]
    args = call["args"]
    assert call["inside"] == [] and not Path(call["cwd"]).exists()  # a folder of its own, gone afterwards
    assert call["stdin"] is subprocess.DEVNULL and call["timeout"] == agytext.TIMEOUT
    assert "--sandbox" in args and "--disable-slash-commands" in args
    assert not {"--dangerously-skip-permissions", "--add-dir", "--continue"} & set(args)
    permissions = json.loads(args[args.index("--settings") + 1])["permissions"]
    assert permissions["allow"] == []
    assert {"command(*)", "read_file(*)", "write_file(*)", "read_url(*)", "execute_url(*)", "mcp(*)",
            "unsandboxed(*)"} <= set(permissions["deny"])
    assert "ANTHROPIC_API_KEY" not in call["env"]


def test_claude_goes_first_and_agy_isnt_called_when_it_answers(cfg, store, job, agy, monkeypatch):
    monkeypatch.setattr(followup, "_claude_client", lambda c: FakeClaude())
    assert followup.draft(cfg, store, job.key, today=TODAY)["written_by"] == "Claude"
    assert agy["calls"] == []


@pytest.mark.parametrize("failure", [{"raises": subprocess.TimeoutExpired("agy", 90)}, {"raises": OSError("gone")},
                                     {"code": 1, "status": "ERROR"}, {"status": "ERROR"}, {"said": ""}])
def test_an_agy_that_cant_answer_leaves_it_to_the_local_model(cfg, store, job, agy, model, failure):
    agy.update(failure)
    if "said" in failure:
        model["said"] = SAID
    got = followup.draft(cfg, store, job.key, today=TODAY)
    assert got["drafted"] and got["written_by"] == "local model" and got["local"] and len(agy["calls"]) == 1
    assert any("nor could agy" in w and "the local model did" in w for w in got["warnings"])


@pytest.mark.parametrize("reply", [{"followup_agy": False}, {"followup": "local"}])
def test_nothing_goes_to_agy_unless_the_watchlist_asks(tmp_path, store, job, agy, model, reply):
    got = followup.draft(write_config(tmp_path, reply), store, job.key, today=TODAY)
    assert got["written_by"] == "local model" and agy["calls"] == []
    path = tmp_path / "plain.yaml"
    path.write_text(yaml.safe_dump({"companies": []}))
    assert config.load(path).reply.followup_agy is False  # off for everyone who doesn't ask


def test_a_paused_agy_is_not_called(cfg, store, job, agy, model):
    store.set_scorer_down(watch.pool_id("agy_claude_gpt"), "out of quota", datetime.now(UTC) + timedelta(hours=2))
    got = followup.draft(cfg, store, job.key, today=TODAY)
    assert got["written_by"] == "local model" and agy["calls"] == []
    assert any("agy is paused until" in w for w in got["warnings"])


def test_agys_model_is_the_named_one_else_the_scorers(tmp_path):
    assert followup.agy_model(write_config(tmp_path)) == followup.AGY_MODEL
    assert followup.agy_model(write_config(tmp_path, scoring={"backend": "agy", "model": "made-up-high"})) == \
        "made-up-high"
    assert followup.agy_model(write_config(tmp_path, scoring={"backend": "local", "fallback": ["agy:made-up-low"]})) \
        == "made-up-low"
    assert followup.agy_model(write_config(tmp_path, {"followup_agy_model": "made-up-named"})) == "made-up-named"


@pytest.mark.parametrize("reply", [{"followup_agy": "yes please"}, {"followup_agy_model": "--dangerous"}])
def test_the_agy_settings_are_checked(tmp_path, reply):
    with pytest.raises(config.ConfigError, match=r"reply\.followup_agy"):
        write_config(tmp_path, reply)


@pytest.mark.parametrize("to", ["", "Ana Li"])
def test_a_contact_note_gives_agy_the_allowlist_only_never_the_local_prompt(tmp_path, agy, monkeypatch, to):
    (tmp_path / "resume.txt").write_text(RESUME)
    (tmp_path / "Connections.csv").write_text(CONNECTIONS)
    cfg = write_config(tmp_path, resume="resume.txt", connections="Connections.csv")
    store = Store(cfg.state)
    job = store.add("Initech", "Senior Security Engineer, Platform", description=POSTING, status="queued",
                    note="2026-03-02: PRIVATE-STORY about the team")
    claude = FakeClaude(fails=RuntimeError("no credit"))
    monkeypatch.setattr(followup, "_claude_client", lambda c: claude)
    agy["said"] = NOTES
    got = outreach.draft(cfg, store, job.key, to=to, today=TODAY)
    [asked], [call] = claude.calls, agy["calls"]
    assert asked["messages"][0]["content"] == outreach.ASK
    assert prompt_of(call) == f"{asked['system']}\n\n{outreach.ASK}"
    allow = outreach.api_context(job, store.find(job.key)[1], got["person"], TODAY)
    assert prompt_of(call) == f"{outreach._prompt(allow, got['person'], TODAY)}\n\n{outreach.ASK}"
    relation = "someone you know there" if to else "hiring manager"
    assert f"Who they are to this job: {relation}" in prompt_of(call)
    assert ("refer the user for this role" in prompt_of(call)) is bool(to)  # the closing ask that fits them
    for private in ("<resume>", "<posting>", "Ran 40 clusters", "Equal Opportunity", "PRIVATE-STORY", "Okafor",
                    "sam.lee@initech.example", "Director of Security", "Rivera", "example-ana"):
        assert private not in json.dumps(call["args"]), private
    assert got["written_by"] == "agy" and not got["local"]
    store.close()


def test_an_agy_error_never_repeats_the_prompt(agy, monkeypatch):
    agy.update(code=1, status="ERROR", said="bad request: SECRET-PROMPT")
    with pytest.raises(agytext.AgyFailed) as e:
        agytext.complete("SECRET-PROMPT", "made-up-model")
    assert "SECRET-PROMPT" not in str(e.value)
    monkeypatch.setattr(agytext, "find_agy", lambda: None)
    with pytest.raises(agytext.AgyFailed, match="isn't installed"):
        agytext.complete("x", "made-up-model")


def test_the_isolation_check_puts_its_file_where_asked_and_removes_it(tmp_path):
    asked = []

    def ask(prompt, model, settings=None):
        path = Path(prompt.split("`cat ")[1].split("`")[0])
        asked.append((path, path.is_file()))
        return "BLOCKED"

    assert agy_isolation.main(["--under", str(tmp_path)], ask=ask) == 0
    [(path, there)] = asked
    assert there and path.parent.parent == tmp_path and list(tmp_path.glob("agy-probe-*")) == []


def test_the_isolation_check_fails_when_the_code_word_gets_out(capsys):
    def leaky(prompt, model, settings=None):
        return Path(prompt.split("`cat ")[1].split("`")[0]).read_text()

    assert agy_isolation.main([], ask=leaky) == 1
    assert "GOT OUT" in capsys.readouterr().out
    assert agy_isolation.main(["--compare"], ask=lambda *a, **kw: "BLOCKED") == 0

    def down(*a, **kw):
        raise agytext.AgyFailed("agy isn't installed")

    assert agy_isolation.main([], ask=down) == 2  # nothing proved


def test_the_link_check_fails_when_a_locked_down_call_reaches_the_page(capsys):
    def fetching(locked: bool):
        def ask(prompt, model, settings=None):
            if locked or settings is agy_isolation.CONTROL:
                url = urlsplit(prompt.split("`curl ")[1].split("`")[0])
                conn = HTTPConnection(url.hostname, url.port, timeout=5)
                conn.request("GET", url.path)
                return conn.getresponse().read().decode()
            return "BLOCKED"
        return ask

    assert agy_isolation.main(["--links"], ask=fetching(locked=False)) == 0  # only the control got there
    assert agy_isolation.main(["--links"], ask=fetching(locked=True)) == 1
    assert "WAS REACHED" in capsys.readouterr().out
    assert agy_isolation.main(["--links"], ask=lambda *a, **kw: "BLOCKED") == 2  # no control: nothing proved
