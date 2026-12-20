"""The old "never applies for you" wording, kept out of the videos' scripts.

The videos say "You review and you submit!": the person is in charge, not a missing feature. A build fails when any
script that feeds a video says the old thing again (`python scripts/videos/wording.py` lists the hits).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

OLD = re.compile(
    r"never (?:auto-)?(?:applies|submits|sends|presses submit|clicks submit)"
    r"|jobwatch never does|it never sends|cannot apply or send", re.I)

# Every script whose words end up on a video's screen, in its voice, captions or upload text.
SCRIPTS = (*sorted((ROOT / "scripts" / "videos").glob("*.py")),
           *(ROOT / "chrome-extension" / "tools" / n for n in ("demo_video.py", "suggest_video.py", "store_assets.py")))


def problems(files=SCRIPTS) -> list[str]:
    """`file:line: text` for each line of `files` that has the old wording (this file excepted)."""
    found = []
    for path in files:
        if path.name == Path(__file__).name or not path.exists():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if OLD.search(line):
                found.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()}")
    return found


def assert_clean() -> None:
    """Stop a build whose scripts still say the old wording."""
    found = problems()
    if found:
        sys.exit('The videos say "You review and you submit!", not the old wording:\n  ' + "\n  ".join(found))


if __name__ == "__main__":
    hits = problems()
    print("\n".join(hits) or "No old wording.")
    sys.exit(1 if hits else 0)
