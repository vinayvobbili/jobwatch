"""The resume score kept with a job (resumescore.py): what `resume score --json` or its brief text says, stored in the
job's package and shown by `jobwatch show`, the applications list, the card's and the details' API. resume-kit is
faked, so no shortlist-ai, node or LibreOffice; every name and number is made up."""

import io
import json
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from jobwatch import cli, config, credit, resumescore, tailor
from jobwatch.store import Store
from jobwatch.web import App

SCORED = {
    "backend": "agy:model-a", "pdf": "/cache/builds/Jordan_Rivera_Resume_Initech.pdf", "pages": 2,
    "version": "initech-staff-data-engineer", "scored_at": "2026-11-30T16:22:05-05:00",
    "flags": ["skills not found in the document text, removed: Fine-tuning"],
    "matches": [{
        "job": {"title": "Staff Data Engineer"}, "score": 81.4, "must_haves_met": 9, "must_haves_total": 11,
        "summary": "Strong pipelines background; no fine-tuning.",
        "gaps": ["Expert-level Python skills.", "Production Kubernetes experience."],
        "gap_notes": {"Production Kubernetes experience.": ["kubernetes: never ran it in production"],
                      "Expert-level Python skills.": []},
        "requirements": [
            {"requirement_id": "python_programming", "kind": "must_have", "verdict": "partial", "evidence": ["Python"],
             "evidence_verified": True},
            {"requirement_id": "sql", "kind": "must_have", "verdict": "met", "evidence": ["SQL"],
             "evidence_verified": True},
            {"requirement_id": "model_adaptation", "kind": "nice_to_have", "verdict": "not_met", "evidence": [],
             "evidence_verified": True},
        ]}],
    "errors": {}}

BRIEF = """Scored /cache/builds/Jordan_Rivera_Resume_Initech.pdf (2 page(s)) with local
⚠️  skipped claude: the paid claude backend is never used for scoring
⚠️  agy failed, so it fell back: shortlist failed (1): AGY_ERROR: quota
⚠️  resume flag: skills not found in the document text, removed: Fine-tuning

Staff Data Engineer: 81/100, must-haves 9/11
  Strong pipelines background; no fine-tuning.
  Gaps (must-haves not fully met):
    - Expert-level Python skills.
    - Production Kubernetes experience.
      real gap, don't add it; guardrail kubernetes: never ran it in production
  Requirements not fully met:
    🟡 python_programming (must-have) ⚠️ a quote was not found in the resume
        “custom Python scripts”  ← not found
    ❌ model_adaptation (nice-to-have)
        “”

[exited with code 0]
"""


class ScoreKit:
    """Stands in for subprocess.run of `resume`: lists versions, and scores one (the `nice` in front is dropped)."""

    def __init__(self, versions=("initech-staff-data-engineer",), out=None, code=0, err=""):
        self.versions, self.out, self.code, self.err = list(versions), out, code, err
        self.calls: list[list[str]] = []
        self.envs: list[dict] = []  # each score's environment

    def __call__(self, argv, input=None, capture_output=None, text=None, timeout=None, **kw):
        assert isinstance(argv, list) and timeout
        self.calls.append(argv)
        if kw.get("env"):
            self.envs.append(kw["env"])
        if argv[0] == "nice":
            assert argv[1:3] == ["-n", "19"]
            argv = argv[3:]
        verb = argv[1]
        if verb == "list":
            listed = [{"name": v, "title": "T", "output": "Jordan_Rivera_Resume_X", "posting": "", "applied": ""}
                      for v in self.versions]
            return subprocess.CompletedProcess(argv, 0, json.dumps(listed), "")
        assert verb == "score" and "--json" in argv
        out = json.dumps(SCORED) if self.out is None else self.out
        return subprocess.CompletedProcess(argv, self.code, out, self.err)


