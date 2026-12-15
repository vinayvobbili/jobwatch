"""`jobwatch doctor`: why a draft failed, in one screen, from what is on this computer.

It reads the UI's log (service.py: ~/Library/Logs/jobwatch-ui.log) for errors, grouped by root cause, and for the line
each draft request leaves (uilog.py); asks the local model server named by chat.local_url() for a tiny completion,
twice when the first is slow (a model that has to load answers its first call late and the next at once); looks at
the server's launchd job and the scoring chain's state; and ends with one sentence when a known cause fits.

A log line is read only for its shape: an error's class and message (the UI's own lines say nothing more), a draft
request's endpoint, backend, time and outcome. Nothing else in the log is copied out of it.
"""

from __future__ import annotations

import json
import plistlib
import re
import sys
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from . import chat, credit, localmodel, logtail, service, uilog, updatecheck
from .config import fallback_entry
from .watch import chain_steps, paused_steps

COLD_SECONDS = 10  # a first completion slower than this, with a fast second one, is a model that had to load
DRAFT_WAIT = 120  # seconds the extension waits for a draft (DRAFT_TIMEOUT_MS in chrome-extension/lib.js)
LOG_BYTES = 1024 * 1024  # how much of the log's end is read
GROUPS = 6  # error groups shown
CLIENT = "client gave up"
CLIENT_CLASSES = {c.__name__ for c in uilog.CLIENT_GONE}
PROBE_ASK = [{"role": "user", "content": "Reply with the word ok."}]

_ONE_LINE = re.compile(r"jobwatch(?: ui)?: (?P<body>.+)$")
_CLASS = re.compile(r"\b(?P<cls>[A-Z]\w*(?:Error|Exception|Timeout|Unavailable))\b: ?(?P<msg>.*)$")
_EXCEPTION = re.compile(r"(?P<cls>[\w.]+)(?:: ?(?P<msg>.*))?$")
_SINCE = re.compile(r"(\d+)\s*([mhd])")
_CREDIT = re.compile(r"credit balance|insufficient|billing|out of credit|quota", re.IGNORECASE)
_TIMEOUT = re.compile(r"timed? ?out|Timeout", re.IGNORECASE)


def cutoff(since: str, now: datetime | None = None) -> datetime | None:
    """When --since starts, local time: "today" is this day's midnight, "30m", "1h" or "2d" that long ago; empty,
    all the log holds."""
    text, now = (since or "").strip().lower(), now or datetime.now()
    if not text:
        return None
    if text == "today":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    if m := _SINCE.fullmatch(text):
        return now - timedelta(**{{"m": "minutes", "h": "hours", "d": "days"}[m.group(2)]: int(m.group(1))})
    raise ValueError(f"--since is today, or a time ago such as 30m, 1h or 2d, not {since!r}")


def _norm(text: str) -> str:
    return re.sub(r"\d+", "N", " ".join(text.split()))[:100]


class Scan:
    """The errors and the draft requests in a log's lines, each with the time it was written (None before the log
    carried times: a traceback has none of its own and takes the time of the line before it)."""

    def __init__(self):
        self.errors: list[tuple[datetime | None, str, str]] = []  # (time, key, label)
        self.drafts: list[tuple[datetime, dict]] = []
        self.stamped = False  # some line carried a time
        self._at: datetime | None = None
        self._last: str | None = None  # the class of the error line just read: the traceback after it is the same one
        self._tb = False  # inside a traceback
        self._seen = False  # its current exception line has been read
        self._first = ""  # the first exception of the traceback: the root cause of a chain

    def error(self, cls: str, msg: str):
        if cls in CLIENT_CLASSES:
            self.errors.append((self._at, CLIENT, CLIENT))
        else:
            label = f"{cls}: {msg}" if cls and msg else cls or msg
            self.errors.append((self._at, _norm(label), " ".join(label.split())[:90]))

    def _end_traceback(self):
        self._tb = False
        if m := _EXCEPTION.match(self._first):
            cls = m["cls"].rsplit(".", 1)[-1]
            if self._last == cls:  # the "jobwatch ui: extension: BrokenPipeError" line before it counted it already
                self._last = None
            else:
                self.error(cls, m["msg"] or "")
        self._first = ""

    def feed(self, row: str):
        if self._tb:
            text = row.strip()
            if not text or row[0].isspace() or text.startswith(("During handling", "The above exception")):
                return
            if text.startswith("Traceback (most recent call last)"):
                self._seen = False
                return
            if not self._seen:  # the exception line
                self._seen = True
                self._first = self._first or text
                return
            self._end_traceback()
        parsed = logtail.parse_line(row)
        if parsed["at"]:
            self._at, self.stamped = datetime.fromisoformat(parsed["at"]), True
        text = parsed["text"]
        if text.startswith("Traceback (most recent call last)"):
            self._tb, self._seen, self._first = True, False, ""
        elif text.startswith(("Exception occurred during processing", "---")):
            return  # between an error line and its traceback
        elif (ext := uilog.parse_ext(text)) is not None:
            if self._at:
                self.drafts.append((self._at, ext))
            if ext["outcome"] == "client-gone":
                self.error("BrokenPipeError", "")
            elif ext["outcome"] == "error":
                if self._last == ext["error"]:
                    self._last = None
                else:
                    self.error(ext["error"], ext["msg"])
        elif (m := _ONE_LINE.match(text)) and not m["body"].startswith("ext "):
            body = m["body"]
            found = _CLASS.search(body)
            if body.startswith("client gone"):
                self.error("BrokenPipeError", "")
                self._last = None
            elif found:
                self.error(found["cls"], found["msg"])
                self._last = found["cls"]
            else:
                self.error("", body)
                self._last = None
        else:
            self._last = None

    def finish(self):
        if self._tb:
            self._end_traceback()


