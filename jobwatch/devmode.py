"""Dev: a second page (jobwatch-dev.localhost:8888) for trying a change, on a copy of the data, with nothing going out.

`jobwatch dev` starts it (or restarts it: that is always fine) as the launchd job DEV_LABEL, from the main checkout or
any worktree given with `--tree`, so a change is looked at without restarting the page you use (prod, deploy.py).

What keeps it apart from the real data:

- A SNAPSHOT, made the first time and again on `--refresh-data`, in home() (~/.local/share/jobwatch-dev): the store
  copied with SQLite's own backup, the small files beside it (what you sent with applications, letters, the resume),
  the watchlist with its `state:` and `cache:` pointed into the snapshot, and the files the watchlist names next to it
  (stories, connections, the profile and its guardrails, prep sheets without their videos). Settings saved on dev
  change the copy.
- The dev process refuses to start pointed at the real store's folder or watchlist (check_isolated), and sets
  store.PROD_STATE_ENV so no Store in it opens a file there, whatever its watchlist is edited to say.
- No background work: no fit scoring, no scheduled board checks or mail reading, no Reminders sync, no pay or logo
  look-ups. And offline(): every connection off this computer is refused (loopback, like the local model, is
  allowed), and so are the programs that reach accounts or the screen (osascript drives Reminders and notifications,
  `security` reads the keychain, agy and claude spend quota). `--online` lifts that for a test that needs it.
- resume-kit: when the watchlist is kept in its content folder, its versions and confirmed keywords are copied too and
  RESUME_KIT_CONTENT points at the copy, so Prepare and the keyword pass can draft, build and add keywords on dev
  without changing the real ones; offline, only its local commands run (KIT_COMMANDS: never `score`).
- Nothing is shown from it either, even where osascript is allowed (`--online`): every notification and Reminders
  write checks copymark.reason(), which says "this is dev mode" while store.PROD_STATE_ENV is set, and prints what
  it would have shown. The dev store is itself a marked copy (timing.copy_store), as is every copy jobwatch makes.
"""

from __future__ import annotations

import ipaddress
import json
import os
import plistlib
import re
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from . import DEV_HOST
from .store import PROD_STATE_ENV

DEV_LABEL = "io.github.jobwatch.ui-dev"
DEV_PORT = 8888
HOME_ENV = "JOBWATCH_DEV_HOME"
SNAPSHOT = "snapshot.json"
SKIP_BESIDE = ("extension-token",)  # the extension's own key: dev makes its own
BIG = 200 * 1024 * 1024             # a file beside the store bigger than this isn't copied (old copies of the store)
SHEET_FILE_MAX = 5 * 1024 * 1024    # prep sheets are copied without their videos
# Programs dev may start: local ones that reach no account (git for the page's version, the PDF reader, sysctl and
# defaults for the Mac's memory and theme, ffmpeg for drill videos) and this Python itself.
ALLOWED_PROGRAMS = frozenset({"git", "sysctl", "defaults", "pdftotext", "ffmpeg", "ffprobe", "uname", "sw_vers"})
# resume-kit's own files beside a watchlist kept in its content folder: copied too, and RESUME_KIT_CONTENT points
# resume-kit at the copy, so tailoring on dev (a draft, a build, a confirmed keyword) never changes the real ones
KIT_FILES = ("variants", "postings", "terms.yaml")
# the resume-kit commands dev may then start: local ones that read and write only that copy. Never `score` (it
# spends a scoring model's quota) or one given its own --content.
KIT_COMMANDS = frozenset({"list", "show", "draft", "build", "check", "terms", "plan-terms", "add-term",
                          "auto-terms"})


class DevError(RuntimeError):
    pass


class Blocked(PermissionError):
    """What dev raises for a connection or a program it keeps off (an OSError, so callers handle it as one)."""


def home() -> Path:
    return Path(os.environ.get(HOME_ENV) or Path.home() / ".local" / "share" / "jobwatch-dev").expanduser()


def _inside(path: Path, folder: Path) -> bool:
    return path.expanduser().resolve().is_relative_to(folder.expanduser().resolve())


# ---- the snapshot

@dataclass
class Snapshot:
    config: Path        # the dev watchlist
    state: Path         # the dev store
    prod_config: Path   # what it was copied from
    prod_state: Path
    taken: str          # when (ISO)

    @property
    def taken_day(self) -> str:
        try:
            return datetime.fromisoformat(self.taken).astimezone().strftime("%b %-d, %-I:%M %p")
        except ValueError:
            return self.taken


