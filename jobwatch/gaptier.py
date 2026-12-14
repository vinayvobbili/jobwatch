"""How honestly you could answer for each gap of a fit score: its tier.

The scorer (shortlist-ai) tiers every requirement it judges partly or not met, and jobwatch keeps that on the score's
requirement rows (score.requirement_rows):

  hard   a specific hands-on tool, skill or credential your profile lacks: years of experience can't stand in for it.
  soft   not stated outright, but something the profile shows would honestly cover it (years, seniority, the scale of
         past work, adjacent work); the row's covered_by says what.
  close  nearly met: the profile shows it, but not in the posting's words or with weaker evidence.

A fit read back carries "gap_tiers": [{gap, tier, covered_by?}] for the gaps (fit.gaps, or fit.soft_gaps when it has
none of its own), one per requirement (a gap string joined with " · " is split first, see gaplist.py). Two sources:

- the scorer's tier, matched to the gap by the requirement's wording. A score made before the scorer tiered, or by an
  edited prompt that doesn't ask, has none: such a gap is left untiered and the page shows it as it always did.
- your guardrails (guardrails.yaml beside the profile: resume-kit's `forbidden` rules, the claims you never make).
  A gap that trips one is hard, whatever the scorer said and even in an old score, unless a model read the line and
  found it can be met without that claim ("Anthropic, OpenAI or AWS Bedrock": see gapjudge.py). With no model, or
  none asked yet, the pattern decides. It runs when the score is read, so a rule added later applies at once.

Nothing here changes a score, its must-haves or any verdict.
"""

from __future__ import annotations

import re
from pathlib import Path

from .gapjudge import key, tripped
from .gaplist import gap_items, split_gap

# what score.soft_gaps adds after a requirement: "(must-have, missing)", "(nice to have, partly)"
_SOFT_SUFFIX = re.compile(r"\s*\((?:must-have|nice to have), (?:missing|partly)\)$")
TIERS = ("hard", "soft", "close")
GUARDRAIL_WHY = "Your guardrails list a claim like this one that you never make."

_CACHE: dict[Path, tuple[float, tuple]] = {}


def load_rules(profile: Path | None) -> tuple:
    """The `forbidden` rules of the guardrails.yaml beside the profile (scorecontext.guardrails), kept until the file
    changes; none when there is no profile or no file."""
    from .scorecontext import guardrails

    path = profile.parent / "guardrails.yaml" if profile else None
    if not path:
        return ()
    try:
        stamp = path.stat().st_mtime
    except OSError:
        return ()
    if (hit := _CACHE.get(path)) and hit[0] == stamp:
        return hit[1]
    rules = tuple(guardrails(path))
    _CACHE[path] = (stamp, rules)
    return rules


def _requirement_tiers(fit: dict) -> dict[str, dict]:
    """The scorer's tier for each requirement row that has one, by the requirement's normalized wording."""
    from .scorecontext import _norm

    return {_norm(r.get("requirement", "")): r for r in fit.get("requirements") or [] if r.get("tier") in TIERS}


def tiers(fit: dict | None, rules: tuple = (), judged: dict[str, bool] | None = None) -> list[dict]:
    """[{gap, tier, covered_by?}] for the gaps of `fit` that have a tier (see the module's doc), in the gaps' order.
    judged: gapjudge.load's answers on the lines that trip a guardrail."""
    if not fit:
        return []
    from .score import soft_gaps
    from .scorecontext import _norm

    rows = _requirement_tiers(fit)
    out, seen = [], set()
    for gap in fit.get("gaps") or soft_gaps(fit):
        for part in split_gap(gap):
            if part in seen:
                continue
            seen.add(part)
            hits = tripped(part, rules) if rules else []
            if hits and (judged or {}).get(key(part, hits)) is not False:
                out.append({"gap": part, "tier": "hard", "covered_by": GUARDRAIL_WHY})
                continue
            row = rows.get(_norm(part)) or rows.get(_norm(_SOFT_SUFFIX.sub("", part)))
            if row:
                entry = {"gap": part, "tier": row["tier"]}
                if row["tier"] == "soft" and row.get("covered_by"):
                    entry["covered_by"] = row["covered_by"]
                out.append(entry)
    return out


def annotate(fit: dict | None, rules: tuple = (), judged: dict[str, bool] | None = None) -> dict | None:
    """The fit with its gap tiers under "gap_tiers"; the fit itself when no gap has one."""
    if found := tiers(fit, rules, judged):
        return {**fit, "gap_tiers": found}
    return fit


def ordered(fit: dict | None, soft: bool = True) -> list[dict]:
    """Every gap of `fit` as {gap, tier, covered_by} (tier None when the scorer placed none), joined entries split,
    hard first, then soft, close and the untiered, each group in the gaps' order. For the prep sheet and the
    terminal; the page does the same in gapRows. soft: a fit with no gaps of its own lists what it judged missing
    or partly shown (score.soft_gaps), as a job card does."""
    if not fit:
        return []
    from .score import soft_gaps

    found = {t["gap"]: t for t in fit.get("gap_tiers") or tiers(fit)}
    items = [{"gap": g, "tier": (t := found.get(g, {})).get("tier"), "covered_by": t.get("covered_by", "")}
             for g in gap_items(fit.get("gaps") or (soft_gaps(fit) if soft else []))]
    return sorted(items, key=lambda i: TIERS.index(i["tier"]) if i["tier"] else len(TIERS))


def say(item: dict) -> str:
    """One ordered gap as a line: "Kafka (hard gap)", "Go (soft gap: covered by ten years of platform work)"."""
    if not item["tier"]:
        return item["gap"]
    why = item["covered_by"].strip().rstrip(".")
    return f"{item['gap']} ({item['tier']} gap" + (f": {why[:1].lower()}{why[1:]}" if why else "") + ")"
