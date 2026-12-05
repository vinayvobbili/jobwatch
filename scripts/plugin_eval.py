#!/usr/bin/env python3
"""Run the plugin's `claude plugin eval` suite (evals/plugin/): does Claude with the jobwatch plugin do what the
README promises? Nothing real is touched: the plugin under test is a temporary copy of plugin/ whose server is
scripts/plugin_eval_server.py (made-up records in a throwaway folder, canned boards, no network).

    python scripts/plugin_eval.py                          # every case; uses your Claude Code login (paid or plan)
    python scripts/plugin_eval.py --case 'never-*' --runs 3
    python scripts/plugin_eval.py list                     # the cases, without running them
    python scripts/plugin_eval.py show evals/plugin/results/<time>/seeded/result.json   # what failed, in full
    python scripts/plugin_eval.py call list_applications   # one tool on a fresh seeded world, no model
    python scripts/plugin_eval.py call get_job '{"key": "ashby:initech:c0"}'

Run it with a Python that has jobwatch's mcp extra. A case's tag says what plugin it gets: seeded (a job search in
progress), fresh (no watchlist yet) or skill-only (the skill with no server, as the Claude directory lists it).
Results (JSON and an HTML report, never published) go to evals/plugin/results/. Not part of CI: it calls a model.
"""

from __future__ import annotations

import argparse
import fnmatch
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
VARIANTS = ("seeded", "fresh", "skill-only")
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
    """The plugin under test for one variant, in `dest`: the skills and manifest of plugin/, the eval's server in
    place of the released one (none for skill-only), and that variant's cases in evals/."""
    (dest / ".claude-plugin").mkdir(parents=True)
    shutil.copytree(PLUGIN / "skills", dest / "skills")
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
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


def failures(result: dict, pattern: str = "*") -> list[str]:
    """Each failed grader of the matching cases, with the answer an LLM grader judged."""
    return [f"== {case['name']} / {grader.get('name')}: {grader.get('explanation', '')}\n"
            f"{answer_in(grader.get('evidence', ''))}"
            for case in result.get("cases", []) if fnmatch.fnmatch(case["name"], pattern)
            for run in case.get("arms", {}).get("with", [])
            for grader in run.get("graders", []) if grader.get("passed") is False]


def run_suite(args: argparse.Namespace) -> int:
    chosen = {n: v for n, v in cases().items() if not args.case or fnmatch.fnmatch(n, args.case)}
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
    parser.add_argument("what", nargs="?", choices=("run", "list", "call", "show"), default="run")
    parser.add_argument("tool", nargs="?", help="call: the tool's name; show: a run's result.json")
    parser.add_argument("arguments", nargs="?", default="{}", help="call: its arguments, as JSON")
    parser.add_argument("--world", choices=("seeded", "fresh"), default="seeded", help="call: which world")
    parser.add_argument("--case", help="only the cases whose name matches this glob")
    parser.add_argument("--runs", type=int, help="runs per case (default: the case's own, 1)")
    parser.add_argument("--model", default="sonnet", help="the model under test (default: sonnet)")
    parser.add_argument("--judge-model", default="sonnet",
                        help="the model that grades answers (default: sonnet; a small one misreads long tool results)")
    parser.add_argument("--jobs", type=int, default=3, help="runs at once (default: 3)")
    parser.add_argument("--max-cost-usd", type=float, default=8.0, help="ceiling per variant, at list price")
    parser.add_argument("--output", type=Path, help="results folder (default: evals/plugin/results/<time>)")
    parser.add_argument("--keep-temp", action="store_true", help="keep each run's transcript, to read what happened")
    args = parser.parse_args(argv)
    if args.what == "list":
        print("\n".join(f"{name}  [{variant}]" for name, variant in cases().items()))
        return 0
    if args.what == "show":
        if not args.tool:
            parser.error("show needs a result.json")
        print("\n\n".join(failures(json.loads(Path(args.tool).read_text(encoding="utf-8")), args.case or "*")))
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
