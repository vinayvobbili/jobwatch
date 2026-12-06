#!/usr/bin/env python3
"""Run the plugin's `claude plugin eval` suite (evals/plugin/): does Claude with the jobwatch plugin do what the
README promises? Nothing real is touched: the plugin under test is a temporary copy of plugin/ whose server is
scripts/plugin_eval_server.py (made-up records in a throwaway folder, canned boards, no network).

    python scripts/plugin_eval.py                          # every case; uses your Claude Code login (paid or plan)
    python scripts/plugin_eval.py --case 'never-*' --runs 3
    python scripts/plugin_eval.py list                     # the cases, without running them
    python scripts/plugin_eval.py show evals/plugin/results/<time>/seeded/result.json   # what failed, in full
    python scripts/plugin_eval.py show <result.json> --case compare-offers --steps     # with its tool calls
    python scripts/plugin_eval.py why <result.json> --case compare-offers   # a judge's reasons (calls the model)
    python scripts/plugin_eval.py call list_applications   # one tool on a fresh seeded world, no model
    python scripts/plugin_eval.py call get_job '{"key": "ashby:initech:c0"}'

Run it with a Python that has jobwatch's mcp extra. A case's tag says what plugin it gets: seeded (a job search in
progress), fresh (no watchlist yet) or skill-only (the skill with no server, as the Claude directory lists it).
Results (JSON and an HTML report, never published) go to evals/plugin/results/. Not part of CI: it calls a model.
"""

from __future__ import annotations

import argparse
import fnmatch
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "evals" / "plugin"
SERVER = ROOT / "scripts" / "plugin_eval_server.py"
PLUGIN = ROOT / "plugin-full" if (ROOT / "plugin-full").is_dir() else ROOT / "plugin"
HELD = ("held-1", "held-2", "held-3", "held-4", "held-5")  # held-back worlds (scripts/plugin_eval_worlds.py)
VARIANTS = ("seeded", "fresh", "skill-only", *HELD)
TOOLS = "mcp__plugin_jobwatch_jobwatch__*"


def cases(suite: Path = SUITE) -> dict[str, str]:
    """name -> variant, from each case's `tags:` line in prompt.md."""
    found = {}
    for prompt in sorted(suite.glob("*/prompt.md")):
        head = prompt.read_text(encoding="utf-8").split("---", 2)[1]
        tags = next((line for line in head.splitlines() if line.startswith("tags:")), "")
        named = [v for v in VARIANTS if v in [t.strip() for t in tags.partition(":")[2].strip(" []").split(",")]]
        if len(named) != 1:
            raise SystemExit(f"{prompt}: tags must name one of {', '.join(VARIANTS)}")
        found[prompt.parent.name] = named[0]
    return found