def read_log(path: Path, since: datetime | None = None) -> dict | None:
    """{errors, drafts, undated, any_dated}: the errors grouped by root cause ([{cause, count, last}], the most
    first; "last" is when it was last written, "" when the log had no times yet) and the draft requests since then,
    oldest first. None when there is no such log. A log from before it carried times can't be cut by --since: all
    of it is read, and `dated` says so."""
    rows = logtail.tail(path, lines=10 ** 7, max_bytes=LOG_BYTES)
    if rows is None:
        return None
    scan = Scan()
    for row in rows:
        scan.feed(row)
    scan.finish()
    dated = scan.stamped
    groups: dict[str, dict] = {}
    for at, key, label in scan.errors:
        if dated and (at is None or (since and at < since)):
            continue
        g = groups.setdefault(key, {"cause": label, "count": 0, "last": None})
        g["count"] += 1
        g["last"] = max([t for t in (g["last"], at) if t], default=None)
    out = sorted(groups.values(), key=lambda g: (-g["count"], g["cause"]))
    drafts = [{"at": at, **d} for at, d in scan.drafts if not since or at >= since]
    return {"errors": out, "drafts": drafts, "dated": dated}


def _timed(ask: Callable[[], object]) -> float:
    started = time.monotonic()
    ask()
    return time.monotonic() - started


def _complete():
    """A tiny completion, through the path a draft takes (chat.reply, the local backend)."""
    return "".join(p for p in chat.reply("local", "", PROBE_ASK, max_tokens=5) if isinstance(p, str))


def probe_model(url: str, ask: Callable[[], object] = _complete) -> dict:
    """{url, reachable, model, first_s, second_s, cold, busy, error}: whether the server at `url` answers GET
    /models (which never loads a model), the time of a tiny completion, and, when that took over COLD_SECONDS, of a
    second one. `cold`: the first was slow and the second fast, so the model was loading, not slow."""
    out = {"url": url, "reachable": False, "model": None, "first_s": None, "second_s": None, "cold": False,
           "busy": False, "error": ""}
    out["model"] = localmodel.running_model(url)
    if out["model"] is None:
        out["error"] = "no answer to GET /models"
        return out
    out["reachable"], out["busy"] = True, chat.local_busy()
    try:
        out["first_s"] = round(_timed(ask), 2)
        if out["first_s"] > COLD_SECONDS:
            out["second_s"] = round(_timed(ask), 2)
            out["cold"] = out["second_s"] < COLD_SECONDS and out["second_s"] < out["first_s"] / 2
    except Exception as e:  # the server is up but won't complete: say how
        out["error"] = f"{type(e).__name__}: {' '.join(str(e).split())[:120]}"
    return out


def launchd_job(url: str, agents: Path | None = None) -> str:
    """The label of the launchd job that serves `url` (its --port is the URL's), or "": the label isn't in the
    watchlist, so the user's agents are read."""
    port = urlsplit(url).port
    for plist in sorted((agents or Path.home() / "Library" / "LaunchAgents").glob("*.plist")):
        try:
            job = plistlib.loads(plist.read_bytes())
        except (OSError, ValueError):  # plistlib.InvalidFileException is a ValueError
            continue
        args = [str(a) for a in job.get("ProgramArguments", [])]
        if port and "--port" in args and args[args.index("--port") + 1:][:1] == [str(port)]:
            return str(job.get("Label", ""))
    return ""


