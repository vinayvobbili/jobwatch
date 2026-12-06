"""The plugin eval (scripts/plugin_eval.py, evals/plugin/): it can't touch anything real, and its cases still name
real tools. No model is called here: running the suite itself is `python scripts/plugin_eval.py`."""

import asyncio
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner, server = load("plugin_eval"), load("plugin_eval_server")


def test_the_server_refuses_the_network_programs_and_the_real_home(tmp_path):
    home, checkout = str(tmp_path / "home") + "/", str(tmp_path / "home" / "code") + "/"

    def refused(event, *args):
        return server.refusal(event, args, home, (checkout,)) is not None

    assert refused("socket.connect", None, ("127.0.0.1", 8010)) and refused("socket.getaddrinfo", "example.com", 443)
    assert refused("subprocess.Popen", "security", [], None, None)
    assert refused("open", f"{home}.config/jobwatch/config.yaml", "r", 0)
    assert refused("sqlite3.connect", f"{home}.local/share/jobwatch/state.db")
    assert not refused("open", f"{checkout}jobwatch/config.py", "r", 0)
    assert not refused("open", str(tmp_path / "data" / "state.db"), "w", 0)


def test_the_eval_server_answers_from_made_up_records_only(monkeypatch):
    pytest.importorskip("mcp.server.mcpserver")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(ROOT / "never-read.yaml"))  # the shell's watchlist never gets through

    def text(tool, arguments=None, world="seeded"):
        result = runner.call(tool, arguments or {}, world)
        return result.get("isError", False), "\n".join(c.get("text", "") for c in result["content"])

    assert text("fetch_jobs") == (False, "Checked 5 board(s): 14 open roles, 1 new.")
    compared = json.loads(text("get_comps")[1])["opportunities"]  # a compared process says if its next round is last
    assert [o["rounds"].endswith("flagged the final round; 3 rounds in all, 1 still to come; when they decide after "
                                 "the final round is not recorded")
            for o in compared if o["key"] == "ashby:initech:c0"] == [True]
    failed, said = text("add_board", {"entry": "ashby:initech"}, "fresh")
    watchlist = Path(json.loads(said)["watchlist"])
    assert not failed and watchlist.parent.name == "world" and "jobwatch-eval-" in str(watchlist)


def test_every_held_back_world_builds_and_holds_an_offer():
    pytest.importorskip("mcp.server.mcpserver")
    assert set(runner.HELD) <= set(runner.cases().values())
    for world in runner.HELD:
        result = runner.call("get_comps", {}, world)
        said = json.loads("\n".join(c.get("text", "") for c in result["content"]))
        assert any(o["status"] == "offer" for o in said["opportunities"]), world


def test_the_plugin_under_test_never_runs_the_released_server_or_publishes(tmp_path):
    for variant in runner.VARIANTS:
        names = [n for n, v in runner.cases().items() if v == variant]
        assert names, variant
        plugin = runner.build(variant, names, tmp_path / variant, tmp_path / "data", python=sys.executable)
        assert "userConfig" not in json.loads((plugin / ".claude-plugin" / "plugin.json").read_text())
        assert (plugin / ".mcp.json").exists() == (variant != "skill-only")
        if variant != "skill-only":
            run = json.loads((plugin / ".mcp.json").read_text())["mcpServers"]["jobwatch"]
            assert run["command"] == sys.executable and run["args"][0] == str(runner.SERVER)
    args = type("Args", (), dict(model="sonnet", judge_model="sonnet", max_cost_usd=1.0, jobs=1, runs=None,
                                 keep_temp=False))
    assert "--no-publish" in runner.command(tmp_path, "seeded", tmp_path, args)


def test_show_lists_each_failed_runs_tool_calls_and_counts_the_runs():
    use = {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "mcp__plugin_jobwatch_jobwatch__get_comps", "input": {"stages": ["offer"]}}]}}
    said = {"type": "user", "message": {"content": [
        {"type": "tool_result", "content": [{"type": "text", "text": '{"opportunities": []}'}]}]}}
    evidence = "\n".join([json.dumps(use), json.dumps(said), '{"type":"user","mess[…5 chars elided…]',
                          json.dumps({"type": "result", "result": "Nothing to compare."})])
    assert runner.steps_in(evidence).splitlines() == ['-> get_comps {"stages": ["offer"]}',
                                                      '   <- {"opportunities": []}',
                                                      '   (not JSON, 38 chars: {"type":"user","mess[…5 chars elided…])']
    runs = [{"graders": [{"name": "grounded", "passed": False, "evidence": evidence}]}, {"graders": [{"passed": True}]}]
    result = {"cases": [{"name": "compare-offers", "arms": {"with": runs}}]}
    assert runner.tally(result) == ["compare-offers: 1/2 runs passed"]
    assert runner.failures(result, steps=True)[0].endswith("--\nNothing to compare.")


def test_every_case_has_graders_that_name_real_tools():
    mcp = pytest.importorskip("jobwatch.mcp_server")
    tools = {t.name for t in asyncio.run(mcp.server.list_tools())}
    for name in runner.cases():
        graders = sorted((runner.SUITE / name / "graders").glob("*.md"))
        assert graders, name
        for grader in graders:
            assert set(re.findall(r"mcp__plugin_jobwatch_jobwatch__(\w+)", grader.read_text())) <= tools, grader
