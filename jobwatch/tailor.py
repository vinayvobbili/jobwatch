"""Tailor a resume to one job with resume-kit (an optional add-on, like shortlist-ai for fit scores): its `resume
draft` picks and orders your confirmed facts by what the posting asks for, its `resume build` renders the PDF and
checks the page target and the fact guardrails. jobwatch builds nothing itself: it runs the tool, keeps the PDF
with the job's application (see package.py) and the browser extension attaches it (autofill.resume_for).

Setting: `resume_kit` in the watchlist is the command (default `resume` on PATH). resume-kit finds your facts
itself (RESUME_KIT_CONTENT, else ~/.config/resume-kit/content). A draft's headline and summary start as a general
resume's; a model writes them for the posting from your facts (fitwording.py, checked by resume-kit), and where none
passes, the Prepare dialog shows them, says whose they are, and asks you to approve or edit them (`review`, `edit`)
before the resume counts as ready. A last page that ends in blank space is filled with your most relevant facts.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import callrec, versionmatch
from .config import Config
from .models import Job
from .store import PROD_STATE_ENV, STAGES, Store

# The PDF's name starts with your name and "Resume" (21 characters or so), and some application sites refuse a
# file name over 55: the version's name leaves room for both.
NAME_MAX = 40
TITLE_MAX = 80
DRAFT_TIMEOUT = 60
PICK_TIMEOUT = 120    # `resume draft` itself: a newer resume-kit asks a model which skill lines and bullets to show
BUILD_TIMEOUT = 300   # rendering needs node and LibreOffice, a few seconds when they're warm
RESUME_KIT = "https://github.com/vinayvobbili/resume-kit"
SETUP = (f"Tailoring needs resume-kit ({RESUME_KIT}): set it up following its README (your facts in its content "
         "folder; rendering needs node and LibreOffice), then either put its `resume` command on your PATH or set "
         "resume_kit in Settings > Applying to the command's full path.")


class TailorError(ValueError):
    pass


class NotInstalled(TailorError):
    """resume-kit isn't set up here; the message says how to."""


def command(setting: str) -> list[str]:
    """resume-kit's command as argv: the resume_kit setting, else `resume` on PATH."""
    if setting.strip():
        argv = shlex.split(setting)
        argv[0] = str(Path(argv[0]).expanduser())
    else:
        argv = ["resume"]
    if not shutil.which(argv[0]):
        raise NotInstalled(f"{argv[0]!r} was not found. {SETUP}")
    return argv


def ready(setting: str) -> bool:
    try:
        command(setting)
    except TailorError:
        return False
    return True


def version_name(job: Job) -> str:
    """The resume-kit version for a job: company and title, lowercase words joined by hyphens, at most NAME_MAX
    characters and ending on a whole word."""
    slug = re.sub(r"[^a-z0-9]+", "-", f"{job.display_company} {job.title}".lower()).strip("-")
    if len(slug) > NAME_MAX:
        slug = slug[:NAME_MAX + 1].rpartition("-")[0] or slug[:NAME_MAX]
    return slug.strip("-") or "job-" + hashlib.sha1(job.key.encode()).hexdigest()[:8]


def _trim(text: str, most: int = 600) -> str:
    text = text.strip()
    return text if len(text) <= most else "…" + text[-most:]


def _run(argv: list[str], timeout: int, stdin: str | None = None) -> subprocess.CompletedProcess:
    """resume-kit's answer. Inside a Prepare step, with the step's model setting and its call log (callrec.py)."""
    from . import callbook, redonote
    try:
        with callrec.kit() as env:
            # a Prepare at half price: resume-kit's Claude calls use the same book; a redo's note goes with its draft
            env = {**env, **callbook.env(), **redonote.env()}
            done = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout,
                                  **({"env": {**os.environ, **env}} if env else {}))
            if done.returncode == callbook.DEFERRED_EXIT and callbook.active():
                raise callbook.Deferred(" ".join(argv[1:3]))  # it stopped at a call the batch is to answer
            return done
    except subprocess.TimeoutExpired:
        raise TailorError(f"`{' '.join(argv[:2])}` took over {timeout} seconds and was stopped") from None
    except OSError as e:
        raise NotInstalled(f"could not run {argv[0]!r}: {e}. {SETUP}") from None


def _fail(step: str, done: subprocess.CompletedProcess) -> TailorError:
    """Why a resume-kit step failed: the last lines of what it said (stderr, else stdout; a blank stderr isn't
    saying anything), and its exit code, never a bare "failed"."""
    said = _trim((done.stderr or "").strip() or (done.stdout or "").strip() or f"exit {done.returncode}, no output")
    return TailorError(f"resume-kit {step} failed: {said}")


