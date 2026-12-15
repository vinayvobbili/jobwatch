"""The "update available" notice for an installed jobwatch: is there a newer release on PyPI, and what is in it.

Only people who install from PyPI (`uv tool upgrade jobwatch`, pip) need it; the author's prod page has its own update
chip (deploy.py) and never asks here.

- One anonymous GET of PyPI's JSON page for jobwatch, and (only when a newer version exists) one of the project's
  GitHub releases for their notes, at most once a day (EVERY), the answer kept in the cache folder (CACHE_FILE). The
  requests carry nothing about the person: no id, no version, no data, only a fixed User-Agent. A short timeout, and any
  failure is silent: the page simply shows no notice, and the next try is after RETRY.
- `updates: {check: false}` in the watchlist turns it off (config.Config.update_check); nothing is then fetched.
- The page and `jobwatch doctor` read `status()`. Pages that git-deploy (role prod or dev) never check: they would show
  the notice twice.
- Test hook: a file `update-fake.json` in the cache folder, {"latest": "9.9.9", "notes": [{"version": "9.9.9", "body":
  "- ..."}]}, stands in for PyPI and GitHub (nothing is fetched or cached) and works on any page, dev included.
"""

from __future__ import annotations

import json
import re
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

from . import __version__, sources

PYPI_URL = "https://pypi.org/pypi/jobwatch/json"
RELEASES_URL = "https://api.github.com/repos/vinayvobbili/jobwatch/releases?per_page=30"
CACHE_FILE = "update-check.json"
FAKE_FILE = "update-fake.json"
EVERY = 24 * 3600   # seconds between looks at PyPI
RETRY = 3600        # after a look that failed
TIMEOUT = 4.0
USER_AGENT = "jobwatch-update-check"
NOTE_MAX = 4000     # characters of one release's notes kept
UPGRADE = {"uv": "uv tool upgrade jobwatch", "pip": "python -m pip install --upgrade jobwatch"}

_NUMBERS = re.compile(r"\d+")


def version_key(text: str) -> tuple[int, ...]:
    """A version's numbers ("v0.16.1" -> (0, 16, 1)); a part that is not a number ends it, so 0.17.0rc1 is 0.17.0."""
    text = str(text or "").strip().lstrip("vV")
    key = []
    for part in text.split("."):
        m = _NUMBERS.match(part)
        if not m:
            break
        key.append(int(m.group()))
        if m.end() != len(part):
            break
    return tuple(key)


def is_newer(latest: str, installed: str) -> bool:
    a, b = version_key(latest), version_key(installed)
    return bool(a) and bool(b) and a > b


def _get_json(url: str, timeout: float = TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with sources._urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read(2_000_000))


def latest_version(payload: dict) -> str:
    """The newest release in PyPI's JSON page (info.version), or "" when the page isn't shaped so."""
    info = payload.get("info") if isinstance(payload, dict) else None
    version = info.get("version") if isinstance(info, dict) else ""
    return version if isinstance(version, str) and version_key(version) else ""


def release_notes(payload, installed: str, latest: str) -> list[dict]:
    """The GitHub releases newer than `installed` (up to `latest`), newest first: [{version, body}]. Drafts and
    pre-releases are left out."""
    notes = []
    for rel in payload if isinstance(payload, list) else []:
        if not isinstance(rel, dict) or rel.get("draft") or rel.get("prerelease"):
            continue
        tag = str(rel.get("tag_name") or "")
        if not is_newer(tag, installed) or version_key(tag) > version_key(latest):
            continue
        notes.append({"version": tag.lstrip("vV"), "body": str(rel.get("body") or "").strip()[:NOTE_MAX]})
    return sorted(notes, key=lambda n: version_key(n["version"]), reverse=True)


def _read_cache(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_cache(path: Path, data: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


def _fake(cache: Path) -> dict | None:
    data = _read_cache(cache / FAKE_FILE)
    return data if data.get("latest") else None


def status(cache: Path, enabled: bool = True, installed: str = __version__, now: float | None = None,
           fetch: Callable[[str], object] | None = None) -> dict:
    """What the page and doctor show: {enabled, installed, latest, newer, notes, upgrade}. Looks at PyPI only when the
    cached answer is older than EVERY (RETRY after a failure), and at GitHub only when a newer version exists and its
    notes aren't cached. Never raises; `latest` is "" when it is not known."""
    out = {"enabled": enabled, "installed": installed, "latest": "", "newer": False, "notes": [], "upgrade": UPGRADE}
    if fake := _fake(cache):
        notes = fake.get("notes") if isinstance(fake.get("notes"), list) else []
        return {**out, "enabled": True, "latest": str(fake["latest"]), "newer": is_newer(str(fake["latest"]), installed),
                "notes": notes}
    if not enabled:
        return out
    now = time.time() if now is None else now
    path = cache / CACHE_FILE
    kept = _read_cache(path)
    stale = "at" not in kept or now - float(kept["at"]) >= (EVERY if kept.get("latest") else RETRY)
    if stale:
        kept = _look(kept, installed, now, fetch or _get_json)
        _write_cache(path, kept)
    latest = str(kept.get("latest") or "")
    newer = is_newer(latest, installed)
    return {**out, "latest": latest, "newer": newer, "notes": kept.get("notes", []) if newer else []}


def _look(kept: dict, installed: str, now: float, fetch: Callable[[str], object]) -> dict:
    """The cache after a new look: the failure of either request leaves what was known (and counts as a try)."""
    try:
        latest = latest_version(fetch(PYPI_URL))
    except Exception:  # noqa: BLE001 - offline, blocked, a bad answer: silent by design
        return {**kept, "at": now}
    if not latest:
        return {**kept, "at": now}
    out = {"at": now, "latest": latest, "notes": [], "notes_for": ""}
    if not is_newer(latest, installed):
        return out
    if kept.get("notes_for") == latest and kept.get("notes"):
        return {**out, "notes": kept["notes"], "notes_for": latest}
    try:
        out["notes"] = release_notes(fetch(RELEASES_URL), installed, latest)
        out["notes_for"] = latest
    except Exception:  # noqa: BLE001 - the notice still shows, without notes
        pass
    return out


def doctor_line(info: dict) -> str:
    """The one line `jobwatch doctor` prints."""
    if not info["enabled"]:
        return f"Updates: installed {info['installed']}; the check is off (updates.check: false)"
    if not info["latest"]:
        return f"Updates: installed {info['installed']}; latest unknown (PyPI not reached)"
    state = f"an update exists: {UPGRADE['uv']}" if info["newer"] else "up to date"
    return f"Updates: installed {info['installed']}, latest {info['latest']}, {state}"