@pytest.fixture
def kit(monkeypatch):
    fake = ScoreKit()
    monkeypatch.setattr(subprocess, "run", fake)
    # No scorer of jobwatch's own (`path=`) and none set by this machine's shell, so a run here is a run in CI.
    monkeypatch.setattr(tailor.shutil, "which", lambda name, path=None: None if path else "/bin/" + Path(name).name)
    monkeypatch.delenv(resumescore.SCORER_ENV, raising=False)
    return fake


@pytest.fixture
def ctx(watchlist, web):
    App(watchlist).post_fetch({})
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    yield cfg, store
    store.close()


# -- reading what resume-kit said

def test_the_json_gives_the_score_the_gaps_and_what_is_not_fully_met():
    r = resumescore.from_json(SCORED)
    assert (r["score"], r["must_haves_met"], r["must_haves_total"]) == (81.4, 9, 11)
    assert r["role"] == "Staff Data Engineer" and r["summary"].startswith("Strong pipelines")
    assert r["gaps"] == [{"gap": "Expert-level Python skills.", "real": ""},
                         {"gap": "Production Kubernetes experience.", "real": "kubernetes: never ran it in production"}]
    assert r["unmet"] == [{"id": "python_programming", "kind": "must_have", "verdict": "partial"},
                          {"id": "model_adaptation", "kind": "nice_to_have", "verdict": "not_met"}]  # no met one
    assert (r["scored_by"], r["version"], r["pages"], r["pdf"]) == ("agy:model-a", "initech-staff-data-engineer", 2,
                                                                    "Jordan_Rivera_Resume_Initech.pdf")
    assert r["scored_at"] == "2026-11-30T16:22:05-05:00" and r["flags"]


def test_a_json_from_an_older_resume_kit_without_a_time_or_version_is_dated_now_and_named_by_the_caller():
    old = {k: v for k, v in SCORED.items() if k not in ("scored_at", "version")}
    r = resumescore.from_json(old, "initech-data")
    assert r["version"] == "initech-data"
    assert 0 <= (datetime.now().astimezone() - datetime.fromisoformat(r["scored_at"])).total_seconds() < 60


def test_a_json_with_no_result_says_why():
    with pytest.raises(resumescore.ResumeScoreError, match="the score has no result: Staff: failed: no key"):
        resumescore.from_json({"matches": [], "errors": {"Staff": "failed: no key"}})


def test_the_brief_text_gives_the_same_record_as_the_json():
    r = resumescore.from_text(BRIEF, "initech-data", "2026-11-30T16:22:00")
    assert (r["score"], r["must_haves_met"], r["must_haves_total"], r["role"]) == (81.0, 9, 11, "Staff Data Engineer")
    assert r["summary"] == "Strong pipelines background; no fine-tuning."
    assert r["gaps"] == [{"gap": "Expert-level Python skills.", "real": ""},
                         {"gap": "Production Kubernetes experience.", "real": "kubernetes: never ran it in production"}]
    assert r["unmet"] == [{"id": "python_programming", "kind": "must_have", "verdict": "partial"},
                          {"id": "model_adaptation", "kind": "nice_to_have", "verdict": "not_met"}]
    assert (r["scored_by"], r["version"], r["pdf"]) == ("local", "initech-data", "Jordan_Rivera_Resume_Initech.pdf")
    assert r["flags"] == ["skills not found in the document text, removed: Fine-tuning"]
    assert datetime.fromisoformat(r["scored_at"]).replace(tzinfo=None) == datetime(2026, 11, 30, 16, 22)


def test_parse_takes_either_and_refuses_anything_else():
    assert resumescore.parse(json.dumps(SCORED))["score"] == 81.4
    assert resumescore.parse(BRIEF)["score"] == 81.0
    with pytest.raises(resumescore.ResumeScoreError, match="neither the JSON nor the text"):
        resumescore.parse("hello")
    with pytest.raises(resumescore.ResumeScoreError, match="isn't from `resume score --json`"):
        resumescore.parse('{"a": 1}')
    with pytest.raises(resumescore.ResumeScoreError, match="no score line"):
        resumescore.from_text("Scored /x/y.pdf (2 page(s)) with local\n")