def _versions(argv: list[str]) -> list[dict]:
    """The versions resume-kit has (`resume list --json`): name, title, output (the PDF's stem), posting, applied; one
    it can't read has an `error` and is listed still. Kept until a version file changes (kitlist.py)."""
    from . import kitlist
    return kitlist.cached(argv, lambda: _list(argv))


def _list(argv: list[str]) -> list[dict]:
    done = _run([*argv, "list", "--json"], DRAFT_TIMEOUT)
    if done.returncode:
        raise _fail("list", done) if "--json" not in (done.stderr or "") else \
            TailorError("this resume-kit is too old to list its versions for jobwatch: update it")
    try:
        return [v for v in json.loads(done.stdout) if isinstance(v, dict) and v.get("name")]
    except ValueError:
        raise TailorError("resume-kit's version list wasn't JSON: update it") from None


def _version_for(job: Job, kept: Path | None, versions: list[dict]) -> tuple[str, bool]:
    """(version, new) for the job: the version that built the resume its package already has (one tailored by
    hand, under any name), else the one named after the job, else one written by hand for it (versionmatch.py), else
    a new one named after the job."""
    name = version_name(job)
    if kept and (built := versionmatch.builders(kept, versions)):
        mine = next((v for v in built if v["name"] == name), built[0])  # several can share one output
        return mine["name"], False
    if name in {v["name"] for v in versions}:
        return name, False
    if by_hand := versionmatch.hand_made(job, versions):
        return by_hand, False
    return name, True


def auto_draft(new: bool, version: dict, before: dict) -> bool:
    """Whether a build is an auto draft: its headline and summary weren't written for this job (a general resume's, or
    another job's), so it isn't ready to send until you approve or edit them. resume-kit says so (`wording.ready`, or
    `own_summary` in an older one); an even older one doesn't, so a fresh draft is one, and a rebuild stays what the
    build it replaces was."""
    if isinstance(version.get("wording"), dict):
        return not version["wording"].get("ready")
    if new:
        return True
    if "own_summary" in version:
        return not version["own_summary"]
    return bool(before.get("auto_draft"))


# What the Prepare dialog and the extension show of a resume's headline and summary (resume-kit's `resume wording`).
WORDING_KEYS = ("headline", "summary", "source", "from", "from_title", "by", "reviewed", "ready", "why")


def _wording(argv: list[str], name: str, titles: bool = False) -> dict:
    done = _run([*argv, "wording", name, "--json", *(["--titles"] if titles else [])], DRAFT_TIMEOUT)
    if done.returncode:
        raise _fail("wording", done)
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise TailorError("resume-kit's wording answer wasn't JSON: update it") from None


def _set_wording(argv: list[str], name: str, headline: str, summary: str, by: str = "") -> dict:
    """resume-kit checks the headline and summary against your facts and writes them: its new state, or ValueError
    with what failed."""
    done = _run([*argv, "wording", name, "--set", "-", "--json", *(["--by", by] if by else [])], DRAFT_TIMEOUT,
                stdin=json.dumps({"headline": headline, "summary": summary}))
    if done.returncode:
        raise ValueError(_trim((done.stderr or done.stdout).removeprefix("error: "), 1500))
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise TailorError("resume-kit's wording answer wasn't JSON: update it") from None


def _fit_wording(cfg: Config, store: Store, argv: list[str], name: str, job: Job, state: dict) -> dict:
    """Have a model write the version's headline and summary for this posting (fitwording.py). Returns the state
    resume-kit gives back, with `tried` (why each attempt failed) when none passed."""
    from . import fitwording
    shown = _run([*argv, "show", name], DRAFT_TIMEOUT)
    if shown.returncode:
        raise _fail("show", shown)
    posting = (store.linked(job) or job).to_text()
    got = fitwording.write(cfg, store, posting, shown.stdout, state.get("titles") or [],
                           lambda h, s, by: _set_wording(argv, name, h, s, by))
    if not got["by"]:
        return {**state, "tried": got["tried"]}
    return {**got["state"], **({"not_shown": got["not_shown"]} if got.get("not_shown") else {})}


def _build(argv: list[str], name: str, out: str) -> subprocess.CompletedProcess:
    # the dev page builds on a copy: it never replaces the PDF a version copies to another tool's folder
    quiet = ["--no-copy"] if os.environ.get(PROD_STATE_ENV) else []
    return _run([*argv, "build", name, "--out", out, *quiet], BUILD_TIMEOUT)


