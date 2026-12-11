"""Your edits to the prompts (promptbook.py), with a version kept at every change, as plain files in a prompts
folder beside the watchlist:

    prompts/cover.txt              the text in use; no file, the built-in one (so an upgrade still improves it)
    prompts/history/cover.jsonl    every version, a line each: {"v": 3, "at": "...", "action": "save", "text": "..."}

A save checks the edit first (promptbook.check: every placeholder it must keep) and keeps a version. Restore puts an
old version back as a new one; reset goes back to the built-in prompt (a version too, with no text). Any two
versions, or one and the built-in prompt, can be compared. Nothing here is sent anywhere.

An older watchlist kept edits in scoring.prompts, chat.prompt and prep.prompt. Those still count until the prompt is
saved, restored or reset here: the first change keeps the watchlist's text as version 1 ("from the watchlist"), and
from then on the folder decides (the watchlist's line is left as it was, and no longer read).

A file edited by hand is read too, and when it can't be used (it lost a placeholder it must keep) the built-in prompt
is used instead and the list says why.
"""

from __future__ import annotations

import difflib
import json
import os
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from . import promptbook
from .promptbook import CHAT, PREP, SCORING, PromptError

if TYPE_CHECKING:
    from .config import Config

FROM_WATCHLIST = "from the watchlist"


def folder(watchlist: Path) -> Path:
    return Path(watchlist).expanduser().absolute().parent / "prompts"


def _live(root: Path, name: str) -> Path:
    return root / f"{name}.txt"


def _log(root: Path, name: str) -> Path:
    return root / "history" / f"{name}.jsonl"


def _write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".new")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def history(watchlist: Path, name: str) -> list[dict]:
    """The prompt's versions, oldest first: {v, at, action, text (None: the built-in prompt), from (restored)}."""
    path = _log(folder(watchlist), name)
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue  # a line cut short by a crash: the rest still reads
        if isinstance(item, dict) and isinstance(item.get("v"), int):
            out.append(item)
    return out


def legacy(watchlist: Path) -> dict[str, str]:
    """The edits an older watchlist keeps (scoring.prompts, chat.prompt, prep.prompt), by prompt name."""
    try:
        raw = yaml.safe_load(Path(watchlist).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    if not isinstance(raw, dict):
        return {}
    pick = lambda section, key: (raw.get(section) or {}).get(key) if isinstance(raw.get(section), dict) else None  # noqa: E731
    out = {str(k): v for k, v in (pick("scoring", "prompts") or {}).items() if isinstance(v, str) and v.strip()} \
        if isinstance(pick("scoring", "prompts"), dict) else {}
    for name, section in (("chat", "chat"), ("prep_answers", "prep")):
        if isinstance(text := pick(section, "prompt"), str) and text.strip():
            out[name] = text
    return out


def _read_live(root: Path, name: str) -> tuple[str | None, str]:
    """(the prompt's file text, or None for none or one that can't be used; why it can't)."""
    path = _live(root, name)
    if not path.is_file():
        return None, ""
    try:
        return promptbook.check(name, path.read_text(encoding="utf-8")), ""
    except (OSError, UnicodeDecodeError) as e:
        return None, f"{path} can't be read ({e}): the built-in prompt is used"
    except PromptError as e:
        return None, f"{path}: {e}. The built-in prompt is used until it's fixed, saved again or reset."


def state(watchlist: Path, name: str, old: dict[str, str] | None = None) -> dict:
    """{text: what is in use, source: default | edited | watchlist, problem}. old: legacy()'s, when already read."""
    e = promptbook.entry(name)
    root = folder(watchlist)
    text, problem = _read_live(root, name)
    if text is not None:
        return {"text": text, "source": "edited", "problem": ""}
    if not problem and not _log(root, name).is_file():
        held = (legacy(watchlist) if old is None else old).get(name)
        if held:
            return {"text": held.rstrip(), "source": "watchlist", "problem": ""}
    return {"text": e.default, "source": "default", "problem": problem}


def _append(watchlist: Path, name: str, action: str, text: str | None, **more) -> dict:
    versions = history(watchlist, name)
    item = {"v": max((x["v"] for x in versions), default=0) + 1, "at": datetime.now().isoformat(timespec="seconds"),
            "action": action, "text": text, **more}
    path = _log(folder(watchlist), name)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(item) + "\n")
    return item


