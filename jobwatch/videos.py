"""The tutorial videos: one list (data/videos.json) that the page's "About this tab" dialog reads (GET /api/videos)
and tests check, so a video's title, length and address are written once.

Each has a `key` (what a tab's entry in the page names it by), a `title`, its length in `minutes`, a one-line
`blurb`, its `youtube` id (the 11 characters after v= in its link; empty until it is on YouTube) and its copy on
GitHub: `github` (the address GitHub gave it, as the guide pages embed it so it plays inline there) and `file` (its
name under tutorials/ on the project's GitHub Pages site, which plays inline in the page; empty for the demo, which no
tab shows). The page plays the YouTube one when there is an id and the GitHub copy when there is not. The README plays
the `github` uploads and docs/pypi-videos.html (PyPI's page) links the YouTube ids; a test keeps them and this file in
step.
"""

from __future__ import annotations

import json
import re
from importlib import resources

YOUTUBE_ID = re.compile(r"[\w-]{11}")


def load() -> list[dict]:
    """The videos, in the order of the file."""
    raw = json.loads(resources.files("jobwatch").joinpath("data/videos.json").read_text(encoding="utf-8"))
    for v in raw:
        if v.get("youtube") and not YOUTUBE_ID.fullmatch(v["youtube"]):
            v["youtube"] = ""  # a typo in the id is no id: the GitHub copy is used
    return raw