def launchd_state(label: str, run: Callable[..., object] = service._launchctl) -> dict:
    """{label, state, pid, exit}: what `launchctl print gui/UID/LABEL` says of the job; state "not loaded" when
    launchd doesn't know it."""
    r = run("print", f"{service._domain()}/{label}", check=False)
    if r.returncode:
        return {"label": label, "state": "not loaded", "pid": None, "exit": None}
    found = {k: re.search(rf"^\s*{pat}", r.stdout, re.MULTILINE) for k, pat in
             (("state", r"state = (\S+)"), ("pid", r"pid = (\d+)"), ("exit", r"last exit code = (.+?)\s*$"))}
    return {"label": label, "state": found["state"][1] if found["state"] else "unknown",
            "pid": int(found["pid"][1]) if found["pid"] else None,
            "exit": found["exit"][1] if found["exit"] else None}


def launchd_of(url: str) -> dict | None:
    """The state of the launchd job that serves `url`, or None when there is none (not a Mac, or no such job)."""
    label = launchd_job(url) if sys.platform == "darwin" else ""
    return launchd_state(label) if label else None


def scoring_status(cfg, store) -> dict:
    """The chain a fit score is made by, each step with its pause if it has one, and the Claude credit step's state
    (what `jobwatch scorers` and `jobwatch credit` say), plus the backend the extension's drafts use."""
    paused = paused_steps(cfg, store)
    steps = [{"step": s.removesuffix(":"), "paused": (paused[s]["reason"] if s in paused else "")}
             for s in chain_steps(cfg)]
    credits = [{"entry": ":".join(fallback_entry(c["entry"])), "skipped": c["skipped"]}
               for c in credit.status(cfg, store)]
    return {"steps": steps, "credit": credits, "chat": cfg.chat.backend}


def likely_cause(errors: list[dict], drafts: list[dict], model: dict | None, scoring: dict) -> str:
    """One plain sentence for the first rule that fits, else "". `model` is the probe (None when it was skipped)."""
    drafted = " ".join(f"{d['error']} {d['msg']}" for d in drafts)
    said = " ".join([*(g["cause"] for g in errors), drafted])
    gave_up = any(g["cause"] == CLIENT for g in errors) or any(d["outcome"] == "client-gone" for d in drafts)
    # a model server that isn't there is a cause only where something uses it: drafts, a scoring step or a logged call
    on_local = scoring["chat"] == "local" or any(s["step"].split(":")[0] == "local" for s in scoring["steps"]) \
        or any(str(d.get("backend") or "").startswith("local") for d in drafts)
    if (model is not None and not model["reachable"] and on_local) or re.search("no (local )?model server", said, re.I):
        return ("the local model server is not answering, so drafts on it fail: start it (launchctl kickstart -k "
                "on its launchd job, shown above).")
    paused = " ".join(s["paused"] for s in scoring["steps"] if s["step"].startswith("claude") and s["paused"])
    if _CREDIT.search(said) or (scoring["chat"] == "claude" and (_CREDIT.search(paused) or any(
            c["skipped"] and "cap" in c["skipped"] for c in scoring["credit"]))):
        return "Claude's API credit or quota is used up: the step is paused or refused (see the scoring line)."
    if _TIMEOUT.search(drafted):  # a draft's own call: other timeouts in the log (a pay lookup) are not why it failed
        return "an API call timed out: the backend answered too slowly, or not at all, before the call gave up."
    if gave_up and model and model["cold"]:
        return (f"the extension gave up waiting ({DRAFT_WAIT} s) before a cold local model answered: its first "
                f"call took {model['first_s']:.1f} s and the next {model['second_s']:.1f} s.")
    if gave_up and any(d["ms"] >= DRAFT_WAIT * 1000 * 0.9 for d in drafts):
        return f"a draft ran past the {DRAFT_WAIT} s the extension waits, and the extension gave up."
    if gave_up:
        now = f"; the probe took {model['first_s']:.1f} s now" if model and model["first_s"] is not None else ""
        return f"the extension gave up before the answer came (the model may have been busy or loading){now}."
    return ""