def test_compact_is_none_without_a_score_never_a_zero():
    assert resumescore.compact(None) is None and resumescore.compact({}) is None
    assert resumescore.compact(resumescore.from_json(SCORED)) == {
        "score": 81, "met": 9, "total": 11, "date": "2026-11-30", "version": "initech-staff-data-engineer",
        "by": "agy:model-a"}


# -- keeping it

def test_a_score_made_before_the_resume_now_kept_is_marked_older_on_cards(ctx):
    _, store = ctx
    pkg = store.package("c1")
    pkg.attach("Resume.pdf", b"first build", kind="resume")
    pkg.keep_resume_score(resumescore.from_json({**SCORED, "scored_at": "2020-01-01T10:00:00"}))  # before it
    assert resumescore.compact(pkg.resume_score())["older"] is True
    assert resumescore.state(pkg)["score"] is None and resumescore.state(pkg)["older_score"]["score"] == 81
    pkg.keep_resume_score(resumescore.from_json({**SCORED, "scored_at": "2099-01-01T10:00:00"}))  # after it
    assert "older" not in resumescore.compact(pkg.resume_score())

def test_the_score_is_kept_in_the_package_beside_everything_else_in_it(ctx):
    _, store = ctx
    pkg = store.package("c1")
    assert pkg.resume_score() is None and pkg.data()["resume_score"] is None
    pkg.keep_resume_score(resumescore.from_json(SCORED))
    pkg.write(answers=[{"question": "Notice period", "answer": "Two weeks"}], note="Hello")  # a later write keeps it
    pkg.practise("Why us?", "Because", "Because, specifically")
    assert store.package("c1").resume_score()["score"] == 81.4
    assert store.package("c1").data()["resume_score"]["gaps"][0]["gap"] == "Expert-level Python skills."
    pkg.keep_resume_score({**resumescore.from_json(SCORED), "score": 90.0})  # a new one replaces it
    assert pkg.resume_score()["score"] == 90.0
    with pytest.raises(ValueError, match="needs a score"):
        pkg.keep_resume_score({"summary": "no score"})


# -- the command

def test_record_keeps_a_json_file_and_show_prints_it(watchlist, web, tmp_path, capsys):
    cli.main(["-c", str(watchlist), "fetch"])
    capsys.readouterr()
    saved = tmp_path / "score.json"
    saved.write_text(json.dumps(SCORED))
    cli.main(["-c", str(watchlist), "resume-score", "c1", "--record", str(saved)])
    assert "Kept: 81/100, must-haves 9/11, scored 2026-11-30" in capsys.readouterr().out
    cli.main(["-c", str(watchlist), "show", "c1"])
    out = capsys.readouterr().out
    assert ("Resume score 81/100, must-haves 9/11 "
            "(scored 2026-11-30 by model-a (agy), version initech-staff-data-engineer)") in out
    assert "  Missing: Expert-level Python skills.\n" in out
    assert ("  Missing: Production Kubernetes experience. "
            "(a real gap, don't add it: kubernetes: never ran it in production)") in out


def test_record_takes_the_brief_text_and_dates_it_by_the_file(watchlist, web, tmp_path, capsys):
    cli.main(["-c", str(watchlist), "fetch"])
    saved = tmp_path / "score.txt"
    saved.write_text(BRIEF)
    when = datetime(2026, 11, 29, 9, 30).timestamp()
    os.utime(saved, (when, when))
    cli.main(["-c", str(watchlist), "resume-score", "c1", "--version", "initech-data", "--record", str(saved)])
    assert "Kept: 81/100, must-haves 9/11, scored 2026-11-29" in capsys.readouterr().out
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        assert store.package("c1").resume_score()["version"] == "initech-data"
    finally:
        store.close()


def test_the_applications_list_shows_the_score(watchlist, web, tmp_path, capsys):
    cli.main(["-c", str(watchlist), "fetch"])
    cli.main(["-c", str(watchlist), "mark", "applied", "c1"])
    cli.main(["-c", str(watchlist), "applications"])
    assert "resume score" not in capsys.readouterr().out  # none yet: nothing is shown
    saved = tmp_path / "score.json"
    saved.write_text(json.dumps(SCORED))
    cli.main(["-c", str(watchlist), "resume-score", "c1", "--record", str(saved)])
    cli.main(["-c", str(watchlist), "applications"])
    assert "resume score 81" in capsys.readouterr().out


