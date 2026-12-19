#!/usr/bin/env python3
"""Build the Claude Desktop extension, dist/<name>-<version>.mcpb, from desktop/, and check it.

    scripts/build-mcpb                   # the release's bundle: it installs the release desktop/pyproject.toml pins
    scripts/build-mcpb --from-checkout   # this commit's jobwatch inside the bundle: installable before a release
    scripts/build-mcpb --no-smoke        # pack, check and validate, without the trial install
    scripts/build-mcpb --walk            # the trial also searches, adds a public board and fetches it

Only the files named in FILES go in (never whatever else lies in desktop/). Dependencies are locked (uv.lock),
starting from the repo's own lock and resolved against PyPI alone, whatever index this machine is set up with.
Every file, the wheel's members too, is checked for keys, tokens and this machine's home folder. The archive has
fixed times and order, so the same commit builds the same bytes. The official MCPB CLI validates the manifest, and
clean_install.py then installs the result with an empty home and only uv.

--from-checkout builds the wheel from the files git tracks, as they are on disk: nothing untracked can slip in.
Its version carries the commit (0.14.0+1a2b3c4, with .dirty for uncommitted changes).

Needs uv, git, Node (npx) and the network. Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MCPB = "@anthropic-ai/mcpb@2.1.2"  # pinned: the official CLI that validates the manifest
PYPI = "https://pypi.org/simple"
FILES = ("manifest.json", "pyproject.toml", "server.py", "icon.png", ".python-version")  # from desktop/
# with the package folder, what a wheel is built from
WHEEL_SOURCES = ("pyproject.toml", "README.md", "LICENSE", "hatch_build.py", "docs/pypi-videos.html")
MEMBER = re.compile("|".join([*map(re.escape, FILES), r"uv\.lock", r"wheels/[\w.+-]+\.whl"]))  # all it may hold
PRIVATE_FILE = re.compile(r"(?:^|/)(?:\.env(?:\.[\w-]+)?|\.netrc|\.pypirc|id_rsa|id_ed25519|jobwatch\.yaml)$"
                          r"|\.(?:pem|key|p12|pfx|db|sqlite3?)$", re.I)
SECRETS = {
    "a private key": rb"-----BEGIN [A-Z ]{0,20}PRIVATE KEY-----\r?\n[A-Za-z0-9+/]{40}",
    "an Anthropic key": rb"sk-ant-[A-Za-z0-9_-]{24,}",
    "an OpenAI key": rb"\bsk-(?:proj-)?[A-Za-z0-9]{32,}",
    "a Google API key": rb"\bAIza[0-9A-Za-z_-]{35}",
    "a GitHub token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{50,})",
    "a PyPI token": rb"\bpypi-AgE[A-Za-z0-9_-]{50,}",
    "an AWS key id": rb"\bAKIA[0-9A-Z]{16}\b",
    "a Slack token": rb"\bxox[abprs]-[0-9]{6,}-[A-Za-z0-9-]{10,}",
}


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(cmd: list[str], env: dict[str, str] | None = None) -> str:
    done = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode:
        tail = "\n".join((done.stdout + done.stderr).splitlines()[-25:])
        raise SystemExit(f"build_mcpb: {' '.join(map(str, cmd[:3]))} failed\n{tail}")
    return done.stdout


def tool(name: str, why: str) -> str:
    found = shutil.which(name)
    if not found:
        raise SystemExit(f"build_mcpb: needs {name} ({why})")
    return found


def uv_env(base: dict[str, str] | None = None, **more: str) -> dict[str, str]:
    """The environment uv builds and locks in: this machine's own uv settings (another index, say, with its
    password in the address) never reach the bundle. Only where its cache lives is kept."""
    base = dict(os.environ) if base is None else base
    keep = ("UV_CACHE_DIR", "UV_NO_CACHE", "UV_PYTHON_INSTALL_DIR")
    return {**{k: v for k, v in base.items() if not k.startswith("UV_") or k in keep}, **more}


def commit(root: Path) -> tuple[str, int]:
    """The checkout's short commit (with .dirty when a tracked file differs from it) and the commit's time."""
    git = ["git", "-C", str(root)]
    sha = run([*git, "rev-parse", "--short=7", "HEAD"]).strip()
    dirty = run([*git, "status", "--porcelain", "--untracked-files=no"]).strip()
    return sha + (".dirty" if dirty else ""), int(run([*git, "log", "-1", "--format=%ct"]).strip())


def export_tracked(root: Path, dest: Path, package: str) -> list[str]:
    """Copy what the wheel is built from, only files git tracks; returns the package's untracked files, left out."""
    git = ["git", "-C", str(root), "ls-files", "-z"]
    for name in run([*git, "--", *WHEEL_SOURCES, package]).split("\0"):
        if name and (root / name).is_file():  # a tracked file deleted in the checkout stays deleted
            (dest / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / name, dest / name)
    return [n for n in run([*git, "--others", "--exclude-standard", "--", package]).split("\0") if n]


