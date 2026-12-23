"""A tiny stand-in for jobwatch's /ext endpoints (see chrome-extension/API.md), for the end-to-end test.

Made-up data only. It remembers what the extension sent, so a test can look at it afterwards.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

try:  # report the real version, so the demo video never shows a stale one
    from jobwatch import __version__ as JOBWATCH_VERSION
except ImportError:
    JOBWATCH_VERSION = "0.7.0"
TOKEN = "test-token"
RESUME = b"%PDF-1.4\n% a made-up resume for Jordan Rivera\n%%EOF\n"
TAILORED = "Jordan_Rivera_Resume_Initech_Platform_Engineer.pdf"  # the job's own, once /ext/tailor built it
RESUME_TAILORED = b"%PDF-1.4\n% a made-up resume for Jordan Rivera, tailored to Initech\n%%EOF\n"

APPLICANT = {
    "first_name": "Jordan", "last_name": "Rivera", "preferred_name": "Jo", "email": "jordan@example.com",
    "phone": "+1 555 0100", "city": "Boulder", "state": "CO", "country": "United States", "postal_code": "80301",
    "linkedin": "https://www.linkedin.com/in/jordan-rivera-example", "github": "https://github.com/jordan-example",
    "website": "https://jordan.example.com", "work_authorized": "yes", "needs_sponsorship": "no", "relocate": "yes",
    "notice_period": "2 weeks", "salary": "180K-190K", "gender": "decline", "race": "decline", "hispanic": "decline",
    "veteran": "decline", "disability": "decline",
}

ANSWERS = [
    {"question": "Why do you want to work at Globex?", "answer": "I like small teams that own what they run.",
     "company": "Globex", "title": "SRE", "applied_at": "2026-09-14"},
    {"question": "Describe a time you handled a production incident.",
     "answer": "A bad deploy took checkout down; I rolled back in ten minutes and wrote the fix.",
     "company": "Umbrella", "title": "Platform Engineer", "applied_at": "2026-08-02"},
    {"question": "Describe a project you are most proud of and your role in it.",
     "answer": "I led the move of our nightly batch jobs onto a small queue-based system. I wrote the design, "
               "built the retry logic and trained two teammates to run it. Failed runs dropped by about "
               "eighty percent, and on-call pages for it nearly stopped.",
     "company": "Umbrella", "title": "Platform Engineer", "applied_at": "2026-08-02"},
    {"question": "What are your greatest strengths, and one area you are working on?",
     "answer": "I am good at turning a vague problem into a short written plan that a team can act on. "
               "I am working on delegating sooner: I tend to fix things myself, so I now hand them off "
               "with clear notes and check in a day later.",
     "company": "Globex", "title": "SRE", "applied_at": "2026-09-14"},
    {"question": "Tell us about a time you disagreed with a teammate and how you resolved it.",
     "answer": "A teammate wanted to ship a risky change on a Friday, and I wanted to wait. We wrote down "
               "what could go wrong and agreed on a staged rollout on Monday instead. It went out cleanly, "
               "and we kept the checklist for later launches.",
     "company": "Umbrella", "title": "Platform Engineer", "applied_at": "2026-08-02"},
    {"question": "How much notice do you need before starting?", "answer": "Two weeks.",
     "company": "Globex", "title": "SRE", "applied_at": "2026-09-14"},
    # a one-word question from another form: never the answer to a date's "Year" box (demo/workday.html)
    {"question": "Years", "answer": "04/2023-Present", "company": "Globex", "title": "SRE", "applied_at": "2026-09-14"},
]

# The profile's roles as /ext/context sends them (jobwatch/workhistory.py), newest first
WORK_HISTORY = [
    {"title": "Platform Engineer", "company": "Hooli", "location": "Golden, CO",
     "start": {"month": "04", "year": "2022"}, "end": None, "current": True},
    {"title": "Site Reliability Engineer", "company": "Globex", "location": "Fort Collins, CO",
     "start": {"month": "01", "year": "2018"}, "end": {"month": "03", "year": "2022"}, "current": False},
]


# What the model would write from demo/resume.html (the made-up resume) for a question no earlier answer covers.
DRAFTS = {
    "kubernetes": "At Globex I ran 40 Kubernetes clusters serving 2M requests a minute. I owned the upgrades, "
                  "autoscaling and on-call, and right-sizing the nodes cut our compute bill by a quarter. "
                  "At Initech I now build the deploy pipeline that 30 teams use to ship onto those clusters.",
}


# A stand-in for jobwatch's Today page: a long list with a Read posting button on one card, speaking to the
# extension the way jobwatch/static/index.html does (window messages through page-bridge.js), and drawing only that
# card when it is read.
TODAY_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>jobwatch (demo)</title></head><body>
<div style="height:1500px">Cards above</div>
<div id="job-demo"><span id="state">no text</span> <button id="read">Read posting</button></div>
<div style="height:1500px">Cards below</div>
<script>
  window.answers = [];
  window.addEventListener('message', (e) => {
    if (e.source !== window || !e.data || e.data.type !== 'jobwatch:read-posting-done') return;
    window.answers.push(e.data);
    const word = e.data.closed ? 'closed' : 'read';
    document.getElementById('state').textContent = e.data.ok ? word : 'failed: ' + e.data.error;
  });
  const posting = new URLSearchParams(location.search).get('posting');
  document.getElementById('read').onclick = () => window.postMessage(
    { type: 'jobwatch:read-posting', key: 'demo', url: posting }, location.origin);
</script></body></html>"""