def test_record_is_not_for_a_background_run(watchlist, web, tmp_path):
    cli.main(["-c", str(watchlist), "fetch"])
    saved = tmp_path / "score.json"
    saved.write_text(json.dumps(SCORED))
    with pytest.raises(SystemExit, match="not with --background"):
        cli.main(["-c", str(watchlist), "resume-score", "c1", "--record", str(saved), "--background"])


# -- running it

def test_run_scores_the_jobs_version_niced_keeps_the_result_and_logs_it(ctx, kit):
    cfg, store = ctx
    store.package("c1").attach("Jordan_Rivera_Resume_X.pdf", b"%PDF-1 built", "resume")  # the version that built it
    made = resumescore.run(cfg, store, "c1")
    score = next(a for a in kit.calls if "score" in a)
    assert score == ["nice", "-n", "19", "resume", "score", "initech-staff-data-engineer", "--json"]
    assert made["score"] == 81.4 and store.package("c1").resume_score()["score"] == 81.4
    entry = store.activity(kind="score")[0]
    assert entry["text"] == "Resume score for Staff Data Engineer at Initech: 81/100, must-haves 9/11"
    assert entry["detail"] == ["Missing: Expert-level Python skills.", "Missing: Production Kubernetes experience."]
    assert entry["jobs"][0]["key"] == "ashby:initech:c1"
    assert not (store.package("c1").dir / resumescore.PID_FILE).exists()


def test_several_jobs_are_scored_in_turn_and_missing_keeps_the_scores_there_are(watchlist, ctx, kit, capsys):
    _cfg, store = ctx
    store.package("c1").attach("Jordan_Rivera_Resume_X.pdf", b"%PDF-1 built", "resume")
    with pytest.raises(SystemExit, match="1 of 2 not scored"):
        cli.main(["-c", str(watchlist), "resume-score", "c1", "no-such-job", "--backend", "agy:model-a"])
    out = capsys.readouterr().out
    assert "[1/2] c1: 81/100, must-haves 9/11, by agy:model-a" in out and "[2/2] no-such-job: not scored" in out
    assert ["resume", "score", "initech-staff-data-engineer", "--json", "--backend", "agy:model-a"] in \
        [a[3:] for a in kit.calls if "score" in a]
    kit.calls.clear()
    cli.main(["-c", str(watchlist), "resume-score", "c1", "--missing"])
    assert "Left out 1 job(s) that already have a resume score" in capsys.readouterr().out
    assert not [a for a in kit.calls if "score" in a]
    with pytest.raises(SystemExit, match="one job at a time"):
        cli.main(["-c", str(watchlist), "resume-score", "c1", "c2", "--version", "initech-data"])


def test_run_passes_the_version_and_the_backend_it_was_given(ctx, kit):
    cfg, store = ctx
    kit.versions = ["initech-data"]
    resumescore.run(cfg, store, "c1", version="initech-data", backend="local")
    assert next(a for a in kit.calls if "score" in a) == [
        "nice", "-n", "19", "resume", "score", "initech-data", "--json", "--backend", "local"]