def build_wheel(source: Path, out: Path, uv: str, epoch: int) -> Path:
    run([uv, "build", "--wheel", "--no-config", "--default-index", PYPI, "-o", str(out), str(source)],
        uv_env(SOURCE_DATE_EPOCH=str(epoch)))
    return next(out.glob("*.whl"))


def point_at(pyproject: str, package: str, wheel: str) -> str:
    """The bundle's pyproject.toml, taking the package from a wheel inside the bundle instead of PyPI."""
    return pyproject.rstrip("\n") + f'\n\n[tool.uv.sources]\n{package} = {{ path = "{wheel}" }}\n'


def stage(desktop: Path, dest: Path, wheel: Path | None = None, label: str = "") -> dict:
    """Lay the bundle's files out in dest (an empty folder) and return its manifest. With a wheel, the bundle
    carries it and its version names the commit (label)."""
    for name in FILES:
        shutil.copyfile(desktop / name, dest / name)
    manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    if wheel:
        (dest / "wheels").mkdir()
        shutil.copyfile(wheel, dest / "wheels" / wheel.name)
        pyproject = dest / "pyproject.toml"
        pyproject.write_text(point_at(pyproject.read_text(encoding="utf-8"), manifest["name"],
                                      f"wheels/{wheel.name}"), encoding="utf-8", newline="\n")
        manifest["version"] = f"{manifest['version']}+{label}"
        (dest / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                            encoding="utf-8", newline="\n")
    return manifest


def lock(dest: Path, seed: Path, uv: str) -> None:
    """Write dest/uv.lock: the versions in the repo's lock (seed) where they still fit, resolved against PyPI."""
    if seed.is_file():
        shutil.copyfile(seed, dest / "uv.lock")
    run([uv, "lock", "--no-config", "--default-index", PYPI, "--directory", str(dest)], uv_env())


def _members(root: Path):
    """(name, bytes) of every file in the bundle, and of every file inside its wheels."""
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        name, data = path.relative_to(root).as_posix(), path.read_bytes()
        yield name, data
        if name.endswith(".whl"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for inner in z.namelist():
                    yield f"{name}!{inner}", z.read(inner)


def audit(dest: Path, home: Path | None = None) -> list[str]:
    """Why the staged bundle mustn't be packed: a file that doesn't belong, a key or token, this machine's home
    folder, or a lock that names an index other than PyPI. Empty when it's clean."""
    home = Path.home() if home is None else home
    mine = [s.encode() for s in {str(home), home.as_posix()} if len(home.parts) > 1]
    bad = []
    for name, data in _members(dest):
        outer, _, inner = name.partition("!")
        if not inner and not MEMBER.fullmatch(outer):
            bad.append(f"{name}: not a file of the bundle")
        if PRIVATE_FILE.search(inner or outer):
            bad.append(f"{name}: a private kind of file")
        bad += [f"{name}: looks like {what}" for what, shape in SECRETS.items() if re.search(shape, data)]
        if any(path in data for path in mine):
            bad.append(f"{name}: names this machine's home folder")
        if name == "uv.lock":
            urls = re.findall(r'https?://[^\s"]+', data.decode("utf-8"))
            other = [u for u in urls if not u.startswith((PYPI, "https://files.pythonhosted.org/"))]
            if other:
                bad.append(f"{name}: names an index other than PyPI ({len(other)} addresses)")
    return bad


def pack(source: Path, out: Path, epoch: int) -> None:
    """Zip the staged folder into out: sorted names, one time and one mode, so equal inputs give equal bytes."""
    when = time.gmtime(max(epoch, 315532800))[:6]  # a zip can't say earlier than 1980
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w") as z:
        for name, path in sorted((p.relative_to(source).as_posix(), p) for p in source.rglob("*") if p.is_file()):
            info = zipfile.ZipInfo(name, date_time=when)
            info.create_system, info.external_attr = 3, 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, path.read_bytes(), compresslevel=9)