def _adopt(watchlist: Path, name: str):
    """Before the first change here: the watchlist's edit, if it has one, becomes version 1."""
    if not history(watchlist, name) and not _live(folder(watchlist), name).is_file():
        if held := legacy(watchlist).get(name):
            _append(watchlist, name, FROM_WATCHLIST, held.rstrip())


def save(watchlist: Path, name: str, text: str, action: str = "save", **more) -> dict:
    """Keep `text` as the prompt in use, as a new version: {changed, version}. A PromptError when it can't be used;
    the built-in text itself is a reset."""
    e = promptbook.entry(name)
    text = promptbook.check(name, text)
    if text.strip() == e.default.strip():
        return reset(watchlist, name)
    _adopt(watchlist, name)
    now = state(watchlist, name)
    if now["source"] == "edited" and now["text"] == text:
        return {"changed": False, "version": None}
    _write(_live(folder(watchlist), name), text + "\n")
    return {"changed": True, "version": _append(watchlist, name, action, text, **more)["v"]}


def reset(watchlist: Path, name: str) -> dict:
    """Back to the built-in prompt, as a new version: {changed, version}."""
    promptbook.entry(name)
    _adopt(watchlist, name)
    root = folder(watchlist)
    versions = history(watchlist, name)
    if not _live(root, name).is_file() and versions and versions[-1]["text"] is None:
        return {"changed": False, "version": None}
    _live(root, name).unlink(missing_ok=True)
    return {"changed": True, "version": _append(watchlist, name, "reset", None)["v"]}


def version_text(watchlist: Path, name: str, which: str | int) -> str:
    """A version's text: a number from history, "default" (the built-in prompt) or "current" (the one in use)."""
    e = promptbook.entry(name)
    which = str(which).strip().lower()
    if which in ("default", "0", "built-in"):
        return e.default
    if which in ("current", "now", ""):
        return state(watchlist, name)["text"]
    try:
        v = int(which.lstrip("v"))
    except ValueError:
        raise PromptError(f"a version is a number from the history, default or current, not {which!r}") from None
    for item in history(watchlist, name):
        if item["v"] == v:
            return e.default if item["text"] is None else item["text"]
    raise PromptError(f"{name} has no version {v}: `jobwatch prompts history {name}` lists them")


def restore(watchlist: Path, name: str, which: str | int) -> dict:
    """Put an old version back, as a new version: {changed, version}. An older watchlist's edit, from before a fixed
    part had a place of its own ({guard}), gets that place at the end, where it was sent all along (promptbook.fill)."""
    e = promptbook.entry(name)
    text = version_text(watchlist, name, which)
    if text.strip() == e.default.strip():
        return reset(watchlist, name)
    if e.fixed and not e.shortlist:
        try:
            found = promptbook._fields(text)
        except PromptError:
            found = set()
        if left := [k for k, _ in e.fixed if k not in found]:
            text = "\n\n".join([text.rstrip(), "\n".join("{" + k + "}" for k in left)])
    return save(watchlist, name, text, action="restore", **({"from": int(str(which).lstrip("v"))}
                                                            if str(which).lstrip("v").isdigit() else {}))