def test_a_claude_credit_scores_the_resume_first_its_spend_is_counted_and_a_skip_is_said(
        watchlist, ctx, kit, monkeypatch, capsys):
    cfg, store = ctx
    # The shell's list names a bare claude, which resume-kit alone refuses: the watchlist's credit takes its place
    monkeypatch.setenv("RESUME_KIT_BACKEND", "claude,agy,local")
    cfg.score_fallback = ("claude:claude-sonnet-5-5 until 2099-01-01",)
    cfg.score_credit_daily = 0.1
    kit.out = json.dumps({**SCORED, "backend": "claude:claude-sonnet-5-5", "usage": {"input_tokens": 100_000}})
    made = resumescore.run(cfg, store, "c1", version="initech-staff-data-engineer")
    sent = next(a for a in kit.calls if "score" in a)
    assert sent[-2:] == ["--backend", "claude:claude-sonnet-5-5 until 2099-01-01,agy,local"]
    assert kit.envs[-1][resumescore.PLANNED_ENV] == "1"  # resume-kit must not count this run a second time
    assert made["scored_by"] == "claude:claude-sonnet-5-5" and "passed_over" not in made
    assert store.credit_spent(credit.today_eastern())[0] == pytest.approx(0.2)  # a Sonnet 5.5 call at list price
    assert store.activity(kind="score")[0]["detail"][0] == "$0.20 of the Claude credit"

    # past the day's cap now: Claude is left out, agy's own quota failure comes back from resume-kit, and both are said
    kit.out = json.dumps({**SCORED, "backend": "agy:model-b",
                          "failed_backends": {"agy:model-a": "shortlist failed (1):\nnoise\nAGY_ERROR: quota"}})
    kit.calls.clear()
    made = resumescore.run(cfg, store, "c1", version="initech-staff-data-engineer")
    assert next(a for a in kit.calls if "score" in a)[-2:] == ["--backend", "agy,local"]
    assert [p["scorer"] for p in made["passed_over"]] == ["claude:claude-sonnet-5-5", "agy:model-a"]
    said = resumescore.lines(made)
    assert said[1].startswith("  Claude didn't score it: credit daily cap $0.10 reached")
    assert said[2] == "  model-a (agy) didn't score it: shortlist failed (1): AGY_ERROR: quota"
    assert store.credit_spent(credit.today_eastern())[0] == pytest.approx(0.2)  # agy's score costs nothing
    with pytest.raises(resumescore.ResumeScoreError, match=r"no scorer to try\. Claude didn't score it"):
        resumescore.run(cfg, store, "c1", version="initech-staff-data-engineer", backend="claude")

    capsys.readouterr()
    cli.main(["-c", str(watchlist), "scored", "--resume", "--since", "2026-01-01"])
    out = capsys.readouterr().out
    assert "by model-b (agy)  ashby:initech:c1" in out and "Claude didn't score it" in out
    cli.main(["-c", str(watchlist), "scored", "--resume", "--since", "2026-01-01", "--skip", "C1"])
    assert "No resume scores since" in capsys.readouterr().out  # a skipped job's package is never opened


def test_resume_kit_asks_for_the_monthly_credit_and_its_spend_counts_against_the_caps(watchlist, capsys,
                                                                                      monkeypatch):
    entry = "claude:claude-sonnet-5-5 monthly 15"
    watchlist.write_text(watchlist.read_text() + f"scoring:\n  backend: agy\n  fallback: [\"{entry}\", local]\n"
                                                 "  credit: {daily_usd: 0.1, monthly_usd: 40}\n")

    def ask(*argv, stdin=""):
        monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
        capsys.readouterr()
        cli.main(["-c", str(watchlist), "resume-credit", *argv])
        return json.loads(capsys.readouterr().out)

    plan = ask("plan", "--backend", "claude,agy:model-a,local")
    assert plan["credit"] == entry and not plan["passed"]
    assert re.fullmatch(r"claude:claude-sonnet-5-5 until \d{4}-\d\d-\d\d,agy:model-a,local", plan["backend"])
    used = {"backend": "local", "also_spent": [  # Claude gave no score, another scorer did: its tokens count too
        {"backend": "claude:claude-sonnet-5-5", "usage": {"input_tokens": 25_000_000}}]}
    assert ask("spend", "--entry", entry, stdin=json.dumps(used))["spent"] == "$50.00 of the Claude credit"
    plan = ask("plan", "--backend", "claude,agy:model-a,local")  # past the cycle's cap now, whatever day it is
    assert plan["credit"] == "" and plan["backend"] == "agy:model-a,local"
    assert plan["passed"][0]["why"].startswith("credit monthly cap $40.00 reached")
    with pytest.raises(SystemExit, match=r"a credit entry of scoring\.fallback"):
        ask("spend", "--entry", "claude:claude-sonnet-5-5 monthly 3", stdin=json.dumps(used))


