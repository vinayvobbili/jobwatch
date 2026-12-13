"""The LinkedIn conversation to open for each person, from messages.csv's CONVERSATION ID column: a link for you to
click. Only the id is kept, never a message, and jobwatch never fetches linkedin.com."""

from __future__ import annotations

import re

_ID = re.compile(r"[A-Za-z0-9_=+-]+")  # anything else is not put into a link


def thread_url(conversation: str) -> str:
    """The conversation's page on LinkedIn, or "" when there is no id that can go in a link."""
    if not _ID.fullmatch(conversation or ""):
        return ""
    return f"https://www.linkedin.com/messaging/thread/{conversation}/"


def best_threads(messages: list[tuple[str, str, set[str]]]) -> dict[str, str]:
    """{person: conversation id} from (conversation id, day, the others in that message): the person's most recent
    one-to-one conversation, else their most recent group one. Everyone in any of a conversation's messages counts
    as in it, so a group is a group even where a message names one of them only."""
    members: dict[str, set[str]] = {}
    latest: dict[str, str] = {}
    for cid, day, others in messages:
        if thread_url(cid):
            members.setdefault(cid, set()).update(others)
            latest[cid] = max(day, latest.get(cid, ""))
    best: dict[str, tuple[bool, str, str]] = {}
    for cid, people in members.items():
        rank = (len(people) == 1, latest[cid], cid)
        for person in people:
            best[person] = max(rank, best.get(person, rank))
    return {person: rank[2] for person, rank in best.items()}
