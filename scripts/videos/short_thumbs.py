"""Every Short's designed thumbnail, and the one command that rebuilds them. Only thumbnails are drawn: the videos
are not touched.

    python scripts/videos/short_thumbs.py                    # all, into ~/Movies/jobwatch-shorts/<short>_thumbnail.jpg
    python scripts/videos/short_thumbs.py referrals comps    # by number or part of the name (08, referrals ...)
    python scripts/videos/short_thumbs.py --out DIR --list

Titles are three or four words at most, in two lines; the picture is the feature drawn with made-up data
(short_thumb_heroes.py); the colours are the Short's own.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from short_thumb import Thumb  # noqa: E402

OUT = Path.home() / "Movies" / "jobwatch-shorts"

THUMBS = {
    "jobwatch-short-01-fill": Thumb(("One-press", "form fill"), "fill", ("#ff9f43", "#ffd166"), "ready",
                                    ("Press once,", "the form fills in")),
    "jobwatch-short-02-fit-score": Thumb(("Know your", "fit score"), "score", ("#22c55e", "#bef264"), "counting",
                                         ("See what", "you're missing")),
    "jobwatch-short-03-tailored-resume": Thumb(("A resume", "per job"), "resume", ("#3b9cff", "#67e8f9"),
                                               "tinkering", ("Tailored,", "fact-checked")),
    "jobwatch-short-04-interview-prep": Thumb(("Walk in", "ready"), "prep", ("#a855f7", "#f5b8ff"), "studying",
                                              ("Questions,", "mock, feedback")),
    "jobwatch-short-05-ask-pip": Thumb(("Ask Pip",), "chat", ("#8b5cf6", "#f08cff"), "waving", (),
                                       "What's coming up?"),
    "jobwatch-short-06-apply-queue": Thumb(("Your apply", "queue"), "queue", ("#14b8a6", "#7ef2dd"), "focused",
                                           ("Best first,", "step by step")),
    "jobwatch-short-07-applications": Thumb(("Who owes", "a reply?"), "applications", ("#4f7cff", "#9dc3ff"),
                                            "detective", ("Every application,", "one page")),
    "jobwatch-short-08-referrals": Thumb(("Ask for", "a referral"), "referrals", ("#ec4899", "#ffa6c9"), "cheering",
                                         ("See who you", "know there")),
    "jobwatch-short-09-comps": Thumb(("Compare", "offers"), "comps", ("#f5b301", "#9af0b5"), "eager",
                                     ("Side by side,", "per year")),
    "jobwatch-short-10-company": Thumb(("One company,", "one page"), "company", ("#6366f1", "#c4b5fd"), "curious",
                                       ("Jobs, people,", "pay, all here")),
}


def pick(names: list[str]) -> list[str]:
    """The Shorts that `names` (a number like 08, or part of a slug) pick; none given means all."""
    if not names:
        return list(THUMBS)
    chosen = [slug for slug in THUMBS if any(n in slug for n in names)]
    missing = [n for n in names if not any(n in slug for slug in THUMBS)]
    if missing:
        raise SystemExit(f"no Short matches {', '.join(missing)}; known: {', '.join(THUMBS)}")
    return chosen


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help="Shorts to draw (default: all)")
    ap.add_argument("--out", type=Path, default=OUT, help=f"folder for NAME_thumbnail.jpg (default {OUT})")
    ap.add_argument("--list", action="store_true", help="only name the Shorts")
    args = ap.parse_args(argv)
    slugs = pick(args.names)
    if args.list:
        print("\n".join(slugs))
        return
    import short_thumb

    for slug in slugs:
        print(f"Wrote {short_thumb.render(THUMBS[slug], args.out / f'{slug}_thumbnail.jpg')}", flush=True)


if __name__ == "__main__":
    main()