def test_a_job_with_no_resume_version_is_pointed_to_tailor(ctx, kit):
    cfg, store = ctx
    kit.versions = []
    with pytest.raises(resumescore.ResumeScoreError, match="`jobwatch tailor ashby:initech:c1` builds one"):
        resumescore.run(cfg, store, "c1")
    with pytest.raises(resumescore.ResumeScoreError, match="no version 'nope'"):
        resumescore.run(cfg, store, "c1", version="nope")


def test_a_failed_score_is_raised_and_logged_for_the_activity_tab(ctx, kit):
    cfg, store = ctx
    kit.out, kit.code, kit.err = "", 1, "shortlist failed (1): out of quota"
    with pytest.raises(resumescore.ResumeScoreError, match="printed no JSON: shortlist failed"):
        resumescore.run(cfg, store, "c1")
    entry = store.activity(kind="score")[0]
    assert entry["ok"] is False and entry["notable"]
    assert "Couldn't score the resume for Staff Data Engineer" in entry["text"]
    assert store.package("c1").resume_score() is None
    assert not (store.package("c1").dir / resumescore.PID_FILE).exists()  # a failure doesn't leave it marked as running


def test_a_backfill_says_so_and_skips_resumes_older_than_the_facts_quietly(ctx, kit):
    cfg, store = ctx
    store.set_status(["ashby:initech:c1"], "rejected")
    batch = resumescore.batch_start()
    resumescore.run(cfg, store, "c1", batch=batch)
    entry = store.activity(kind="score")[0]
    assert entry["text"].startswith("Backfill: resume score for ") and entry["by"] == resumescore.BACKFILL
    kit.out, kit.code = "", 1
    kit.err = "error: initech-staff-data-engineer fails fact checks:\n  " + "a claim since withdrawn\n  " * 60
    for _ in range(2):
        with pytest.raises(resumescore.OlderThanFacts, match="skipped: sent version is older than today's facts"):
            resumescore.run(cfg, store, "c1", batch=batch)
    first, *rest = store.activity(kind="score")
    assert first["text"] == "Backfill: skipped 2 past applications: sent version is older than today's facts"
    assert first["ok"] and not first["notable"] and len(first["detail"]) == 2 and len(rest) == 1
    # outside a backfill, a version that fails the checks is a failure, unless resume-kit says only newer rules fail it
    with pytest.raises(resumescore.ResumeScoreError, match="printed no JSON"):
        resumescore.run(cfg, store, "c1")
    assert store.activity(kind="score")[0]["ok"] is False
    kit.err += "\ninitech-staff-data-engineer was sent on 2026-09-01, before these rules: draft a new version"
    with pytest.raises(resumescore.OlderThanFacts):
        resumescore.run(cfg, store, "c1")
    assert store.activity(kind="score")[0]["ok"] is True


def test_the_backfill_demo_seeds_each_kind_of_row(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parent.parent / "scripts" / "demo"))
    import backfill_rows

    store = Store(config.load(backfill_rows.build(tmp_path / "demo")).state)
    by = sorted(e["by"] for e in store.activity(kind="score"))
    store.close()
    assert by == [resumescore.BACKFILL, resumescore.BACKFILL, resumescore.BACKFILL_SKIPPED, "resume-score"]


