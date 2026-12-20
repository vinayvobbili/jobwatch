"""What each model call of a Prepare step was, kept per job for the dialog's "How this was made": which model
answered, through what (the Claude API, agy or this computer), the effort sent, the tokens, and what it cost by the
prices the spend ledger uses (scorestats.PRICES). An answer a tool took from its cache cost nothing new; a model that
didn't answer is kept with why, so the dialog can say the next one took over.

A Prepare step runs inside `recording(store, key, step)`: jobwatch's own calls (llmorder, writer, fitwording) add a
row through `note` and `usage`, and resume-kit's come back through its call log (`kit()`, RESUME_KIT_CALL_LOG). The
step's rows replace its last run's in covers/<job>/calls.json. A step run again inside another (a rebuild in the final
check) adds to the one that is running. Outside a recording nothing is kept.
"""

from __future__ import annotations

import json
import os
import tempfile
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

FILE = "calls.json"
STEPS = {"resume": "Resume", "check": "Final check", "cover": "Cover letter"}
API_DEFAULT = "high (API default)"


@dataclass
class _Run:
    folder: Path
    step: str
    what: str
    first: tuple[str, str] = ("", "")   # (backend, model) the Prepare setting puts first; ("", "") keeps llm.order
    effort: str = ""                    # the effort sent to the Claude API; "" sends none
    rows: list[dict] = field(default_factory=list)


_RUN: ContextVar[_Run | None] = ContextVar("prepare_calls", default=None)


def active() -> _Run | None:
    return _RUN.get()


@contextmanager
def recording(folder: Path, step: str, first: tuple[str, str] = ("", ""), effort: str = ""):
    """Keep the model calls made inside as `step`'s ("resume", "check", "cover") in `folder` (the job's covers
    folder). Inside another recording, the calls go to that one."""
    if _RUN.get() is not None:
        yield _RUN.get()
        return
    run = _Run(folder, step, STEPS.get(step, step), first, effort)
    token = _RUN.set(run)
    try:
        yield run
    finally:
        _RUN.reset(token)
        _save(run)


@contextmanager
def what(label: str):
    """Name the calls made inside ("Headline and summary") within the step that is running."""
    run = _RUN.get()
    if run is None:
        yield
        return
    before, run.what = run.what, label
    try:
        yield
    finally:
        run.what = before


def note(route: str, model: str = "", **more) -> None:
    """One call (or one that failed: failed="why"; one answered from a cache: cached=True)."""
    if (run := _RUN.get()) is not None:
        run.rows.append({"what": run.what, "route": route, "model": model or "",
                         **{k: v for k, v in more.items() if v not in (None, "", False)}})


def usage(model: str, used: dict, batch: bool = False) -> None:
    """A Claude call's tokens, told after its answer: on that call's row. batch: answered by the Message Batches API,
    at half price (callbook.py)."""
    if (run := _RUN.get()) is None:
        return
    row = next((r for r in reversed(run.rows) if r["route"] == "claude" and "usage" not in r and not r.get("failed")),
               None)
    if row is None:
        note("claude", model)
        row = run.rows[-1]
    row["usage"] = {k: used.get(k, 0) for k in ("input_tokens", "output_tokens", "cache_write_tokens",
                                                "cache_read_tokens")}
    row["model"] = row["model"] or model
    if batch:
        row["batch"] = True


def effort() -> str:
    run = _RUN.get()
    return run.effort if run else ""


def first() -> tuple[str, str]:
    run = _RUN.get()
    return run.first if run else ("", "")


@contextmanager
def kit():
    """The environment to run resume-kit with (its call log, and the model and effort the Prepare setting chose); its
    calls join the step's rows when it is done. {} outside a recording."""
    run = _RUN.get()
    if run is None:
        yield {}
        return
    fd, path = tempfile.mkstemp(prefix="jobwatch-calls-", suffix=".jsonl")
    os.close(fd)
    backend, model = run.first
    env = {"RESUME_KIT_CALL_LOG": path,
           # resume-kit's claude entry is its credit step, whatever model it names: "claude" finds it
           **({"RESUME_KIT_MODEL": f"{backend}:{model}" if model and backend == "agy" else backend}
              if backend else {}),
           **({"RESUME_KIT_EFFORT": run.effort} if run.effort else {})}
    try:
        yield env
    finally:
        try:
            for line in Path(path).read_text(encoding="utf-8").splitlines():
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and row.get("what"):
                    run.rows.append({k: v for k, v in row.items() if k in KEYS})
        except OSError:
            pass
        Path(path).unlink(missing_ok=True)


KEYS = ("what", "route", "model", "effort", "usage", "cached", "failed", "batch")


def _save(run: _Run) -> None:
    path = run.folder / FILE
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
        kept = kept if isinstance(kept, dict) else {}
    except (OSError, ValueError):
        kept = {}
    kept[run.step] = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "rows": run.rows}
    try:
        run.folder.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.new")
        tmp.write_text(json.dumps(kept, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass  # the dialog then says nothing was kept for this step


def load(folder: Path) -> dict:
    try:
        kept = json.loads((folder / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return kept if isinstance(kept, dict) else {}
