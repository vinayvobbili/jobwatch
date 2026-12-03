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


# What a site shows in place of a posting it no longer has: not a closed notice above the description, but a page with
# nothing on it but these words (LinkedIn: "Job id provided may not be valid or the job posting has been removed.",
# Indeed: "We can't find this page", with HTTP 404). The extension's reader has the same list (GONE_FRAGMENTS). The
# words hedge ("may not be valid", "isn't available right now"), so one sighting marks the job as may-have-closed and a
# second look settles it (autoread.report); either way it is an answer about the job, never a sign of trouble.
GONE_FRAGMENTS = (
    r"job id provided may not be valid or the job posting has been removed",
    r"we can[’']t find this page",
)
GONE = re.compile("|".join(GONE_FRAGMENTS), re.I)
GONE_SAMPLES = (
    "Job id provided may not be valid or the job posting has been removed.",
    "We can’t find this page",
    "We can't find this page",
)
GONE_HEAD = 3000  # the gone words are looked for this far into a page's text: they are its first lines, never deeper


def gone(text: str) -> str:
    """The line of a page's text that says its posting is gone, as written (trimmed), else ''."""
    head = (text or "")[:GONE_HEAD]
    m = GONE.search(head)
    if not m:
        return ""
    start, end = head.rfind("\n", 0, m.start()) + 1, head.find("\n", m.end())
    return head[start:end if end >= 0 else len(head)].strip()


def notice(text: str) -> str:
    """The first line of `text` that is a closed notice, as written (trimmed), else ''."""
    found = BANNER.search(text or "")
    return found.group(0).strip(" \t\r.·•") if found else ""


def notice_in(top: str) -> str:
    """The notice in a page's top card (the text above the description): the same words, even inside a line of
    chips ("Remote · No longer accepting applications"), else ''."""
    return notice(top) or (m.group(0) if (m := LOOSE.search(top or "")) else "")
