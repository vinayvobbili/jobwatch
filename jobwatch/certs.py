"""Your certifications as an application form asks for them: the name, who issued it, when, when it expires (and so
whether it is active or expired), its credential id or verify link, and the certificate file to upload where a form
asks for one. Read from the profile (profile.yaml, as degrees.profile_file finds it), the same file resume-kit uses.

resume-kit keeps a certification as one line, by id, and prints it as is:

    certs:
      initech-analyst: Initech Certified Analyst (ICA)

What a form asks beyond the name goes beside it, by the same id (resume-kit leaves this key alone):

    cert_details:
      initech-analyst:
        issuer: Initech Institute
        issued: 2021-04              # YYYY-MM (or 04/2021, "Apr 2021")
        expires: 2024-04             # YYYY-MM; leave it out (or `none`) for one that doesn't expire
        status: expired              # optional: worked out from `expires` when that is given
        credential_id: ICA-1001      # optional
        url: https://verify.example.com/ica-1001   # optional
        file: initech-analyst.pdf    # optional: the certificate, in cert_files (or a full path)
    cert_files: ~/Documents/certificates   # the folder of certificate files (relative: to profile.yaml's folder)

A certification with no `file` uses `<id>.pdf` (or .png, .jpg, .jpeg) in cert_files when there is one, so dropping
the file in that folder registers it. `certs:` may also hold these fields itself (`initech-analyst: {name: ...,
issuer: ...}`) for a profile resume-kit doesn't read. Only a registered file is ever served (GET /ext/cert, by id,
never by path), and only to the extension on this computer, which puts it in the form's upload box.
"""

from __future__ import annotations

import mimetypes
import re
from datetime import date
from pathlib import Path

import yaml

from .workhistory import _point

FILE_TYPES = (".pdf", ".png", ".jpg", ".jpeg")
FILE_MAX = 10 * 1024 * 1024  # bytes: a certificate scan is far smaller; a form's own limit is often 5 to 10 MB
STATUSES = ("active", "expired")
_NONE = re.compile(r"^(none|never|no|n/?a|-)?$", re.I)


def _month(text) -> dict | None:
    """{month, year} from "2021-04", "04/2021" or "Apr 2021"; None for none or one that doesn't read."""
    text = " ".join(str(text or "").split())
    return None if _NONE.match(text) else _point(text)


def _status(expires: dict | None, given: str, today: date) -> str:
    """'expired' once the month after `expires` has begun, else 'active'; with no expiry, what the profile says."""
    if expires and expires.get("month"):
        return "expired" if (int(expires["year"]), int(expires["month"])) < (today.year, today.month) else "active"
    if expires:
        return "expired" if int(expires["year"]) < today.year else "active"
    return given if given in STATUSES else ""


def _folder(raw: dict, profile: Path | None) -> Path | None:
    where = str(raw.get("cert_files") or "").strip()
    if not where:
        return None
    p = Path(where).expanduser()
    return p if p.is_absolute() or not profile else profile.parent / p


def _file(cid: str, named: str, folder: Path | None) -> Path | None:
    """The registered file of a certification: its own `file` (in the folder, or a full path), else <id>.<type> in the
    folder. None when there is none, it isn't a PDF or image, or it is too big."""
    if named:
        p = Path(named).expanduser()
        found = [p if p.is_absolute() or not folder else folder / p]
    else:
        found = [folder / f"{cid}{ext}" for ext in FILE_TYPES] if folder else []
    for p in found:
        if p.suffix.lower() in FILE_TYPES and p.is_file() and p.stat().st_size <= FILE_MAX:
            return p
    return None


def _merged(value, details: dict, cid) -> dict:
    """A certification's fields: its own (a dict under `certs`, or the plain name) with its `cert_details` over them."""
    own = value if isinstance(value, dict) else {"name": value}
    return {**own, **(details.get(cid) if isinstance(details.get(cid), dict) else {})}


def _text(value) -> str:
    return " ".join(str(value or "").split())


