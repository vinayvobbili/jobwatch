"""`jobwatch deploy` takes only what passed its tests: the newest commit of origin/main whose CI succeeded, never a
failed, running or untested one unless `--untested` ("Update anyway" in Settings) asks; nothing readable means the same
rule; a checkout with no CI deploys as before. Real git repositories (test_deploy.py's) and a stand-in `gh` that
prints what `gh run list --json` would; GitHub is never asked."""

# ruff: noqa: F811  (fixtures imported from test_deploy)
from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from jobwatch import cichecks, deploy, web
from jobwatch.store import Store

from .conftest import TOKEN
from .test_deploy import activity, compile_only, head, land, prod_env, repos, run  # noqa: F401 (fixtures)
from .test_devmode import request, role_server  # noqa: F401 (fixture)

CI_YML = "name: CI\non:\n  push:\n    branches: [main]\n  pull_request:\njobs: {}\n"
NOW = datetime(2026, 1, 5, 12, 10, tzinfo=UTC)


def a_run(commit: str, status: str = "completed", conclusion: str = "success", workflow: str = "CI",
          event: str = "push") -> dict:
    start, end = "2026-01-05T12:00:00Z", "2026-01-05T12:16:00Z"
    return {"headSha": commit, "workflowName": workflow, "status": status, "conclusion": conclusion, "event": event,
            "createdAt": start, "startedAt": start, "updatedAt": end}


@pytest.fixture
def gh(tmp_path, monkeypatch):
    """gh(*runs): from now on `gh` answers with these runs, newest first; gh(code=1) fails. Its calls are in
    gh.calls()."""
    script, answer, calls = tmp_path / "gh", tmp_path / "gh.json", tmp_path / "gh.calls"
    script.write_text(f"#!/bin/sh\necho \"$@\" >> '{calls}'\ncat '{answer}'\nexit $(cat '{answer}.code')\n")
    script.chmod(0o755)
    monkeypatch.setattr(cichecks, "find_gh", lambda: str(script))

    def say(*runs, code=0):
        answer.write_text(json.dumps(list(runs)) if not code else "")
        Path(f"{answer}.code").write_text(str(code))
    say.calls = lambda: calls.read_text().splitlines() if calls.exists() else []
    say()
    return say


@pytest.fixture
def three(repos):
    """origin/main three commits ahead of prod, in a repository whose CI runs on each push."""
    main, prod, first = repos
    a = land(main, "Add the Globex board", {".github/workflows/ci.yml": CI_YML, "a.txt": "1"})
    b = land(main, "Show pay on the card", {"b.txt": "2"})
    c = land(main, "Calmer spinners", {"c.txt": "3"})
    return main, prod, first, a, b, c


def go(prod, tmp_path, **kw):
    return deploy.deploy(prod, history=tmp_path / "d.json", python=Path(sys.executable), steps=compile_only, **kw)


def test_the_newest_commit_that_passed_is_taken_and_the_newer_ones_are_named(three, gh, tmp_path):
    _, prod, _, a, b, c = three
    gh(a_run(c, "in_progress", ""), a_run(b), a_run(a, conclusion="failure"))
    r = go(prod, tmp_path)
    assert r.deployed and head(prod) == b and not r.untested
    assert r.changes == ["Show pay on the card", "Add the Globex board"]  # the failed one is covered by a later pass
    assert f"CI passed on {b[:7]}" in r.ci and "Calmer spinners: still being tested (CI)" in r.ci


@pytest.mark.parametrize("newest, said", [
    (("in_progress", ""), "still being tested"), (("queued", ""), "still being tested"),
    (("completed", "failure"), "tests FAILED"), (("completed", "cancelled"), "run was cancelled"),
    (None, "no test run"),
])
def test_with_nothing_passed_prod_stays_until_untested_is_asked_for(three, gh, tmp_path, newest, said):
    _nothing_passed(three, gh, tmp_path, newest, said)


def test_a_failed_publish_of_the_docs_site_holds_nothing_back(three, gh, tmp_path):
    main, prod, _, _, _, _ = three
    pages = "name: Pages\non:\n  push:\n    branches: [main]\njobs:\n  d:\n    steps:\n" \
            "      - uses: actions/deploy-pages@v5\n"
    tip = land(main, "New screenshots on the site", {".github/workflows/pages.yml": pages})
    gh(a_run(tip, conclusion="failure", workflow="Pages"), a_run(tip))
    r = go(prod, tmp_path)
    assert r.deployed and not r.untested and head(prod) == tip


