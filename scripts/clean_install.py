#!/usr/bin/env python3
"""Install the Claude Desktop extension as a machine with no developer tools would, and start it.

    scripts/clean_install.py                      # the newest dist/*.mcpb (scripts/build-mcpb makes it)
    scripts/clean_install.py --platforms          # also: every dependency has a ready-built wheel on each system
    scripts/clean_install.py --walk               # also: a search, find and add a public board, fetch, a digest
    scripts/clean_install.py --page               # keep the page open_page started running, to look at it

Claude Desktop brings its own uv for an extension of type "uv": it unpacks the bundle, runs `uv sync`, then
`uv run server.py`. This does the same with an empty home folder, an empty cache, a PATH holding uv alone (no
Python, git or compiler), a Python that uv downloads itself, no building from source and, where the bundle has a
uv.lock, exactly the versions in it. It then makes a first run's calls over stdio: the server lists its tools, says
there's no watchlist yet, and (where the release has it) saves a made-up nurse's search, then open_page starts the
page (on a free port, no browser opened) and it must stop once the server ends. Everything is in a
temporary folder that is removed; your own watchlist is never read. scripts/build-mcpb runs this on what it builds
(its --from-checkout tries unreleased code). Needs uv and the network (PyPI, and the Python uv downloads).
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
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
    system = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR", "LANG")
    keep = {k: v for k, v in base.items() if k.upper() in system}
    return {**keep, "HOME": str(home), "USERPROFILE": str(home), "PATH": str(bin_dir),
            "APPDATA": str(home / "AppData" / "Roaming"), "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "UV_CACHE_DIR": str(home / "uv-cache"), "UV_PYTHON_INSTALL_DIR": str(home / "uv-python"),
            "UV_PYTHON_PREFERENCE": "only-managed", "UV_LINK_MODE": "copy",
            "JOBWATCH_CONFIG": str(home / ".config" / "jobwatch" / "config.yaml")}


def session(cmd: list[str], env: dict[str, str], calls: list[tuple[str, dict]], timeout: float = 120,
            hold=None) -> list[dict]:
    """Start an MCP server over stdio, initialize, list its tools and make `calls` one after another: the replies,
    in order (initialize's, tools/list's, then each call's). A call to a tool the server doesn't list is skipped
    (its reply is {}). hold(replies), when given, runs before the server is closed (--page: look at the page)."""
    err = tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(cmd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True,
                            encoding="utf-8")  # MCP is UTF-8, whatever this system's own encoding is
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
        watchdog.cancel()
        if hold:
            hold(replies)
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


def sync_args(ext: Path) -> list[str]:
    """`uv sync` for the unpacked bundle: no building from source (a fresh machine has no compiler, so every
    dependency must come ready-built), and the lock's versions where the bundle has one (it must still fit)."""
    return ["sync", "--directory", str(ext), "--no-build", *(["--locked"] if (ext / "uv.lock").is_file() else [])]


def python_of(ext: Path) -> str:
    """The version of the Python in the bundle's environment, followed by a space; "" when it doesn't say."""
    cfg = ext / ".venv" / "pyvenv.cfg"
    found = re.search(r"^version_info\s*=\s*(\d+\.\d+\.\d+)", cfg.read_text(), re.M) if cfg.is_file() else None
    return f"{found.group(1)} " if found else ""


def free_port() -> int:
    """A port nothing listens on: the trial's page goes there, never near a page of your own (8765 and up)."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def answers(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
        return True
    except OSError:
        return False


def page_opened(reply: dict, live: bool = True) -> dict:
    """open_page's reply ({} when the release has no open_page); raises SystemExit when it didn't open the page
    (live: and the page must still answer, as it does while the server runs)."""
    if not reply:
        return {}
    if reply.get("isError"):
        raise SystemExit(f"clean_install: open_page failed: {text_of(reply)[:300]}")
    found = reply.get("structuredContent") or json.loads(text_of(reply) or "{}")
    found = found.get("result", found)
    if not found.get("url") or (live and not answers(found.get("port", 0))):
        raise SystemExit(f"clean_install: open_page gave no page that answers: {found}")
    return found


def page_lines(found: dict, stopped: bool) -> list[str]:
    if not found:
        return ["open_page: not in this release"]
    if not stopped:
        raise SystemExit(f"clean_install: the page on port {found['port']} still answers after the server ended")
    return [f"open_page: the page started at {found['url']} and answered",
            "the page stopped when the server ended (its lifeline)"]


def hold_page(replies: list[dict]):
    """--page: say where the page is and keep the server (so the page) running until Ctrl+C."""
    found = page_opened(replies[5]) if len(replies) > 5 else {}
    if not found:
        return
    print(f"The page is at {found['url']} (127.0.0.1:{found['port']}). Ctrl+C ends the server, and so the page.",
          flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


def install(bundle: Path, work: Path, uv: str, walk: bool = False, hold=None) -> list[str]:
    ext, home, bin_dir = work / "extension", work / "home", work / "bin"
    for d in (ext, home, bin_dir):
        d.mkdir()
    with zipfile.ZipFile(bundle) as z:
        z.extractall(ext)
    command = bin_dir / Path(uv).name
    try:
        command.symlink_to(uv)
    except OSError:  # Windows without the right to make links
        shutil.copy2(uv, command)
    # open_page's page: on a free port, with no browser opened
    env = clean_env(home, bin_dir) | {"JOBWATCH_PAGE_PORT": str(free_port()), "JOBWATCH_NO_BROWSER": "1"}
    command = str(command)
    began = time.monotonic()
    run([command, *sync_args(ext)], env)
    synced = time.monotonic() - began
    began = time.monotonic()

    def while_serving(replies: list[dict]):
        # the page is asked for while its server runs: once the server has ended, the page is already stopping
        page_opened(replies[5])
        if hold:
            hold(replies)

    replies = session([command, "run", "--directory", str(ext), "server.py"], env,
                      [("list_boards", {}), ("set_search", SEARCH), ("list_boards", {}), ("open_page", {}),
                       *(WALK if walk else [])], hold=while_serving)
    answered = time.monotonic() - began
    found = page_opened(replies[5], live=False)
    until = time.monotonic() + 15
    while found and answers(found["port"]) and time.monotonic() < until:
        time.sleep(0.2)
    return [f"installed with an empty home, cache and PATH in {synced:.0f}s "
            f"(Python {python_of(ext)}downloaded by uv)",
            *first_run(replies[:5]), *page_lines(found, not (found and answers(found["port"]))),
            *(walk_lines(replies[6:]) if walk else []), f"started and answered in {answered:.1f}s"]


def check_platforms(bundle: Path, work: Path, uv: str, platforms: tuple[str, ...] = PLATFORMS) -> list[str]:
    ext = work / "platforms"
    with zipfile.ZipFile(bundle) as z:
        z.extractall(ext)  # the whole bundle: its pyproject may point at a wheel inside it
    pyproject = (ext / "pyproject.toml").read_text(encoding="utf-8")
    pinned = ext / ".python-version"
    if pinned.is_file():  # the one Python the bundle runs on
        pythons = [pinned.read_text().strip()]
    else:
        pythons = [re.search(r'requires-python\s*=\s*">=(\d+\.\d+)"', pyproject).group(1), "3.13", "3.14"]
    locked = []
    if (ext / "uv.lock").is_file():  # check the versions the bundle installs, not whatever is newest
        name = re.search(r'dependencies\s*=\s*\["([\w-]+)(?:\[[\w,-]+\])?==', pyproject).group(1)  # extras: [score]
        run([uv, "export", "--quiet", "--frozen", "--no-hashes", "--no-emit-project", "--no-emit-package", name,
             "--directory", str(ext), "-o", str(work / "locked.txt")])
        locked = ["--constraints", str(work / "locked.txt")]
    out = []
    for platform in platforms:
        for python in pythons:
            done = subprocess.run([uv, "pip", "compile", "--quiet", "--no-header", "--only-binary", ":all:",
                                   "--python-platform", platform, "--python-version", python, *locked,
                                   str(ext / "pyproject.toml"), "-o", str(work / "lock.txt")],
                                  capture_output=True, text=True)
            why = next((line.strip() for line in done.stderr.splitlines() if "usable wheels" in line), "")
            out.append(f"{platform}, Python {python}: " + ("every dependency has a wheel" if not done.returncode
                                                          else f"needs a build: {why or done.stderr.strip()[:300]}"))
    return out


def gaps(lines: list[str]) -> list[str]:
    """The check_platforms lines for a system the bundle couldn't be installed on."""
    return [line for line in lines if "needs a build" in line]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bundle", nargs="?", type=Path, help="the .mcpb (default: the newest in dist/)")
    ap.add_argument("--walk", action="store_true",
                    help="then a first conversation's next calls: a search, find and add a public board, fetch, digest")
    ap.add_argument("--platforms", action="store_true",
                    help="also check that every dependency has a wheel for Windows, macOS and Linux")
    ap.add_argument("--page", action="store_true",
                    help="keep the page open_page started (in the empty home) running to look at, until Ctrl+C")
    args = ap.parse_args(argv)
    uv = shutil.which("uv")
    if not uv:
        raise SystemExit("clean_install: needs uv (https://docs.astral.sh/uv/)")
    bundle = (args.bundle or newest_bundle(ROOT / "dist")).resolve()
    print(f"bundle: {bundle.name} ({bundle.stat().st_size // 1024} kB)")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for line in install(bundle, Path(tmp), uv, args.walk, hold_page if args.page else None):
            print(line)
        missing = []
        if args.platforms:
            lines = check_platforms(bundle, Path(tmp), uv)
            print("\n".join(lines))
            missing = gaps(lines)
    print(f"FAILED: {len(missing)} system(s) would need a compiler" if missing else "OK")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
