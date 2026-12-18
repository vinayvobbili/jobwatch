"""What an earlier form answer is offered as on a later form, kept apart from the record of what was sent.

package.json's answers are the record: what was on the application's form. Two other files change only what is
offered again, never that record:

- packages/<job>/learned.json: the answers typed by hand on that job's forms (learnedanswers.py), with what each one
  replaced. One typed after the application was sent (after_sent) is not part of what was sent, so it lives only here.
- answer-rules.json, beside the database: the person's own decisions, for every application at once. "Don't reuse"
  (off) and Edit (reuse), each for one question and one answer as it was given.

A file of its own each, so an older jobwatch rewriting package.json never drops them.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

from .secretfields import _normal

LOG = "learned.json"
RULES = "answer-rules.json"
LOCK = threading.RLock()  # the page serves each request on its own thread: one writer of these files at a time


def question_key(question: str) -> str:
    """A question however the form punctuates it ("Notice period*", "Notice period?")."""
    return _normal(question)


def answer_key(answer: str) -> str:
    return " ".join(str(answer or "").split()).casefold()


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="microseconds")


def _read(path: Path) -> list[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, NotADirectoryError):
        return []


def _write(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".new")
    tmp.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def log(folder: Path) -> list[dict]:
    """The answers typed by hand for the job whose package is `folder`, oldest first: {question, answer, at, before,
    after_sent}."""
    return _read(folder / LOG)


def keep_log(folder: Path, rows: list[dict]):
    if rows or (folder / LOG).is_file():
        _write(folder / LOG, rows)


def superseded(folder: Path, questions: list[str]):
    """A later Submit put these questions into the record: what was typed after the first one no longer stands over
    it."""
    with LOCK:
        keys = {question_key(q) for q in questions}
        rows = log(folder)
        if any(r.get("after_sent") and question_key(r["question"]) in keys for r in rows):
            keep_log(folder, [{**r, "after_sent": False} if question_key(r["question"]) in keys else r for r in rows])


def current(record: list[dict], rows: list[dict]) -> list[dict]:
    """A job's answers as they stand for reuse: the record, with what was typed after it was sent over it. Each is
    {question, answer, at}: `at` is when it was typed by hand, "" for one that wasn't."""
    typed = {question_key(r["question"]): r for r in rows}
    out, seen = [], set()
    for a in record:
        key = question_key(a["question"])
        row = typed.get(key)
        seen.add(key)
        answer = row["answer"] if row and row.get("after_sent") else a["answer"]
        out.append({"question": a["question"], "answer": answer, "at": row["at"] if row else ""})
    out += [{"question": r["question"], "answer": r["answer"], "at": r["at"]}
            for key, r in typed.items() if key not in seen and r.get("after_sent")]
    return out


class Rules:
    """The person's Edit and "Don't reuse" decisions, for the database in `home`."""

    def __init__(self, home: Path):
        self.path = Path(home) / RULES
        self.rows = {(r["question"], answer_key(r["answer"])): r for r in _read(self.path)}

    def get(self, question: str, answer: str) -> dict | None:
        return self.rows.get((question_key(question), answer_key(answer)))

    def offered(self, question: str, answer: str) -> tuple[str | None, str]:
        """What this answer is offered as on a later form (None: not at all), and when an Edit made it so ("")."""
        rule = self.get(question, answer)
        if not rule:
            return answer, ""
        if rule.get("off"):
            return None, ""
        edited = answer_key(rule["reuse"]) != answer_key(answer)
        return (rule["reuse"], rule["at"]) if edited else (answer, "")

    def put(self, question: str, answer: str, reuse: str, off: bool, at: str):
        """Keep a rule; one that says nothing (offer it, as it is) is dropped."""
        key = (question_key(question), answer_key(answer))
        if not off and answer_key(reuse) == key[1]:
            self.rows.pop(key, None)
        else:
            self.rows[key] = {"question": key[0], "answer": answer, "reuse": reuse, "off": off, "at": at}

    def drop(self, question: str, answer: str):
        self.rows.pop((question_key(question), answer_key(answer)), None)

    def turned_into(self, question: str, reuse: str) -> list[dict]:
        """The rules offering `reuse` for this question in another answer's place."""
        q, a = question_key(question), answer_key(reuse)
        return [r for r in self.rows.values() if r["question"] == q and answer_key(r["reuse"]) == a]

    def save(self):
        if self.rows or self.path.is_file():
            _write(self.path, list(self.rows.values()))