def _nothing_passed(three, gh, tmp_path, newest, said):
    _, prod, first, _, b, c = three
    gh(*([a_run(c, *newest)] if newest else []), a_run(b, conclusion="cancelled"))
    r = go(prod, tmp_path)
    assert r.held and not r.deployed and head(prod) == first and not (tmp_path / "d.json").exists()
    assert said in r.ci and "jobwatch deploy --untested" in r.line
    assert r.failed == (newest == ("completed", "failure"))
    forced = go(prod, tmp_path, untested=True)
    assert forced.deployed and forced.untested and head(prod) == c and forced.ci.startswith("WARNING")
    assert deploy.read_history(tmp_path / "d.json")[-1]["how"] == "untested"


def test_unreadable_results_are_said_and_held_the_same_way(three, gh, tmp_path, monkeypatch):
    _, prod, first, _, _, c = three
    gh(code=1)
    r = go(prod, tmp_path)
    assert r.held and head(prod) == first and "CI status can't be read" in r.line and "gh couldn't say" in r.ci
    monkeypatch.setattr(cichecks, "find_gh", lambda: None)
    r = go(prod, tmp_path)
    assert r.held and "gh (the GitHub CLI) isn't installed" in r.ci
    assert go(prod, tmp_path, untested=True).deployed and head(prod) == c


@pytest.mark.parametrize("workflow", [None, "name: Release\non:\n  push:\n    tags: ['v*']\n"],
                         ids=["no workflows", "tags only"])
def test_a_checkout_with_no_ci_on_push_deploys_the_newest_without_gh(repos, tmp_path, monkeypatch, workflow):
    main, prod, _ = repos
    new = land(main, "Add the Globex board", {"a.txt": "1"} | (
        {".github/workflows/release.yml": workflow} if workflow else {}))
    monkeypatch.setattr(cichecks, "find_gh", lambda: pytest.fail("asked for gh with nothing to read"))
    r = go(prod, tmp_path)
    assert r.deployed and head(prod) == new and "only the safety gate" in r.ci and not r.untested


def test_a_commit_named_by_hand_is_held_to_the_same_rule_and_nothing_takes_its_place(three, gh, tmp_path):
    _, prod, first, _, b, c = three
    gh(a_run(c, conclusion="failure"), a_run(b))
    r = go(prod, tmp_path, target=c)
    assert r.held and head(prod) == first and f"jobwatch deploy --untested {c}" in r.line
    assert f"--commit {c}" in gh.calls()[-1]
    assert go(prod, tmp_path, target=b).deployed and head(prod) == b


@pytest.mark.parametrize("runs, state", [
    ([a_run("x")], cichecks.PASSED),
    ([a_run("x"), a_run("x", conclusion="failure")], cichecks.PASSED),  # a green re-run after a red one
    ([a_run("x"), a_run("x", conclusion="failure", workflow="Windows")], cichecks.FAILED),
    ([a_run("x"), a_run("x", "in_progress", "", workflow="Windows")], cichecks.TESTING),
    ([a_run("x", workflow="Pages")], cichecks.UNTESTED),  # something else succeeded: the tests never ran
    ([a_run("x", workflow="Pages"), a_run("x", conclusion="cancelled")], cichecks.CANCELLED),
    ([a_run("x", conclusion="skipped")], cichecks.UNTESTED),
    ([a_run("x", conclusion="timed_out")], cichecks.FAILED),
])
def test_what_a_commits_runs_add_up_to(runs, state):
    assert cichecks.judge(cichecks.Change("x", "t"), runs, "CI").state == state


def test_the_time_is_said_for_a_run_going_and_a_run_done():
    going = cichecks.judge(cichecks.Change("x", "t"), [a_run("x", "in_progress", "")], "CI")
    assert going.elapsed(NOW) == 600 and "10 min so far, usually about 16 min" in going.words(NOW, usual=960)
    assert cichecks.judge(cichecks.Change("x", "t"), [a_run("x")], "CI").words() == "tests passed in 16 min"


@pytest.mark.parametrize("url, repo", [
    ("https://github.com/globex/jobwatch.git", "globex/jobwatch"),
    ("git@github.com:globex/jobwatch", "globex/jobwatch"),
    ("ssh://git@github.com/globex/jobwatch.git", "globex/jobwatch"),
    ("/tmp/origin.git", ""), ("https://gitlab.com/globex/jobwatch.git", ""),
])
def test_the_repository_gh_is_asked_about_is_origins(url, repo):
    assert cichecks.github_repo(url) == repo


