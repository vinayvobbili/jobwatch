"""Stored fit scores worked out again from their own verdicts after shortlist-ai changes its math (recompute.py):
free, no model call, a dry run unless applied."""

import json
import sys
from types import ModuleType

import pytest

from jobwatch import cli, config, recompute
from jobwatch.score import resume_family
from jobwatch.store import Store

WEIGHTS, CREDIT = {"must_have": 3, "nice_to_have": 1}, {"met": 1.0, "partial": 0.5, "not_met": 0.0}


def score_of(requirements, judged=None):
    """A stand-in for shortlist_ai.score.score_of with its shape: the weighted share, then a not-met core caps at
    40, the core must-haves first and with none the core nice-to-haves (the change being recomputed for)."""
    judged = judged or {}
    total = sum(WEIGHTS[r.kind] for r in requirements)
    score = round(100 * sum(WEIGHTS[r.kind] * CREDIT[r.verdict] for r in requirements) / total, 1)
    core = [r for r in requirements if r.core]
    flags = []
    for r in [r for r in core if r.kind == "must_have"] or core:
        if judged.get(r.requirement_id, r.verdict) == "not_met" and score > 40:
            flags.append(f"core requirement '{r.requirement_id}' not met: score capped at 40 (was {score})")
            score = 40.0
    return score, flags


def row(rid, text, kind, verdict, **extra):
    return {"id": rid, "requirement": text, "kind": kind, "verdict": verdict, "evidence": [],
            "evidence_verified": True, "reasoning": "", **extra}


# A posting that lists its central skill as preferred: the old scorer didn't cap for it.
ROWS = [row("widgets", "Widget kernel development", "nice_to_have", "not_met"),
        row("python", "Python scripting", "nice_to_have", "met"),
        row("degree", "Bachelor's degree", "must_have", "met")]
SPEC = {"title": "Globex Widget Manager", "requirements": [
    {"id": "widgets", "description": "Widget kernel development", "kind": "nice_to_have", "core": True},
    {"id": "python", "description": "Python scripting", "kind": "nice_to_have", "core": False},
    {"id": "degree", "description": "Bachelor's degree", "kind": "must_have", "core": False}]}
FIT = {"score": 80.0, "must_haves_met": 1, "must_haves_total": 1, "gaps": [], "summary": "s", "flags": [],
       "requirements": ROWS, "scored_by": "local:stub"}
OLD = "cv.md:0123456789ab:scorer-00000000:context-aaaaaaaaaaaa"
NEW_SCORER = "11111111"


def cache_with(tmp_path, *specs):
    jobs = tmp_path / "cache" / "shortlist" / "jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    for i, spec in enumerate(specs):
        (jobs / f"{i:020d}.json").write_text(json.dumps(spec))
    return tmp_path / "cache"


def test_judged_reads_both_forms_of_the_downgrade_flag():
    assert recompute.judged([
        "'widgets': evidence not found in profile (“Widget kernels; more”); downgraded met -> partial",
        "'python': evidence not found in profile; downgraded partial -> not_met",
        "missing must-have: degree"]) == {"widgets": "met", "python": "partial"}


def test_core_comes_from_the_rows_or_the_cached_requirement_list(tmp_path):
    index = recompute.core_index(cache_with(tmp_path, SPEC))
    assert recompute.core_of(ROWS, index) == {"widgets": True, "python": False, "degree": False}
    assert recompute.core_of([{**r, "core": False} for r in ROWS], {}) == dict.fromkeys(["widgets", "python",
                                                                                          "degree"], False)
    assert recompute.core_of([row("other", "Other", "must_have", "met")], index) is None


def test_two_cached_lists_that_disagree_about_core_match_neither(tmp_path):
    other = {**SPEC, "requirements": [{**r, "core": False} for r in SPEC["requirements"]]}
    assert recompute.core_of(ROWS, recompute.core_index(cache_with(tmp_path, SPEC, other))) is None


def test_recompute_applies_the_new_cap_and_replaces_the_old_cap_flags():
    core = {"widgets": True, "python": False, "degree": False}
    new = recompute.recompute(FIT, core, score_of)
    assert new["score"] == 40.0
    assert new["flags"] == ["core requirement 'widgets' not met: score capped at 40 (was 80.0)"]
    assert [r["core"] for r in new["requirements"]] == [True, False, False]
    # worked out again with the same math, nothing moves
    assert recompute.recompute(new, core, score_of)["score"] == 40.0


