"""Point every player at new GitHub uploads: README.md, the guide pages and data/videos.json.

    python scripts/videos/swap_uploads.py OLD=NEW [OLD=NEW ...]
    python scripts/videos/swap_uploads.py --in-order FILE   # FILE: every new address, in data/videos.json's order

OLD and NEW are the ids at the end of user-attachments addresses. An OLD that no file holds is an error, so a typo
doesn't leave a player on the old upload. With --in-order, FILE is the text of the box the videos were attached in, one
upload after another, so no address is typed again.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = "user-attachments/assets/"
ASSET = re.compile(ASSETS + r"([\w-]+)")


def in_order(text: str, root: Path = ROOT) -> list[tuple[str, str]]:
    """(old, new) for each video of data/videos.json, the new ids read from `text` in the same order."""
    videos = json.loads((root / "jobwatch/data/videos.json").read_text(encoding="utf-8"))
    old = [ASSET.search(v["github"])[1] for v in videos]
    new = ASSET.findall(text)
    if len(new) != len(old) or len(set(new)) != len(new):
        raise SystemExit(f"{len(old)} videos, {len(set(new))} different new addresses: nothing changed")
    return list(zip(old, new, strict=True))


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
    args = sys.argv[1:]
    pairs = (in_order(Path(args[1]).read_text(encoding="utf-8")) if args[:1] == ["--in-order"]
             else [tuple(a.split("=", 1)) for a in args])
    for name, count in swap(pairs).items():
        print(f"{name}: {count}")