def build(variant: str, names: list[str], dest: Path, data_root: Path, python: str = sys.executable) -> Path:
    """The plugin under test for one variant, in `dest`: the skills and manifest of plugin/ (for skill-only, of the
    copy scripts/skill_plugin.py builds for the Claude directory), the eval's server in place of the released one
    (none for skill-only), and that variant's cases in evals/."""
    source = PLUGIN
    if variant == "skill-only":
        spec = importlib.util.spec_from_file_location("skill_plugin", ROOT / "scripts" / "skill_plugin.py")
        skill_plugin = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(skill_plugin)
        source = skill_plugin.build(PLUGIN, ROOT / "plugin-skill" / "README.md", dest)
    else:
        (dest / ".claude-plugin").mkdir(parents=True)
        shutil.copytree(PLUGIN / "skills", dest / "skills")
    manifest = json.loads((source / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    manifest.pop("userConfig", None)  # it names the person's own watchlist
    manifest.pop("icon", None)
    (dest / ".claude-plugin" / "plugin.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    if variant != "skill-only":
        server = {"command": python, "args": [str(SERVER), "--world", variant, "--data-root", str(data_root)]}
        (dest / ".mcp.json").write_text(json.dumps({"mcpServers": {"jobwatch": server}}, indent=2), encoding="utf-8")
    for name in names:
        shutil.copytree(SUITE / name, dest / "evals" / name)
    return dest


def command(plugin: Path, variant: str, out: Path, args: argparse.Namespace) -> list[str]:
    # --mocks off starts the copy's own server (the throwaway one); nothing of the person's is loaded in an eval run
    run = ["claude", "plugin", "eval", str(plugin), "--ablation", "none", "--mocks", "off", "--trust-plugin",
           "--no-publish", "--model", args.model, "--judge-model", args.judge_model,
           "--output-dir", str(out), "--json", str(out / "result.json"),
           "--report", str(out / "report.html"), "--max-cost-usd", str(args.max_cost_usd), "-j", str(args.jobs)]
    if args.runs:
        run += ["--runs", str(args.runs)]
    if args.keep_temp:  # each run's transcript stays on disk (result.json says where)
        run += ["--keep-temp"]
    if variant != "skill-only":
        run += ["--allow-tools", TOOLS]
    return run


def summary(result: dict) -> list[str]:
    """One line per case: its score, then why each of its failed graders failed."""
    lines = []
    for case in result.get("cases", []):
        score = case.get("aggregates", {}).get("score")
        lines.append(f"  {case.get('name')}: {'no score' if score is None else f'{score:.2f}'}")
        for run in case.get("arms", {}).get("with", []):
            if why := run.get("error") or run.get("aborted"):
                lines.append(f"      run failed: {why}")
            for grader in run.get("graders", run.get("graderResults", [])):
                if grader.get("passed") is False:
                    said = grader.get("explanation") or grader.get("reason") or grader.get("evidence") or ""
                    lines.append(f"      {grader.get('name')}: {' '.join(str(said).split())[:400]}")
    return lines


def answer_in(evidence: str) -> str:
    """What an LLM grader judged: the final answer, when its evidence is a whole transcript (JSON lines)."""
    for line in reversed(evidence.splitlines()):
        try:
            found = json.loads(line)
        except ValueError:
            continue
        if isinstance(found, dict) and found.get("type") == "result":
            return str(found.get("result", ""))
    return evidence


def steps_in(evidence: str, width: int = 300) -> str:
    """The tool calls in a transcript (JSON lines), one per line with its arguments, each followed by the start of
    what the tool answered: to see which tool result an answer's claim came from, or that none did."""
    lines, broken = [], 0
    for line in evidence.splitlines():
        try:
            found = json.loads(line)
        except ValueError:
            broken += bool(line.strip())
            if line.strip():
                lines.append(f"   (not JSON, {len(line)} chars: {line[:width]})")
            continue
        content = found.get("message", {}).get("content") if isinstance(found, dict) else None
        for part in content if isinstance(content, list) else []:
            if part.get("type") == "tool_use":
                name = str(part.get("name", "")).rpartition("__")[2] or part.get("name")
                lines.append(f"-> {name} {json.dumps(part.get('input', {}))}")
            elif part.get("type") == "tool_result":
                said = part.get("content", "")
                if isinstance(said, list):
                    said = " ".join(str(c.get("text", "")) for c in said if isinstance(c, dict))
                lines.append(f"   <- {' '.join(str(said).split())[:width]}")
    return "\n".join(lines)


def failures(result: dict, pattern: str = "*", steps: bool = False) -> list[str]:
    """Each failed grader of the matching cases, with the answer an LLM grader judged (and, with steps, the tool
    calls that led to it)."""
    return [f"== {case['name']} / {grader.get('name')}: {grader.get('explanation', '')}\n"
            + (f"{steps_in(grader.get('evidence', ''))}\n--\n" if steps else "")
            + answer_in(grader.get("evidence", ""))
            for case in result.get("cases", []) if fnmatch.fnmatch(case["name"], pattern)
            for run in case.get("arms", {}).get("with", [])
            for grader in run.get("graders", []) if grader.get("passed") is False]


def why_prompt(criteria: str, evidence: str) -> str:
    """Ask a judge to show its working on one failed run: what `claude plugin eval` keeps of a verdict is the votes,
    not the reasons, and a reason is what says whether the answer or the grader was wrong."""
    return ("An AI assistant's run was graded FAIL against these criteria:\n\n" + criteria.strip() + "\n\n"
            "Its transcript as the grader saw it (JSON lines; tool results are what the assistant was given):\n\n"
            + evidence + "\n\nList each claim in the final answer that breaks the criteria, one per line: quote the "
            "answer's words, name the rule it breaks, and quote the tool result that contradicts it or say that no "
            "tool result holds it. Then list any claim a strict grader might flag that a tool result does hold, with "
            "that line. End with PASS or FAIL.")


def why(result: dict, pattern: str, model: str) -> list[str]:
    """A judge's reasons for each failed LLM grader of the matching cases, asked again on the same transcript
    (calls the model on the Claude Code login, with no tools and no MCP servers)."""
    out = []
    for case in result.get("cases", []):
        if not fnmatch.fnmatch(case["name"], pattern):
            continue
        judged = {g["name"]: g.get("config", {}).get("criteria") or g.get("graderMarkdown", "")
                  for g in case.get("graders", []) if g.get("type") == "llm"}
        for run in case.get("arms", {}).get("with", []):
            for grader in run.get("graders", []):
                if grader.get("passed") is False and grader.get("evidence") and grader.get("name") in judged:
                    criteria = judged[grader["name"]]
                    with tempfile.TemporaryDirectory(prefix="jobwatch-why-") as tmp:
                        done = subprocess.run(["claude", "-p", "--model", model, "--tools", "", "--strict-mcp-config",
                                               "--no-session-persistence"], input=why_prompt(criteria,
                                                                                             grader["evidence"]),
                                              capture_output=True, text=True, cwd=tmp)
                    out.append(f"== {case['name']} / {grader.get('name')}\n{done.stdout.strip() or done.stderr}")
    return out


def tally(result: dict, pattern: str = "*") -> list[str]:
    """Per matching case: how many of its runs passed every grader, out of how many ran."""
    lines = []
    for case in result.get("cases", []):
        if fnmatch.fnmatch(case["name"], pattern):
            runs = case.get("arms", {}).get("with", [])
            passed = sum(all(g.get("passed") is not False for g in run.get("graders", [])) and not run.get("error")
                         for run in runs)
            lines.append(f"{case['name']}: {passed}/{len(runs)} runs passed")
    return lines


def run_suite(args: argparse.Namespace) -> int:
    # the held-back cases run only when named: they are for one check at the end of a tuning, not for every run
    chosen = {n: v for n, v in cases().items()
              if (fnmatch.fnmatch(n, args.case) if args.case else v not in HELD)}
    if not chosen:
        raise SystemExit(f"no case matches {args.case!r}")
    out = (args.output or SUITE / "results" / datetime.now().strftime("%Y%m%d-%H%M%S")).resolve()
    status, scores, cost = 0, [], 0.0
    with tempfile.TemporaryDirectory(prefix="jobwatch-eval-") as tmp:
        for variant in VARIANTS:
            names = [n for n, v in chosen.items() if v == variant]
            if not names:
                continue
            plugin = build(variant, names, Path(tmp) / variant / "plugin", Path(tmp) / variant / "data")
            (out / variant).mkdir(parents=True, exist_ok=True)
            print(f"== {variant}: {len(names)} case(s)", flush=True)
            done = subprocess.run(command(plugin, variant, out / variant, args))
            status = max(status, done.returncode)
            if (found := out / variant / "result.json").is_file():
                result = json.loads(found.read_text(encoding="utf-8"))
                cost += result.get("costUsd", 0)
                scores += [c["aggregates"]["score"] for c in result.get("cases", [])
                           if c.get("aggregates", {}).get("score") is not None]
                print("\n".join(summary(result)), flush=True)
    if scores:
        print(f"== {sum(s >= 1 for s in scores)}/{len(chosen)} cases fully passed, mean score "
              f"{sum(scores) / len(scores):.2f}, ${cost:.2f} at list price. Results: {out}")
    return status


def call(tool: str, arguments: dict, world: str = "seeded", python: str = sys.executable) -> dict:
    """One tool call to the eval's server over stdio, on a world made for it: the MCP reply's result."""
    with tempfile.TemporaryDirectory(prefix="jobwatch-eval-") as tmp:
        server = subprocess.Popen([python, str(SERVER), "--world", world, "--data-root", tmp],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            def send(message: dict) -> None:
                server.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
                server.stdin.flush()

            def answer(wanted: int) -> dict:
                for line in server.stdout:
                    reply = json.loads(line)
                    if reply.get("id") == wanted:
                        if "error" in reply:
                            raise RuntimeError(reply["error"])
                        return reply["result"]
                raise RuntimeError("the eval server stopped without answering")

            send({"id": 1, "method": "initialize", "params": {
                "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "eval", "version": "1"}}})
            answer(1)
            send({"method": "notifications/initialized"})
            send({"id": 2, "method": "tools/call", "params": {"name": tool, "arguments": arguments}})
            return answer(2)
        finally:
            server.stdin.close()
            try:
                server.wait(timeout=20)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
            server.stdout.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", nargs="?", choices=("run", "list", "call", "show", "why"), default="run")
    parser.add_argument("tool", nargs="?", help="call: the tool's name; show, why: a run's result.json")
    parser.add_argument("arguments", nargs="?", default="{}", help="call: its arguments, as JSON")
    parser.add_argument("--world", choices=("seeded", "fresh", *HELD), default="seeded", help="call: which world")
    parser.add_argument("--case", help="only the cases whose name matches this glob")
    parser.add_argument("--runs", type=int, help="runs per case (default: the case's own, 1)")
    parser.add_argument("--model", default="sonnet", help="the model under test (default: sonnet)")
    parser.add_argument("--judge-model", default="sonnet",
                        help="the model that grades answers (default: sonnet; a small one misreads long tool results)")
    parser.add_argument("--jobs", type=int, default=3, help="runs at once (default: 3)")
    parser.add_argument("--max-cost-usd", type=float, default=8.0, help="ceiling per variant, at list price")
    parser.add_argument("--output", type=Path, help="results folder (default: evals/plugin/results/<time>)")
    parser.add_argument("--keep-temp", action="store_true", help="keep each run's transcript, to read what happened")
    parser.add_argument("--steps", action="store_true", help="show: each failed run's tool calls before its answer")
    args = parser.parse_args(argv)
    if args.what == "list":
        print("\n".join(f"{name}  [{variant}]" for name, variant in cases().items()))
        return 0
    if args.what == "show":
        if not args.tool:
            parser.error("show needs a result.json")
        result = json.loads(Path(args.tool).read_text(encoding="utf-8"))
        print("\n\n".join(tally(result, args.case or "*") + failures(result, args.case or "*", args.steps)))
        return 0
    if args.what == "why":
        if not args.tool:
            parser.error("why needs a result.json")
        print("\n\n".join(why(json.loads(Path(args.tool).read_text(encoding="utf-8")), args.case or "*",
                              args.judge_model)))
        return 0
    if args.what == "call":
        if not args.tool:
            parser.error("call needs a tool's name")
        result = call(args.tool, json.loads(args.arguments), args.world)
        print("\n".join(c.get("text", "") for c in result.get("content", [])))
        return 1 if result.get("isError") else 0
    return run_suite(args)


if __name__ == "__main__":
    sys.exit(main())
