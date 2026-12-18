"""Learned from you: the answers typed by hand for an application, for the person to review in the extension's panel
(GET and POST /ext/learned). Edit and "Don't reuse" change only what later forms are offered (reuse.py): the record of
what was sent with the application stays as it was.

Never listed, and never logged: a password or private number, a date of birth (secretfields.py) or an answer about who
the person is (voluntary self-identification).
"""

from __future__ import annotations

import re

from . import answers, reuse, secretfields
from .autofill import job_for
from .package import MAX_TEXT
from .store import STAGES, Store

ACTIONS = ("edit", "forget", "undo")

# The voluntary questions (logic.js isVoluntary leaves them out on the page; checked again here), and an answer that
# only makes sense to one ("I am not a protected veteran") under a label that doesn't say
_SELF_ID = re.compile(r"\b(?:gender|sex|sexual orientation|transgender|pronouns?|race|racial|ethnic\w*|hispanic|"
                      r"latin[oax]|veteran|military service|disabilit(?:y|ies)|self identif\w*)\b")
_SELF_ID_ANSWER = re.compile(r"\bprotected veteran\b|\bi (?:do not |dont |don t )?have a disability\b|"
                             r"\bself identif\w*\b")


def never(question: str, answer: str = "") -> bool:
    """Whether this question or answer may not be logged or listed."""
    if secretfields.is_secret_answer({"question": question, "answer": answer}):
        return True
    return bool(_SELF_ID.search(secretfields._normal(question))
                or _SELF_ID_ANSWER.search(secretfields._normal(answer)))


def is_sent(rec: dict) -> bool:
    return rec.get("status") in STAGES or bool(rec.get("applied_at"))


def _record(store: Store, key: str) -> dict[str, str]:
    """What the application's record says, by question."""
    return {reuse.question_key(a["question"]): a["answer"] for a in store.package(key).data()["answers"]}


def _earlier(store: Store, key: str, question: str, answer: str) -> dict | None:
    """What this question was last answered with, when that differs from `answer`: this application's own earlier
    value, else the latest other application's."""
    q = reuse.question_key(question)
    own = _record(store, key).get(q)
    if own and reuse.answer_key(own) != reuse.answer_key(answer):
        return {"answer": own, "from": "earlier"}
    for found in answers.find(store, full=True):
        if found["key"] != key and reuse.question_key(found["question"]) == q and found["answer"]:
            return {"answer": found["answer"], "from": "earlier", "company": found["company"]}
    return None


def note(store: Store, key: str, typed: list[dict], sent: bool):
    """Log the answers just typed by hand for `key` ([{question, answer, was}], `was` what the field held before),
    before they are merged into the record. An empty answer takes the question out of the log (after it was sent,
    only what was typed since)."""
    with reuse.LOCK:
        folder = store.package(key).dir
        rows = {reuse.question_key(r["question"]): r for r in reuse.log(folder)}
        rules = reuse.Rules(store.path.parent)
        for item in typed:
            question = " ".join(str(item.get("question") or "").split())[:2000]
            answer = str(item.get("answer") or "").strip()[:MAX_TEXT]
            was = str(item.get("was") or "").strip()[:MAX_TEXT]
            q = reuse.question_key(question)
            if not q or never(question, answer):
                continue
            old = rows.get(q)
            if not answer:
                if old and (not sent or old.get("after_sent")):
                    del rows[q]
                continue
            if old:  # typed again: what it replaced is still what was there before the person first touched it
                before = old.get("before")
                if not before and sent and not old.get("after_sent"):  # changed since it was sent
                    before = _earlier(store, key, question, answer)
            elif was and reuse.answer_key(was) != reuse.answer_key(answer) and not never(question, was):
                before = {"answer": was, "from": "field"}
            else:
                before = _earlier(store, key, question, answer)
            rows[q] = {"question": question, "answer": answer, "at": reuse.now(), "before": before,
                       "after_sent": sent}
            # typed by hand again: it is the person's choice now, whatever was decided about it before
            rules.drop(question, answer)
            for rule in rules.turned_into(question, answer):
                rules.put(question, rule["answer"], rule["reuse"], False, rule["at"])
        reuse.keep_log(folder, list(rows.values()))
        rules.save()


