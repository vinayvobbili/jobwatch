"""Answers typed by hand into a field the extension left are kept with the application as they are made, and found by a
later application's lookup. Every name and value here is made up."""

# ruff: noqa: E501  (tables of form text)

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from jobwatch import answers, autofill, typed
from jobwatch.config import Config
from jobwatch.package import MANIFEST
from jobwatch.store import Store

from .test_extension_e2e import (  # noqa: F401  (the fixtures)
    ext,
    harness,
    open_form,
    panels,
    pw,
    stack,
    start_panel,
)

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
FAKE = "Plum-Teapot-0000"  # stands for a value that must show nowhere


@pytest.fixture
def tracked(tmp_path):
    store = Store(tmp_path / "state.db")
    job = store.add("Initech", "Platform Engineer", url="https://jobs.example.com/initech/1", status="queued")
    yield store, job
    store.close()


def kept(pkg):
    return {a["question"]: a["answer"] for a in pkg.data()["answers"]}


def test_a_typed_answer_is_kept_with_the_application_and_the_next_one_finds_it(tracked):
    store, job = tracked
    pkg = store.package(job.key)
    pkg.write(answers=[{"question": "Notice period", "answer": "Two weeks"}])
    got = typed.keep_typed(store, {"url": job.url, "answers": [
        {"question": "How did you hear about Initech?", "answer": "A friend"},
        {"question": "Notice period", "answer": "One month"}]})
    assert got["saved"] is True and got["count"] == 2
    # what the page sent is merged by question: the rest of the package stays, the status is not touched
    assert kept(pkg) == {"How did you hear about Initech?": "A friend", "Notice period": "One month"}
    assert store.find(job.key)[1]["status"] == "queued"
    # a later application's lookup (the extension's context, `jobwatch answers`) offers it
    nxt = store.add("Globex", "Platform Engineer", url="https://jobs.example.com/globex/2", status="queued")
    context = autofill.context(Config(path=pkg.dir / "watchlist.yaml", boards=[]), store, nxt.url)
    assert {a["question"]: a["answer"] for a in context["answers"]}["Notice period"] == "One month"
    assert [r["answer"] for r in answers.find(store, "hear about")] == ["A friend"]
    # a field the person emptied again takes its question out
    typed.keep_typed(store, {"url": job.url, "answers": [{"question": "Notice period", "answer": ""}]})
    assert "Notice period" not in kept(pkg)


def test_a_job_jobwatch_does_not_know_is_not_saved(tracked):
    store, _ = tracked
    got = typed.keep_typed(store, {"url": "https://jobs.example.com/umbrella/9", "answers": [{"question": "Notice period", "answer": "Two weeks"}]})
    assert got["saved"] is False
    with pytest.raises(ValueError, match="typed answers"):
        typed.keep_typed(store, {"url": "https://jobs.example.com/initech/1", "answers": ["Two weeks"]})


def test_a_password_private_number_or_date_of_birth_is_never_kept(tracked):
    store, job = tracked
    pkg = store.package(job.key)
    only = typed.keep_typed(store, {"url": job.url, "answers": [
        {"question": "Password", "answer": FAKE}, {"question": "Date of birth", "answer": FAKE}]})
    assert only["saved"] is False and not (pkg.dir / MANIFEST).is_file()
    got = typed.keep_typed(store, {"url": job.url, "answers": [
        {"question": "Social Security Number", "answer": FAKE}, {"question": "Birthday (MM/DD)", "answer": FAKE},
        {"question": "Start date", "answer": "May"}]})
    assert got["count"] == 1 and kept(pkg) == {"Start date": "May"}
    assert FAKE not in (pkg.dir / MANIFEST).read_text(encoding="utf-8")