def forget(watchlist: Path, name: str, which: str | int | None = None, old: bool = False) -> dict:
    """Take versions out of the history for good: one (`which`) or every one but the text in use (`old`). The rest keep
    their numbers. The version in use (the newest) is refused: put another back or reset first, and the text you meant
    to remove is then an old version. The history file is rewritten whole and swapped in, so it is never half written.
    -> {removed: [numbers], kept: how many versions are left}."""
    promptbook.entry(name)
    versions = history(watchlist, name)
    if not versions:
        raise PromptError(f"{name} has no versions to remove.")
    in_use = versions[-1]["v"]
    if old:
        gone = [x["v"] for x in versions if x["v"] != in_use]
        if not gone:
            return {"removed": [], "kept": len(versions)}
    else:
        try:
            v = int(str(which).strip().lower().lstrip("v"))
        except ValueError:
            raise PromptError(f"a version is a number from the history, not {which!r}") from None
        if v not in [x["v"] for x in versions]:
            raise PromptError(f"{name} has no version {v}: `jobwatch prompts history {name}` lists them")
        if v == in_use:
            raise PromptError(f"Version {v} is the one in use, so it can't be removed. Restore another version or "
                              "reset to the built-in prompt first, then remove it.")
        gone = [v]
    keep = [x for x in versions if x["v"] not in gone]
    _write(_log(folder(watchlist), name), "".join(json.dumps(x) + "\n" for x in keep))
    return {"removed": gone, "kept": len(keep)}


def diff(watchlist: Path, name: str, a: str | int = "default", b: str | int = "current") -> list[str]:
    """A unified diff of two versions' texts, line by line (empty when they are the same)."""
    label = lambda w: "built-in" if str(w) in ("default", "0") else f"v{w}" if str(w).isdigit() else str(w)  # noqa: E731
    old, new = version_text(watchlist, name, a), version_text(watchlist, name, b)
    return list(difflib.unified_diff(old.splitlines(), new.splitlines(), f"{name} ({label(a)})",
                                     f"{name} ({label(b)})", lineterm=""))


def listing(watchlist: Path) -> list[dict]:
    """Every prompt as Settings and `jobwatch prompts` show it."""
    old = legacy(watchlist)
    out = []
    for e in promptbook.entries().values():
        now = state(watchlist, e.name, old)
        out.append({"name": e.name, "group": e.group, "title": e.title, "about": e.about, "default": e.default,
                    "text": now["text"], "source": now["source"], "problem": now["problem"],
                    "edited": now["text"].strip() != e.default.strip(),
                    "placeholders": list(e.placeholders), "optional": list(e.optional),
                    "fixed": [{"name": k, "text": v, "why": promptbook.FIXED_WHY[k]} for k, v in e.fixed],
                    "added": list(e.added), "request": e.request, "keys": list(e.keys), "home": e.home,
                    "versions": len(history(watchlist, e.name))})
    return out


def overlay(cfg: Config) -> Config:
    """The watchlist as loaded, with the prompts folder's edits put where each is read: fit-score prompts in
    cfg.prompts (so they are part of resume_id, as scoring.prompts' are), the chat's in chat.prompt, prep's in
    prep.prompt, the rest in prompt_edits. A prompt the folder decides (it has a file or a history) wins over the
    watchlist's line, even when it was reset."""
    root = folder(cfg.path)
    if not root.is_dir():
        return cfg
    prompts, chat, prep, edits = dict(cfg.prompts), cfg.chat.prompt, cfg.prep.prompt, dict(cfg.prompt_edits)
    for e in promptbook.entries().values():
        if not (_live(root, e.name).is_file() or _log(root, e.name).is_file()):
            continue
        text = _read_live(root, e.name)[0] or ""
        if e.home == SCORING:
            if text:
                prompts[e.name] = text
            else:
                prompts.pop(e.name, None)
        elif e.home == CHAT:
            chat = text
        elif e.home == PREP:
            prep = text
        elif text:
            edits[e.name] = text
    return replace(cfg, prompts=prompts, chat=replace(cfg.chat, prompt=chat), prep=replace(cfg.prep, prompt=prep),
                   prompt_edits=edits)
