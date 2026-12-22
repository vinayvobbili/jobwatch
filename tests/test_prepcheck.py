"""Prepare's final check (prepcheck.py), what each model step cost ("How this was made": callrec.py, preptrace.py) and
the Prepare setting (prepset.py). resume-kit is faked (test_tailor's FakeKit, with `verify` answered from a fixed
reply), so no model, node or LibreOffice runs."""

import json
import subprocess
from pathlib import Path

import pytest

from jobwatch import (
    ats,
    atsauto,
    atsterms,
    callrec,
    config,
    cover,
    llmorder,
    prepcheck,
    prepgate,
    prepset,
    preptrace,
    tailor,
)
from jobwatch.config import ConfigError
from jobwatch.store import Store
from jobwatch.web import App

from .test_tailor import FakeKit

FIXED = {"changed": True, "by": "claude-sonnet-5-5", "items": [
    {"check": "claims", "state": "fixed", "say": "The summary said more than your facts: rewritten from them.",
     "quote": "shipped agents across 40 systems"},
    {"check": "same", "state": "fixed", "say": "Two bullets told one fact: one was left off."},
    {"check": "repeats", "state": "open", "say": "“staged rollouts, feature flags” is printed in 3 lines."},
    {"check": "pages", "state": "ok", "say": "2 pages, the last one 95% full."}]}
AFTER = {"changed": False, "by": "", "items": [
    {"check": "repeats", "state": "open", "say": "“staged rollouts, feature flags” is printed in 3 lines."},
    {"check": "pages", "state": "open", "say": "2 pages, the last one 70% full: under 90%."}]}


class CheckKit(FakeKit):
    def __call__(self, argv, input=None, **kw):
        if len(argv) > 1 and argv[1] == "verify":
            self.calls.append((argv, input))
            if kw.get("env", {}).get("RESUME_KIT_CALL_LOG") and "--no-model" not in argv:
                Path(kw["env"]["RESUME_KIT_CALL_LOG"]).write_text(json.dumps(
                    {"what": "Final check of the resume", "route": "claude", "model": "claude-sonnet-5-5",
                     "effort": kw["env"].get("RESUME_KIT_EFFORT", ""),
                     "usage": {"input_tokens": 15000, "output_tokens": 3000}}) + "\n")
            reply = AFTER if "--no-model" in argv else FIXED
            return subprocess.CompletedProcess(argv, 0, json.dumps(reply), "")
        return super().__call__(argv, input, **kw)


@pytest.fixture
def ctx(watchlist, web, monkeypatch):
    kit = CheckKit()
    monkeypatch.setattr(tailor.subprocess, "run", kit)
    monkeypatch.setattr(tailor.shutil, "which", lambda name: "/bin/" + Path(name).name)
    with watchlist.open("a") as f:
        f.write('llm:\n  order: [claude, "agy:gemini-4-hydrogen-high", local]\n'
                "prepare: {check_model: claude, check_effort: medium}\n")
    App(watchlist).post_fetch({})
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    yield cfg, store, kit
    store.close()


def test_the_final_check_fixes_the_resume_builds_it_again_and_says_what_is_left_beside_each_document(ctx):
    """The weak resume that reached the user: Prepare built it and stopped. Now it reads both documents, puts right
    what it can in the resume, builds it again, and says the rest, a claim the letter repeats included."""
    cfg, store, kit = ctx
    tailor.tailor(cfg, store, "c1")
    cover.save(store, "c1", "Hello Initech team,\n\nI shipped agents across 40 systems at Globex.\n", "direct", "", "m")
    kit.calls.clear()
    got = prepcheck.run(cfg, store, "c1")
    verbs = [(a[1], "--fix" in a, "--no-model" in a) for a, _ in kit.calls if a[1] in ("verify", "build")]
    assert verbs == [("verify", True, False), ("build", False, False), ("verify", False, True)]
    fix = next(a for a, _ in kit.calls if a[1] == "verify")
    assert fix[fix.index("--pdf") + 1].endswith(".pdf")
    says = {(i["state"], i["check"]) for i in got["resume"]["items"]}
    assert says == {("fixed", "claims"), ("fixed", "same"), ("open", "repeats"), ("open", "pages")}  # measured again
    assert got["resume"]["rebuilt"] is True
    assert any("40 systems" in i["say"] for i in got["cover"]["items"] if i["state"] == "open")
    assert got["counts"] == {"fixed": 2, "open": 3} and got["older"] is False
    made = preptrace.summary(cfg, store, "c1")
    call = next(c for s in made["steps"] if s["step"] == "check" for c in s["calls"])
    assert call["effort"] == "medium" and call["tokens"] == {"in": 15000, "out": 3000}
    assert call["cost"] == "$0.060"  # 15K in at $2 and 3K out at $10 a million, the ledger's prices
    kit.pdf = b"%PDF-1 rebuilt by hand"
    tailor.tailor(cfg, store, "c1")
    assert prepcheck.state(store, store.find("c1")[0])["older"] is True