def from_profile(raw, profile: Path | None = None, today: date | None = None) -> list[dict]:
    """Each certification as {id, name, issuer, issued, expires, status, credential_id, url, file}: dates as {month,
    year} or None, `file` the registered file's Path or None. In the profile's order."""
    today = today or date.today()
    if not isinstance(raw, dict):
        return []
    certs = raw.get("certs") if isinstance(raw.get("certs"), dict) else {}
    details = raw.get("cert_details") if isinstance(raw.get("cert_details"), dict) else {}
    folder = _folder(raw, profile)
    out = []
    for cid, value in certs.items():
        more = _merged(value, details, cid)
        name = _text(more.get("name"))
        if not name:
            continue
        expires = _month(more.get("expires"))
        out.append({"id": str(cid), "name": name, "issuer": _text(more.get("issuer")),
                    "issued": _month(more.get("issued")), "expires": expires,
                    "status": _status(expires, _text(more.get("status")).lower(), today),
                    "credential_id": _text(more.get("credential_id")), "url": _text(more.get("url")),
                    "file": _file(str(cid), _text(more.get("file")), folder)})
    return out


def problems(raw, profile: Path | None = None) -> list[str]:
    """What in the profile's certifications doesn't read: details for an id `certs` doesn't have, a date that isn't a
    month, a status that isn't active or expired, a `file` that isn't there. [] when all is well."""
    if not isinstance(raw, dict):
        return []
    certs = raw.get("certs") if isinstance(raw.get("certs"), dict) else {}
    details = raw.get("cert_details") if isinstance(raw.get("cert_details"), dict) else {}
    folder = _folder(raw, profile)
    out = [f"cert_details.{cid}: no certification with this id under certs" for cid in details if cid not in certs]
    if folder and not folder.is_dir():
        out.append(f"cert_files: {folder} is not a folder")
    for cid, value in certs.items():
        more = _merged(value, details, cid)
        for key in ("issued", "expires"):
            if str(more.get(key) or "").strip() and not _NONE.match(str(more[key]).strip()) and not _month(more[key]):
                out.append(f"{cid}.{key}: {more[key]!r} is not a month (use YYYY-MM)")
        if (s := str(more.get("status") or "").strip().lower()) and s not in STATUSES:
            out.append(f"{cid}.status: {s!r} is not active or expired")
        if (named := str(more.get("file") or "").strip()) and not _file(str(cid), named, folder):
            out.append(f"{cid}.file: {named} is not a PDF, PNG or JPEG file up to {FILE_MAX // 1048576} MB "
                       f"in {folder or 'place'}")
    return out


def read(path: Path | None):
    """The profile at `path` as YAML reads it; None when there is none or it doesn't read."""
    if not path:
        return None
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        return None


def load(path: Path | None, today: date | None = None) -> list[dict]:
    """The certifications in the profile at `path`; [] when there are none or it doesn't read."""
    return from_profile(read(path), path, today)


def for_form(path: Path | None, today: date | None = None) -> list[dict]:
    """What /ext/context gives the extension: each certification without its file's place (only whether there is one,
    and its name to show)."""
    return [{**{k: v for k, v in c.items() if k != "file"}, "file": bool(c["file"]),
             "file_name": c["file"].name if c["file"] else ""} for c in load(path, today)]


def cert_file(path: Path | None, cid: str) -> tuple[bytes, str, str]:
    """(bytes, content type, file name) of certification `cid`'s registered file. KeyError when it has none."""
    found = next((c for c in load(path) if c["id"] == cid), None)
    if not found:
        raise KeyError(f"no certification {cid!r} in the profile")
    if not found["file"]:
        raise KeyError(f"no certificate file registered for {found['name']}: put it in cert_files as {cid}.pdf")
    p = found["file"]
    return p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream", p.name


def render(path: Path | None, today: date | None = None) -> str:
    """`jobwatch certs`: each certification on a line (name, issuer, dates, status, its file or none), then what
    doesn't read."""
    raw = read(path)
    def when(d: dict | None) -> str:
        return f"{d['month'] + '/' if d['month'] else ''}{d['year']}" if d else ""

    lines = []
    for c in from_profile(raw, path, today):
        dates = ", ".join(x for x in (f"issued {when(c['issued'])}" if c["issued"] else "",
                                      f"expires {when(c['expires'])}" if c["expires"] else "") if x)
        bits = ", ".join(x for x in (c["issuer"], dates, c["status"]) if x)
        kept = f"file {c['file'].name}" if c["file"] else "no file"
        lines.append(f"{c['name']}{f' ({bits})' if bits else ''}: {kept}")
    if not lines:
        lines.append("No certifications in the profile (certs: in profile.yaml).")
    lines += [f"problem: {p}" for p in problems(raw, path)]
    return "\n".join(lines)
