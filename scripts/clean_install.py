#!/usr/bin/env python3
"""Install the Claude Desktop extension as a machine with no developer tools would, and start it.

    scripts/clean_install.py                      # the newest dist/*.mcpb (scripts/build-mcpb makes it)
    scripts/clean_install.py --from-checkout      # run this checkout's jobwatch in it, not the pinned release
    scripts/clean_install.py --platforms          # also: every dependency has a ready-built wheel on each system
    scripts/clean_install.py --walk               # also: a search, find and add a public board, fetch, a digest

Claude Desktop brings its own uv for an extension of type "uv": it unpacks the bundle, runs `uv sync`, then
`uv run server.py`. This does the same with an empty home folder, an empty cache, a PATH holding uv alone (no
Python, git or compiler), a Python that uv downloads itself and no building from source. It then makes a first
run's calls over stdio: the server lists its tools, says there's no watchlist yet, and (where the release has it)
saves a made-up nurse's search. Everything is in a temporary folder that is removed; your own watchlist is never
read. Needs uv and the network (PyPI, and the Python uv downloads). Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = "2025-06-18"
PLATFORMS = ("x86_64-pc-windows-msvc", "aarch64-pc-windows-msvc", "aarch64-apple-darwin", "x86_64-apple-darwin",
             "x86_64-unknown-linux-gnu")
SEARCH = {"titles": ["registered nurse", "RN"], "locations": ["remote", "Maplewick"], "min_salary": 78000}


def newest_bundle(dist: Path) -> Path:
    bundles = sorted(dist.glob("*.mcpb"), key=lambda p: p.stat().st_mtime)
    if not bundles:
        raise SystemExit(f"clean_install: no .mcpb in {dist}: build one with scripts/build-mcpb")
    return bundles[-1]


def clean_env(home: Path, bin_dir: Path, base: dict[str, str] | None = None) -> dict[str, str]:
    """The environment of a fresh account: an empty home, a PATH holding only bin_dir, and uv told to use a Python
    it downloads itself. Nothing of the caller's is carried over but what a system needs to run at all."""
    base = dict(os.environ) if base is None else base
    keep = {k: v for k, v in base.items() if k.upper() in ("SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "LANG")}
    return {**keep, "HOME": str(home), "USERPROFILE": str(home), "PATH": str(bin_dir),
            "UV_CACHE_DIR": str(home / "uv-cache"), "UV_PYTHON_INSTALL_DIR": str(home / "uv-python"),
            "UV_PYTHON_PREFERENCE": "only-managed", "UV_LINK_MODE": "copy",
            "JOBWATCH_CONFIG": str(home / ".config" / "jobwatch" / "config.yaml")}


def point_at(pyproject: str, wheel: Path) -> str:
    """The bundle's pyproject.toml, taking jobwatch from a wheel on disk instead of PyPI."""
    return pyproject.rstrip("\n") + f'\n\n[tool.uv.sources]\njobwatch = {{ path = "{wheel.as_posix()}" }}\n'


def session(cmd: list[str], env: dict[str, str], calls: list[tuple[str, dict]], timeout: float = 120) -> list[dict]:
    """Start an MCP server over stdio, initialize, list its tools and make `calls` one after another: the replies,
    in order (initialize's, tools/list's, then each call's). A call to a tool the server doesn't list is skipped
    (its reply is {})."""
    err = tempfile.TemporaryFile(mode="w+")
    proc = subprocess.Popen(cmd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True)
    watchdog = threading.Timer(timeout, proc.kill)
    watchdog.start()

    def send(msg: dict):
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", **msg}) + "\n")
        proc.stdin.flush()

    def ask(i: int, method: str, params: dict) -> dict:
        send({"id": i, "method": method, "params": params})
        for line in proc.stdout:
            try:
                reply = json.loads(line)
            except ValueError:
                continue
            if isinstance(reply, dict) and reply.get("id") == i:
                if "error" in reply:
                    raise RuntimeError(f"{method}: {reply['error']}")
                return reply["result"]
        raise RuntimeError(f"no reply to {method}")

    try:
        replies = [ask(1, "initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                         "clientInfo": {"name": "clean_install", "version": "0"}})]
        send({"method": "notifications/initialized"})
        replies.append(ask(2, "tools/list", {}))
        tools = {t["name"] for t in replies[1].get("tools", [])}
        for i, (name, arguments) in enumerate(calls, 3):
            replies.append(ask(i, "tools/call", {"name": name, "arguments": arguments}) if name in tools else {})
        return replies
    except (RuntimeError, OSError) as e:
        proc.kill()
        proc.wait()
        err.seek(0)
        tail = "\n".join(err.read().splitlines()[-15:])
        raise SystemExit(f"clean_install: {e}\n--- stderr (last lines)\n{tail}") from None
    finally:
        watchdog.cancel()
        if proc.poll() is None:
            proc.stdin.close()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        err.close()


def text_of(result: dict) -> str:
    return " ".join(c.get("text", "") for c in result.get("content", []))


def first_run(replies: list[dict]) -> list[str]:
    """What the first run said, as lines to print; raises SystemExit when a new user would be stuck. replies:
    initialize, tools/list, list_boards on nothing, set_search, list_boards."""
    info, listed, empty, saved, after = replies
    tools = [t["name"] for t in listed.get("tools", [])]
    if not tools:
        raise SystemExit("clean_install: the server started but lists no tools")
    out = [f"started: {info.get('serverInfo', {}).get('name')} {info.get('serverInfo', {}).get('version')}, "
           f"{len(tools)} tools"]
    if not empty.get("isError") or "no watchlist yet" not in text_of(empty):
        raise SystemExit(f"clean_install: a first run didn't say there's no watchlist yet: {text_of(empty)[:300]}")
    out.append("first run: says there's no watchlist yet, and what to ask for")
    if not saved:
        out.append("set_search: not in this release")
    elif saved.get("isError") or after.get("isError") or "registered nurse" not in text_of(after):
        raise SystemExit(f"clean_install: a first search didn't save: {text_of(saved)[:300]} {text_of(after)[:300]}")
    else:
        out.append("set_search: a first search saved and read back")
    return out


# --walk: what a new user's first conversation asks next, on a real public board (the network is needed)
WALK = [("set_search", {"titles": ["engineer"], "locations": ["remote"]}), ("find_board", {"company": "Duolingo"}),
        ("add_board", {"entry": "greenhouse:duolingo"}), ("fetch_jobs", {}), ("get_digest", {"limit": 3})]


def walk_lines(replies: list[dict], calls: list[tuple[str, dict]] = WALK, width: int = 240) -> list[str]:
    """One line per --walk call: its name, ok / ERROR / not in this release, and the start of what it said."""
    out = []
    for (name, _), reply in zip(calls, replies, strict=True):
        said = " ".join(text_of(reply).split())
        state = "not in this release" if not reply else "ERROR" if reply.get("isError") else "ok"
        out.append(f"{name}: {state}" + (f": {said[:width]}" if said else ""))
    return out


def run(cmd: list[str], env: dict[str, str] | None = None) -> None:
    done = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if done.returncode:
        tail = "\n".join((done.stdout + done.stderr).splitlines()[-20:])
        raise SystemExit(f"clean_install: {' '.join(cmd[:3])} failed\n{tail}")


def install(bundle: Path, work: Path, uv: str, from_checkout: bool, walk: bool = False) -> list[str]:
    ext, home, bin_dir = work / "extension", work / "home", work / "bin"
    for d in (ext, home, bin_dir):
        d.mkdir()
    with zipfile.ZipFile(bundle) as z:
        z.extractall(ext)
    (bin_dir / Path(uv).name).symlink_to(uv)
    build = []
    if from_checkout:
        run([uv, "build", "--wheel", "--quiet", "-o", str(work / "wheel"), str(ROOT)])
        wheel = next((work / "wheel").glob("*.whl"))
        pyproject = ext / "pyproject.toml"
        pyproject.write_text(point_at(pyproject.read_text(), wheel))
    else:
        build = ["--no-build"]  # a fresh machine has no compiler: every dependency must come ready-built
    env = clean_env(home, bin_dir)
    command = str(bin_dir / Path(uv).name)
    began = time.monotonic()
    run([command, "sync", "--directory", str(ext), *build], env)
    synced = time.monotonic() - began
    began = time.monotonic()
    replies = session([command, "run", "--directory", str(ext), "server.py"], env,
                      [("list_boards", {}), ("set_search", SEARCH), ("list_boards", {}), *(WALK if walk else [])])
    return [f"installed with an empty home, cache and PATH in {synced:.0f}s (a Python downloaded by uv)",
            *first_run(replies[:5]), *(walk_lines(replies[5:]) if walk else []),
            f"started and answered in {time.monotonic() - began:.1f}s"]


def check_platforms(bundle: Path, work: Path, uv: str, platforms: tuple[str, ...] = PLATFORMS) -> list[str]:
    with zipfile.ZipFile(bundle) as z:
        pyproject = z.read("pyproject.toml").decode()
    floor = re.search(r'requires-python\s*=\s*">=(\d+\.\d+)"', pyproject).group(1)
    req = work / "pyproject.toml"
    req.write_text(pyproject)
    out = []
    for platform in platforms:
        for python in (floor, "3.13", "3.14"):
            done = subprocess.run([uv, "pip", "compile", "--quiet", "--no-header", "--only-binary", ":all:",
                                   "--python-platform", platform, "--python-version", python, str(req),
                                   "-o", str(work / "lock.txt")], capture_output=True, text=True)
            why = next((line.strip() for line in done.stderr.splitlines() if "usable wheels" in line), "")
            out.append(f"{platform}, Python {python}: " + ("every dependency has a wheel" if not done.returncode
                                                          else f"needs a build: {why or done.stderr.strip()[:300]}"))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bundle", nargs="?", type=Path, help="the .mcpb (default: the newest in dist/)")
    ap.add_argument("--from-checkout", action="store_true",
                    help="build this checkout's jobwatch and run that in the bundle, to try changes before a release")
    ap.add_argument("--walk", action="store_true",
                    help="then a first conversation's next calls: a search, find and add a public board, fetch, digest")
    ap.add_argument("--platforms", action="store_true",
                    help="also check that every dependency has a wheel for Windows, macOS and Linux")
    args = ap.parse_args(argv)
    uv = shutil.which("uv")
    if not uv:
        raise SystemExit("clean_install: needs uv (https://docs.astral.sh/uv/)")
    bundle = (args.bundle or newest_bundle(ROOT / "dist")).resolve()
    print(f"bundle: {bundle.name} ({bundle.stat().st_size // 1024} kB)")
    with tempfile.TemporaryDirectory() as tmp:
        for line in install(bundle, Path(tmp), uv, args.from_checkout, args.walk):
            print(line)
        if args.platforms:
            for line in check_platforms(bundle, Path(tmp), uv):
                print(line)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