def load_snapshot(where: Path | None = None) -> Snapshot:
    where = where or home()
    try:
        d = json.loads((where / SNAPSHOT).read_text(encoding="utf-8"))
        return Snapshot(Path(d["config"]), Path(d["state"]), Path(d["prod_config"]), Path(d["prod_state"]), d["taken"])
    except (OSError, ValueError, KeyError, TypeError):
        raise DevError(f"no snapshot in {where}: `jobwatch dev --refresh-data` makes one") from None


def check_isolated(dev_config: Path, prod_config: Path, prod_state: Path) -> Path:
    """Refuse a dev watchlist that is the real one, or whose store is in the real store's folder; the dev store."""
    from . import config

    if dev_config.expanduser().resolve() == prod_config.expanduser().resolve():
        raise DevError(f"dev is pointed at the real watchlist ({prod_config}): it runs on a copy "
                       "(`jobwatch dev --refresh-data`)")
    state = Path(config.load(dev_config).state).expanduser()
    if _inside(state, prod_state.parent):
        raise DevError(f"dev is pointed at the real store ({state}): it runs on a copy (`jobwatch dev --refresh-data`)")
    return state


def rewrite_watchlist(text: str, state: Path, cache: Path) -> str:
    """The watchlist with its own top-level state: and cache: lines (if any) replaced by the snapshot's."""
    kept = [line for line in text.splitlines() if not re.match(r"(state|cache)\s*:", line)]
    head = "\n".join(kept).rstrip("\n")
    return head + ("\n\n# jobwatch dev: this is a copy; its store and cache are the snapshot's\n"
                   f"state: {json.dumps(str(state))}\ncache: {json.dumps(str(cache))}\n")


def _sidecars(cfg, base: Path) -> list[Path]:
    """The files the watchlist names next to it (copied with it, so its relative paths still work on dev)."""
    from .contacts import TIES_FILE

    # the profile's guardrails too: scoring.context never sends a fact they forbid (see scorecontext.py); and the
    # answers file, so dev flags the same must-haves you'd answer No to (knockout.py)
    named = [cfg.stories, cfg.connections, cfg.resume, getattr(cfg.prep, "sheets", None), base / "profile.yaml",
             base / "guardrails.yaml", base / "answers.yaml"]
    if (base / "profile.yaml").is_file():  # resume-kit's content folder: its versions and confirmed keywords
        named += [base / name for name in KIT_FILES]
    if cfg.connections:
        named.append(Path(cfg.connections).parent / TIES_FILE)
    return [Path(p) for p in named if p and Path(p).exists() and _inside(Path(p), base)]


def _small(limit: int):
    def ignore(folder, names):
        return [n for n in names if (p := Path(folder) / n).is_file() and p.stat().st_size > limit]
    return ignore


def snapshot(prod_config: Path, where: Path | None = None, now: datetime | None = None,
             say: Callable[[str], None] = print) -> Snapshot:
    """Copy the real watchlist and store into `where` (replacing an older snapshot there)."""
    from . import config
    from .timing import copy_store

    where = (where or home()).expanduser().resolve()
    prod_config = prod_config.expanduser().resolve()
    cfg = config.load(prod_config)
    prod_state = Path(cfg.state).expanduser().resolve()
    for a, b in ((where, prod_state.parent), (prod_state.parent, where), (prod_config, where)):
        if _inside(a, b):
            raise DevError(f"the dev folder ({where}) and the real data ({prod_state.parent}, {prod_config}) "
                           "must be apart: set $JOBWATCH_DEV_HOME to another folder")
    watch, state_dir, cache = where / "watchlist", where / "state", where / "cache"
    for d in (watch, state_dir):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    cache.mkdir(parents=True, exist_ok=True)
    state = state_dir / prod_state.name
    if prod_state.is_file():
        copy_store(prod_state, state)
    copied = 0
    if prod_state.parent.is_dir():
        for p in prod_state.parent.iterdir():
            if p.name.startswith(prod_state.name) or p.name in SKIP_BESIDE:
                continue
            if p.is_dir():
                shutil.copytree(p, state_dir / p.name, ignore=_small(BIG))
            elif p.stat().st_size <= BIG:
                shutil.copy2(p, state_dir / p.name)
            copied += 1
    base = prod_config.parent
    for p in _sidecars(cfg, base):
        dest = watch / p.resolve().relative_to(base.resolve())
        dest.parent.mkdir(parents=True, exist_ok=True)
        if p.is_dir():
            shutil.copytree(p, dest, ignore=_small(SHEET_FILE_MAX), dirs_exist_ok=True)
        else:
            shutil.copy2(p, dest)
    dev_config = watch / prod_config.name
    dev_config.write_text(rewrite_watchlist(prod_config.read_text(encoding="utf-8"), state, cache), encoding="utf-8")
    taken = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    snap = Snapshot(dev_config, state, prod_config, prod_state, taken)
    (where / SNAPSHOT).write_text(json.dumps({k: str(v) for k, v in snap.__dict__.items()}, indent=2) + "\n",
                                  encoding="utf-8")
    check_isolated(dev_config, prod_config, prod_state)
    size = state.stat().st_size if state.exists() else 0
    say(f"snapshot taken: the store ({size / 1e6:.0f} MB) and {copied} files beside it, in {where}")
    return snap