def test_resume_kit_is_told_where_jobwatchs_own_scorer_is(ctx, kit, monkeypatch, tmp_path):
    """The page runs as a service: no RESUME_KIT_SHORTLIST, and jobwatch's scripts folder isn't on PATH."""
    cfg, store = ctx
    own = tmp_path / ("shortlist.exe" if os.name == "nt" else "shortlist")
    own.write_text("")
    own.chmod(0o755)
    monkeypatch.setattr(resumescore.sys, "executable", str(tmp_path / "python"))
    monkeypatch.setattr(resumescore.sysconfig, "get_path", lambda name: str(tmp_path))
    monkeypatch.setattr(tailor.shutil, "which", lambda name, path=None: str(own) if path and own.exists() else
                        None if path else "/bin/" + Path(name).name)
    monkeypatch.delenv(resumescore.SCORER_ENV, raising=False)
    envs = []

    def run(argv, **kw):
        if "score" in argv:
            envs.append(kw["env"])
        return kit(argv, **kw)

    monkeypatch.setattr(subprocess, "run", run)
    resumescore.run(cfg, store, "c1")
    assert Path(envs[-1][resumescore.SCORER_ENV]) == own
    monkeypatch.setenv(resumescore.SCORER_ENV, "/opt/other/shortlist")  # an explicit setting wins
    resumescore.run(cfg, store, "c1")
    assert envs[-1][resumescore.SCORER_ENV] == "/opt/other/shortlist"
    monkeypatch.delenv(resumescore.SCORER_ENV)
    own.unlink()  # no scorer anywhere: resume-kit's failure comes out in plain words, on one line
    kit.out, kit.code, kit.err = "", 1, "agy: shortlist-ai not found: pip install it\nlocal: shortlist-ai not found"
    with pytest.raises(resumescore.ResumeScoreError, match="shortlist-ai add-on, and it isn't installed"):
        resumescore.run(cfg, store, "c1")
    assert resumescore.SCORER_ENV not in envs[-1]


def test_the_scorer_is_told_where_you_are_based_and_may_work_and_nothing_more(ctx, kit, monkeypatch):
    """The screener blinds the resume's own location, so "based in the United States" came back as unmet."""
    cfg, store = ctx
    (cfg.path.parent / "profile.yaml").write_text("name: Jordan Rivera\ncontact:\n  - jordan@example.com\n"
                                                  "  - Boulder, CO\nsummary: Pipelines.\n")
    (cfg.path.parent / "answers.yaml").write_text("work_authorization:\n  authorized_us: true\n"
                                                  "  sponsorship_now_or_future: false\n  status: made-up status\n")
    told = []

    def run(argv, **kw):
        if "--context" in argv:
            told.append(Path(argv[argv.index("--context") + 1]).read_text())
        return kit(argv, **kw)

    monkeypatch.setattr(subprocess, "run", run)
    made = resumescore.run(cfg, store, "c1", backend="local")
    assert "Based in the United States (Boulder, CO; the state of Colorado)" in told[0]
    assert "Open to remote work within the United States" in told[0]
    assert "Authorized to work in the United States; needs no visa sponsorship" in told[0]
    assert not any(x in told[0] for x in ("jordan@", "Rivera", "made-up status", "Pipelines"))
    assert resumescore.NOT_TOLD not in made["flags"]
    assert not (store.package("c1").dir / resumescore.CONTEXT_FILE).exists()

    def older(argv, **kw):  # a resume-kit from before --context
        if "--context" in argv:
            return subprocess.CompletedProcess(argv, 2, "", "resume: error: unrecognized arguments: --context x")
        return kit(argv, **kw)

    monkeypatch.setattr(subprocess, "run", older)
    made = resumescore.run(cfg, store, "c1")
    assert made["score"] == 81.4 and made["flags"][0] == resumescore.NOT_TOLD


def test_a_second_score_of_the_same_job_is_refused_while_one_runs(ctx, kit):
    cfg, store = ctx
    pkg = store.package("c1")
    pkg.dir.mkdir(parents=True, exist_ok=True)
    (pkg.dir / resumescore.PID_FILE).write_text(str(os.getpid()))  # this test's own process stands for the running one
    with pytest.raises(resumescore.ResumeScoreError, match=r"already running \(process \d+\)"):
        resumescore.run(cfg, store, "c1")
    with pytest.raises(resumescore.ResumeScoreError, match="already running"):
        resumescore.start_background(cfg, store, "c1")
    (pkg.dir / resumescore.PID_FILE).write_text("99999999")  # a process that is gone leaves nothing in the way
    assert resumescore.running(pkg) is None


