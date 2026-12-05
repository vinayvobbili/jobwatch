"""What a person is looking for, set from plain words: the watchlist's title, place, pay and keyword settings, and a
resume given as text. For someone who never opens the file (the Claude Desktop extension's user has no terminal and
no Settings page): the MCP tool set_search writes through here."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import yaml

from . import config
from .filters import Filters, _unbool

RESUME_NAME = "resume-from-chat.txt"  # beside the watchlist; a resume file of the person's own is never written to
_SPECIAL = re.compile(r"([\\^$.*+?()\[\]{}|])")
_SHORT = 4  # a word this short ("RN", "ICU") is matched whole, or it matches inside others ("intern", "picture")


def pattern(word: str, kept: list[str] | tuple[str, ...] = ()) -> str:
    """A title or place the person said, as the filters read it (a regex). One already in the list, or written as a
    pattern (a backslash or | that compiles), is kept as it is; anything else means itself."""
    word = word.strip()
    if word in kept:
        return word
    if "\\" in word or "|" in word:
        try:
            re.compile(word)
            return word
        except re.error:
            pass
    if word.isalpha() and len(word) <= _SHORT and word.lower() != "remote":
        return rf"\b(?:{word})\b"  # filters.WHOLE_WORD: a big board is still searched for it
    return _SPECIAL.sub(r"\\\1", word)


def _read(path: Path) -> dict:
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.is_file() else {}


def _patterns(words: list[str], kept: list) -> list[str]:
    return list(dict.fromkeys(pattern(w, kept) for w in words if w.strip()))


def view(cfg: config.Config) -> dict:
    """The search as it stands: titles, exclude_titles, locations, remote_country, min_salary (null: any pay),
    keywords (the words that rank jobs higher) and resume (the file's path, "" with none)."""
    f = cfg.filters
    return {"titles": f.titles, "exclude_titles": f.exclude_titles, "locations": f.locations,
            "remote_country": f.remote_country, "min_salary": f.min_salary, "keywords": list(cfg.keywords),
            "resume": str(cfg.resume) if cfg.resume and cfg.resume.is_file() else ""}


def update(path: Path, titles: list[str] | None = None, exclude_titles: list[str] | None = None,
           locations: list[str] | None = None, remote_country: str | None = None, min_salary: int | None = None,
           keywords: list[str] | None = None, resume_text: str | None = None) -> config.Config:
    """Change what's given and leave the rest (None: left as it is; [] or a min_salary of 0 takes the setting off),
    creating the watchlist when there is none. Raises config.ConfigError, with nothing written, for a value the
    watchlist refuses."""
    raw = _read(path)
    filters = _unbool(dict(raw.get("filters") or {}))
    settings: dict = {}
    changed = False
    for name, words in (("titles", titles), ("exclude_titles", exclude_titles), ("locations", locations)):
        if words is not None:
            filters[name] = _patterns(words, filters.get(name) or [])
            changed = True
    if remote_country is not None and remote_country.strip():
        filters["remote_country"] = remote_country.strip()
        changed = True
    if min_salary is not None:
        filters["min_salary"] = min_salary or None
        changed = True
    if changed:
        try:
            Filters.from_dict(filters)
        except (TypeError, ValueError) as e:
            raise config.ConfigError(f"{path}: {e}") from None
        settings["filters"] = {k: v for k, v in filters.items() if v not in (None, [])}
    if keywords is not None:
        weights = {str(k).lower(): v for k, v in (raw.get("keywords") or {}).items()}
        settings["keywords"] = {w: weights.get(w.lower(), 1) for w in (k.strip() for k in keywords) if w}
    text = (resume_text or "").strip()
    if text:
        settings["resume"] = RESUME_NAME
    if not settings:
        if not path.is_file():
            raise config.ConfigError("nothing to set: give titles, locations, keywords, pay or the resume's text")
        return config.load(path)
    cfg = config.save(path, settings)
    if text:
        resume = path.parent / RESUME_NAME
        if resume.is_file():
            shutil.copyfile(resume, resume.with_name(resume.name + ".bak"))
        resume.write_text(text + "\n", encoding="utf-8")
    return cfg