NOT_TRACKED = "jobwatch doesn't track this job yet: save the posting to jobwatch first"
# What jobwatch's ats.check answers for the demo job (autofill.ats_check adds matched_by and can_tailor)
ATS = {"key": "ashby:initech/4f1c", "company": "Initech", "title": "Platform Engineer", "file": "resume.pdf",
       "tailored": False, "read_with": "pdftotext", "chars": 2400, "score": 50,
       "found": [{"term": "Python", "kind": "must", "count": 3}, {"term": "Kubernetes", "kind": "must", "count": 2}],
       "missing": [{"term": "Terraform", "kind": "must", "count": 2}, {"term": "Kafka", "kind": "nice", "count": 1}],
       "checks": [], "matched_by": "link", "can_tailor": True}
COVER = ("Hello Initech team,\n\nAt Globex I ran 40 Kubernetes clusters and wrote the Python tooling the on-call "
         "rotation used. That is the platform work your posting asks for, and I would like to bring it to Initech.\n\n"
         "Thank you for your time.")


class State:
    def __init__(self) -> None:
        self.contexts: list[dict] = []  # /ext/context: the query of each call (url, company, title)
        self.ats_calls: list[dict] = []  # /ext/ats: what the extension sent
        self.picks: dict[str, str] = {}  # /ext/pick: the entry the "model" picks for a fact; none for the rest
        self.covers: list[dict] = []  # /ext/cover: what the extension sent
        self.tailors: list[dict] = []  # /ext/tailor: what the extension sent
        self.tailored = False  # after /ext/tailor: the resume is the job's own, and the ATS check says so
        self.auto_draft = True  # the job's own resume is an auto draft (a person tailored it: False)
        self.can_tailor = False  # /ext/context's can_tailor: resume-kit is set up, so the panel builds one
        self.tailor_delay = 0.0  # /ext/tailor: seconds to take before answering, to see the spinner and its seconds
        self.tailor_error = ""  # /ext/tailor: answer with this error (HTTP 400) instead of a resume
        self.score_calls: list[dict] = []  # /ext/resume-score: what the extension sent
        self.score_answers: list[dict] = []  # /ext/resume-score: answers in turn, the last one repeated
        self.ats_answer: dict = {}  # /ext/ats: fields to change in the canned answer (score, checks, ...)
        self.cover_answer: dict = {}  # /ext/cover: fields to change in the canned answer (local, warnings, ...)
        self.cover_delay = 0.0  # /ext/cover: seconds to take before answering, to see the panel's working view
        self.cover_kept = ""  # /ext/cover peek and reuse: a letter the job has already, newer than its resume
        self.cover_drafted = 0  # /ext/cover: how many letters the "model" wrote (a peek, or a kept letter, writes none)
        self.submitted: list[dict] = []
        self.answers: list[dict] = []  # /ext/answers: a snapshot per Submit press
        self.typed: list[dict] = []  # /ext/learn: the answers typed by hand, per send
        self.drafts: list[dict] = []
        self.draft_delay = 0.0  # /ext/draft: seconds to take before answering, to see the panel's busy button
        self.draft_error = ""  # /ext/draft: answer with this error (HTTP 503) instead of a draft
        self.postings: list[dict] = []
        self.imports: list[dict] = []  # /ext/import-list: a snapshot per import
        self.imported: set[tuple[str, str]] = set()  # (site, id) of the jobs an earlier import added
        self.import_runs: dict[str, dict] = {}  # a background import's result, for /ext/import-status
        self.import_hold = False  # /ext/import-status: still running, to see the panel follow it
        self.import_stages: dict[str, dict] = {}  # /ext/import-status per run: still running, at this stage and count
        self.requests: list[tuple[str, str]] = []
        self.token = TOKEN
        self.know_every_page = False  # live_check.py: every page is a known job, with a resume
        # A page not about Initech: its job becomes known once /ext/posting saved it. Until then /ext/context offers it
        # the general resume only with general_for_unknown (as jobwatch does); posting_text False: /ext/posting with
        # only_with_text answers that the page shows no job description, and saves nothing
        self.saved_pages: set[str] = set()
        self.general_for_unknown = False
        self.posting_text = True
        # /ext/ping's features (web.EXT_FEATURES); an older jobwatch has none
        self.features = ["posting", "reply", "import-list", "ats", "cover", "list-ladders", "auto-read", "auto-recheck",
                         "list-mygreenhouse", "resume-score", "cover-pdf", "draft-choices",
                         "ai-rules", "cover-live"]
        self.mascot = True  # /ext/ping's look.mascot: the watchlist's display.mascot (Pip shown)
        self.added_applications: list[dict] = []  # /ext/add-applications: the rows the panel sent back
        self.replies: list[dict] = []  # /ext/reply: what the extension sent from a conversation
        self.reply_answer: dict = {}  # /ext/reply: fields to change in the canned answer (local, warnings, ...)
        self.reply_delay = 0.0  # /ext/reply: seconds to take before answering, to see the panel's working view
        self.reply_status = 200  # /ext/reply: an error status, to see how the panel words it
        self.draft_answer = ""  # store_assets.py: a draft that reads like one; else it names the question
        # /ext/draft for a question holding one of these words: (answer, fact), the fact as autofill.draft words it
        # (a quote from the resume, or pastfacts.source's "Your earlier answer to ..."); the video's short facts
        self.draft_rules: dict[str, tuple[str, str]] = {}
        self.drafts_at = {"label": "Claude", "local": False}  # /ext/ping's drafts: where a form draft is written
        self.pay: dict | None = None  # /ext/context's pay (jobwatch/paysuggest.py); None: a jobwatch without it
        self.education: list[dict] = []  # /ext/context's education (the profile's degrees); not sent when empty
        self.page_url = ""  # a real jobwatch page "/" sends the browser on to: where a tag's source link lands

    def resume(self) -> dict:
        """/ext/context's resume: the general one until the job has its own (tailored, maybe an auto draft)."""
        if not self.tailored:
            return {"name": "resume.pdf", "type": "application/pdf", "tailored": False, "auto_draft": False,
                    "general": None}
        return {"name": TAILORED, "type": "application/pdf", "tailored": True, "auto_draft": self.auto_draft,
                "general": "resume.pdf"}