def test_background_starts_a_detached_run_that_records_itself(ctx, kit, monkeypatch):
    cfg, store = ctx
    started = {}

    class Proc:
        pid = 4242

    def popen(cmd, **kw):
        started.update(cmd=cmd, **kw)
        return Proc()

    monkeypatch.setattr(subprocess, "Popen", popen)
    name, pid = resumescore.start_background(cfg, store, "c1")
    assert (name, pid) == ("initech-staff-data-engineer", 4242)
    assert started["cmd"][1:] == ["-m", "jobwatch", "resume-score", "ashby:initech:c1", "--version",
                                  "initech-staff-data-engineer"]
    assert started["start_new_session"] is True and started["env"]["JOBWATCH_CONFIG"] == str(cfg.path)
    assert (store.package("c1").dir / resumescore.LOG_FILE).is_file()


def test_the_extension_starts_a_score_follows_it_and_shows_only_one_of_this_build(ctx, kit, monkeypatch):
    """The side panel asks for the score of the resume it attaches: none kept says so, `start` runs one in the
    background, a running one says since when, a score older than the build isn't shown, a new one is."""
    from jobwatch import autofill
    cfg, store = ctx
    form = "https://jobs.ashbyhq.com/initech/c1/application"
    assert "no resume kept" in autofill.resume_score(cfg, store, form)["error"]
    pkg = store.package("c1")
    pkg.attach("Jordan_Rivera_Resume_X.pdf", b"%PDF-1 built", "resume", auto_draft=True)
    pkg.keep_resume_score(resumescore.from_json(SCORED))  # made 2026-11-30, before this build
    idle = autofill.resume_score(cfg, store, form)
    assert (idle["score"], idle["running"], idle["error"]) == (None, False, "")
    assert idle["file"] == "Jordan_Rivera_Resume_X.pdf"

    class Proc:
        pid = 4242
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **kw: Proc())
    started = autofill.resume_score(cfg, store, form, start=True)
    assert started["running"] is True and started["since"]
    (pkg.dir / resumescore.PID_FILE).write_text(str(os.getpid()))  # this test's own process stands for the running one
    assert autofill.resume_score(cfg, store, form, start=True)["running"] is True  # never two at once
    (pkg.dir / resumescore.PID_FILE).unlink()
    (pkg.dir / resumescore.LOG_FILE).write_text("resume-kit: the scorer ran out of memory\n")
    assert "didn't finish: resume-kit: the scorer ran out of memory" in autofill.resume_score(cfg, store, form)["error"]
    pkg.keep_resume_score({**resumescore.from_json(SCORED), "scored_at": datetime.now().astimezone().isoformat()})
    done = autofill.resume_score(cfg, store, form)
    assert done["score"]["score"] == 81 and done["running"] is False and done["error"] == ""
    with pytest.raises(KeyError, match="doesn't track this job"):
        autofill.resume_score(cfg, store, "https://careers.umbrella.example/jobs/42/apply")


# -- showing it

def test_the_pages_api_carries_the_score_on_cards_applications_and_details(watchlist, web):
    app = App(watchlist)
    app.post_fetch({})
    app.post_track({"key": "c1", "status": "applied"})
    assert app.get_applications({})["applications"][0]["resume_score"] is None  # none yet: no badge
    assert app.get_job({"key": ["c1"]})["package"]["resume_score"] is None
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        resumescore.record(store, "c1", json.dumps(SCORED))
    finally:
        store.close()
    row = next(a for a in app.get_applications({})["applications"] if a["key"] == "ashby:initech:c1")
    assert row["resume_score"] == {"score": 81, "met": 9, "total": 11, "date": "2026-11-30",
                                   "version": "initech-staff-data-engineer", "by": "agy:model-a"}
    assert app.get_job({"key": ["c1"]})["package"]["resume_score"]["gaps"][0]["gap"] == "Expert-level Python skills."
    app.post_track({"key": "c1", "status": "queued"})  # a queued job's card: the extra part carries the badge's data
    (card,) = app.get_queue({"part": ["extra"]}).values()
    assert card["resume_score"]["score"] == 81 and App.LATE["resume_score"] is None
