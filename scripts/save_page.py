"""Save a web page exactly as jobwatch reads it, to see why a reader got the wrong thing from it.

    python scripts/save_page.py URL OUT.html
    python scripts/save_page.py --read URL      print the posting text jobwatch gets from a job link

The page is only saved, never run or parsed here. OUT must not exist yet.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobwatch import sources


def save(url: str, out: Path, get=None) -> int:
    """Write the page at `url` to the new file `out`; returns how many characters it has."""
    text = (get or sources.get_text)(url) or ""
    with out.open("x", encoding="utf-8") as f:
        f.write(text)
    return len(text)


def read(url: str, get=None) -> str:
    """The posting text jobwatch gets from the job link `url`, as it would keep it."""
    job = sources.posting(url, get)
    return job.description if job else ""


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "--read":
        text = read(argv[1])
        print(f"{text}\n\n[{len(text):,} characters of posting text]")
        return 0
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    print(f"{save(argv[0], Path(argv[1])):,} characters saved to {argv[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
