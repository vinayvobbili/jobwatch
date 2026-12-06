#!/usr/bin/env python3
"""jobwatch's real MCP server in a throwaway world, for the plugin eval (scripts/plugin_eval.py starts it).

Every start makes a new data folder under --data-root and seeds it with made-up records (scripts/demo/seed.py).
The home folder, watchlist, state and cache all live there. The job boards are canned, and an audit hook refuses
every network connection, every other program, and every file under the real home folder that isn't this checkout
or Python itself, so no tool can reach a real board, a model server, a keychain, Reminders or the person's records.

    python scripts/plugin_eval_server.py --world seeded --data-root /tmp/eval-data     # speaks MCP over stdio

Worlds: seeded (a job search in progress) and fresh (a first run: no watchlist yet).
"""

from __future__ import annotations

import argparse
import dataclasses
import os
import re
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORLDS = ("seeded", "fresh", "held-1", "held-2", "held-3", "held-4", "held-5")
SECRET = re.compile(r"API_KEY|TOKEN|SECRET|PASSWORD|^JOBWATCH_|^LOCAL_LLM|^ANTHROPIC_|^CLAUDE")
OUTSIDE = ("socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.sendmsg", "subprocess.Popen", "os.system",
           "os.exec", "os.posix_spawn", "os.spawn")
FILES = ("open", "sqlite3.connect", "os.listdir", "os.scandir", "os.remove", "os.rename", "os.mkdir")
NEW_POSTING = ("greenhouse", "acme", "4120")  # on Acme's canned board, not yet in the seeded state


def sandbox_env(data: Path) -> None:
    """Point everything a person's records could be found by at `data`, and drop keys and settings from the shell."""
    for name in [n for n in os.environ if SECRET.search(n)]:
        del os.environ[name]
    home, nothing = data / "home", data / "bin"
    home.mkdir(parents=True, exist_ok=True)
    nothing.mkdir(exist_ok=True)
    os.environ.update(HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                      XDG_DATA_HOME=str(home / ".local" / "share"), XDG_CACHE_HOME=str(home / ".cache"),
                      PATH=str(nothing), JOBWATCH_CACHE=str(data / "cache"),
                      JOBWATCH_CONFIG=str(data / "world" / "jobwatch.yaml"))


def refusal(event: str, args: tuple, private: str, allowed: tuple[str, ...]) -> Exception | None:
    """Why this audited action is refused in the eval, or None. private: the real home folder; allowed: the folders
    under it that stay readable (this checkout, Python)."""
    if event in OUTSIDE:
        return OSError(f"off in the plugin eval: {event} (no network and no other programs)")
    if event in FILES and args and isinstance(args[0], (str, bytes, os.PathLike)):
        path = os.path.realpath(os.fsdecode(args[0]))
        if (path + os.sep).startswith(private) and not (path + os.sep).startswith(allowed):
            return PermissionError(f"off in the plugin eval: {path} is outside its throwaway folder")
    return None


def guard(real_home: Path, data: Path) -> None:
    """Install the refusals for the rest of this process (an audit hook can't be taken off again)."""
    private = os.path.realpath(real_home) + os.sep
    allowed = tuple(os.path.realpath(p) + os.sep for p in (ROOT, data, sys.prefix, sys.base_prefix))

    def hook(event: str, args: tuple) -> None:
        if event in OUTSIDE or event in FILES:
            if why := refusal(event, args, private, allowed):
                raise why

    sys.addaudithook(hook)


def canned_boards() -> None:
    """The seeded companies' boards answer from the demo's made-up postings (plus one new one at Acme); every other
    board, and every web page, is not found."""
    import seed

    from jobwatch import sources

    boards = {k: list(v) for k, v in seed.BOARDS.items()}
    source, board, new_id = NEW_POSTING
    boards[(source, board)].append(seed.job(source, board, "Acme", new_id, "Senior AI Platform Engineer",
                                            ["Remote, United States"], 196000, 240000, 0, seed.AGENTS))

    def fetch(source: str, board: str, *args, **kwargs):
        if (source, board) not in boards:
            raise sources.NotFound(f"{source}:{board}: no such board")
        return [dataclasses.replace(job) for job in boards[(source, board)]]

    def read(url: str, *args, **kwargs):
        raise sources.NotFound(f"{url}: HTTP 404")

    sources.fetch, sources._read = fetch, read


def build_world(world: str, folder: Path) -> None:
    """Write the world's records into `folder`. fresh: nothing, so the first add_board creates the watchlist."""
    if world == "fresh":
        folder.mkdir(parents=True, exist_ok=True)
        return
    import seed

    from jobwatch import config, dupes
    from jobwatch.store import Store

    watchlist = seed.seed(folder, more=True)
    store = Store(config.load(watchlist).state)
    try:  # the same opening as Globex's board posting, applied to through a link of its own
        job = store.add("Globex", "Data Platform Engineer", "https://careers.example.com/globex/dpe", "applied",
                        applied=(date.today() - timedelta(days=8)).isoformat(), location="Remote, United States")
        dupes.record(store, [job])
        if world.startswith("held-"):
            import plugin_eval_worlds

            plugin_eval_worlds.apply_held(world, store)
    finally:
        store.close()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--world", choices=WORLDS, default="seeded")
    parser.add_argument("--data-root", type=Path, required=True, help="where each start makes its data folder")
    args = parser.parse_args(argv)
    real_home = Path.home()
    args.data_root.mkdir(parents=True, exist_ok=True)
    data = Path(tempfile.mkdtemp(prefix=f"{args.world}-", dir=args.data_root))
    sandbox_env(data)
    sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "scripts" / "demo")]
    from jobwatch import mcp_server  # after sandbox_env: some default folders are read at import

    guard(real_home, data)
    canned_boards()
    build_world(args.world, data / "world")
    mcp_server.main()


if __name__ == "__main__":
    main()