def _base(row: dict, record: dict[str, str]) -> str:
    """The answer as it was given: the record's, unless it was typed after the application was sent."""
    q = reuse.question_key(row["question"])
    return row["answer"] if row.get("after_sent") else record.get(q) or row["answer"]


def _item(row: dict, record: dict[str, str], rules: reuse.Rules, sent: bool) -> dict:
    base = _base(row, record)
    rule = rules.get(row["question"], base)
    now = rule["reuse"] if rule else base
    before = row.get("before")
    if before and never(row["question"], before["answer"]):
        before = None
    status = "new" if not before else "same" if reuse.answer_key(before["answer"]) == reuse.answer_key(base) \
        else "changed"
    out = {"question": row["question"], "answer": now, "status": status, "before": before,
           "off": bool(rule and rule.get("off")), "edited": reuse.answer_key(now) != reuse.answer_key(base)}
    if sent:  # what went with the application, when it isn't what is offered from now on
        was_sent = record.get(reuse.question_key(row["question"]))
        if was_sent and reuse.answer_key(was_sent) != reuse.answer_key(now) and not never(row["question"], was_sent):
            out["sent"] = was_sent
    return out


def _listing(store: Store, key: str) -> dict:
    job, rec = store.find(key)
    sent = is_sent(rec)
    record, rules = _record(store, job.key), reuse.Rules(store.path.parent)
    items = [_item(r, record, rules, sent) for r in reuse.log(store.package(job.key).dir)
             if not never(r["question"], r["answer"])]
    return {"job": {"key": job.key, "title": job.title, "company": job.display_company}, "sent": sent,
            "items": [i for i in items if not never(i["question"], i["answer"])]}


def listing(store: Store, url: str = "", key: str = "") -> dict:
    """What GET /ext/learned answers: for the job the page at `url` is for, else the job `key` (a thank-you page's
    address is no job's). {job: null, items: []} when neither is one."""
    if url and (found := job_for(store, url)):
        return _listing(store, found[0].key)
    if key:
        return _listing(store, key)
    return {"job": None, "sent": False, "items": []}


def act(store: Store, body: dict) -> dict:
    """What POST /ext/learned does, to one row of job `key` (`question`): `edit` offers `answer` from now on, `forget`
    ("Don't reuse") offers it no more, `undo` takes that back. The record of what was sent is never written. Returns
    the listing afterwards."""
    action = body.get("action")
    if action not in ACTIONS:
        raise ValueError(f"action must be one of: {', '.join(ACTIONS)}")
    with reuse.LOCK:
        job, _ = store.find(str(body.get("key") or ""))
        q = reuse.question_key(str(body.get("question") or ""))
        row = next((r for r in reuse.log(store.package(job.key).dir) if reuse.question_key(r["question"]) == q), None)
        if not row or never(row["question"], row["answer"]):
            raise KeyError("jobwatch has no such answer learned for this application")
        question = row["question"]
        base = _base(row, _record(store, job.key))
        rules = reuse.Rules(store.path.parent)
        rule = rules.get(question, base)
        now = rule["reuse"] if rule else base
        # the answer as given, as shown, and any other answer already being offered as the one shown
        family = {reuse.answer_key(a): a for a in
                  [base, now, *(r["answer"] for r in rules.turned_into(question, now))]}
        if action == "edit":
            new = str(body.get("answer") or "").strip()[:MAX_TEXT]
            if not new:
                raise ValueError("write the answer to reuse, or press Don't reuse")
            if never(question, new):
                raise ValueError("jobwatch never keeps a password, private number, date of birth or "
                                 "self-identification answer")
            at = reuse.now()
            rules.drop(question, new)  # chosen now, whatever was decided about it before
            for given in family.values():
                rules.put(question, given, new, False, at)
        else:
            for given in family.values():
                old = rules.get(question, given)
                rules.put(question, given, old["reuse"] if old else now, action == "forget",
                          old["at"] if old else reuse.now())
        rules.save()
        return _listing(store, job.key)