SHORT = re.compile(r"% full; add content|room to add content|spills onto page")


def _draft(cfg: Config, store: Store, argv: list[str], name: str, title: str, job: Job,
           force: bool = False) -> subprocess.CompletedProcess:
    """`resume draft`, given this check's reading of the posting (`--terms`) so the facts it picks print the keywords
    the ATS check counts; a resume-kit without `--terms`, or no terms read, drafts the plain way. `force`: over the
    version there is (a redo with the person's note, resumeredo.py)."""
    from . import autoterms
    plain = [*argv, "draft", name, "-", "--title", title, *(["--force"] if force else [])]
    try:
        rows = autoterms.posting_terms(cfg, store, job)
    except Exception:  # the reading is a help: a model or catalog trouble never stops a draft
        rows = []
    if not rows:
        return _run(plain, PICK_TIMEOUT, stdin=job.to_text())
    with tempfile.TemporaryDirectory(prefix="jobwatch-terms-") as tmp:
        file = Path(tmp) / "terms.json"
        file.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        done = _run([*plain, "--terms", str(file)], PICK_TIMEOUT, stdin=job.to_text())
    if done.returncode and "--terms" in done.stderr:  # an older resume-kit
        return _run(plain, PICK_TIMEOUT, stdin=job.to_text())
    return done


def tailor(cfg: Config, store: Store, key: str, versions: list[dict] | None = None, write: bool = True,
           redo: bool = False) -> dict:
    """Draft (the first time) or rebuild a resume version for the job, and keep its PDF as the job's resume.

    An existing version is never redrafted: you may have edited it. Returns {key, version, title, new, auto_draft
    (see `auto_draft`), pdf (the name kept in the package), pages, ok, problems, wording, fitted}; ok is resume-kit's
    verdict (page target and fact checks), and problems what it said otherwise. A PDF that missed the page target is
    still kept, flagged: review it. `versions`: resume-kit's list, when the caller just read it (listing a large content
    folder takes seconds).

    With a resume-kit that has `resume wording` (newer ones), a version not yet applied with whose headline and summary
    weren't written for this job gets them written by a model from your facts (`write`, see fitwording.py); where
    none passes resume-kit's checks, `wording.ready` stays false and the resume is kept as an auto draft for you to
    approve or edit (`review`, `edit`). A build whose last page ends in blank space, or spills, is fitted with
    confirmed facts (`resume fit-page`) and built again; `fitted` says what changed.

    `redo` (resumeredo.py, with the person's note): the version is drafted again over itself and its headline and
    summary written again, both with the note; never once the job is applied to."""
    argv = command(cfg.resume_kit)
    job, rec = store.find(key)
    versions = _versions(argv) if versions is None else versions
    name, new = _version_for(job, store.package(job.key).resume(), versions)
    title = f"{job.display_company}: {job.title}"[:TITLE_MAX]
    mine = next((v for v in versions if v["name"] == name), {})
    newer = any("wording" in v for v in versions)  # this resume-kit says whose headline and summary a version has
    sent = rec.get("status") in STAGES
    if new or redo:
        done = _draft(cfg, store, argv, name, title, job, force=not new)
        if done.returncode:
            raise _fail("draft", done)
    words: dict = {}
    if newer or not versions:  # with no version yet to say, asking is how to tell
        try:
            words = _wording(argv, name, titles=True)
        except TailorError:
            if newer:
                raise
        newer = bool(words)
    if newer:
        if write and not sent and not words.get("applied") and (redo or (
                words.get("source") in ("general", "inherited") and not words.get("ready"))):
            words = _fit_wording(cfg, store, argv, name, job, words)
        mine = {**mine, "wording": words}
    fitted: dict = {}
    if not sent and not words.get("applied"):
        from . import autoterms
        autoterms.ask(cfg, store, job, argv, name)  # confirmed keywords the posting asks for (autoterms.py)
    with tempfile.TemporaryDirectory(prefix="jobwatch-resume-") as out:
        done = _build(argv, name, out)
        if newer and not sent and not words.get("applied") and SHORT.search(done.stdout + done.stderr):
            fit = _run([*argv, "fit-page", name, "--json"], BUILD_TIMEOUT)
            try:
                fitted = json.loads(fit.stdout) if fit.stdout.strip() else {}
            except ValueError:
                fitted = {}
            if fitted.get("changed"):
                for old in Path(out).iterdir():
                    old.unlink()
                done = _build(argv, name, out)
        pdfs = sorted(Path(out).glob("*.pdf"))
        if not pdfs:  # a failed fact check or missing renderer builds nothing
            raise _fail("build", done)
        pdf = pdfs[0]
        pkg = store.package(job.key)
        files = {f["name"] for f in pkg.data()["files"]}
        spill = pdf.name.endswith(".spill.pdf")  # resume-kit's name for a build past its page target
        good = pdf.name.removesuffix(".spill.pdf") + ".pdf"
        keep_good = spill and good in files  # never put a spilled build ahead of a good one
        auto = auto_draft(new, mine, pkg.file(good if keep_good else pdf.name))
        if keep_good:
            kept = good
        else:
            # A rebuild replaces the earlier build (moved aside, see Package.remove) so the name stays put, and a
            # good one clears a spilled one left behind; once applied, what was sent stays, the new one beside it.
            if rec.get("status") not in STAGES:
                stale = {pdf.name} if spill else {pdf.name, f"{pdf.stem}.spill.pdf"}
                for old in sorted(stale & files):
                    pkg.remove(old)
            kept = pkg.attach(pdf.name, pdf.read_bytes(), "resume", auto_draft=auto, keep_both=True)
        shown = {k: words[k] for k in WORDING_KEYS if k in words} | ({"version": name} if words else {})
        # the same bytes again (a review, a rebuild that changed nothing) keep their entry: say what they are now
        pkg.mark(kept, auto_draft=auto or None, wording=shown or None)
    said_words: list[dict] = []
    if write and not sent and not words.get("applied") and not (spill and not keep_good):
        from . import atsauto
        said_words = atsauto.run(cfg, store, job.key)  # keywords your facts say in the same words (atsauto.py)
    pages = re.search(r"(\d+) page\(s\)", done.stdout)
    notes = [line.strip() for line in done.stdout.splitlines()[1:] if line.strip()] + \
        ([done.stderr.strip()] if done.stderr.strip() else [])
    from .autoterms import said
    added, notes = said(notes)
    if fitted.get("note") and not fitted.get("full"):  # resume-kit's own "add content" line says less than this
        notes = [n for n in notes if not SHORT.search(n)] + [f"Fitting the page with your facts: {fitted['note']}"]
    return {"key": job.key, "version": name, "title": title, "new": new, "auto_draft": auto, "pdf": kept,
            "pages": int(pages.group(1)) if pages else None, "ok": done.returncode == 0, "spill": spill,
            "problems": [_trim(n, 300) for n in notes], "added": added,
            "auto_added": [a["term"] for a in said_words], "not_shown": words.get("not_shown") or [],
            "wording": {**shown, **({"tried": words["tried"]} if words.get("tried") else {})} if words else None,
            "fitted": {k: fitted[k] for k in ("added", "removed", "full", "note") if k in fitted} or None}


