"""What you sent with each application: the resume and cover letter as submitted, the answers you gave on the
form, and the posting as it read when you applied.

Everything is a copy, in a folder per job next to jobwatch's history (packages/<job>/), because tailored resumes
get rebuilt and postings get edited or taken down. When a recruiter calls weeks later, this is what they saw.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import stat
from datetime import date, datetime
from pathlib import Path

from . import secretfields
from .degrees import reconcile_resume
from .models import Job

MANIFEST = "package.json"   # {"answers": [{"question", "answer"}], "note": "...", "files": {name: {...}},
                            #  "practised": [{"question", "answer", "improved", "saved"}],
                            #  "sessions": [{"saved", "answers": [{"question", "answer", "seconds"}], "report"}]}
POSTING = "posting.md"
RESUME_SCORE = "resume-score.json"  # what a screener says of the resume against the posting (resumescore.py): a file
                                    # of its own, so a manifest written by an older jobwatch never drops it
REMOVED = ".removed"        # files taken out of a package are moved here, not deleted
MAX_FILE = 20 * 1024 * 1024
MAX_TEXT = 20000
MAX_SESSIONS = 20   # voice mock interviews kept per job
MAX_ANSWERS = 40    # answers kept per session
MAX_REPORT = 100000  # characters of a session's report, as JSON


def _safe(text: str) -> str:
    return re.sub(r"[^\w.-]+", "_", text).strip("._") or "file"


def read_sent(path: Path) -> bytes:
    """A file named as sent with an application (by a model, through MCP's save_application_package): one ordinary
    file of MAX_FILE at most, never one inside a hidden folder such as ~/.ssh or ~/.aws, nor a hidden file, since a
    document sent with an application is never there. ValueError otherwise."""
    path = Path(path).expanduser().absolute()
    if any(part.startswith(".") for part in path.parts):
        raise ValueError(f"{path.name}: a hidden file or one in a hidden folder is never kept")
    if not path.is_file():
        raise ValueError(f"{path}: not a file")
    if path.stat().st_size > MAX_FILE:
        raise ValueError(f"{path.name}: that file is too large (20 MB at most)")
    return path.read_bytes()


def kind_of(name: str) -> str:
    """resume, letter or other, from the file name."""
    n = name.lower()
    if re.search(r"cover|letter", n):
        return "letter"
    if re.search(r"resume|résumé|\bcv\b|_cv|cv[_.-]", n):
        return "resume"
    return "other"


class Package:
    def __init__(self, root: Path, key: str, education: tuple = ()):
        self.education = education  # the profile's degrees: a resume score read back has no gap for a met one
        self.key = key
        self.dir = Path(root) / _safe(key)

    # -- reading

    def _manifest(self) -> dict:
        path = self.dir / MANIFEST
        m = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        return {"answers": m.get("answers") or [], "note": m.get("note") or "", "files": m.get("files") or {},
                "practised": m.get("practised") or [], "sessions": m.get("sessions") or [],
                "asked_set": m.get("asked_set") or ""}

    def asked_set(self) -> str:
        """The pay figure jobwatch filled in from these answers (see askedpay.py), "" when none."""
        return self._manifest()["asked_set"]

    def keep_asked_set(self, figure: str):
        m = self._manifest()
        m["asked_set"] = figure
        self._save(m)

    def data(self) -> dict:
        """Files (newest first), answers, note, and when the posting was saved."""
        m = self._manifest()
        files = self._files(m)
        posting = self.dir / POSTING
        saved = posting.read_text(encoding="utf-8").split("\n", 1)[0] if posting.is_file() else ""
        return {"files": files, "answers": secretfields.mask(m["answers"]), "note": m["note"], "folder": str(self.dir),
                "resume_score": self.resume_score(),
                "posting_saved": saved.removeprefix("<!-- saved ").removesuffix(" -->") if saved else None}

    def _files(self, m: dict) -> list[dict]:
        """The files that are there, newest first."""
        files = []
        for n, f in m["files"].items():
            try:  # a rebuild moves the old file aside (remove) while this reads: gone between look and stat is gone
                info = (self.dir / n).stat()
            except (FileNotFoundError, NotADirectoryError):
                continue
            if stat.S_ISREG(info.st_mode):
                files.append({"name": n, **f, "size": info.st_size})
        files.sort(key=lambda f: datetime.fromisoformat(f["added"]), reverse=True)
        return files

    def practised(self) -> list[dict]:
        """The answers kept from mock interviews (see mock.py), oldest first."""
        return self._manifest()["practised"]

    def sessions(self) -> list[dict]:
        """The voice mock interviews kept (see mock.py): transcripts and report, oldest first."""
        return self._manifest()["sessions"]

    def resume_score(self) -> dict | None:
        """What a screener said of the resume against the posting (resumescore.py), or None before one was made.
        `older` is added when the resume now kept was attached after the score was made."""
        try:
            record = json.loads((self.dir / RESUME_SCORE).read_text(encoding="utf-8")) or None
        except FileNotFoundError:
            return None
        record = reconcile_resume(record, self.education)
        return {**record, "older": True} if record and self._predates_resume(record.get("scored_at")) else record

    def _predates_resume(self, stamp) -> bool:
        kept = self.resume()
        if not kept:
            return False
        try:
            made = datetime.fromisoformat(stamp).astimezone()
            added = datetime.fromisoformat(self.file(kept.name)["added"]).astimezone()
        except (KeyError, TypeError, ValueError):
            return False
        if len(stamp) == 10:  # a day with no time: only a later day is after it
            return added.date() > made.date()
        return added.replace(microsecond=0) > made  # a score's time is kept to the second

    def summary(self) -> dict:
        m = self._manifest()
        return {"files": len(m["files"]), "answers": len(m["answers"]), "note": bool(m["note"])}

    def path(self, name: str) -> Path:
        """A file in the package, by the name it's listed under."""
        if name == POSTING and (self.dir / POSTING).is_file():
            return self.dir / POSTING
        if name not in self._manifest()["files"]:
            raise KeyError(f"no file {name!r} in the package for {self.key}")
        return self.dir / name

    def resume(self) -> Path | None:
        """The resume sent, if one is attached (the latest sent or attached, when there are several). One a submitted
        form went without, because another file was on it, is never it (see not_sent)."""
        files = [f for f in self._files(self._manifest()) if f["kind"] == "resume" and not f.get("not_sent")]
        if not files:
            return None
        return self.dir / max(files, key=lambda f: datetime.fromisoformat(f.get("sent") or f["added"]))["name"]

    def same(self, data: bytes) -> str | None:
        """The name this very file is kept under, or None."""
        digest = hashlib.sha256(data).hexdigest()
        return next((n for n, f in self._manifest()["files"].items() if f.get("sha256") == digest), None)

    def file(self, name: str) -> dict:
        """What the manifest says of one file (kind, added, auto_draft, wording), {} for one it doesn't have."""
        return dict(self._manifest()["files"].get(name) or {})

    # -- writing

    def _save(self, m: dict):
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / (MANIFEST + ".new")
        tmp.write_text(json.dumps(m, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.dir / MANIFEST)

    def keep_posting(self, job: Job, again: bool = False):
        """Save the posting as it reads now, once: the first time is the one that matters (again: replace it, for
        a posting whose text was given later)."""
        path = self.dir / POSTING
        if again or not path.is_file():
            self.dir.mkdir(parents=True, exist_ok=True)
            path.write_text(f"<!-- saved {date.today().isoformat()} -->\n{job.to_text()}", encoding="utf-8")

    def attach(self, name: str, data: bytes, kind: str | None = None, auto_draft: bool = False,
               keep_both: bool = False) -> str:
        """Add a copy of a file; returns the name it's kept under. The same file twice is kept once. A different file
        under a name in the package replaces the old copy (moved to .removed/, and one that was sent stays), unless
        `keep_both`: a rebuilt resume keeps the earlier build, suffixed "-2". `auto_draft`
        marks a resume built from a draft nobody tailored yet (see tailor.py): its headline and summary aren't this
        job's."""
        if not data:
            raise ValueError("the file is empty")
        if len(data) > MAX_FILE:
            raise ValueError("that file is too large (20 MB at most)")
        if kind not in (None, "resume", "letter", "other"):
            raise ValueError("kind must be resume, letter or other")
        if existing := self.same(data):
            if kind and self.file(existing).get("kind") != kind:  # said again as another kind: that is what it is
                self.mark(existing, kind=kind)
            return existing
        digest = hashlib.sha256(data).hexdigest()
        stem, dot, ext = _safe(Path(name).name).rpartition(".")
        stem, ext = (stem, dot + ext) if dot and stem else (_safe(Path(name).name), "")
        final, n = f"{stem}{ext}", 2
        if not keep_both and (old := self.file(final)) and not old.get("sent"):
            self.remove(final)
        m = self._manifest()
        while final in m["files"] or final in (MANIFEST, POSTING) or (self.dir / final).exists():
            final, n = f"{stem}-{n}{ext}", n + 1
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / final).write_bytes(data)
        m["files"][final] = {"kind": kind or kind_of(name), "sha256": digest,
                             # local time: "added 2025-03-02" is the day it was for the person
                             "added": datetime.now().astimezone().isoformat(timespec="microseconds"),
                             **({"auto_draft": True} if auto_draft else {})}
        self._save(m)
        return final

    def mark(self, name: str, **fields):
        """Set what the manifest says of a file it has (auto_draft, wording: see tailor.py); None takes a field off."""
        m = self._manifest()
        if name not in m["files"]:
            raise KeyError(f"no file {name!r} in the package for {self.key}")
        entry = m["files"][name]
        for k, v in fields.items():
            if v is None:
                entry.pop(k, None)
            else:
                entry[k] = v
        self._save(m)

    def remove(self, name: str):
        """Take a file out of the package. It's moved to packages/<job>/.removed/, not deleted."""
        path = self.path(name)
        m = self._manifest()
        gone = self.dir / REMOVED
        gone.mkdir(exist_ok=True)
        shutil.move(path, gone / f"{datetime.now():%Y%m%d-%H%M%S}-{name}")
        m["files"].pop(name, None)
        self._save(m)

    def mark_sent(self, name: str, kind: str):
        """Record that a submitted application carried this file as its resume or cover letter: it is what was sent,
        so no longer an auto draft waiting to be read."""
        self.path(name)
        m = self._manifest()
        f = m["files"][name]
        f.pop("auto_draft", None)
        f.pop("not_sent", None)
        f.update(kind=kind, sent=datetime.now().astimezone().isoformat(timespec="microseconds"))
        self._save(m)

    def mark_not_sent(self, kind: str):
        """A submitted form carried a file of this kind jobwatch has no copy of: none of those kept is what was sent.
        They stay in the package, said to be unsent."""
        m = self._manifest()
        for f in m["files"].values():
            if f["kind"] == kind:
                f.pop("sent", None)
                f["not_sent"] = True
        self._save(m)

    def secret_labels(self) -> list[str]:
        """The labels of saved answers that are a password or a private number (see secretfields.py)."""
        return secretfields.split(self._manifest()["answers"])[1]

    def remove_secrets(self) -> int:
        """Delete those answers (gone, not moved to .removed/); how many there were."""
        m = self._manifest()
        m["answers"], dropped = secretfields.split(m["answers"])
        if dropped:
            self._save(m)
        return len(dropped)

    def write(self, answers: list[dict] | None = None, note: str | None = None) -> list[str]:
        """Replace the form answers ([{question, answer}]) and/or the note (a cover letter or message you sent).
        None leaves one as it is. A password or private number is never kept (see secretfields.py): returns the
        labels of those left out."""
        m = self._manifest()
        dropped = []
        if answers is not None:
            if not isinstance(answers, list) or not all(isinstance(a, dict) for a in answers):
                raise ValueError("answers are a list of {question, answer}")
            answers, dropped = secretfields.split(answers)
            pairs = [(str(a.get("question") or "").strip()[:2000], str(a.get("answer") or "").strip()[:MAX_TEXT])
                     for a in answers]
            m["answers"] = [{"question": q, "answer": a} for q, a in pairs if q or a]
        if note is not None:
            m["note"] = str(note).strip()[:MAX_TEXT]
        self._save(m)
        return dropped

    def keep_resume_score(self, score: dict):
        """Keep the resume score (replacing an earlier one): a made one has a score and the time it was made."""
        if not (isinstance(score, dict) and isinstance(score.get("score"), (int, float)) and score.get("scored_at")):
            raise ValueError("a resume score needs a score and the time it was made")
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / (RESUME_SCORE + ".new")
        tmp.write_text(json.dumps(score, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.dir / RESUME_SCORE)

    def practise(self, question: str, answer: str, improved: str):
        """Keep an answer practised in a mock interview: what was said and the tightened version. One per
        question: practising it again replaces it."""
        question, answer, improved = (str(x).strip()[:MAX_TEXT] for x in (question, answer, improved))
        if not (question and improved):
            raise ValueError("a practised answer needs a question and the answer to keep")
        m = self._manifest()
        m["practised"] = [p for p in m["practised"] if p["question"].lower() != question.lower()] + [
            {"question": question, "answer": answer, "improved": improved, "saved": date.today().isoformat()}]
        self._save(m)

    def keep_session(self, answers: list[dict], report: dict):
        """Keep a voice mock interview: each answer's transcript (never the audio) and the report. The latest
        MAX_SESSIONS are kept."""
        if not isinstance(answers, list) or not answers or not all(isinstance(a, dict) for a in answers):
            raise ValueError("a session needs its answers, as a list of {question, answer, seconds}")
        if not isinstance(report, dict):
            raise ValueError("a session needs its report")
        if len(json.dumps(report, ensure_ascii=False)) > MAX_REPORT:
            raise ValueError("that report is too large to keep")
        kept = []
        for a in answers[:MAX_ANSWERS]:
            try:
                seconds = round(max(0.0, float(a.get("seconds") or 0)), 1)
            except (TypeError, ValueError):
                seconds = 0.0
            kept.append({"question": str(a.get("question") or "").strip()[:2000],
                         "answer": str(a.get("answer") or "").strip()[:MAX_TEXT], "seconds": seconds})
        m = self._manifest()
        m["sessions"] = (m["sessions"] + [{"saved": datetime.now().astimezone().isoformat(timespec="seconds"),
                                           "answers": kept, "report": report}])[-MAX_SESSIONS:]
        self._save(m)

    # -- for the chat

    def context(self) -> str:
        """What was sent, as text for the chat: answers and note in full, files by name."""
        d = self.data()
        if not (d["files"] or d["answers"] or d["note"]):
            return ""
        out = ["## What the user sent with this application"]
        if d["files"]:
            out.append("Files: " + "; ".join(f"{f['name']} ({f['kind']}, added {f['added'][:10]})" for f in d["files"]))
        for a in d["answers"]:
            out.append(f"Q: {a['question']}\nA: {a['answer']}")
        if d["note"]:
            out.append(f"Cover letter or message:\n{d['note']}")
        return "\n\n".join(out)
