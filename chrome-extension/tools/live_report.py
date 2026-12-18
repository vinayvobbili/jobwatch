"""What a live form check prints: each field's verdict, with none of the person's own values in it.

The rows are the extension's own reading of the form after Fill (background.js `analyze`): `value` is what jobwatch
meant to put in (from the profile), `current` what the page holds now. Pure functions, so they are tested without a
browser (tests/test_live_report.py).

Verdicts:
  ok          the page holds what jobwatch meant to put in
  wrong       the page holds something else
  empty       jobwatch had an answer and the page holds none (the fill failed or never ran)
  kept        the page already held an answer and jobwatch had none to compare (left as it was)
  needs-you   no answer on file and the box is empty; the panel's reason goes with it
  suggested   a drafted answer the panel marked for the person to check
"""

from __future__ import annotations

import re

# answers that say nothing about the person, safe to print as they are
GENERIC = re.compile(r"^(yes|no|true|false|select one|"
                     r"(bachelor|master|doctor|associate)('?s)?( degree)?|"
                     r"doctorate|ph\.? ?d|mba|high school( diploma)?)$",
                     re.I)
MIN_MASK = 3  # shorter values ("CO", "06") are not masked inside other text: they'd blank out ordinary words


def norm(text) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def digits(text) -> str:
    return re.sub(r"\D", "", str(text or ""))


def same(value, current, kind: str = "") -> bool:
    """Whether the page's `current` is the answer `value`: equal as words, a date equal as digits (06/2014 = 062014),
    a list's choice either way round (a pill reads "Master's Degree" for "Master's")."""
    v, c = norm(value), norm(current)
    if not v or not c:
        return False
    if v == c:
        return True
    if "," in str(value) and "," in str(current):  # a list of picks (Skills): the same entries in any order
        return sorted(map(norm, str(value).split(","))) == sorted(map(norm, str(current).split(",")))
    if kind == "date":  # a month box reads "9" for the "09" typed in: compare the numbers
        return [int(n) for n in re.findall(r"\d+", v)] == [int(n) for n in re.findall(r"\d+", c)]
    if digits(value) and digits(value) == digits(current) and not re.sub(r"[\d\s/.-]", "", str(value)):
        return True
    if kind in ("combobox", "select", "radio", "buttons") or len(v) > 3:
        return f" {v} " in f" {c} " or f" {c} " in f" {v} "
    return False


ENTRY_KEYS = {"entry": ("work_history",
                        {"work.title": "title", "work.company": "company", "work.location": "location"}),
              "edu": ("education", {"education.school": "school", "education.field": "field"}),
              "cert": ("certifications", {"cert.name": "name"})}


def expect(items: list[dict], context: dict) -> None:
    """Give each entry row the page already holds (its plan drops the answer) what the profile says for it, from
    /ext/context, as `meant`: so a box Add Another filled, or one a model picked from the page's list, is judged too."""
    for it in items:
        for own, (section, keys) in ENTRY_KEYS.items():
            n, key = it.get(own), keys.get(it.get("key") or "")
            rows = context.get(section) or []
            # the row on file the plan matched the entry to (a site may sort entries when it saves), else by number
            at = it.get({"entry": "workRow", "edu": "eduRow"}.get(own, ""), (n or 0) - 1)
            if n and key and not it.get("value") and 0 <= at < len(rows):
                it["meant"] = str(rows[at].get(key) or "")


def verdict(item: dict, suggested: set[str] = frozenset()) -> str:
    value, current = item.get("value") or item.get("meant") or "", item.get("current") or ""
    if not re.search(r"[a-z0-9]", current, re.I):  # an empty date reads "/", an empty list "Select One"
        current = ""
    if re.fullmatch(r"\s*select one\s*", current, re.I):
        current = ""
    if item.get("kind") == "file":
        current = current or ("(listed)" if item.get("listed") else "")
    if item.get("question") in suggested:
        return "suggested"
    if value and current:
        return "ok" if same(value, current, item.get("kind", "")) else "wrong"
    if value:
        return "empty"
    if current:
        return "kept"
    return "needs-you"


def secrets(items: list[dict], extra: list[str] = ()) -> list[str]:
    """Every value of the person's the rows hold (meant and on the page), longest first, to be masked in any text
    printed; generic answers stay readable."""
    found = {str(v).strip() for it in items for v in (it.get("value"), it.get("current"), it.get("meant")) if v}
    found |= {e for e in extra if e}
    keep = [v for v in found if len(v) >= MIN_MASK and not GENERIC.match(v.strip())]
    return sorted(keep, key=len, reverse=True)


def mask(text: str, hidden: list[str]) -> str:
    out = str(text or "")
    for value in hidden:
        out = re.sub(re.escape(value), "‹…›", out, flags=re.I)
    return out


def shown(value, kind: str = "") -> str:
    """A value as the report prints it: a generic answer as it is, a date as its shape (09/9999), anything else as its
    length only."""
    v = str(value or "").strip()
    if not v:
        return "-"
    if kind == "date":
        return re.sub(r"\d", "9", v)
    return v if GENERIC.match(v) else f"‹{len(v)} chars›"


def line(item: dict, suggested: set[str], hidden: list[str], reveal: bool = False) -> str:
    """One row. `reveal` prints a wrong row's two values as they are: for the console of the person checking their own
    form, never for a report that is kept or sent."""
    v = verdict(item, suggested)
    meant = item.get("value") or item.get("meant") or ""
    if reveal and v == "wrong":
        return (f"  wrong      {item.get('kind', ''):<9} {item.get('question')}: "
                f"meant {meant!r}, page {item.get('current')!r}")
    q = mask(" ".join(str(item.get("question") or "?").split()), hidden)[:70]
    where = next((item[k] and f"{k}{item[k]}" for k in ("entry", "edu", "cert") if item.get(k)), "")
    why = ""
    result = item.get("result") or {}
    if v in ("needs-you", "empty", "wrong"):
        why = result.get("error") or item.get("note") or ""
    opts = ""
    if v in ("needs-you", "empty", "wrong") and item.get("options"):  # the form's own list: what there was to pick from
        opts = f"  options ({len(item['options'])}): " + " | ".join(
            o if mask(o, hidden) == o else f"{shown(o)} {mask(o, hidden)[:60]}" for o in item["options"][:40])
    req = "*" if item.get("required") else " "
    kind = item.get("kind", "")
    return (f"  {v:<10}{req} {kind:<9} {where:<7} {q:<70} meant={shown(meant, kind)} "
            f"page={shown(item.get('current'), kind)}" + (f" from={item['source']}" if item.get("source") else "")
            + (" [unticked]" if item.get("value") and not item.get("checked") else "")
            + (f"  ({mask(why, hidden)})" if why else "") + opts)


def report(items: list[dict], suggested: set[str] = frozenset(), extra: list[str] = (),
           only: set[str] = frozenset(), reveal: bool = False) -> tuple[str, dict]:
    """The lines for every row (or only the rows with a verdict in `only`), and the count of each verdict."""
    hidden = secrets(items, extra)
    counts: dict[str, int] = {}
    for it in items:
        v = verdict(it, suggested)
        counts[v] = counts.get(v, 0) + 1
    rows = [it for it in items if not only or verdict(it, suggested) in only]
    return "\n".join(line(it, suggested, hidden, reveal) for it in rows), counts
