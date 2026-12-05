"""Check that jobwatch accepts a never-send file (llm.never_send), through the real watchlist loader, without printing
any of its lines or asking any model.

    python scripts/check_never_send.py ~/Documents/never-send.txt
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from jobwatch import config, neversend


def check(path: Path) -> int:
    """How many patterns the file holds, as a watchlist naming it reads it. neversend.Unreadable when it doesn't."""
    with tempfile.TemporaryDirectory() as tmp:
        watchlist = Path(tmp) / "jobwatch.yaml"
        watchlist.write_text(f"companies: []\nllm:\n  order: [local]\n  never_send: {json.dumps(str(path))}\n",
                             encoding="utf-8")
        return len(neversend.load(config.load(watchlist).llm.never_send))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("file", type=Path, help="the never-send file")
    args = ap.parse_args(argv)
    try:
        found = check(args.file.expanduser().resolve())
    except (neversend.Unreadable, config.ConfigError) as e:
        print(f"Not accepted: {e}")
        return 1
    print(f"Accepted: {found} pattern{'' if found == 1 else 's'}" + ("" if found else " (comments only)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
