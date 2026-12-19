"""Which model writes and checks what Prepare makes, and at what effort (`prepare:` in the watchlist, the Settings card
"Prepare"). It doesn't add a second list of models: a choice is one step of `llm.order`, which that Prepare step then
tries first (llmorder.steps, and resume-kit through $RESUME_KIT_MODEL); the rest of the order still stands behind it.

    prepare:
      model: claude            # the writing steps: bullet picks, headline and summary, keywords, cover letter
      effort: medium           # the Claude API's effort for them (low, medium, high, max)
      check_model: "agy:gemini-4-hydrogen-high"   # the final check, when it should differ
      check_effort: ""

Unset (the default) changes nothing: llm.order (or each feature's own setting) decides, and Claude gets the API's
default effort (high). Effort is offered only for Claude: an agy model's id carries its effort, and the local model has
none.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # config.py reads the setting with parse(): nothing of it is imported at load
    from .config import Config

EFFORTS = ("low", "medium", "high", "max")


@dataclass(frozen=True)
class Prepare:
    model: str = ""
    effort: str = ""
    check_model: str = ""
    check_effort: str = ""


def parse(raw, path: Path) -> Prepare:
    from .config import ConfigError
    if not raw:
        return Prepare()
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: prepare looks like {{model: claude, effort: medium}}, got {raw!r:.80}")
    unknown = set(raw) - set(Prepare.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"{path}: unknown prepare setting(s): {', '.join(sorted(unknown))}")
    got = {k: str(v).strip() for k, v in raw.items() if v not in (None, "")}
    for k in ("effort", "check_effort"):
        if got.get(k) and got[k] not in EFFORTS:
            raise ConfigError(f"{path}: prepare.{k} is one of {', '.join(EFFORTS)}, got {got[k]!r}")
    return Prepare(**got)


def _step(cfg: Config, want: str) -> tuple[str, str]:
    """(backend, model) of llm.order the setting names, ("", "") when it names none there (then the order decides)."""
    if not want:
        return "", ""
    from .config import fallback_entry
    from .llmorder import steps
    backend, model = fallback_entry(want)
    return next(((b, m) for b, m in steps_plain(cfg, steps) if b == backend and (not model or m == model)), ("", ""))


def choice(cfg: Config, step: str) -> tuple[tuple[str, str], str]:
    """((backend, model) to try first, the Claude effort) for a Prepare step ("check" or a writing one)."""
    p = cfg.prepare
    model, effort = (p.check_model or p.model, p.check_effort or p.effort) if step == "check" else (p.model, p.effort)
    first = _step(cfg, model)
    return first, effort if first[0] in ("claude", "") else ""


def choices(cfg: Config) -> list[dict]:
    """What the Settings card offers: each step of llm.order, with its price in plain words and whether it takes an
    effort. Empty without llm.order: the card then says where to turn the cloud on."""
    from .llmorder import name, steps
    from .preptrace import price_note
    return [{"value": f"{b}:{m}" if b != "local" and m else b, "label": name(b, m), "price": price_note(b, m),
             "effort": b == "claude"} for b, m in steps_plain(cfg, steps)]


def steps_plain(cfg: Config, steps) -> list[tuple[str, str]]:
    """llm.order's steps as configured, not as a running Prepare step reorders them."""
    from . import callrec
    if (run := callrec.active()) is None:
        return steps(cfg)
    before, run.first = run.first, ("", "")
    try:
        return steps(cfg)
    finally:
        run.first = before
