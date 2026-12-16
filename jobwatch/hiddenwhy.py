"""Why one role is hidden, in plain words, for a company's hidden-roles list: the filter's name as a person says it
("title filter", "excluded", "place", "fit") and a short detail ("“Recruiter” is a word your job titles never show").

The verdict is never decided here: it is filters.rejection's (kind, why), the code that hides a role at view time. This
only words it; for a title it asks ruletry which word or rule keeps the title out."""

from __future__ import annotations

from . import ruletry
from .filters import Filters, hidden_short
from .models import Job
from .plainrules import view

LABELS = {"title": "title filter", "company": "excluded", "excluded": "excluded", "fit": "fit"}
MISSING_SHOWN = 3  # the words a closest title rule still needs, named at most


def _title_detail(job: Job, f: Filters) -> str:
    """Which word of the title the title rules never show, or what the closest rule still lacks."""
    got = ruletry.try_title({"titles": list(f.titles)}, job.listed_title)
    if got.get("word"):
        return f"“{got['word']}” is a word your job titles never show"
    near = got.get("near")
    if near:
        parts = view(f.titles[near["index"]], "titles").get("parts") or []
        words = [parts[k]["chips"][0]["text"] for k in near["missing"] if k < len(parts) and parts[k]["chips"]]
        if words:
            return "no title rule finds all its words; the closest still needs " + ", ".join(words[:MISSING_SHOWN])
    return "none of your job titles match it"


def _excluded_detail(why: str) -> str:
    """The words of a rejection's `why` ("company 'Initech'", "title matches 'manager'", "text matches 'red team'")."""
    for prefix, said in (("company ", "company {} is on your leave-out list"),
                         ("title matches ", "its title has {}, a word you leave out"),
                         ("text matches ", "its posting mentions {}, which you leave out")):
        if why.startswith(prefix):
            return said.format(why[len(prefix):])
    return why


def hidden_words(job: Job, f: Filters, kind: str, why: str) -> dict:
    """{label, detail} for a role filters.rejection hid as (kind, why). A place keeps its own short line (detail is
    empty: the tooltip's sentence says it); the other filters (pay, age, department, client) read as they did."""
    if kind == "place":
        return {"label": "place", "detail": ""}
    if kind == "title":
        return {"label": LABELS[kind], "detail": _title_detail(job, f)}
    if kind in ("company", "excluded"):
        return {"label": LABELS[kind], "detail": _excluded_detail(why)}
    if kind == "fit":
        return {"label": LABELS[kind], "detail": f"{why.removeprefix('fit ')}, below your cut-off of {f.min_fit}"}
    return {"label": hidden_short(kind, why), "detail": ""}
