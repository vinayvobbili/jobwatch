"""The languages you speak, for a form's Languages section: the profile's `languages:` list (profile.yaml, as
degrees.profile_file finds it), each with its level in your own word:

    languages:
      - {name: Spanish, level: Native}
      - {name: French, level: Advanced}

A level is Native, Fluent, Advanced, Intermediate or Beginner; a form's proficiency list takes only a choice that
clearly says it, and a "fluent" box is ticked only for Native or Fluent.
"""

from __future__ import annotations

from pathlib import Path

from . import certs


def from_profile(raw) -> list[dict]:
    """[{"name", "level"}] of a profile as YAML reads it; an entry with no name is dropped."""
    listed = raw.get("languages") if isinstance(raw, dict) else None
    out = []
    for item in listed if isinstance(listed, list) else []:
        entry = item if isinstance(item, dict) else {"name": item}
        name = str(entry.get("name") or "").strip()
        if name:
            out.append({"name": name, "level": str(entry.get("level") or "").strip()})
    return out


def load(path: Path | None) -> list[dict]:
    """The languages in the profile at `path`; [] when there are none or it doesn't read."""
    return from_profile(certs.read(path))