# ---- nothing going out

def _loopback(address) -> bool:
    host = address[0] if isinstance(address, tuple) else address
    host = str(host).strip("[]")
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        pass
    try:
        return all(ipaddress.ip_address(ai[4][0].split("%")[0]).is_loopback for ai in socket.getaddrinfo(host, None))
    except (OSError, ValueError):
        return False


def offline(allowed: frozenset[str] = ALLOWED_PROGRAMS, kit: bool = False, only_port: int | None = None
            ) -> Callable[[], None]:
    """Refuse every connection off this computer and every program outside `allowed`, process-wide; undo with the
    function returned. `kit`: resume-kit's content is the snapshot's copy, so its KIT_COMMANDS may run too.
    only_port (demo mode): a connection to this computer is refused too, the local model's among them, except to
    that port (the page itself)."""
    real_connect, real_connect_ex, real_popen = socket.socket.connect, socket.socket.connect_ex, subprocess.Popen

    def check(sock, address):
        if sock.family not in (socket.AF_INET, socket.AF_INET6):
            return
        if only_port is not None:
            if address[1] != only_port or not _loopback(address):
                raise Blocked("the demo makes no outside calls: it never reaches a model, a board or your accounts")
        elif not _loopback(address):
            raise Blocked(f"jobwatch dev is offline: no connection to {address[0]} (`jobwatch dev --online` allows "
                          "them for a test that needs one)")

    def connect(sock, address):
        check(sock, address)
        return real_connect(sock, address)

    def connect_ex(sock, address):
        check(sock, address)
        return real_connect_ex(sock, address)

    class Guarded(real_popen):
        def __init__(self, args, *a, **kw):
            if isinstance(args, (str, bytes)):  # a shell line: its words
                argv = os.fsdecode(args).split()
            else:
                argv = [os.fsdecode(a) if isinstance(a, (str, bytes, os.PathLike)) else str(a)
                        for a in ([args] if isinstance(args, os.PathLike) else list(args))]
            first = argv[0] if argv else ""
            safe_kit = kit and os.path.basename(first) == "resume" and len(argv) > 1 and argv[1] in KIT_COMMANDS \
                and not any(a == "--content" or a.startswith("--content=") for a in argv)
            if first != sys.executable and os.path.basename(first) not in allowed and not safe_kit:
                raise Blocked(f"jobwatch dev is offline: it doesn't start {os.path.basename(first)} "
                              "(`jobwatch dev --online` does)")
            super().__init__(args, *a, **kw)

    socket.socket.connect, socket.socket.connect_ex, subprocess.Popen = connect, connect_ex, Guarded

    def undo():
        socket.socket.connect, socket.socket.connect_ex, subprocess.Popen = real_connect, real_connect_ex, real_popen
    return undo


def kit_content(snap: Snapshot) -> bool:
    """Point resume-kit (and the profile jobwatch reads) at the snapshot's copy of its content folder, when the
    watchlist was kept in one; whether it was. Without a copy, resume-kit isn't started offline (its real folder)."""
    if not (snap.config.parent / "profile.yaml").is_file():
        return False
    os.environ["RESUME_KIT_CONTENT"] = str(snap.config.parent)
    return True


def note(snap: Snapshot, online: bool) -> str:
    """The dev strip's words."""
    return (f"Dev copy · data from {snap.taken_day} · "
            + ("ONLINE: outbound calls are on" if online
               else "scoring, scheduled checks, mail and outbound calls are off"))


def serve_dev(port: int = DEV_PORT, online: bool = False, where: Path | None = None):
    """What the dev launchd job runs: the page on the snapshot, isolated (see the module's docstring)."""
    from .web import serve

    snap = load_snapshot(where)
    before = os.environ.get(PROD_STATE_ENV)
    os.environ[PROD_STATE_ENV] = str(snap.prod_state.parent)
    try:
        check_isolated(snap.config, snap.prod_config, snap.prod_state)
    except DevError:  # it never started: this process is not a dev page (copymark.reason would say it was)
        if before is None:
            del os.environ[PROD_STATE_ENV]
        else:
            os.environ[PROD_STATE_ENV] = before
        raise
    kit = kit_content(snap)
    if not online:
        offline(kit=kit)
    server = serve(snap.config, port=port, open_browser=False, role="dev", background=False, note=note(snap, online))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


