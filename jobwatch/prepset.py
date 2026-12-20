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
class Overnight:
    """prepare.overnight (prepnight.py): packets for queued jobs made each night through the Message Batches API.
    Off unless turned on."""
    on: bool = False
    at: str = "22:00"   # on the hour or half hour, this computer's time
    ready: int = 5      # packets kept ready to review: the best queued jobs by fit
    min_fit: int = 80   # no packet for a job whose fit score is below this


ATS_FLOOR = 70  # prepare.ats_floor: the share of a posting's real keywords a ready packet's resume shows (prepgate.py)


@dataclass(frozen=True)
class Prepare:
    model: str = ""
    effort: str = ""
    check_model: str = ""
    check_effort: str = ""
    overnight: Overnight = Overnight()
    ats_floor: int = ATS_FLOOR  # 0: no bar, every finished packet counts as ready


def _as_typed(raw):
    """prepare.overnight as the person typed it: YAML 1.1 reads a bare `on:` key as true and an unquoted 22:00 as
    1320 (minutes, base 60)."""
    if not isinstance(raw, dict):
        return raw
    raw = {("on" if k is True else k): v for k, v in raw.items()}
    at = raw.get("at")
    if isinstance(at, int) and not isinstance(at, bool):
        raw["at"] = f"{at // 60:02d}:{at % 60:02d}"
    return raw


def written(raw) -> dict:
    """The `prepare:` block for the Settings page, its overnight keys read back as typed (_as_typed)."""
    if not isinstance(raw, dict):
        return {}
    return {**raw, "overnight": _as_typed(raw["overnight"])} if "overnight" in raw else raw


def _overnight(raw, path: Path) -> Overnight:
    from .config import ConfigError
    if not raw:
        return Overnight()
    shape = "prepare.overnight looks like {on: true, at: \"22:00\", ready: 5, min_fit: 80}"
    raw = _as_typed(raw)
    if not isinstance(raw, dict) or set(raw) - set(Overnight.__dataclass_fields__):
        raise ConfigError(f"{path}: {shape}, got {raw!r:.80}")
    on, at = raw.get("on", False), str(raw.get("at") or Overnight.at).strip()
    if not isinstance(on, bool):
        raise ConfigError(f"{path}: prepare.overnight.on is true or false, got {on!r}")
    h, _, m = at.partition(":")
    if not (h.isdigit() and m in ("00", "30") and 0 <= int(h) <= 23):
        raise ConfigError(f"{path}: prepare.overnight.at is a time on the hour or half hour (\"22:00\"), got {at!r}")
    nums = {}
    for k, low, high in (("ready", 1, 50), ("min_fit", 0, 100)):
        v = raw.get(k, getattr(Overnight, k))
        if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= high:
            raise ConfigError(f"{path}: prepare.overnight.{k} is a whole number from {low} to {high}, got {v!r}")
        nums[k] = v
    return Overnight(on=on, at=f"{int(h):02d}:{m}", **nums)


def parse(raw, path: Path) -> Prepare:
    from .config import ConfigError
    if not raw:
        return Prepare()
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: prepare looks like {{model: claude, effort: medium}}, got {raw!r:.80}")
    unknown = set(raw) - set(Prepare.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"{path}: unknown prepare setting(s): {', '.join(sorted(unknown))}")
    got = {k: str(v).strip() for k, v in raw.items() if v not in (None, "") and k not in ("overnight", "ats_floor")}
    for k in ("effort", "check_effort"):
        if got.get(k) and got[k] not in EFFORTS:
            raise ConfigError(f"{path}: prepare.{k} is one of {', '.join(EFFORTS)}, got {got[k]!r}")
    floor = raw.get("ats_floor", ATS_FLOOR)
    floor = 0 if floor is False else ATS_FLOOR if floor in (None, "") else floor  # `ats_floor: off` is no bar
    if isinstance(floor, bool) or not isinstance(floor, int) or not 0 <= floor <= 100:
        raise ConfigError(f"{path}: prepare.ats_floor is a whole number from 0 to 100 (0: no bar), got {floor!r}")
    return Prepare(**got, overnight=_overnight(raw.get("overnight"), path), ats_floor=floor)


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
