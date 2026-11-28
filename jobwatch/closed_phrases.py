"""The words a LinkedIn or Indeed page uses to say a posting is closed: one list for everything that looks for them.

The extension's reader (chrome-extension/read-posting.js, CLOSED_FRAGMENTS) looks for them in the page's top card and
reports `closed: true` with the notice's text; the server (filltext.posting_from_page, autofill.posting) looks for the
same words in a page's text or in the text the extension sent. Each fragment is a regular expression written so that it
means the same in Python and in JavaScript (case-insensitive, no named groups); tests/test_closed_phrases.py checks that
the extension's list is this one, and that every sample here is found by both readers.

A notice is a line of its own ("No longer accepting applications."): a stray space, icon text or a closing dot around
it doesn't hide it, and the same words inside a sentence of the description are not the notice.
"""

from __future__ import annotations

import re

FRAGMENTS = (
    r"(?:not currently|no longer|not) accepting applications",
    r"this (?:job|position|posting|role|listing)(?: posting)? (?:is|was|has been) no longer "
    r"(?:accepting applications|available|open)",
    r"this (?:job|position|posting|role|listing)(?: posting)? (?:is|has been|was) (?:closed|filled|removed)",
    r"this (?:job|position|posting|role|listing)(?: posting)? has expired(?: on indeed)?",
    r"(?:job|posting|position) (?:has )?expired",
    r"applications? (?:(?:are|is|have|has) )?(?:now |already )?closed",
    r"(?:job|position|posting|role) (?:is )?(?:now )?closed",
    r"this job is no longer being advertised",
)

# a line of its own, with only icon text, spaces or dots around it
BANNER = re.compile(r"^[^\w\n]*(?:" + "|".join(FRAGMENTS) + r")[^\w\n]*$", re.I | re.M)
# the same words anywhere in a line: for a page's top card, where the description has not begun
LOOSE = re.compile("|".join(FRAGMENTS), re.I)

# What the sites write: used by the tests for both readers
SAMPLES = (
    "No longer accepting applications",
    "Not currently accepting applications",
    "Not accepting applications",
    "This job is no longer accepting applications",
    "This job is no longer available",
    "This job has expired",
    "This job has expired on Indeed",
    "This position has been filled",
    "This job posting is no longer open",
    "Job expired",
    "Applications closed",
    "Applications are closed",
    "Application closed",
    "This job is closed",
    "Position closed",
)


def notice(text: str) -> str:
    """The first line of `text` that is a closed notice, as written (trimmed), else ''."""
    found = BANNER.search(text or "")
    return found.group(0).strip(" \t\r.·•") if found else ""


def notice_in(top: str) -> str:
    """The notice in a page's top card (the text above the description): the same words, even inside a line of
    chips ("Remote · No longer accepting applications"), else ''."""
    return notice(top) or (m.group(0) if (m := LOOSE.search(top or "")) else "")