def test_the_daily_job_holds_back_quietly_and_a_person_is_told(prod_env, gh, capsys):
    c = land(prod_env.main, "Add the Globex board", {".github/workflows/ci.yml": CI_YML, "a.txt": "1"})
    gh(a_run(c, conclusion="failure"))
    run("-c", str(prod_env.watchlist), "deploy", "--if-idle")  # no error: it tries again tomorrow
    assert capsys.readouterr().out.startswith("Held back: no newer version has passed its tests")
    with pytest.raises(SystemExit) as e:
        run("-c", str(prod_env.watchlist), "deploy")
    assert e.value.code == 1 and head(prod_env.prod) == prod_env.first
    with pytest.raises(SystemExit, match="never takes it"):
        run("-c", str(prod_env.watchlist), "deploy", "--if-idle", "--untested")
    run("-c", str(prod_env.watchlist), "deploy", "--status")
    assert "tests FAILED" in capsys.readouterr().out
    run("-c", str(prod_env.watchlist), "deploy", "--untested")
    assert head(prod_env.prod) == c
    assert activity(prod_env.watchlist)[0] == "Deployed prod without passed tests: 1 change"
    from jobwatch import config
    store = Store(config.load(prod_env.watchlist).state)
    try:
        held = [a for a in store.activity(kind="deploy") if a["text"].startswith("Deploy held back")]
    finally:
        store.close()
    assert len(held) == 2 and not held[0]["ok"]


def test_what_had_passed_is_still_offered_while_a_newer_push_is_read():
    old = cichecks.Change("b" * 40, "Add the Globex board", cichecks.PASSED)
    report = cichecks.Checks("ci", [old], covered=1, pick=old)
    app = SimpleNamespace(_tests_seen=(0.0, ("a" * 40, "b" * 40), report), _tests_reading=True)
    got = web.App._tests_of(app, Path(), ("a" * 40, "c" * 40))
    assert got["reading"] and got["tested"] == old.commit and got["ready"] == 1
    assert web.App._tests_of(app, Path(), ("b" * 40, "c" * 40))["mode"] == "checking"  # prod moved


def test_the_page_looks_again_soon_while_the_newest_commit_is_still_tested():
    """An update whose own run failed is offered once a later test-only commit passes: until then the page must ask
    again after half a minute, not five (the pill came 10 minutes late)."""
    update = cichecks.Change("b" * 40, "Show pay on the card", cichecks.FAILED)
    tip = cichecks.Change("c" * 40, "tests: pay card", cichecks.TESTING)
    report = cichecks.Checks("ci", [update], head=tip)
    assert report.waiting() and report.as_dict()["head_waiting"]
    tip.state = cichecks.PASSED
    assert not report.waiting()
    assert deploy.pill_answer(deploy.Status(Path(), "a" * 40, "t", "main", "c" * 40, ["Show pay"], page=["bbbbbbb"]),
                              report)["page"] == ["bbbbbbb"]


def test_the_page_is_told_the_test_state_and_passes_the_choice_on(role_server, monkeypatch, tmp_path):
    tip = "c" * 40
    report = cichecks.Checks("ci", [cichecks.Change(tip, "Add the Globex board", cichecks.FAILED, seconds=60)])
    monkeypatch.setattr(deploy, "status", lambda tree, target=deploy.REF, fetch=True: deploy.Status(
        tree, "a" * 40, "Start the watcher", target, tip, ["Add the Globex board"]))
    monkeypatch.setattr(deploy, "ci_checks", lambda tree, base, target: report)
    monkeypatch.setattr("jobwatch.web.App._fetch_quietly", lambda self, tree: None)
    monkeypatch.setattr(deploy, "log_path", lambda: tmp_path / "deploy.log")
    started = []

    class Proc:
        returncode = 0

        def __init__(self, cmd, **kw):
            started.append(cmd[cmd.index("deploy"):])

        def poll(self):
            return 0
    port, _ = role_server("prod")
    headers = {"X-Jobwatch-Token": TOKEN}

    def tests():
        return json.loads(request(port, "GET", "/api/deploy", headers=headers)[1])["tests"]
    for _ in range(200):  # read behind the answer
        if (got := tests())["mode"] != "checking":
            break
    assert got["tested"] == "" and got["target"] == tip and got["changes"][0]["state"] == "failed"
    monkeypatch.setattr("jobwatch.web.subprocess.Popen", Proc)
    for body in ({}, {"commit": tip, "untested": True}):
        assert request(port, "POST", "/api/deploy", body=body, headers=headers)[0] == 200
    assert started == [["deploy"], ["deploy", tip, "--untested"]]
    for bad in ({"untested": True}, {"commit": "--rollback"}):
        assert request(port, "POST", "/api/deploy", body=bad, headers=headers)[0] == 400
    assert len(started) == 2