def validate(dest: Path, npx: str) -> None:
    run([npx, "--yes", MCPB, "validate", str(dest / "manifest.json")])


def build(root: Path, dist: Path, from_checkout: bool, uv: str, npx: str) -> tuple[Path, list[str]]:
    """Build the bundle into dist; returns its path and the lines to say about it."""
    desktop, said = root / "desktop", []
    label, epoch = commit(root)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        bundle = work / "bundle"
        bundle.mkdir()
        wheel = None
        if from_checkout:
            package = json.loads((desktop / "manifest.json").read_text(encoding="utf-8"))["name"]
            if left := export_tracked(root, work / "source", package):
                said.append(f"left out, not tracked by git (git add them to include them): {', '.join(left)}")
            wheel = build_wheel(work / "source", work / "wheel", uv, epoch)
        manifest = stage(desktop, bundle, wheel, label)
        lock(bundle, root / "uv.lock", uv)
        validate(bundle, npx)
        if bad := audit(bundle):
            raise SystemExit("build_mcpb: not packed:\n  " + "\n  ".join(bad))
        out = dist / f"{manifest['name']}-{manifest['version']}.mcpb"
        pack(bundle, out, epoch)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    with zipfile.ZipFile(out) as z:
        said.append(f"packed {', '.join(z.namelist())}")
    said.append(f"{out.stat().st_size // 1024} kB, sha256 {digest}")
    return out, said


def trial(bundle: Path, uv: str, walk: bool) -> list[str]:
    """Install the bundle as a clean machine would and make a first run's calls, and check that Macs and Windows
    PCs of either kind (and Linux) need no compiler for it; a bundle that fails is removed."""
    clean = _load("clean_install")
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            said = clean.install(bundle, Path(tmp), uv, walk)
            platforms = clean.check_platforms(bundle, Path(tmp), uv)
        if missing := clean.gaps(platforms):
            raise SystemExit("build_mcpb: some computers couldn't install it:\n  " + "\n  ".join(missing))
        return said + platforms
    except SystemExit:
        bundle.unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from-checkout", action="store_true",
                    help="put this checkout's jobwatch in the bundle, instead of the release pinned from PyPI")
    ap.add_argument("--no-smoke", action="store_true", help="don't install the built bundle to try it")
    ap.add_argument("--walk", action="store_true",
                    help="the trial then searches, finds and adds a public board, fetches it and reads the digest")
    ap.add_argument("--dist", type=Path, default=ROOT / "dist", help="where the .mcpb goes (default: dist/)")
    args = ap.parse_args(argv)
    uv = tool("uv", "https://docs.astral.sh/uv/")
    npx = tool("npx", "Node.js, for the official MCPB CLI")
    out, said = build(ROOT, args.dist.resolve(), args.from_checkout, uv, npx)
    print("\n".join(said))
    if not args.no_smoke:
        print("\n".join(trial(out, uv, args.walk)))
    print(f"Built {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
