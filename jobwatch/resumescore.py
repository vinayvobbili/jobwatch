"""The resume score: what a screener's view of a job's built resume says against its posting, kept with the job.

resume-kit's `resume score VERSION --json` (shortlist-ai under it) takes ten minutes or more, and what it says (a
score, the must-haves the resume doesn't show, the requirements it only partly meets) used to be read once and thrown
away. This keeps it in the job's package (package.py), so the card, the details, `jobwatch show` and the applications
list can show it. `jobwatch resume-score KEY` runs the score (in the foreground, or detached with --background: it
records itself, and says in the Activity tab how it went) or records one that was already made: its JSON, or the text
of `resume score --brief`.

A backfill (`resume-score --missing`, over applications already sent, for comparing them) says so in each Activity row,
and a sent resume that today's fact checks no longer pass is skipped quietly, one row per batch, not as a failure.

The fit score (score.py) is a different thing: how well you match a posting, from your resume's facts. This one is how
the resume built for that posting reads against it.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
from datetime import UTC, date, datetime
from pathlib import Path

from . import credit, resumechain, scorecontext, tailor, versionmatch
from .ai import INSTALL_SCORE
from .config import Config, fallback_entry
from .models import Job
from .package import RESUME_SCORE, Package
from .score import scorer_label
from .store import STAGES, Store

RUN_TIMEOUT = 3 * 3600   # the local scorer can take a quarter of an hour; agy falling back to it, longer
MAX_GAPS = 30
MAX_UNMET = 60
MAX_TEXT = 1500
PID_FILE = ".resume-score.pid"
LOG_FILE = ".resume-score.log"
CONTEXT_FILE = ".resume-score.context"  # what the scorer is told beside the resume, while a score runs
NOT_TOLD = "Scored without where you're based and may work: update resume-kit and shortlist-ai, then score again."
_MARKS = {"✅": "met", "🟡": "partial", "❌": "not_met"}
SCORER_ENV = "RESUME_KIT_SHORTLIST"  # where resume-kit looks for shortlist-ai's `shortlist`, before PATH
_NO_SCORER = "shortlist-ai not found"  # resume-kit's words when it found neither
# Set on a `resume score` whose Claude step jobwatch chose and counts: resume-kit then doesn't ask `resume-credit` too
PLANNED_ENV = "RESUME_KIT_CREDIT_PLANNED"
NO_SCORER = (f"Scoring needs the shortlist-ai add-on, and it isn't installed. Run {INSTALL_SCORE} where jobwatch is "
             "installed, then score again.")


_FAILS_FACTS = "fails fact checks"  # resume-kit's words when a version doesn't pass its guardrails
_SENT_BEFORE = "before these rules"  # ...and when it passes them as it was sent: the rules came later
SENT_OLDER = "skipped: sent version is older than today's facts"
# What started an Activity row of a backfill (the page says what that means under each)
BACKFILL = "resume-backfill"
BACKFILL_SKIPPED = "resume-backfill-skipped"


class ResumeScoreError(ValueError):
    pass


class OlderThanFacts(ResumeScoreError):
    """A resume already sent that today's fact checks no longer pass: nothing is wrong, it just isn't scored."""


def batch_start() -> str:
    """What marks the scores of one backfill: when it started, as Activity rows are stamped."""
    return datetime.now(UTC).isoformat(timespec="microseconds")


def _clip(text, most: int = MAX_TEXT) -> str:
    return str(text or "").strip()[:most]


def _local(stamp: datetime | str | None) -> str:
    """An ISO time with its offset, local to this Mac: `stamp` as given (a naive one is taken as local), else now."""
    when = datetime.fromisoformat(stamp) if isinstance(stamp, str) else stamp or datetime.now()
    return (when if when.tzinfo else when.astimezone()).isoformat(timespec="seconds")


# -- turning what `resume score` said into the record that is kept

def from_json(data: dict, version: str = "") -> dict:
    """The kept record from `resume score --json`: the first posting's score, its gaps (each with a guardrail note
    when it is a real gap), the requirements not fully met, and when and by whom it was scored."""
    matches = data.get("matches") or []
    if not matches:
        errors = "; ".join(f"{k}: {v}" for k, v in (data.get("errors") or {}).items())
        raise ResumeScoreError("the score has no result" + (f": {errors}" if errors else ""))
    m = matches[0]
    notes = m.get("gap_notes") or {}
    unmet = [{"id": r["requirement_id"], "kind": r.get("kind", ""), "verdict": r["verdict"]}
             for r in m.get("requirements") or [] if r.get("verdict") != "met"]
    passed = _passed(data)
    return {"score": round(float(m["score"]), 1), "must_haves_met": int(m.get("must_haves_met") or 0),
            "must_haves_total": int(m.get("must_haves_total") or 0),
            "role": _clip((m.get("job") or {}).get("title"), 200),
            "summary": _clip(m.get("summary")),
            "gaps": [{"gap": _clip(g), "real": _clip("; ".join(notes.get(g) or []))}
                     for g in (m.get("gaps") or [])[:MAX_GAPS]],
            "unmet": unmet[:MAX_UNMET], "flags": [_clip(f, 300) for f in (data.get("flags") or [])[:10]],
            "scored_by": _clip(data.get("backend"), 100), "version": _clip(data.get("version") or version, 100),
            "scored_at": _local(data.get("scored_at")),
            "pages": data.get("pages"), "pdf": Path(data["pdf"]).name if data.get("pdf") else None,
            **({"passed_over": passed} if passed else {})}


def _passed(data: dict) -> list[dict]:
    """The scorers `resume score` left out, or that failed before the one that scored: {scorer, why}."""
    why = data.get("skipped_why") or {}
    left = [(s, why.get(s) or "resume-kit left it out") for s in data.get("skipped_backends") or []]
    for s, said in (data.get("failed_backends") or {}).items():
        said = [line.strip() for line in str(said).splitlines() if line.strip()] or ["(no reason given)"]
        left.append((s, said[0] if len(said) == 1 else f"{said[0]} {said[-1]}"))  # the reason is on the last line
    return [{"scorer": resumechain.name(str(s)), "why": _clip(w, 300)} for s, w in left]


_HEADER = re.compile(r"^Scored (?P<pdf>.+?) \((?P<pages>\d+) page\(s\)\)(?: with (?P<by>\S+))?$")
_MATCH = re.compile(r"^(?P<role>.+): (?P<score>\d+(?:\.\d+)?)/100, must-haves (?P<met>\d+)/(?P<total>\d+)$")
_REQUIREMENT = re.compile(r"^ {4}(?P<mark>[✅🟡❌]) (?P<id>\S+) \((?P<kind>[a-z-]+)\)")


def from_text(text: str, version: str = "", scored_at: datetime | str | None = None) -> dict:
    """The kept record from the text `resume score --brief` printed (a run from before `--json` was kept): the
    same fields, from the lines it printed. `scored_at` is when the text was made (a file's time)."""
    lines = text.splitlines()
    head = next((m for line in lines if (m := _HEADER.match(line))), None)
    if not head:
        raise ResumeScoreError("that is neither the JSON nor the text of `resume score`")
    out = {"summary": "", "gaps": [], "unmet": [], "flags": [], "role": "", "score": None, "must_haves_met": 0,
           "must_haves_total": 0}
    section = ""
    for line in lines:
        if m := _MATCH.match(line):
            if out["score"] is not None:
                break  # one posting is scored: a second one isn't this job's
            out.update(role=_clip(m["role"], 200), score=float(m["score"]), must_haves_met=int(m["met"]),
                       must_haves_total=int(m["total"]))
            section = "summary"
        elif line.startswith("⚠️  resume flag: "):
            out["flags"].append(_clip(line.removeprefix("⚠️  resume flag: "), 300))
        elif out["score"] is None:
            continue
        elif line.startswith("  Gaps ("):
            section = "gaps"
        elif line.startswith("  Requirements"):
            section = "unmet"
        elif section == "summary" and line.strip():
            out["summary"], section = _clip(line), ""
        elif section == "gaps" and line.startswith("    - "):
            out["gaps"].append({"gap": _clip(line[6:]), "real": ""})
        elif section == "gaps" and line.strip().startswith("real gap, don't add it; guardrail ") and out["gaps"]:
            out["gaps"][-1]["real"] = _clip(line.strip().split("guardrail ", 1)[1])
        elif section == "unmet" and (m := _REQUIREMENT.match(line)) and _MARKS[m["mark"]] != "met":
            out["unmet"].append({"id": m["id"], "kind": m["kind"].replace("-", "_"), "verdict": _MARKS[m["mark"]]})
    if out["score"] is None:
        raise ResumeScoreError("that text has no score line")
    out["gaps"], out["unmet"], out["flags"] = out["gaps"][:MAX_GAPS], out["unmet"][:MAX_UNMET], out["flags"][:10]
    return {**out, "scored_by": head["by"] or "", "version": version, "scored_at": _local(scored_at),
            "pages": int(head["pages"]), "pdf": Path(head["pdf"]).name}


def parse(text: str, version: str = "", scored_at: datetime | str | None = None) -> dict:
    """The kept record from a file's text: `resume score --json`, else the text of `resume score`."""
    try:
        data = json.loads(text)
    except ValueError:
        return from_text(text, version, scored_at)
    if not isinstance(data, dict) or "matches" not in data:
        raise ResumeScoreError("that JSON isn't from `resume score --json` (it has no \"matches\")")
    if scored_at and not data.get("scored_at"):
        data = {**data, "scored_at": scored_at if isinstance(scored_at, str) else scored_at.isoformat()}
    return from_json(data, version)


# -- what is shown

def compact(record: dict | None) -> dict | None:
    """What a card or a list row needs: the score, how many must-haves, the day, the version and who scored it.
    None when there is no score: nothing is shown, never a zero. `older` (only when true): see Package.resume_score."""
    if not record or record.get("score") is None:
        return None
    return {"score": round(record["score"]), "met": record.get("must_haves_met", 0),
            "total": record.get("must_haves_total", 0), "date": str(record.get("scored_at") or "")[:10],
            "version": record.get("version") or "", "by": record.get("scored_by") or "",
            **({"older": True} if record.get("older") else {})}


def who(scorer: str) -> str:
    """A resume scorer, for people."""
    return "this Mac" if scorer == "local" else scorer_label(scorer)


def passed_over_lines(record: dict) -> list[str]:
    """Why each scorer ahead of the one that scored didn't: "Claude didn't score it: ..."."""
    return [f"{'Claude' if p['scorer'].startswith('claude') else who(p['scorer'])} didn't score it: {p['why']}"
            for p in record.get("passed_over") or []]


def kept_scores(store: Store, since: date | None = None, by: str = "",
                skip: tuple[str, ...] = ()) -> list[tuple[Job, dict]]:
    """(job, record) of every kept resume score, newest first: from a local day on, made by a backend (`by`), and
    never opening a job whose key holds one of `skip`."""
    scored = {p.parent.name for p in store.packages.glob(f"*/{RESUME_SCORE}")}
    out = []
    for job in store.iter_where(include_closed=True):
        if any(s.lower() in job.key.lower() for s in skip):
            continue
        pkg = Package(store.packages, job.key, store.education)
        if pkg.dir.name not in scored or not (record := pkg.resume_score()):
            continue
        made = str(record.get("scored_at") or "")[:10]
        if since and made < since.isoformat():
            continue
        if by and str(record.get("scored_by") or "").partition(":")[0] != by:
            continue
        out.append((job, record))
    return sorted(out, key=lambda r: str(r[1].get("scored_at") or ""), reverse=True)


def lines(record: dict) -> list[str]:
    """`jobwatch show`'s lines: the score and who made it and when, why a preferred scorer didn't, the summary, what is
    missing."""
    by = f" by {who(record['scored_by'])}" if record.get("scored_by") else ""
    out = [f"Resume score {record['score']:.0f}/100, must-haves {record['must_haves_met']}/{record['must_haves_total']}"
           f" (scored {record['scored_at'][:10]}{by}"
           + (f", version {record['version']}" if record.get("version") else "") + ")"
           + (", older: the resume was rebuilt since" if record.get("older") else "")]
    out += [f"  {line}" for line in passed_over_lines(record)]
    if record.get("summary"):
        out.append(f"  {record['summary']}")
    for g in record.get("gaps") or []:
        out.append(f"  Missing: {g['gap']}" + (f" (a real gap, don't add it: {g['real']})" if g.get("real") else ""))
    out += [f"  Flag: {f}" for f in record.get("flags") or []]
    if record.get("pdf"):
        out.append(f"  Read: {record['pdf']}")
    return out


# -- running and recording

def version_for(cfg: Config, store: Store, key: str, version: str = "") -> tuple[Job, str, list[str]]:
    """(job, the resume-kit version built for it, resume-kit's command): the one named, else the one that built the
    resume kept with the job, else the one named after the job. A job with no such version has no resume yet."""
    argv = tailor.command(cfg.resume_kit)
    job, _ = store.find(key)
    versions = tailor._versions(argv)
    if version:
        if version not in {v["name"] for v in versions}:
            raise ResumeScoreError(f"resume-kit has no version {version!r}: `resume list` shows them")
        return job, version, argv
    kept = store.package(job.key).resume()
    if kept and not versionmatch.builders(kept, versions):  # never score another file than the one with the job
        raise ResumeScoreError(f"the resume kept with the job, {kept.name}, isn't the build of any resume-kit version: "
                               "name the version with --version")
    name, new = tailor._version_for(job, kept, versions)
    if new:
        raise ResumeScoreError(f"there is no resume version for {job.display_company}: {job.title} yet: "
                               f"`jobwatch tailor {job.key}` builds one")
    return job, name, argv


def keep(store: Store, key: str, record: dict) -> dict:
    job, _ = store.find(key)
    store.package(job.key).keep_resume_score(record)
    return record


def record(store: Store, key: str, text: str, version: str = "", scored_at: datetime | str | None = None) -> dict:
    """Keep a score that was already made (its JSON or its brief text) as the job's resume score."""
    return keep(store, key, parse(text, version, scored_at))


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def running(pkg: Package) -> int | None:
    """The process id of a score of this job's resume that is running now, if one is."""
    try:
        pid = int((pkg.dir / PID_FILE).read_text().strip())
    except (OSError, ValueError):
        return None
    return pid if _alive(pid) else None


def _when(stamp: str) -> datetime | None:
    try:
        got = datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return None
    return got if got.tzinfo else got.astimezone()


def state(pkg: Package) -> dict:
    """Where the score of the job's kept resume stands, from files alone: {score (compact, only when made after that
    resume was), older_score (compact, one made before it), running, since (when the running one started), error (why
    the last one since that resume didn't finish), file (the resume's name, None without one)}."""
    kept = pkg.resume()
    out = {"score": None, "older_score": None, "running": False, "since": None, "error": "",
           "file": kept.name if kept else None}
    added = _when(pkg.file(kept.name).get("added", "")) if kept else None
    record = pkg.resume_score()
    made = _when(str((record or {}).get("scored_at") or ""))
    if made:
        out["score" if kept and not record.get("older") else "older_score"] = \
            {**compact(record), "at": record["scored_at"]} if compact(record) else None
    pid_file, log = pkg.dir / PID_FILE, pkg.dir / LOG_FILE
    if running(pkg):
        since = datetime.fromtimestamp(pid_file.stat().st_mtime).astimezone() if pid_file.is_file() else None
        return {**out, "running": True, "since": since.isoformat(timespec="seconds") if since else None}
    if kept and not out["score"] and log.is_file() \
            and (not added or datetime.fromtimestamp(log.stat().st_mtime).astimezone() >= added):
        said = [line.strip() for line in log.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
        out["error"] = f"The last score didn't finish: {said[-1][:300]}" if said else ""
    return out


def _kit_env() -> dict[str, str]:
    """The environment `resume score` runs in: when RESUME_KIT_SHORTLIST is unset and jobwatch's own environment has
    the scoring add-on, it names that `shortlist`. A service (launchd, systemd) has neither the variable nor the
    environment's scripts on PATH, which is all resume-kit would look at."""
    env = dict(os.environ)
    if not env.get(SCORER_ENV):
        own = os.pathsep.join([str(Path(sys.executable).parent), sysconfig.get_path("scripts")])
        if exe := shutil.which("shortlist", path=own):
            env[SCORER_ENV] = exe
    return env


def _score(cmd: list[str], told: Path | None, counted: bool) -> tuple[subprocess.CompletedProcess, bool]:
    """(what `resume score` did, whether the scorer went untold): with `told`, its file goes along as --context; a
    resume-kit or shortlist-ai from before that option refuses it at once, and the score is run without. `counted`:
    the chain has the Claude credit step and its spend is counted here (PLANNED_ENV)."""
    def go(extra: list[str]):
        env = {**_kit_env(), **({PLANNED_ENV: "1"} if counted else {})}
        return subprocess.run([*cmd, *extra], capture_output=True, text=True, timeout=RUN_TIMEOUT, env=env)

    if not told:
        return go([]), False
    done = go(["--context", str(told)])
    said = f"{done.stderr}\n{done.stdout}"
    if done.returncode and "unrecognized arguments" in said and "--context" in said:
        return go([]), True
    return done, False


def _log_skipped(store: Store, job: Job, what: str, batch: str, why: str):
    """Say quietly that a sent resume wasn't scored: its own row, or for a backfill the one row of its batch."""
    if not batch:
        store.log("score", f"Skipped the resume score for {what}: sent version is older than today's facts",
                  detail=[why], by="resume-score", jobs=[job.key])
        return

    def merge(prev):
        detail = [*(prev["detail"] if prev else []), what]
        jobs = [*(prev["jobs"] if prev else []), job.key]
        many = "s" * (len(detail) != 1)
        return (f"Backfill: skipped {len(detail)} past application{many}: sent version is older than today's facts",
                detail, jobs, False)

    store.log_merged("score", BACKFILL_SKIPPED, batch, merge)


def spend(store: Store, entry: str, data: dict) -> str:
    """Put what a score on the Claude credit cost in the ledger the caps are checked against (resume-kit keeps none);
    a line saying so, or "" when Claude was not run. `data`: the JSON of `resume score`, whose `also_spent` lists
    Claude runs that gave no score before another scorer did."""
    runs = [(fallback_entry(str(r.get("backend") or "")), r.get("usage"))
            for r in (data, *(data.get("also_spent") or []))]
    runs = [(model or fallback_entry(entry)[1], usage) for (backend, model), usage in runs if backend == "claude"]
    if not runs:
        return ""
    tokens = ("input_tokens", "output_tokens", "cache_write_tokens", "cache_read_tokens")
    usd = sum(credit.record(store, {"model": model, **{k: int(usage.get(k) or 0) for k in tokens}})
              for model, usage in runs if usage)
    if not all(usage for _, usage in runs):
        return "What Claude spent isn't in the credit ledger: this shortlist-ai reports no token usage (update it)"
    return f"${usd:.2f} of the Claude credit"


def run(cfg: Config, store: Store, key: str, version: str = "", backend: str = "", batch: str = "") -> dict:
    """Score the job's built resume against its posting with resume-kit (minutes), niced so the rest of the Mac stays
    quick, keep the result and say so in the Activity tab. Never two at once for one job. A failure is logged and
    raised. `batch` (batch_start) marks a backfill: for a job already applied to, the row says it is one. A sent
    resume that fails today's fact checks raises OlderThanFacts and is logged as skipped, not as a failure.
    With a Claude API credit in the watchlist, jobwatch picks the scorers (resumechain.py): Claude first while its caps
    allow, its spend kept in the ledger, and when it is left out the reason is kept with the score."""
    job, name, argv = version_for(cfg, store, key, version)
    past = batch if batch and store.find(job.key)[1].get("status") in STAGES else ""
    pkg = store.package(job.key)
    if pid := running(pkg):
        raise ResumeScoreError(f"a score of {name} is already running (process {pid}): it records itself when done")
    pkg.dir.mkdir(parents=True, exist_ok=True)
    (pkg.dir / PID_FILE).write_text(str(os.getpid()))
    what = f"{job.title} at {job.display_company}"
    told_why: list[str] = []  # the scorers left out and what Claude cost, for the Activity row
    try:
        chain = resumechain.plan(cfg, store, backend)
        told_why = passed_over_lines({"passed_over": chain.passed})
        if chain.passed and not chain.steps:
            raise ResumeScoreError(f"no scorer to try. {'; '.join(told_why)}")
        cmd = [*argv, "score", name, "--json", *(["--backend", chain.backend] if chain.backend else [])]
        if shutil.which("nice"):
            cmd = ["nice", "-n", "19", *cmd]
        # The screener blinds the resume's own location, and a resume says nothing about work authorization: the same
        # few lines the fit score sends (scorecontext.whereabouts) go beside it, so neither reads as an unmet must-have
        told = None
        if about := scorecontext.whereabouts(cfg):
            told = (pkg.dir / CONTEXT_FILE).resolve()
            told.write_text(about + "\n", encoding="utf-8")
        try:
            done, untold = _score(cmd, told, bool(chain.credit))
        except subprocess.TimeoutExpired:
            raise ResumeScoreError(
                f"`resume score {name}` took over {RUN_TIMEOUT // 60} minutes and was stopped") from None
        except OSError as e:
            raise ResumeScoreError(f"could not run resume-kit: {e}") from None
        why = (done.stderr or done.stdout or f"exit {done.returncode}").strip()[-600:]
        said = f"{done.stderr}\n{done.stdout}"
        if done.returncode and _FAILS_FACTS in said and (past or _SENT_BEFORE in said):
            _log_skipped(store, job, what, past, why)
            raise OlderThanFacts(SENT_OLDER)
        if done.returncode and _NO_SCORER in why:
            raise ResumeScoreError(NO_SCORER)
        try:
            data = json.loads(done.stdout)
        except ValueError:
            raise ResumeScoreError(f"`resume score {name}` printed no JSON: {why}") from None
        spent = spend(store, chain.credit, data) if chain.credit else ""  # spent even when there is no score
        try:
            made = from_json(data, name)
        except ResumeScoreError as e:
            raise ResumeScoreError(f"`resume score {name}` gave no score: {e}. {why}") from None
        if chain.passed:
            made["passed_over"] = [*chain.passed, *made.get("passed_over", [])]
        told_why = [*passed_over_lines(made), *([spent] if spent else [])]
        if untold:
            made["flags"] = [NOT_TOLD, *made["flags"]]
    except OlderThanFacts:
        raise  # said already, quietly
    except ResumeScoreError as e:
        store.log("score", f"{'Backfill: couldn' if past else 'Couldn'}'t score the resume for {what}", ok=False,
                  detail=[str(e), *(t for t in told_why if t not in str(e))], notable=not past,
                  by=BACKFILL if past else "resume-score", jobs=[job.key])
        raise
    finally:
        (pkg.dir / PID_FILE).unlink(missing_ok=True)
        (pkg.dir / CONTEXT_FILE).unlink(missing_ok=True)
    keep(store, job.key, made)
    store.log("score", f"{'Backfill: resume' if past else 'Resume'} score for {what}: {made['score']:.0f}/100, "
                       f"must-haves {made['must_haves_met']}/{made['must_haves_total']}",
              by=BACKFILL if past else "resume-score", jobs=[job.key],
              detail=[*told_why, *(f"Missing: {g['gap']}" for g in made["gaps"])])
    return made


def start_background(cfg: Config, store: Store, key: str, version: str = "", backend: str = "") -> tuple[str, int]:
    """Start `jobwatch resume-score` for the job, detached: it runs, records the result and logs it by itself, so
    nothing needs to wait for it. Returns (the version, the process id). Its own output goes to the package's
    .resume-score.log."""
    job, name, _ = version_for(cfg, store, key, version)  # asks resume-kit now, so a bad name fails here
    pkg = store.package(job.key)
    if pid := running(pkg):
        raise ResumeScoreError(f"a score of {name} is already running (process {pid}): it records itself when done")
    pkg.dir.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "jobwatch", "resume-score", job.key, "--version", name,
           *(["--backend", backend] if backend else [])]
    with open(pkg.dir / LOG_FILE, "w") as log:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                start_new_session=True, env={**os.environ, "JOBWATCH_CONFIG": str(cfg.path)})
    return name, proc.pid