def test_keywords_the_fixes_took_out_go_back_on_and_the_count_and_bar_judge_the_new_build(ctx, monkeypatch):
    """The packet that reached the user: the keyword step said 18 of 29, then the final check rewrote the summary and
    swapped a bullet, taking confirmed keywords with them; nothing put them back and the 18 stayed on record over a
    resume that showed 14. Now the confirmed ones go back on and the count and the ready bar are the new build's."""
    cfg, store, _ = ctx
    tailor.tailor(cfg, store, "c1")
    put_back = []
    monkeypatch.setattr(atsauto, "run", lambda cfg, store, key: put_back.append(key) or [{"term": "TypeScript"}])
    monkeypatch.setattr(ats, "check", lambda cfg, store, key, wait=True, general=True: {
        "found_n": 15, "total": 29, "missing": [{"term": "Glean", "sort": atsterms.ABSENT}]})
    got = prepcheck.run(cfg, store, "c1")
    key = store.find("c1")[0].key
    assert put_back == [key]
    assert any(i["check"] == "keywords" and "TypeScript" in i["say"] for i in got["resume"]["items"])
    assert got["keywords"] == {"found": 15, "total": 29, "percent": 52, "passed": False}
    gate = prepgate.kept(store, key)
    assert gate["percent"] == 52 and gate["missing"] == ["Glean"]
    assert not prepgate.missing(cfg, store, key)  # judged on the resume the check left, not the one it replaced


def test_how_this_was_made_says_cached_failed_and_covered_calls_plainly(ctx):
    cfg, store, _ = ctx
    folder = cover.folder(store, "c1")
    with callrec.recording(folder, "cover", ("claude", ""), "low"):
        with callrec.what("Cover letter"):
            callrec.note("claude", "claude-sonnet-5-5", failed="over today's cap")
            callrec.note("agy", "gemini-4-hydrogen-high")
        callrec.note("claude", "claude-sonnet-5-5", cached=True)
        assert llmorder.steps(cfg)[0][0] == "claude"
    calls = next(s for s in preptrace.summary(cfg, store, "c1")["steps"] if s["step"] == "cover")["calls"]
    assert [c.get("failed") for c in calls] == ["over today's cap", None, None]
    assert calls[1]["cost"] == "covered by subscription" and calls[1]["effort"] == "high (in the model id)"
    assert calls[2]["cached"] is True and calls[2]["usd"] == 0.0


def test_the_prepare_setting_puts_its_model_first_and_takes_effort_only_for_claude(ctx, tmp_path):
    cfg, _, _ = ctx
    assert prepset.choice(cfg, "check") == (("claude", cfg.chat.claude_model), "medium")
    assert prepset.choice(cfg, "write") == (("", ""), "")  # unset: llm.order decides, as before
    offered = {c["value"]: c for c in prepset.choices(cfg)}
    assert offered["agy:gemini-4-hydrogen-high"]["effort"] is False and offered["local"]["effort"] is False
    with callrec.recording(tmp_path, "resume", ("agy", "gemini-4-hydrogen-high"), ""):
        assert llmorder.steps(cfg)[0] == ("agy", "gemini-4-hydrogen-high")
        with callrec.kit() as env:
            assert env["RESUME_KIT_MODEL"] == "agy:gemini-4-hydrogen-high" and "RESUME_KIT_EFFORT" not in env
    with pytest.raises(ConfigError, match=r"prepare\.effort"):
        prepset.parse({"effort": "extreme"}, tmp_path / "w.yaml")