def test_a_score_its_verdicts_dont_give_back_is_left_alone():
    assert recompute.recompute({**FIT, "score": 91.0}, {"widgets": True}, score_of) is None


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "state.db")
    yield s
    s.close()


def test_a_dry_run_saves_nothing_and_apply_keeps_the_day_and_the_resume(store, tmp_path):
    cache = cache_with(tmp_path, SPEC)
    store.save_score("greenhouse:globex:1", OLD, FIT)
    store.save_score("greenhouse:globex:2", OLD, {**FIT, "requirements": [], "score": 55.0})  # no rows kept
    made = store.newest_scores()[0]["scored_at"]
    p = recompute.plan(store, cache, NEW_SCORER, score_of)
    assert [(c.old, c.new) for c in p.moved] == [(80.0, 40.0)]
    assert p.skipped == {recompute.NO_ROWS: 1}
    assert [r["score"] for r in store.newest_scores() if r["key"] == "greenhouse:globex:1"] == [80.0]

    assert recompute.apply(store, p) == 1
    newest = {r["key"]: r for r in store.newest_scores()}["greenhouse:globex:1"]
    assert newest["score"] == 40.0 and newest["scored_at"] == made
    assert newest["resume"] == "cv.md:0123456789ab:scorer-11111111:context-aaaaaaaaaaaa"
    assert resume_family(newest["resume"]) == resume_family(OLD)  # not newly current: stale stays stale
    fit = json.loads(newest["result"])
    assert fit["kept_from"] == OLD and fit["recomputed"] is True
    # a second run finds it made by the scorer in use
    assert recompute.plan(store, cache, NEW_SCORER, score_of).skipped[recompute.CURRENT] == 1


def test_an_id_from_before_scorer_parts_gets_one_where_resume_id_puts_it():
    assert recompute.with_scorer("cv.md:0123456789ab", "11111111") == "cv.md:0123456789ab:scorer-11111111"
    assert (recompute.with_scorer("cv.md:0123456789ab:prompts-ffffffffffff", "11111111")
            == "cv.md:0123456789ab:scorer-11111111:prompts-ffffffffffff")
    assert recompute.with_scorer("not an id", "11111111") == ""


@pytest.fixture
def shortlist(monkeypatch):
    """shortlist-ai with score_of (jobwatch's tests run without shortlist-ai installed)."""
    pkg, mod = ModuleType("shortlist_ai"), ModuleType("shortlist_ai.score")
    mod.score_of = score_of
    monkeypatch.setitem(sys.modules, "shortlist_ai", pkg)
    monkeypatch.setitem(sys.modules, "shortlist_ai.score", mod)
    monkeypatch.setattr(cli, "scorer_id", lambda: NEW_SCORER)


def test_the_command_is_a_dry_run_unless_applied(watchlist, shortlist, capsys):
    cfg = config.load(watchlist)
    cache_with(watchlist.parent, SPEC)
    s = Store(cfg.state)
    s.save_score("greenhouse:globex:1", OLD, FIT)
    s.close()
    cli.main(["-c", str(watchlist), "scores", "--recompute"])
    out = capsys.readouterr().out
    assert "Would recompute 1 score with scorer 11111111, no model call: 1 change." in out
    assert "80.0 ->  40.0" in out and "new cap 'widgets' (nice-to-have)" in out
    assert "A dry run: nothing was saved." in out
    cli.main(["-c", str(watchlist), "scores", "--recompute", "--apply"])
    assert "Recomputed 1 score" in capsys.readouterr().out
    s = Store(cfg.state)
    assert [r["score"] for r in s.newest_scores()] == [40.0]
    s.close()
    # the undo: a dry run, then each job shows the score it was worked out from
    cli.main(["-c", str(watchlist), "scores", "--recompute", "--undo"])
    assert "Would remove 1 recomputed score" in capsys.readouterr().out
    cli.main(["-c", str(watchlist), "scores", "--recompute", "--undo", "--apply"])
    assert "Removed 1 recomputed score" in capsys.readouterr().out
    s = Store(cfg.state)
    assert [(r["score"], r["resume"]) for r in s.newest_scores()] == [(80.0, OLD)]
    s.close()


def test_the_command_says_when_shortlist_ai_cant_recompute(watchlist, monkeypatch):
    Store(config.load(watchlist).state).close()
    monkeypatch.setitem(sys.modules, "shortlist_ai.score", ModuleType("shortlist_ai.score"))
    with pytest.raises(SystemExit, match="has no score_of"):
        cli.main(["-c", str(watchlist), "scores", "--recompute"])
