#!/usr/bin/env python3
"""Cut a release: bump the version everywhere, run the checks, commit, tag, push, and wait for it to land.

    scripts/release.py 0.2.3 -m "what's in it"      # commits "<name> 0.2.3 — what's in it", tags v0.2.3
    scripts/release.py 0.2.3 --dry-run              # shows the bump and stops
    scripts/release.py 1.4.0 --root ../other-pkg    # releases another project with this copy
    scripts/release.py 0.2.3 --pinned --root ../wt   # releases the checked-out commit though main has moved on

The tag triggers the Release workflow (PyPI). The version is bumped in pyproject.toml, the package's
``__version__`` and, when there is one, server.json (the MCP Registry entry), whose own workflow runs after
the release, and the Claude plugin and desktop extension (plugin/, desktop/) with their pins on the package.
After pushing, it polls PyPI (and the registry) until the new version shows up. Then a project with
scripts/directory-branch has it run on the tag (unless its own workflow does that), which is how the release
reaches the Claude plugin directory; a failed run exits non-zero and leaves the release published.

A first release can give the version the files already declare: when its tag doesn't exist yet, it goes out as
it is, tagged without a bump commit.

It refuses to run off main, with uncommitted changes, behind origin, or when the tag already exists.
With ``--pinned`` the release is cut from the checked-out commit (the last one CI passed, say, while others keep
pushing): it must be in origin/main's history, on any branch or none. The tag is pushed from there and then merged
into main, so main carries the new version and has the tag in its history.
Standard library only, so the same file works in any of these packages.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.compile(r"^\d+\.\d+\.\d+$")
PYPI = "https://pypi.org/pypi/{name}/json"
REGISTRY = "https://registry.modelcontextprotocol.io/v0.1/servers?search={name}"


def project_name(root: Path) -> str:
    m = re.search(r'^name = "([^"]+)"', (root / "pyproject.toml").read_text(), re.M)
    if not m:
        raise SystemExit("release: no name in pyproject.toml")
    return m.group(1)


LITERAL = re.compile(r'^__version__ = "([^"]+)"', re.M)  # a version written out, not read from metadata


def static_version(root: Path) -> str | None:
    m = re.search(r'^version = "([^"]+)"', (root / "pyproject.toml").read_text(), re.M)
    return m.group(1) if m else None


def hatch_version_file(root: Path) -> Path | None:
    """The file a Hatch project reads its version from (`[tool.hatch.version] path = ...`), if it does."""
    m = re.search(r'^\[tool\.hatch\.version\]\s*\npath = "([^"]+)"', (root / "pyproject.toml").read_text(), re.M)
    return root / m.group(1) if m else None


def current_version(root: Path) -> str:
    """pyproject.toml's version, or, when it's dynamic, the one in the file Hatch reads it from."""
    if v := static_version(root):
        return v
    path = hatch_version_file(root)
    m = LITERAL.search(path.read_text()) if path and path.exists() else None
    if not m:
        raise SystemExit("release: no version in pyproject.toml, nor a [tool.hatch.version] file declaring one")
    return m.group(1)


def version_files(root: Path, name: str) -> list[Path]:
    """Every file that writes the version out: pyproject.toml (unless it's dynamic), the file Hatch reads it
    from, the package's __init__.py (flat or src layout), and server.json if there is one. An __init__.py that
    reads its version from the installed metadata has nothing to bump and is left alone."""
    files = [root / "pyproject.toml"] if static_version(root) else []
    package = name.replace("-", "_")
    for init in (hatch_version_file(root), root / package / "__init__.py", root / "src" / package / "__init__.py"):
        if init and init.exists() and init not in files and LITERAL.search(init.read_text()):
            files.append(init)
    if (root / "server.json").exists():
        files.append(root / "server.json")
    files += [p for p in (root / f for f in CLAUDE_FILES + AGENT_FILES + EXTENSION_FILES) if p.exists()]
    return files


# The Claude plugin (its manifest, the server it runs pinned to the release, and the environment its lock comes
# from) and the Claude Desktop extension (its manifest, and the environment that pins the release), when the
# package ships them.
CLAUDE_FILES = ("plugin/.claude-plugin/plugin.json", "plugin/.mcp.json", "plugin/pyproject.toml",
                "desktop/manifest.json", "desktop/pyproject.toml")
# The same plugin as other agents read it (Codex and Copilot CLI, Antigravity, Gemini CLI), when the package has it
AGENT_FILES = ("plugin/plugin.json", "plugin/mcp.json", "plugin/mcp_config.json", "gemini-extension.json",
               ".antigravity-plugin/plugin.json", "mcp_config.json")
# A browser extension shipped with the package: its store zip carries the release's version (jobwatch's and
# attestq's package.py refuse a manifest that differs from the package).
EXTENSION_FILES = ("chrome-extension/manifest.json",)


def bump(text: str, path: Path, old: str, new: str, name: str = "") -> str:
    """Replace ``old`` with ``new`` where the file declares its version; fail if nothing changed. An
    ``__version__`` that had drifted from the release version is set to the new one too (see `drift`).
    A pin on the package itself (``jobwatch==0.6.0`` or ``jobwatch[mcp]==0.6.0``, in the plugin's server
    command or the desktop extension's dependencies) moves with it."""
    if path.name == "pyproject.toml":
        pattern, repl = rf'^version = "{re.escape(old)}"', f'version = "{new}"'
    elif is_extension(path):  # it may have moved on its own since the last release (store submissions)
        pattern, repl = EXTENSION_VERSION.pattern, f'"version": "{new}"'
    elif path.suffix == ".json":
        pattern, repl = rf'"version": "{re.escape(old)}"', f'"version": "{new}"'
    else:
        pattern, repl = LITERAL.pattern, f'__version__ = "{new}"'
    out, n = re.subn(pattern, repl, text, flags=re.M)
    pins = 0
    if name:
        out, pins = re.subn(rf'(\b{re.escape(name)}(?:\[[\w,-]+\])?)=={re.escape(old)}\b', rf"\g<1>=={new}", out)
    if not (n or pins):
        raise SystemExit(f"release: {path.name} doesn't declare version {old}")
    return out


EXTENSION_VERSION = re.compile(r'"version": "(\d+\.\d+\.\d+)"')


def is_extension(path: Path) -> bool:
    return any(path.as_posix().endswith(f"/{f}") for f in EXTENSION_FILES)


STORE_NOTES = "chrome-extension/CHROMEWEBSTORE.md"


def store_notes(root: Path, manifest: Path, new: str) -> tuple[Path, str] | None:
    """The store notes with the version they are prepared for moved up with the extension's manifest, so the notes
    keep naming the zip that is built (a test reads both). None when there are no notes or they name another version."""
    notes = root / STORE_NOTES
    if manifest != root / EXTENSION_FILES[0] or not notes.exists():
        return None
    old = EXTENSION_VERSION.search(manifest.read_text()).group(1)
    text = notes.read_text()
    out = text.replace(f"Paste blocks for {old}", f"Paste blocks for {new}")
    out = out.replace(f"dist/jobwatch-extension-{old}.zip", f"dist/jobwatch-extension-{new}.zip")
    return (notes, out) if out != text else None


def extension_ahead(root: Path, path: Path, version: str) -> str | None:
    """The version of the browser extension's manifest at `path`, when it is already at `version` or past it: the
    store review takes days, so the extension is submitted at the next release's version (and its fixes at later ones)
    before the release is cut, and the release leaves it be."""
    if path not in [root / f for f in EXTENSION_FILES]:
        return None
    m = EXTENSION_VERSION.search(path.read_text())
    if not m or tuple(map(int, m.group(1).split("."))) < tuple(map(int, version.split("."))):
        return None
    return m.group(1)


def drift(files: list[Path], old: str) -> list[str]:
    """Files whose ``__version__`` says something other than the current release, which this release fixes."""
    out = []
    for f in files:
        m = LITERAL.search(f.read_text()) if f.suffix == ".py" else None
        if m and m.group(1) != old:
            out.append(f"{f.name} said {m.group(1)}, not {old}")
    return out


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def tagged(root: Path, tag: str) -> bool:
    """Whether ``tag`` exists; outside a git repository nothing can be released, so it counts as taken."""
    try:
        return bool(git(root, "tag", "--list", tag))
    except (subprocess.CalledProcessError, FileNotFoundError):
        return True


def preflight(root: Path, tag: str, pinned: bool = False) -> None:
    if not pinned and git(root, "branch", "--show-current") != "main":
        raise SystemExit("release: switch to main first")
    if git(root, "status", "--porcelain"):
        raise SystemExit("release: commit or stash your changes first")
    git(root, "fetch", "--quiet", "origin", "main", "--tags")
    if pinned:
        if git(root, "rev-list", "origin/main..HEAD"):
            raise SystemExit("release: --pinned releases a commit that is already on origin/main; this one isn't")
    elif git(root, "rev-list", "HEAD..origin/main"):
        raise SystemExit("release: main is behind origin; pull first")
    if git(root, "tag", "--list", tag):
        raise SystemExit(f"release: {tag} already exists")


def merge_back(root: Path, tag: str, tries: int = 3) -> None:
    """Merge a pinned release's tag into origin/main and push it, starting over when another push got in first.
    A merge, not a rebase: the tagged commit itself has to be in main's history."""
    start = git(root, "branch", "--show-current") or git(root, "rev-parse", "HEAD")
    try:
        for attempt in range(1, tries + 1):
            git(root, "fetch", "--quiet", "origin", "main")
            git(root, "switch", "--quiet", "--detach", "origin/main")
            git(root, "merge", "--quiet", "--no-ff", "-m", f"Merge release {tag} into main", tag)
            if not subprocess.run(["git", "push", "--quiet", "origin", "HEAD:main"], cwd=root, check=False).returncode:
                print(f"Merged {tag} into main.")
                return
            print(f"release: the push of the merge was refused (try {attempt} of {tries})", file=sys.stderr)
    finally:
        subprocess.run(["git", "checkout", "--quiet", start], cwd=root, check=False)
    raise SystemExit(f"release: {tag} is pushed, but main doesn't have it yet; merge it into main and push")


# A project's own script that writes files derived from the version (taxtrace's installs for other agents); its
# checks fail while they are out of date, so it runs between the bump and the checks.
GENERATOR = "scripts/agent_manifests.py"


def regenerate(root: Path) -> list[str]:
    """Run the project's generator, if it has one, and name the other tracked files it rewrote."""
    if not (root / GENERATOR).exists():
        return []
    bumped = set(git(root, "ls-files", "--modified").splitlines())
    subprocess.run([sys.executable, str(root / GENERATOR)], cwd=root, check=True)
    return [f for f in git(root, "ls-files", "--modified").splitlines() if f not in bumped]


def run_checks(root: Path) -> None:
    """The project's scripts/check, or else its tests with its own virtualenv's Python (another project's
    dependencies aren't installed in the Python running this script)."""
    check, venv = root / "scripts" / "check", root / ".venv" / "bin" / "python"
    python = str(venv) if venv.exists() else sys.executable
    cmd = [str(check)] if check.exists() else [python, "-m", "pytest", "-q"]
    print("== checks:", " ".join(cmd))
    subprocess.run(cmd, cwd=root, check=True)


def fetch_json(url: str):
    """GET a JSON document. A Python without root certificates (python.org's macOS build until its "Install
    Certificates" step is run) can't verify any HTTPS site, so then it's fetched with curl, which uses the
    system's certificates."""
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return json.load(r)
    except urllib.error.URLError as e:
        if not isinstance(e.reason, ssl.SSLCertVerificationError) or not shutil.which("curl"):
            raise
    out = subprocess.run(["curl", "-fsSL", "--max-time", "20", url], capture_output=True, text=True, check=False)
    if out.returncode:
        raise OSError(f"curl {url}: {out.stderr.strip() or f'exit {out.returncode}'}")
    return json.loads(out.stdout)


def published(name: str, version: str, registry_name: str | None) -> dict[str, bool | str]:
    """Which of PyPI (and the MCP Registry) already show ``version``: True, False, or why it couldn't be
    checked. A network error isn't "not yet": saying so keeps a broken check from looking like a slow release."""
    seen: dict[str, bool | str] = {}
    try:
        seen["PyPI"] = version in fetch_json(PYPI.format(name=name))["releases"]
    except urllib.error.HTTPError as e:
        seen["PyPI"] = False if e.code == 404 else f"can't check: HTTP {e.code}"  # 404: the first release
    except OSError as e:
        seen["PyPI"] = f"can't check: {e}"
    if registry_name:
        try:
            # Search by the part after the slash: a search with the full name (io.github.x/y) hangs.
            servers = fetch_json(REGISTRY.format(name=registry_name.rsplit("/", 1)[-1]))["servers"]
            seen["MCP Registry"] = any(s["server"]["name"] == registry_name and s["server"]["version"] == version
                                       for s in servers)
        except OSError as e:
            seen["MCP Registry"] = f"can't check: {e}"
    return seen


def status(root: Path) -> str:
    """Where a package stands before a release: the version its files declare, PyPI's latest, the last tag and
    how long ago it was, and the commits since (what would go out). /release's first step reads this."""
    name, files = project_name(root), current_version(root)
    try:
        pypi = fetch_json(PYPI.format(name=name))["info"]["version"]
    except urllib.error.HTTPError as e:
        pypi = "not on PyPI" if e.code == 404 else f"can't check: HTTP {e.code}"
    except OSError as e:
        pypi = f"can't check: {e}"
    try:
        tag = git(root, "describe", "--tags", "--abbrev=0")
    except subprocess.CalledProcessError:
        return f"{name}: files say {files}; PyPI has {pypi}; never tagged"
    when = git(root, "log", "-1", "--format=%cs", tag)
    days = (time.time() - int(git(root, "log", "-1", "--format=%ct", tag))) // 86400
    since = [line for line in git(root, "log", "--oneline", f"{tag}..HEAD").splitlines() if line]
    lines = [f"{name}: files say {files}; PyPI has {pypi}; last tag {tag} on {when} ({days:.0f} days ago); "
             f"{len(since)} commit(s) since"]
    return "\n".join(lines + [f"  {line}" for line in since])


def _shown(v: bool | str) -> str:
    return "yes" if v is True else "not yet" if v is False else v


def wait_for(name: str, version: str, registry_name: str | None, timeout: float = 900, every: float = 20) -> bool:
    deadline = time.monotonic() + timeout
    while True:
        seen = published(name, version, registry_name)
        print("   " + ", ".join(f"{k}: {_shown(v)}" for k, v in seen.items()))
        if all(v is True for v in seen.values()):
            return True
        if time.monotonic() > deadline:
            return False
        time.sleep(every)


# A project's own script that rebuilds the `directory` branch, which the Claude plugin directory reads in place of
# main: without a run of it, a release never reaches the directory's listing.
DIRECTORY = "scripts/directory-branch"


def workflow_moves_directory(root: Path) -> str | None:
    """The workflow that runs the project's directory script itself (jobwatch's release workflow does, once PyPI
    has the release), so a second run from here would only race it."""
    for workflow in sorted((root / ".github" / "workflows").glob("*.yml")):
        if any(DIRECTORY in line and not line.lstrip().startswith("#") for line in workflow.read_text().splitlines()):
            return workflow.name
    return None


def update_directory(root: Path, tag: str, released: bool) -> int:
    """Rebuild the `directory` branch from the release's tag, if the project has one and no workflow does it.
    With ``released`` False (publishing not confirmed) it only says how to. The exit code for the release."""
    if not (root / DIRECTORY).exists():
        return 0
    if workflow := workflow_moves_directory(root):
        print(f"Claude directory: {workflow} rebuilds the directory branch; nothing to do here.")
        return 0
    again = f"cd {root} && {DIRECTORY} {tag}"
    if not released:
        print(f"Claude directory: not updated. Once {tag} is published, run:  {again}")
        return 0
    print(f"== updating the Claude directory's branch from {tag}", flush=True)
    try:
        subprocess.run([str(root / DIRECTORY), tag], cwd=root, check=True)
    except (subprocess.CalledProcessError, OSError) as e:
        print(f"release: {tag} IS released, but the Claude directory's branch was not updated ({e}).\n"
              f"Fix that and run:  {again}", file=sys.stderr)
        return 1
    print("Claude directory: branch updated.")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("version", nargs="?", help="the new version, e.g. 0.2.3")
    ap.add_argument("--status", action="store_true",
                    help="show the files' version, PyPI's, the last tag and the commits since; change nothing")
    ap.add_argument("-m", "--summary", default="", help="what's in it, for the commit message")
    ap.add_argument("--body", default="", help="extra commit message paragraph(s), e.g. trailers")
    ap.add_argument("--dry-run", action="store_true", help="show the bump, change nothing")
    ap.add_argument("--pinned", action="store_true",
                    help="release the checked-out commit of origin/main's history, then merge the tag into main")
    ap.add_argument("--no-wait", action="store_true", help="push and exit without polling PyPI")
    ap.add_argument("--root", type=Path, default=None,
                    help="the project to release (default: the one this script is in)")
    args = ap.parse_args(argv)
    root = (args.root or ROOT).expanduser().resolve()
    if args.status:
        print(status(root))
        return 0

    if not args.version or not VERSION.match(args.version):
        raise SystemExit("release: give a version like 1.2.3")
    name, old, tag = project_name(root), current_version(root), f"v{args.version}"
    # The version the files already declare goes out as it is when it was never tagged: a first release.
    as_is = args.version == old and not tagged(root, tag)
    if not as_is and tuple(map(int, args.version.split("."))) <= tuple(map(int, old.split("."))):
        raise SystemExit(f"release: {args.version} isn't newer than {old}")
    files = version_files(root, name)
    ahead = {f: v for f in files if (v := extension_ahead(root, f, args.version))}
    bumped = {} if as_is else {f: bump(f.read_text(), f, old, args.version, name) for f in files if f not in ahead}
    if not as_is:
        for f in files:
            if f not in ahead and (moved_notes := store_notes(root, f, args.version)):
                bumped[moved_notes[0]] = moved_notes[1]
    for f, v in ahead.items():
        print(f"note: {f.relative_to(root)} already says {v} (submitted to the store ahead of this release)")
    for line in drift(files, old):
        print(f"note: {line}; this release sets it to {args.version}")
    if as_is:
        print(f"{name} {old}: not tagged yet, released as the files declare it (no bump)")
    else:
        moved = [str(f.relative_to(root)) for f in files if f not in ahead]
        print(f"{name} {old} -> {args.version}: " + ", ".join(moved))
    if args.dry_run:
        return 0

    preflight(root, tag, args.pinned)
    before = {f: f.read_text() for f in bumped}
    for f, text in bumped.items():
        f.write_text(text)
    generated: list[str] = []
    try:
        if bumped:
            generated = regenerate(root)
        run_checks(root)
    except subprocess.CalledProcessError:
        if generated:
            git(root, "checkout", "--", *generated)
        for f, text in before.items():  # leave the tree as it was, so a fix-and-retry starts clean
            f.write_text(text)
        raise SystemExit("release: the checks failed; the version bump was undone") from None
    title = f"{name} {args.version}" + (f" — {args.summary}" if args.summary else "")
    message = title + (f"\n\n{args.body}" if args.body else "")
    if bumped:
        git(root, "commit", "--quiet", "-am", message)
    git(root, "tag", "-a", tag, "-m", f"{name} {args.version}")
    refs = [tag] if args.pinned else ["main", tag]
    subprocess.run(["git", "push", "--quiet", "origin", *refs], cwd=root, check=True)
    print(f"Pushed {tag}.")
    if args.pinned:
        merge_back(root, tag)
    if args.no_wait:
        return update_directory(root, tag, released=False)

    registry_name = None
    if (root / "server.json").exists():
        registry_name = json.loads((root / "server.json").read_text())["name"]
    print("== waiting for it to publish")
    if wait_for(name, args.version, registry_name):
        print(f"{name} {args.version} is out.")
        return update_directory(root, tag, released=True)
    print("Not published yet; check the Actions tab.", file=sys.stderr)
    update_directory(root, tag, released=False)
    return 1


if __name__ == "__main__":
    sys.exit(main())