def _handler(state: State):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code: int, body: bytes, kind: str = "application/json", extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, data: dict):
            self._send(code, json.dumps(data).encode())

        def _allowed(self) -> bool:
            if self.headers.get("X-Jobwatch-Extension") == state.token:
                return True
            self._json(403, {"error": "bad token"})
            return False

        def do_GET(self):
            url = urlparse(self.path)
            state.requests.append(("GET", url.path))
            if url.path == "/demo/today":  # jobwatch's own page, standing in for its Today (no token: a browser asks)
                self._send(200, TODAY_PAGE.encode(), "text/html; charset=utf-8")
                return
            if url.path == "/" and state.page_url:  # the browser keeps the address's #cite/... across the redirect
                self._send(302, b"", "text/plain", {"Location": state.page_url})
                return
            if not self._allowed():
                return
            page = parse_qs(url.query).get("url", [""])[0]
            # `job`: the key of the job whose Apply opened the tab (the extension says so): that page is the job's
            opened = bool(parse_qs(url.query).get("job"))
            known = state.know_every_page or "initech" in page or page in state.saved_pages or opened
            if url.path == "/ext/import-status":
                run = parse_qs(url.query).get("run", [""])[0]
                if run in state.import_stages:
                    return self._json(200, {"run": run, "state": "running", **state.import_stages[run]})
                if state.import_hold:  # as jobwatch says it while it is still looking for the companies' boards
                    return self._json(200, {"run": run, "state": "running", "stage": "boards", "done": 3, "total": 12})
                self._json(200, {"run": run, "state": "done", "result": state.import_runs[run]})
            elif url.path == "/ext/ping":
                self._json(200, {"ok": True, "version": JOBWATCH_VERSION, "features": state.features,
                                 "look": {"mascot": state.mascot}, "drafts": state.drafts_at})
            elif url.path == "/ext/context":
                state.contexts.append({k: v[0] for k, v in parse_qs(url.query).items()})
                job = {"key": "ashby:initech/4f1c", "title": "Platform Engineer", "company": "Initech",
                       "status": "queued", "url": page, "matched_by": "link"} if known else None
                self._json(200, {"job": job, "applicant": APPLICANT, "answers": ANSWERS, "work_history": WORK_HISTORY,
                                 "resume": state.resume() if known or state.general_for_unknown else None,
                                 "can_tailor": bool(job) and state.can_tailor, "kit_ready": state.can_tailor,
                                 **({"pay": state.pay} if state.pay else {}),
                                 **({"education": state.education} if state.education else {})})
            elif url.path == "/ext/resume" and (known or state.general_for_unknown):
                general = parse_qs(url.query).get("general", [""])[0] == "1" or not state.tailored
                name = "resume.pdf" if general else TAILORED
                self._send(200, RESUME if general else RESUME_TAILORED, "application/pdf",
                           {"Content-Disposition": f'attachment; filename="{name}"'})
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self):
            state.requests.append(("POST", self.path))
            if not self._allowed():
                return
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path == "/ext/draft":
                state.drafts.append(body)
                if state.draft_delay:
                    time.sleep(state.draft_delay)
                if state.draft_error:
                    return self._json(503, {"error": state.draft_error})
                if "own words" in body["question"].lower():  # no model: only reminders from the stories
                    cues = ["Faster deploys: 40 minutes to 9."]
                    return self._json(200, {"answer": "", "blocked": "own", "cues": cues})
                if rule := next((v for q, v in state.draft_rules.items() if q in body["question"].lower()), None):
                    return self._json(200, {"answer": rule[0], "fact": rule[1], "model": "fake-model"})
                # The real endpoint (autofill.draft) has the chat's model answer from the resume, stories and
                # posting; here a canned answer stands in for it, one that quotes demo/resume.html.
                canned = next((a for q, a in DRAFTS.items() if q in body["question"].lower()), None)
                answer = state.draft_answer or canned or f"A drafted answer to: {body['question']}"
                fact = ""
                if "options" in body or body.get("short"):  # a choice or a fact: only what the resume shows
                    shown = [o for o in body.get("options") or [] if "On-call" in o]
                    remote = "Remote" in (body.get("options") or [])
                    answer, fact = ((shown[0], "ran the on-call rotation") if shown
                                    else ("Remote", "worked remotely for three years") if remote else ("", ""))
                cites = [{"kind": "story", "id": "on-call", "quote": fact, "at": ""}] if "on-call" in fact else []
                self._json(200, {"answer": answer, "fact": fact, "model": "fake-model", "cites": cites})
            elif self.path == "/ext/pick":  # the model's pick of a list's entry: state.picks maps a fact to the entry
                picks = []
                for ask in body.get("asks") or []:
                    want = state.picks.get(ask.get("want"))
                    options = ask.get("options") or []
                    i = options.index(want) if want in options else -1
                    picks.append({"index": i, "option": want if i >= 0 else "", "by": "fake-model" if i >= 0 else ""})
                self._json(200, {"picks": picks})
            elif self.path in ("/ext/ats", "/ext/cover", "/ext/tailor"):
                feature = {"/ext/ats": "ats", "/ext/cover": "cover"}.get(self.path)
                if feature and feature not in state.features:  # an older jobwatch has no such call
                    return self._json(404, {"error": "not found"})
                page = str(body.get("url"))
                if not (state.know_every_page or "initech" in page or page in state.saved_pages):
                    return self._json(404, {"error": NOT_TRACKED})
                if self.path == "/ext/tailor":
                    state.tailors.append(body)
                    if state.tailor_delay:
                        time.sleep(state.tailor_delay)
                    if state.tailor_error:
                        return self._json(400, {"error": state.tailor_error})
                    state.tailored = True
                    return self._json(200, {"version": "initech-platform-engineer", "new": True, "pages": 2, "ok": True,
                                            "auto_draft": state.auto_draft, "problems": [], "pdf": TAILORED,
                                            "matched_by": "link", "resume": state.resume()})
                if self.path == "/ext/ats":
                    state.ats_calls.append(body)
                    file = TAILORED if state.tailored else "resume.pdf"
                    return self._json(200, {**ATS, "tailored": state.tailored, "file": file, **state.ats_answer})
                state.covers.append(body)
                # peek and reuse (coverlive.py): the job's kept letter when it has one; peek never drafts
                if (body.get("peek") or body.get("reuse")) and (state.cover_kept or body.get("peek")):
                    return self._json(200, {"letter": state.cover_kept, "version": 1 if state.cover_kept else None,
                                            "kept": bool(state.cover_kept), "older": False, "drafted": False,
                                            "warnings": [], "model": None, "local": True, "check": [],
                                            "matched_by": "link"})
                if state.cover_delay:
                    time.sleep(state.cover_delay)
                state.cover_drafted += 1
                # the real endpoint (autofill.cover_letter) has the local model write it and keeps it as a version
                self._json(200, {"key": "ashby:initech/4f1c", "company": "Initech", "title": "Platform Engineer",
                                 "tone": body.get("tone") or "direct", "emphasis": body.get("emphasis") or "",
                                 "letter": COVER, "warnings": [], "model": "fake-local-model", "local": True,
                                 "drafted": True, "version": state.cover_drafted, "path": "", "changes": "",
                                 "matched_by": "link", **state.cover_answer})
            elif self.path == "/ext/resume-score":
                if "resume-score" not in state.features:
                    return self._json(404, {"error": "not found"})
                if not (state.know_every_page or "initech" in str(body.get("url"))):
                    return self._json(404, {"error": NOT_TRACKED})
                state.score_calls.append(body)
                n = len(state.score_calls) - 1
                answer = state.score_answers[min(n, len(state.score_answers) - 1)] if state.score_answers else {}
                self._json(200, {"score": None, "running": False, "since": None, "error": "", "file": TAILORED,
                                 "matched_by": "link", **answer})
            elif self.path == "/ext/reply":
                state.replies.append(body)
                if state.reply_delay:
                    time.sleep(state.reply_delay)
                if state.reply_status != 200:
                    self._json(state.reply_status, {"error": "the model is not answering"})
                    return
                # the real endpoint (jobwatch/reply.py) has the local model answer; a canned draft stands in for it
                self._json(200, {"reply": "Thanks Dana. Happy to talk Thursday afternoon. Which client is it?",
                                 "notes": ["Check the range against what you want before you reply."], "warnings": [],
                                 "company": "Northwind Talent", "model": "fake-local-model", "local": True,
                                 "drafted": True, **state.reply_answer})
            elif self.path == "/ext/posting":
                state.postings.append(body)
                if body.get("only_with_text") and not state.posting_text:  # autofill.NO_POSTING_TEXT
                    return self._json(400, {"error": "this page and its posting link show no job description to "
                                                     "tailor a resume from"})
                if body.get("page_url"):
                    state.saved_pages.add(body["page_url"])
                self._json(200, {"key": "greenhouse:initech/4001", "company": body.get("company") or "Initech",
                                 "title": body.get("title") or "Platform Engineer", "added": False,
                                 "has_text": True, "where": "queue", "said": "Filled in from Greenhouse; scoring now",
                                 **({"closed": True} if body.get("closed") else {})})
            elif self.path == "/ext/import-list":
                state.imports.append(body)
                apps = [r for r in body.get("records", []) if r.get("kind") == "application"]
                records = [r for r in body.get("records", []) if r.get("kind") != "application"]
                # made-up coverage: half were already tracked; the others are added the first time, and the same
                # list again finds them already added by that earlier import (as jobwatch's joblist.py says it)
                fresh = [r for r in records if int(r["id"]) % 2 == 0 and (r["source"], r["id"]) not in state.imported]
                added = fresh
                by_source: dict = {}
                for r in records:
                    c = by_source.setdefault(r["source"], {"seen": 0, "tracked": 0, "earlier": 0, "added": 0,
                                                           "unplaced": 0, "coverage": 0.0, "note": None})
                    c["seen"] += 1
                    kind = ("added" if r in fresh else "earlier" if int(r["id"]) % 2 == 0 else "tracked")
                    c[kind] += 1
                for c in by_source.values():
                    c["coverage"] = c["tracked"] / c["seen"]
                    if c["earlier"] * 2 >= c["seen"]:
                        c["note"] = ("Same list as before: nothing new" if not c["added"]
                                     else f"Mostly the same list as before: {c['added']} new")
                state.imported.update((r["source"], r["id"]) for r in fresh)
                # made-up reconciliation of an Applications page: by id, a third are tracked the same, a third under
                # another status, a third missing (with the approximate day jobwatch worked out)
                rows = [{"company": r["company"], "title": r["title"], "id": r["id"], "applied": r["applied"],
                         "portal_status": r["status"], "outcome": ("same", "other", "missing")[int(r["id"]) % 3],
                         "jobwatch_status": "queued", "applied_on": "2026-11-01", "approximate": True,
                         "link": f"https://my.greenhouse.io/applications/{r['id']}"} for r in apps]
                by = lambda outcome: [r for r in rows if r["outcome"] == outcome]  # noqa: E731
                applications = ({"counts": {"seen": len(rows), "same": len(by("same")), "other": len(by("other")),
                                            "missing": len(by("missing")), "added": 0, "repeated": 0},
                                 "missing": by("missing"), "other": by("other"), "added": [], "rows": rows}
                                if apps else None)
                result = {"by_source": by_source, "added": added, "unplaced": [], "unwatched": [],
                          "applications": applications}
                if not body.get("background"):
                    return self._json(200, result)
                run = f"run{len(state.imports)}"
                state.import_runs[run] = result
                self._json(200, {"run": run, "state": "running", "stage": "waiting", "done": 0, "total": 0})
            elif self.path == "/ext/add-applications":
                state.added_applications.extend(body.get("applications", []))
                self._json(200, {"added": [{"key": f"manual:{a['company'].lower()}", "company": a["company"],
                                            "title": a["title"]} for a in body.get("applications", [])],
                                 "skipped": []})
            elif self.path == "/ext/answers":
                # The answers as they stood at the person's Submit; the job is not marked applied by this call.
                state.answers.append(body)
                self._json(200, {"saved": True, "key": "ashby:initech/4f1c", "status": "queued",
                                 "count": len(body.get("answers", []))})
            elif self.path == "/ext/learn":
                state.typed.append(body)
                self._json(200, {"saved": True, "key": "ashby:initech/4f1c", "count": len(body.get("answers", []))})
            elif self.path == "/ext/submitted":
                state.submitted.append(body)
                resume = next((f["name"] for f in body.get("files", []) if f["kind"] == "resume"), "")
                self._json(200, {"key": "ashby:initech/4f1c", "status": "applied", "added": False,
                                 "answers": len(body.get("answers", [])),
                                 "resume": {"name": resume, "how": "sent" if resume else "none"},
                                 "letter": "cover-letter-sent.txt" if body.get("cover_text") else "",
                                 "version": "", "warnings": []})
            else:
                self._json(404, {"error": "not found"})

    return Handler


@contextmanager
def fake_jobwatch() -> Iterator[tuple[str, State]]:
    """Serve the endpoints on a free local port. Yields (base url, state)."""
    state = State()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _handler(state))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}", state
    finally:
        httpd.shutdown()