# ---- the launchd job

def plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{DEV_LABEL}.plist"


def log_path() -> Path:
    return Path.home() / "Library" / "Logs" / "jobwatch-ui-dev.log"


def python_for(tree: Path) -> Path:
    """The tree's own virtualenv when it has one, else this Python (with the tree first on its path)."""
    own = tree / ".venv" / "bin" / "python"
    return own if own.exists() else Path(sys.executable)


def definition(tree: Path, port: int = DEV_PORT, online: bool = False, where: Path | None = None) -> dict:
    """The dev job: the tree's code (PYTHONPATH and the working folder are the tree, ahead of any installed
    jobwatch), the snapshot in `where`, restarted if it stops."""
    args = [str(python_for(tree)), "-m", "jobwatch.cli", "dev", "--serve", "--port", str(port)]
    return {
        "Label": DEV_LABEL,
        "ProgramArguments": args + (["--online"] if online else []),
        "WorkingDirectory": str(tree),
        "EnvironmentVariables": {"PYTHONPATH": str(tree), "PYTHONUNBUFFERED": "1", HOME_ENV: str(where or home()),
                                 "PATH": os.environ.get("PATH", os.defpath)},
        "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 10, "Nice": 10, "LowPriorityIO": True,
        "StandardOutPath": str(log_path()), "StandardErrorPath": str(log_path()),
    }


def _launchctl(*args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["launchctl", *args], capture_output=True, text=True)
    except FileNotFoundError:
        return subprocess.CompletedProcess(["launchctl"], 127, "", "launchctl: command not found")


def _domain() -> str:
    return f"gui/{os.getuid()}"


def stop() -> bool:
    """Stop the dev job and remove it; False when it wasn't there."""
    _launchctl("bootout", f"{_domain()}/{DEV_LABEL}")
    _gone()
    if not plist_path().exists():
        return False
    plist_path().unlink()
    return True


def _gone(seconds: float = 15):
    deadline = time.monotonic() + seconds
    while _launchctl("print", f"{_domain()}/{DEV_LABEL}").returncode == 0 and time.monotonic() < deadline:
        time.sleep(0.2)


def start(tree: Path, port: int = DEV_PORT, online: bool = False, where: Path | None = None):
    """Write the dev job for `tree` and (re)start it."""
    if sys.platform != "darwin":
        raise DevError("`jobwatch dev` runs the dev page as a launchd job (macOS); elsewhere run "
                       "`jobwatch dev --serve` in a terminal")
    _launchctl("bootout", f"{_domain()}/{DEV_LABEL}")
    _gone()
    path = plist_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    log_path().parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(plistlib.dumps(definition(tree, port, online, where)))
    r = _launchctl("bootstrap", _domain(), str(path))
    if r.returncode:
        raise DevError(f"launchctl bootstrap {DEV_LABEL}: {(r.stderr or r.stdout).strip()}")


def installed() -> dict | None:
    try:
        return plistlib.loads(plist_path().read_bytes())
    except (OSError, plistlib.InvalidFileException):
        return None


def url(port: int = DEV_PORT) -> str:
    return f"http://{DEV_HOST}:{port}/"


SHOT_BAND = 96  # px from the top: the dev strip and the header, and none of the data under them


def screenshot(page_url: str, out: Path, width: int = 1280, wait: float = 60) -> list[Path]:
    """Pictures of a running page's top band (the dev strip and the header with its tabs), in light and dark: proof
    the dev page is up and dressed as dev, without the jobs or anything else of yours in the picture. Needs
    Playwright and its Chromium. The files written: `out`, and `out` with -dark before its suffix."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise DevError("a screenshot needs Playwright: pip install 'jobwatch[browser]' && "
                       "python -m playwright install chromium") from None
    out.parent.mkdir(parents=True, exist_ok=True)
    written = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for theme, path in (("light", out), ("dark", out.with_name(f"{out.stem}-dark{out.suffix}"))):
                page = browser.new_page(viewport={"width": width, "height": 720}, color_scheme=theme)
                page.goto(page_url)
                page.wait_for_selector("#tabs button.on", timeout=wait * 1000)  # the page has drawn its first tab
                page.screenshot(path=str(path), clip={"x": 0, "y": 0, "width": width, "height": SHOT_BAND})
                page.close()
                written.append(path)
        finally:
            browser.close()
    return written
