"""What a submitted application carried, kept with it (POST /ext/submitted, see autofill.submitted): the resume and
cover letter that were on the form, a dated note, and the day applied on the resume-kit version that built the resume.
Nothing a person wrote is replaced, and no next step or follow-up day is set: nobody has answered a cold application,
so there is nothing to follow up yet.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import re
import subprocess
from datetime import date
from pathlib import Path

from . import certs, degrees, tailor
from .config import Config
from .models import Job
from .package import MAX_FILE, MAX_TEXT, Package
from .store import PROD_STATE_ENV, Store

MARK ="Recorded by the browser extension"   # opens the note's line, so it is written once
LETTER = "cover-letter-sent.txt"             # a letter typed or pasted into the form
KIT_TIMEOUT = 30
TOO_OLD = "This resume-kit can't record the day applied: update it (it needs `resume applied`)."


def _files(body: dict) -> dict[str, tuple[str, bytes | None]]:
    """The files the form carried, {kind: (name, bytes or None when only the name came)}, kind resume or letter."""
    out = {}
    for f in body.get("files") if isinstance(body.get("files"), list) else []:
        if not isinstance(f, dict) or f.get("kind") not in ("resume", "letter") or not str(f.get("name") or ""):
            continue
        try:
            data = base64.b64decode(str(f.get("b64") or ""), validate=True)
        except (binascii.Error, ValueError):
            data = b""
        out[f["kind"]] = (Path(str(f["name"])).name, data if 0 < len(data) <= MAX_FILE else None)
    return out


def _others(cfg: Config, pkg: Package, files: dict, body: dict) -> list[str]:
    """Keep what else was in the resume's box, as 'other'; the names of all of it. Only names come from the form: a
    registered certificate (certs.py) or a file the package has is kept from here. A certificate that came as the
    resume or letter (an older extension sends whichever file was last) is taken out of `files` and counted here."""
    registered = {c["file"].name: c["file"] for c in certs.load(degrees.profile_file(cfg.path)) if c["file"]}
    names = [Path(str(f.get("name") or "")).name for f in body.get("files") or []
             if isinstance(f, dict) and f.get("kind") == "other"]
    for kind, (name, data) in list(files.items()):
        if name in registered and data in (None, registered[name].read_bytes()):
            names.append(files.pop(kind)[0])
    names = list(dict.fromkeys(n for n in names if n))
    for name in names:
        if path := registered.get(name):
            pkg.mark_sent(pkg.attach(name, path.read_bytes(), "other"), "other")
        elif pkg.file(name):
            pkg.mark_sent(name, "other")
    return names


def _general(cfg: Config) -> Path | None:
    return cfg.resume if cfg.resume and cfg.resume.is_file() else None


def _named(pkg: Package, cfg: Config, name: str) -> str | None:
    """The copy of the resume called `name`: one in the package, else your general resume, copied into it."""
    names = {name, re.sub(r"[^\w.-]+", "_", name).strip("._")}  # as Package.attach spells it
    kept = next((f["name"] for f in pkg.data()["files"] if f["kind"] == "resume" and f["name"] in names), None)
    general = _general(cfg)
    if not kept and general and general.name in names:
        kept = pkg.attach(general.name, general.read_bytes(), "resume")
    return kept


def _resume(cfg: Config, pkg: Package, files: dict, body: dict) -> tuple[dict | None, str]:
    """(what to say of the resume, the name of the copy marked as sent). {name, how}: 'sent' (the one jobwatch had),
    'different' (another file was on the form, and is the one kept now), 'unknown' (only its name came, and jobwatch
    has no copy), 'none' (no resume seen). None from an extension too old to say what was on the form."""
    before = pkg.resume()
    if "resume" in files:
        name, data = files["resume"]
        kept = (pkg.same(data) or pkg.attach(name, data, "resume")) if data else _named(pkg, cfg, name)
        if not kept:
            pkg.mark_not_sent("resume")
            return {"name": name, "how": "unknown"}, ""
    elif "files" in body:
        return {"name": "", "how": "none"}, ""
    else:  # an older extension names one file, which may be any upload: only a resume jobwatch knows counts
        name = str(body.get("resume") or "")
        kept = _named(pkg, cfg, name) if name else None
        if not kept:
            return None, ""
    pkg.mark_sent(kept, "resume")
    return {"name": kept, "how": "different" if before and before.name != kept else "sent"}, kept


def _letter(pkg: Package, files: dict, body: dict) -> tuple[str, str]:
    """(the name the cover letter is kept under, or '', and a warning when only its name came)."""
    kept = warning = ""
    if "letter" in files:
        name, data = files["letter"]
        if data:
            kept = pkg.same(data) or pkg.attach(name, data, "letter")
        else:
            warning = f"Cover letter: the form had {name}, which jobwatch has no copy of. Add it to the job."
    if text := str(body.get("cover_text") or "").strip()[:MAX_TEXT]:
        kept = pkg.attach(LETTER, text.encode("utf-8"), "letter")
    if kept:
        pkg.mark_sent(kept, "letter")
        warning = ""
    return kept, warning


def _kit(argv: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=KIT_TIMEOUT)


def mark_version(cfg: Config, job: Job, resume: Path) -> tuple[str, str]:
    """Record today as the day applied on the resume-kit version that built `resume`, through `resume applied`:
    (the version, or '' when none did, and a warning when it couldn't be recorded). Your general resume is no version
    made for this job, and the dev page never writes to your versions."""
    general = _general(cfg)
    if os.environ.get(PROD_STATE_ENV) or (general and general.read_bytes() == resume.read_bytes()):
        return "", ""
    try:
        argv = tailor.command(cfg.resume_kit)
    except tailor.TailorError:
        return "", ""  # no resume-kit here
    try:
        listed = _kit([*argv, "list", "--json"])
        versions = json.loads(listed.stdout) if not listed.returncode else None
        if not isinstance(versions, list):
            return "", "resume-kit couldn't list its versions, so none was marked applied."
        # a rebuild kept beside the one before it gets a number: name-2.pdf
        stems = {resume.stem, re.sub(r"-\d$", "", resume.stem)}
        built = [v for v in versions if isinstance(v, dict) and v.get("name") and v.get("output") in stems]
        mine = [v for v in built if v["name"] == tailor.version_name(job)] or built
        if len(mine) != 1:
            return "", ""
        if not mine[0].get("applied"):
            done = _kit([*argv, "applied", mine[0]["name"], "--on", date.today().isoformat()])
            if done.returncode:
                why = (done.stderr or done.stdout).strip()
                return "", TOO_OLD if "invalid choice" in why else f"resume-kit couldn't mark it applied: {why[-300:]}"
        return mine[0]["name"], ""
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:
        return "", f"resume-kit couldn't mark the version applied: {type(e).__name__}."


def _note(store: Store, key: str, said: str) -> None:
    """A dated note saying what was recorded, on an application just applied for. One further along, or recorded
    before, is left alone."""
    _, rec = store.find(key)
    if rec["status"] == "applied" and MARK not in (rec.get("note") or ""):
        store.add_note(key, f"{MARK}: {said}.")


def record(cfg: Config, store: Store, job: Job, body: dict) -> dict:
    """Keep what the submitted form carried (`body`: /ext/submitted's, whose answers are already in the package) and
    say what was recorded: {answers (how many are kept), resume (see _resume), letter, version (resume-kit's, marked
    applied), warnings}."""
    pkg = store.package(job.key)
    files = _files(body)
    others = _others(cfg, pkg, files, body)
    if str(body.get("resume") or "") in others:
        body = {k: v for k, v in body.items() if k != "resume"}
    resume, kept = _resume(cfg, pkg, files, body)
    letter, warning = _letter(pkg, files, body)
    version, problem = mark_version(cfg, job, pkg.path(kept)) if kept else ("", "")
    answers = len(pkg.data()["answers"])
    said = [f"{answers} answer{'' if answers == 1 else 's'}"]
    if resume and resume["name"]:
        said.append(f"resume {resume['name']}" + (" (jobwatch has no copy)" if resume["how"] == "unknown" else ""))
    if letter:
        said.append("cover letter")
    if others:
        said.append(f"other files {' and '.join(others)}")
    _note(store, job.key, ", ".join(said))
    return {"answers": answers, "resume": resume, "letter": letter, "other": others, "version": version,
            "warnings": [w for w in (warning, problem) if w]}