def _job_version(cfg: Config, store: Store, key: str) -> tuple[list[str], Job, dict, str]:
    """(argv, job, record, version name) of a job whose resume was tailored; TailorError when it has none yet."""
    argv = command(cfg.resume_kit)
    job, rec = store.find(key)
    name, new = _version_for(job, store.package(job.key).resume(), _versions(argv))
    if new:
        raise TailorError(f"{job.display_company}: {job.title} has no tailored resume yet: build it first")
    if rec.get("status") in STAGES:
        raise TailorError("this job was applied to: the resume sent stays as it was")
    return argv, job, rec, name


def review(cfg: Config, store: Store, key: str) -> dict:
    """You read the headline and summary of the job's resume and they fit: resume-kit records it, and the kept resume
    is no longer an auto draft (the PDF doesn't change). {key, version, pdf, auto_draft: False, wording}."""
    argv, job, _, name = _job_version(cfg, store, key)
    done = _run([*argv, "wording", name, "--reviewed", "--json"], DRAFT_TIMEOUT)
    if done.returncode:
        raise _fail("wording", done)
    words = json.loads(done.stdout)
    pkg = store.package(job.key)
    kept = pkg.resume()
    shown = {k: words[k] for k in WORDING_KEYS if k in words} | {"version": name}
    if kept:
        pkg.mark(kept.name, auto_draft=None if words.get("ready") else True, wording=shown)
    return {"key": job.key, "version": name, "pdf": kept.name if kept else None,
            "auto_draft": not words.get("ready"), "wording": shown}


def edit(cfg: Config, store: Store, key: str, headline: str, summary: str) -> dict:
    """Your own headline and summary for the job's resume: resume-kit refuses only what a fact guardrail forbids
    (TailorError says what), writes them, and the resume is built again (what tailor() returns)."""
    argv, *_rest, name = _job_version(cfg, store, key)
    if not str(headline).strip() or not str(summary).strip():
        raise TailorError("both a headline and a summary are needed")
    try:
        _set_wording(argv, name, str(headline), str(summary))
    except ValueError as e:
        raise TailorError(str(e)) from None
    return tailor(cfg, store, key)


