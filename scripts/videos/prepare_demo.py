"""Made-up answers for the Prepare dialog in the videos: no resume-kit run, no model, nobody's real resume.

The demo's person is invented. The page and its dialog are the real ones; only what resume-kit, the keyword check and
the letter writer would answer is canned, as the chat's reply is.
"""

from __future__ import annotations

import re
import time

from jobwatch import ats, cover, mock, prepare, prepcheck, tailor

PDF = b"%PDF-1.4\n% a made-up resume, tailored for the demo job\n%%EOF\n"
LETTER = ("Hello {company} team,\n\nAt Globex I built the evaluation harness and the Python services other teams ship "
          "on. Your posting asks for that kind of platform work, and I would like to do it at {company}.\n\n"
          "Thank you for your time.")


def _pdf_name(job) -> str:
    return f"Jordan_Rivera_Resume_{re.sub(r'[^A-Za-z0-9]+', '_', job.display_company).strip('_')}.pdf"


def fake_tailor(cfg, store, key, versions=None, write=True) -> dict:
    time.sleep(1.2)  # long enough to see it working
    job, _ = store.find(key)
    package = store.package(job.key)
    kept = package.attach(_pdf_name(job), PDF, "resume")
    return {"key": job.key, "version": re.sub(r"[^a-z0-9]+", "-", job.display_company.lower()), "new": True,
            "title": f"{job.display_company}: {job.title}", "auto_draft": False, "pdf": kept, "pages": 1, "ok": True,
            "problems": [], "wording": None, "fitted": None}


def fake_check(cfg, store, key, resume=None, plans=True) -> dict:
    time.sleep(0.8)
    job, _ = store.find(key)
    name = _pdf_name(job)
    found = [{"term": t, "kind": "must", "count": 2} for t in
             ("Python", "LLM", "RAG", "Evaluation", "APIs", "Kubernetes", "CI/CD")]
    missing = [{"term": "Observability", "kind": "nice", "count": 1, "sort": "supported", "add": "Observability",
                "evidence": []}]
    result = {"key": job.key, "company": job.display_company, "title": job.title, "file": name, "tailored": True,
              "read_with": "pdftotext", "chars": 2400, "score": 93, "found_n": 7, "total": 8, "found": found,
              "missing": missing, "ignored": [], "hard": [], "checks": [], "before": None,
              "first": {"found": 7, "total": 8, "at": ""}}
    path = store.package(job.key).resume()
    if path:
        prepare.save_ats(store, job, job, result, path)
    return result


def fake_act(cfg, store, key, action, term, said="") -> dict:
    """Adding a missing keyword (the Short's step): the resume is "rebuilt" and the check comes back with every term
    found; taking it off again (the toast's Undo) brings the miss back."""
    time.sleep(1.0)
    result = fake_check(cfg, store, key)
    if action in ("add", "confirm"):
        added = {"term": term, "kind": "nice", "count": 1}
        result.update(found=[*result["found"], added], missing=[], found_n=8, score=100,
                      first={"found": 7, "total": 8, "at": ""})
    return {**result, "did": {"action": action, "term": term, "line": f"Skills: {term}"}}


def fake_draft(cfg, store, key, tone=cover.DEFAULT_TONE, emphasis="", prefer=None) -> dict:
    time.sleep(1.2)
    job, _ = store.find(key)
    saved = cover.save(store, job.key, LETTER.format(company=job.display_company), tone, emphasis, "local")
    return {**saved, "drafted": True, "warnings": []}


def fake_final_check(cfg, store, key) -> dict:
    """Prepare's final check, which now follows a new resume or letter: nothing to fix, nothing to look at."""
    time.sleep(0.8)
    return {"at": "", "resume": {"items": [], "note": ""}, "cover": {"items": [], "note": ""},
            "counts": {"fixed": 0, "open": 0}, "older": False}


FEEDBACK = ("**What landed.** You named the serving layer, the language and how long you ran it. That is a clear, "
            "believable start.\n\n**What's missing.** The posting asks about GPU serving. Add a real example of it, "
            "and what changed because of your work.\n\n")
IMPROVED = ("I built and ran the serving layer for our models, in Python, for five years. I'd like to bring that "
            "platform work to Initech.")


def fake_feedback(session, question, answer):
    """Mock-interview feedback as the page streams it: a few words at a time, then the tightened answer (made up, and
    only from what the demo's answer says)."""
    words = FEEDBACK.split(" ")
    for i in range(0, len(words), 3):
        time.sleep(0.12)
        yield " ".join(words[i:i + 3]) + " "
    yield {"improved": IMPROVED, "note": ""}


def stub() -> None:
    """Answer the Prepare dialog's steps with the made-up results, for this process (the served demo)."""
    tailor.ready = lambda setting: True
    tailor.tailor = fake_tailor
    ats.check = fake_check
    ats.act = fake_act
    mock.feedback = fake_feedback
    cover.draft = fake_draft
    prepcheck.run = fake_final_check
