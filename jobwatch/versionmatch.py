"""Which resume-kit version is a job's own, from resume-kit's list (name, title, output, applied): the one that built
the resume kept with the job, else one you wrote by hand for it under the name you call the company by."""

from __future__ import annotations

import re
from pathlib import Path

from .models import Job


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def builders(kept: Path, versions: list[dict]) -> list[dict]:
    """The versions whose build the file is, by its name: the version's output, with or without the number a second
    build kept in the package gets (name-2.pdf) and resume-kit's .spill for one past its page target."""
    stem = kept.stem.removesuffix(".spill")
    for name in (stem, re.sub(r"(\.spill)?-\d+$", "", stem)):
        if found := [v for v in versions if v.get("output") == name]:
            return found
    return []


def hand_made(job: Job, versions: list[dict]) -> str | None:
    """The one version titled "Company: Title" (or with a dash) for this job: the same title, and a company name that is
    the job's or its first words, or the other way round (Initech for Initech Financial Group). One already applied with
    went to another opening, and two that fit say nothing: None."""
    company, title = _words(job.display_company), _words(job.title)
    found = []
    for v in versions:
        parts = re.split(r"\s+[—–-]\s+|:\s+", str(v.get("title") or ""), maxsplit=1)
        if len(parts) != 2 or v.get("applied"):
            continue
        theirs = _words(parts[0])
        short = min(len(theirs), len(company))
        if short and theirs[:short] == company[:short] and _words(parts[1]) == title:
            found.append(v["name"])
    return found[0] if len(found) == 1 else None