# The page half (learn.js) against a form as page.js reads it: `els` are the controls of each field. A change counts
# only when the browser made it (a person's own typing), and the questions never learned are left out.
PAGE = """const fs = require('fs');
globalThis.JW = require(%(logic)s);
const listeners = {}, sent = [], timers = [];
const later = globalThis.setTimeout;
globalThis.setTimeout = (f, ms) => { timers.push(ms); return later(f, 5); };
globalThis.document = { addEventListener: (type, fn) => { listeners[type] = fn; }, removeEventListener: (type) => { delete listeners[type]; },
  querySelectorAll: () => [] };
globalThis.chrome = { runtime: { id: 'x', sendMessage: (m) => { sent.push(m); return Promise.resolve({}); } } };
const box = (name) => ({ tagName: 'INPUT', type: 'text', name, closest(selector) { return /label/.test(selector) ? null : this; } });
const fields = [];
const add = (question, kind, current, extra = {}) => { const el = box(question); fields.push({ question, kind, current, hint: '', sections: [], els: [el], ...extra }); return el; };
const els = {
  notice: add('Notice period', 'text', ' Two weeks '), referral: add('How did you hear about Initech?', 'textarea', 'A friend'),
  dob: add('Date of birth', 'text', '01/02'), pass: add('Account password', 'text', 'x'),
  ssn: add('Social Security Number', 'text', 'x'), gender: add('Gender', 'select', 'Woman'),
  letter: add('Cover letter', 'textarea', 'Dear Initech'), upload: add('Resume', 'file', 'cv.pdf'),
  agree: add('I agree to the terms', 'checkbox', 'Yes'), cleared: add('Expected start', 'text', ''),
  filled: add('Full name', 'text', 'Jordan Test'), hint: add('', 'text', 'x', { hint: 'applicant ssn' }),
};
globalThis.JWPage = { alive: () => true, gather: () => fields, nameOf: (f, q) => q };
const wait = (ms) => new Promise((r) => later(r, ms));
require(%(learn)s);
"""


@needs_node
def test_only_what_the_person_typed_by_hand_is_sent_and_never_a_secret(tmp_path):
    js = tmp_path / "case.js"
    js.write_text(PAGE % {"logic": json.dumps(str(EXT / "logic.js")), "learn": json.dumps(str(EXT / "learn.js"))} + """
(async () => {
  JWLearn.start();
  const change = (el, isTrusted) => listeners.change({ isTrusted, target: el });
  // the extension's own fill (an untrusted event), a change the browser fires for the extension's own press on a box
  // (trusted, but nobody pressed or typed there) and a page's script are not the person
  change(els.filled, false);
  change(els.filled, true);
  await wait(30);
  const untrusted = sent.length;
  for (const key of Object.keys(els)) {
    if (key === 'filled') continue;
    listeners.keydown({ isTrusted: true, target: els[key] });
    change(els[key], true);
  }
  await wait(30);
  console.log(JSON.stringify({ untrusted, sent, timers: timers.filter((t) => t >= 1000) }));
})();
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert got["untrusted"] == 0 and got["timers"] == [1500] * 11  # a pause after each change, one send for them all
    assert got["sent"] == [{"type": "typed", "pairs": [
        {"question": "Notice period", "answer": "Two weeks"},
        {"question": "How did you hear about Initech?", "answer": "A friend"},
        {"question": "Expected start", "answer": ""}]}]


@needs_node
def test_the_setting_turns_it_off_and_the_answers_go_only_to_jobwatch(tmp_path):
    shutil.copy(EXT / "lib.js", tmp_path / "lib.js")
    shutil.copy(EXT / "learn-keep.js", tmp_path / "learn-keep.js")
    js = tmp_path / "case.mjs"
    js.write_text("""
const calls = [];
let stored = {};
globalThis.chrome = { storage: { local: { get: async (k) => (k === 'settings' ? { settings: { token: 't' } } : stored) } } };
globalThis.fetch = async (url, init) => { calls.push({ url, body: JSON.parse(init.body) }); return { ok: true, json: async () => ({ saved: true }) }; };
const { keepTyped } = await import('./learn-keep.js');
const msg = { pairs: [{ question: 'Notice period', answer: 'Two weeks' }, { question: 7, answer: 'x' }] };
const sender = { tab: { url: 'https://jobs.example.com/initech/1' } };
await keepTyped(msg, sender);
stored = { learnTyped: false };
await keepTyped(msg, sender);
console.log(JSON.stringify(calls));
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [{"url": "http://127.0.0.1:8765/ext/learn", "body": {
        "url": "https://jobs.example.com/initech/1", "answers": [{"question": "Notice period", "answer": "Two weeks"}]}}]


def test_an_answer_typed_into_a_box_the_extension_left_is_sent_once_the_person_leaves_it(stack, ext, panels):  # noqa: F811
    """In a real browser (one test): the person's own typing counts, the extension's own fill does not."""
    url = f"http://127.0.0.1:{stack.site_port}/generic.html"
    page = open_form(stack, ext, url)
    start_panel(stack, panels, url)
    stack.server.typed.clear()
    page.click("#exp")
    page.keyboard.type("A made-up incident on a made-up Friday.")
    page.click("#sal")  # leaving the box is the change
    harness.wait_until(lambda: stack.server.typed, 15, "the typed answer to be sent")
    assert stack.server.typed[0]["url"] == url
    assert stack.server.typed[0]["answers"] == [
        {"question": "Describe a time you handled a production incident.", "answer": "A made-up incident on a made-up Friday."}]
    page.close()