def run(cfg, store, since: str = "", drafts: int = 10, log: Path | None = None,
        probe: Callable[[str], dict] | None = probe_model, now: datetime | None = None,
        launchd: Callable[[str], dict | None] = launchd_of,
        updates: Callable[..., dict] = updatecheck.status) -> dict:
    """The whole report, as data (`render` makes it text): the last `drafts` draft requests of the window, slowest
    first. `probe`: None skips the model's completion."""
    path = log or service._mac_log()
    read = read_log(path, cutoff(since, now)) or {"errors": [], "drafts": [], "dated": False}
    url = chat.local_url()
    model = probe(url) if probe else None
    if model is not None:
        model["launchd"] = launchd(url)
    scoring = scoring_status(cfg, store)
    errors, window = read["errors"], read["drafts"]
    shown = sorted(window[-drafts:], key=lambda d: -d["ms"]) if drafts > 0 else []
    return {"log": str(path), "since": since, "found": path.is_file(), "dated": read["dated"], "errors": errors,
            "drafts": shown, "draft_total": len(window), "model": model, "scoring": scoring,
            "update": {k: v for k, v in updates(cfg.cache, cfg.updates.check).items() if k != "notes"},
            "likely_cause": likely_cause(errors, window, model, scoring)}


def _when(at: datetime | None, now: datetime) -> str:
    if at is None:
        return "no time"
    return f"{at:%H:%M}" if at.date() == now.date() else f"{at:%m-%d %H:%M}"


def render(rep: dict, now: datetime | None = None) -> list[str]:
    """The report as lines: under 40 with the defaults."""
    now = now or datetime.now()
    out = [f"jobwatch doctor, {'since ' + rep['since'] if rep['since'] else 'the log as far back as it goes'}"
           f" ({rep['log']})"]
    if not rep["found"]:
        out.append("  no UI log there: jobwatch ui writes it under launchd (service.py).")
    elif not rep["dated"] and rep["errors"]:
        out.append("  the log has no times yet (the UI writes them once updated): --since can't cut it.")
    errors = rep["errors"]
    out.append(f"Errors: {sum(g['count'] for g in errors)} in {len(errors)} groups" if errors else "Errors: none")
    for g in errors[:GROUPS]:
        out.append(f"  {g['count']:>5}x  last {_when(g['last'], now):<11} "
                   + ("client gave up (the caller hung up before the answer)" if g["cause"] == CLIENT else g["cause"]))
    if len(errors) > GROUPS:
        out.append(f"  and {len(errors) - GROUPS} more groups ({sum(g['count'] for g in errors[GROUPS:])} errors)")
    drafts = rep["drafts"]
    out.append(f"Drafts: slowest {len(drafts)} of {rep['draft_total']}" if drafts else
               "Drafts: none logged" + ("" if rep["dated"] else " (the UI logs each once it is updated)"))
    for d in drafts:
        out.append(f"  {_when(d['at'], now):<11} {d['endpoint']:<11} {d['backend']:<24} {d['ms'] / 1000:>6.1f} s  "
                   + d["outcome"] + (f" ({d['error']}{': ' + d['msg'] if d['msg'] else ''})" if d["error"] else ""))
    out += _model_lines(rep["model"])
    s = rep["scoring"]
    out.append("Backends: drafts on " + s["chat"] + "; scoring " + " > ".join(
        x["step"] + (f" (paused: {x['paused'][:50]})" if x["paused"] else "") for x in s["steps"])
        + "".join(f"; credit {c['entry']}: {c['skipped'] or 'in use'}" for c in s["credit"]))
    out.append(updatecheck.doctor_line(rep["update"]))
    out.append("likely cause: " + (rep["likely_cause"] or "none found in the log or the probe."))
    return out


def _model_lines(model: dict | None) -> list[str]:
    if model is None:
        return ["Local model: not probed (--no-probe)"]
    job = model.get("launchd")
    head = f"Local model {model['url']}: " + (f"reachable ({model['model']})" if model["reachable"]
                                              else f"NOT reachable ({model['error']})")
    lines = [head + (", busy with another request" if model["busy"] else "")]
    if job:
        lines.append(f"  launchd {job['label']}: {job['state']}" + (f", pid {job['pid']}" if job["pid"] else "")
                     + (f", last exit {job['exit']}" if job["exit"] not in (None, "(never exited)", "0") else ""))
    else:
        lines.append("  launchd: no job found that serves this port")
    if model["first_s"] is not None:
        lines.append(f"  probe: {model['first_s']:.1f} s"
                     + (f", then {model['second_s']:.1f} s" if model["second_s"] is not None else "")
                     + (": COLD (the first call loads the model)" if model["cold"] else "")
                     + (f"; {model['error']}" if model["error"] else ""))
    elif model["reachable"]:
        lines.append(f"  probe failed: {model['error']}")
    return lines


def as_json(rep: dict) -> str:
    return json.dumps(rep, indent=2, default=lambda o: o.isoformat() if isinstance(o, datetime) else str(o))