TOO_OLD = "this resume-kit can't add a keyword to a version: update it (it needs `resume add-term`)"


def plan_terms(cfg: Config, store: Store, job: Job, asks: list[dict]) -> dict[str, dict]:
    """How each keyword would print on the job's version, changing nothing: {term: {line, before, after}} from
    resume-kit's plan-terms (asks: [{term, near}]). {} while the job has no version yet."""
    argv = command(cfg.resume_kit)
    name, new = _version_for(job, store.package(job.key).resume(), _versions(argv))
    if new:
        return {}
    done = _run([*argv, "plan-terms", name], DRAFT_TIMEOUT, stdin=json.dumps(asks))
    if done.returncode:
        raise TailorError(TOO_OLD if "invalid choice" in done.stderr else _trim(done.stderr or done.stdout))
    try:
        return {p["term"]: p for p in json.loads(done.stdout) if isinstance(p, dict) and p.get("term")}
    except ValueError:
        raise TailorError("resume-kit's plan-terms answer wasn't JSON: update it") from None


def add_term(cfg: Config, store: Store, key: str, term: str, near: str = "", said: str = "",
             backed_by: tuple[str, ...] = ()) -> dict:
    """Put a keyword on the job's version and rebuild its resume (drafting the version first if it has none).

    The keyword must be true of the person: resume-kit refuses one nobody confirmed, and confirms it here only with
    what the person chose, the facts that show it (backed_by) or their own words (said). A rebuild that misses the
    page target or a fact check takes the keyword off again and rebuilds, and says so (TailorError). Returns what
    tailor() does, with term and line ({line, before, after}, and resume-kit's note and limit when it has them)."""
    argv = command(cfg.resume_kit)
    job, _ = store.find(key)
    versions: list[dict] | None = _versions(argv)
    name, new = _version_for(job, store.package(job.key).resume(), versions)
    if new:
        tailor(cfg, store, key, versions)
        versions = None  # the draft added one
    args = [*argv, "add-term", name, term, "--json", *(["--near", near] if near else []),
            *(["--said", said] if said else []), *(x for i in backed_by for x in ("--backed-by", i))]
    done = _run(args, DRAFT_TIMEOUT)
    if done.returncode:
        raise TailorError(TOO_OLD if "invalid choice" in done.stderr else _trim(done.stderr or done.stdout))
    try:
        line = json.loads(done.stdout)[0]
    except (ValueError, IndexError, KeyError):
        line = {}
    try:
        r = tailor(cfg, store, key, versions, write=False)  # a keyword's rebuild doesn't ask a model again
        missed = bool(r.get("spill"))  # only a build that produced no resume or spilled past its target is a miss: a
        # nonzero exit alone (a last page short of full, say) leaves a good resume and keeps the keyword
    except TailorError as e:
        r, missed = {"ok": False, "problems": [str(e)]}, True
    if missed:  # too long, or a fact check: back to the resume it was
        _run([*argv, "add-term", name, term, "--remove"], DRAFT_TIMEOUT)
        try:
            tailor(cfg, store, key, versions, write=False)
        except TailorError as e:
            r["problems"] = [*r["problems"], f"and rebuilding without it failed too: {e}"]
        why = "; ".join(r["problems"][:3]) or "resume-kit gave no reason"
        raise TailorError(f"{term} was taken off again: with it the resume missed its page target or a fact check "
                          f"({why}). Make room in the version (drop a bullet or a skills line), then add it again.")
    return {**r, "term": term, "line": {k: line.get(k) for k in ("line", "before", "after")}
            | {k: line[k] for k in ("note", "limit") if line.get(k)}}


def remove_term(cfg: Config, store: Store, key: str, term: str) -> dict:
    """Take a keyword off the job's version (it stays confirmed) and rebuild: what tailor() returns."""
    argv = command(cfg.resume_kit)
    job, _ = store.find(key)
    versions = _versions(argv)
    name, new = _version_for(job, store.package(job.key).resume(), versions)
    if new:
        raise TailorError(f"{job.display_company}: {job.title} has no resume version to take {term} off")
    done = _run([*argv, "add-term", name, term, "--remove"], DRAFT_TIMEOUT)
    if done.returncode:
        raise TailorError(TOO_OLD if "invalid choice" in done.stderr else _trim(done.stderr or done.stdout))
    return tailor(cfg, store, key, versions, write=False)
