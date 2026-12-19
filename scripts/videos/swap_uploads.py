"""Point every player at new GitHub uploads: README.md, the guide pages and data/videos.json.

    python scripts/videos/swap_uploads.py OLD=NEW [OLD=NEW ...]

OLD and NEW are the ids at the end of user-attachments addresses. An OLD that no file holds is an error, so a typo
doesn't leave a player on the old upload.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = "user-attachments/assets/"


def swap(pairs: list[tuple[str, str]], root: Path = ROOT) -> dict[str, int]:
    """Replace each old id with its new one; returns how many places each file had."""
    files = [root / "README.md", *sorted((root / "docs" / "guide").glob("*.md")), root / "jobwatch/data/videos.json"]
    texts = {f: f.read_text(encoding="utf-8") for f in files}
    if missing := [old for old, _ in pairs if not any(ASSETS + old in t for t in texts.values())]:
        raise SystemExit(f"no file has {', '.join(missing)}: nothing changed")
    changed = {}
    for file, text in texts.items():
        found = sum(text.count(ASSETS + old) for old, _ in pairs)
        for old, new in pairs:
            text = text.replace(ASSETS + old, ASSETS + new)
        if found:
            file.write_text(text, encoding="utf-8")
            changed[file.relative_to(root).as_posix()] = found
    return changed


if __name__ == "__main__":
    for name, count in swap([tuple(a.split("=", 1)) for a in sys.argv[1:]]).items():
        print(f"{name}: {count}")
