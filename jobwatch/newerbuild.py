"""A resume you rebuilt yourself (`resume build`) takes the place of the older copy kept with its job.

jobwatch keeps a copy of the PDF it had resume-kit build. Built again from the command line, the new file lands where
resume-kit puts builds (its library, a version's copy_to folders, else Downloads), and the job went on showing and
attaching the old copy. So wherever the job's resume is looked at, a PDF there of the same name, written after the
kept copy and different from it, is taken in its place, as a rebuild from the page does (the old one is moved aside).

Not taken: after the job was applied to (what was sent stays); a file you once removed from the job; a build whose
name more than one version writes (no telling which made it); a spilled build (resume-kit names it .spill.pdf).
Files are only read: no resume-kit call, and nothing is built.
"""

from __future__ import annotations

import glob
import hashlib
import os
import re
from datetime import datetime
from pathlib import Path

import yaml

from . import degrees
from .package import MANIFEST, REMOVED, Package
from .store import STAGES, Store

_COPY = re.compile(r"-\d+$")  # Package.attach's second copy of a name: x-2.pdf
CARRIED = ("auto_draft", "wording")  # what a rebuild keeps of the build it replaces


_READ: dict[Path, tuple[int, dict]] = {}  # a content folder holds hundreds of versions: each is parsed once


def _yaml(path: Path) -> dict:
    try:
        stamp = path.stat().st_mtime_ns
        if (hit := _READ.get(path)) and hit[0] == stamp:
            return hit[1]
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        return {}
    data = data if isinstance(data, dict) else {}
    _READ[path] = (stamp, data)
    return data


def _versions(content: Path) -> dict[str, dict]:
    return {p.stem: _yaml(p) for p in sorted((content / "variants").glob("*.yaml"))}


def _places(content: Path, version: dict, stem: str) -> list[Path]:
    """Every file `resume build` may have written for this name."""
    name = f"{stem}.pdf"
    library = _yaml(content / "resume-kit.yaml").get("library")
    out = [Path(str(d)).expanduser() / name for d in version.get("copy_to") or []]
    if env := os.environ.get("RESUME_KIT_OUT"):
        out.append(Path(env).expanduser() / name)
    if library:
        root = Path(str(library)).expanduser()
        out += [Path(p) for p in glob.glob(str(Path(glob.escape(str(root))) / "*" / "*" / glob.escape(name)))]
    elif not env:
        out.append(Path.home() / "Downloads" / name)
    return out


def find(content: Path, pkg: Package, kept: Path) -> Path | None:
    """The newest build of the kept resume's name written after it was kept, or None."""
    entry = pkg.file(kept.name)
    if not entry.get("added"):
        return None
    versions = _versions(content)
    stems = [kept.stem, _COPY.sub("", kept.stem)]
    named = (entry.get("wording") or {}).get("version")
    for stem in dict.fromkeys(stems):
        writers = [n for n, v in versions.items() if str(v.get("output") or "") == stem]
        if len(writers) == 1 and named in (None, writers[0]):
            break
    else:
        return None
    since = datetime.fromisoformat(entry["added"]).timestamp()
    newer = []
    for path in _places(content, versions[writers[0]], stem):
        try:
            when = path.stat().st_mtime
        except OSError:
            continue
        if when > since:
            newer.append((when, path))
    if not newer:
        return None
    path = max(newer)[1]
    try:
        data = path.read_bytes()
    except OSError:
        return None
    removed = (p.read_bytes() for p in (pkg.dir / REMOVED).glob("*.pdf") if p.stat().st_size == len(data))
    if not data or pkg.same(data) or any(hashlib.sha256(r).digest() == hashlib.sha256(data).digest() for r in removed):
        return None
    return path


def adopt(cfg, store: Store, key: str) -> str | None:
    """Take a newer build of the job's kept resume, when there is one: the name it is kept under, else None. Never
    raises: a look that can't be made leaves the kept copy."""
    try:
        profile = degrees.profile_file(cfg.path)
        pkg = store.package(key)
        kept = pkg.resume()
        if not profile or not kept or not (path := find(profile.parent, pkg, kept)):
            return None
        job, rec = store.find(key)
        if rec.get("status") in STAGES:
            return None
        carried = {k: v for k, v in pkg.file(kept.name).items() if k in CARRIED}
        data = path.read_bytes()
        pkg.remove(kept.name)
        name = pkg.attach(path.name, data, "resume", auto_draft=bool(carried.get("auto_draft")), keep_both=True)
        pkg.mark(name, **carried)
        store.log("resume", f"Took your newer resume build for {job.display_company}: {job.title}", True,
                  [path.name], by="resume-kit", jobs=[job.key])
    except Exception:  # a locked folder, a half-written file, a read-only store: the next look tries again
        return None
    return name


def kept_stamp(store: Store) -> tuple[int, int]:
    """What changes when a job's kept files do, which no database write shows: (how many, the newest time) of every
    package's manifest (the resume and its wording) and every saved check or letter. A rebuild or `jobwatch ats` run
    from the command line moves it, so a page that is open reads its job again."""
    files = [*store.packages.glob(f"*/{MANIFEST}"), *(store.packages.parent / "covers").glob("*/*.json")]
    times = []
    for path in files:
        try:
            times.append(path.stat().st_mtime_ns)
        except OSError:
            continue
    return len(times), max(times, default=0)


def adopt_queued(cfg, store: Store) -> list[str]:
    """adopt() for every queued job that keeps a resume (the page asks as it polls, so a build made while it is open
    shows without a click): the names taken."""
    keys = [k for (k,) in store.db.execute("SELECT key FROM jobs WHERE status='queued'")]
    return [name for k in keys if (name := adopt(cfg, store, k))]
