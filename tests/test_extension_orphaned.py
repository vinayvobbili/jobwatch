"""Content scripts left behind when the extension is reloaded or updated: chrome.runtime.id goes and sendMessage throws
before there is a promise to catch. Each stops quietly (no error, no message, no further looks at the page and no timer),
and a fresh copy behaves as usual. Run with node against made-up pages; tests/test_extension_reload_e2e.py reloads a
real extension in Chromium."""
# ruff: noqa: E501  (the node cases)

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from .ext_files import names
from .test_filltext import LINKEDIN_PAGE, REMOVED_LINKEDIN, SIGN_IN

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

# `orphan()` does to the fake chrome what a reload does to the real one; `errors` collects whatever escapes a script,
# `timers` counts the setTimeouts asked for (delays of 500 ms and more run in 5 ms)
PRELUDE = """const errors = [], sent = [], timers = [];
process.on('uncaughtException', (e) => errors.push(String(e.message || e)));
process.on('unhandledRejection', (e) => errors.push(String(e.message || e)));
const later = globalThis.setTimeout;
globalThis.setTimeout = (f, ms) => { timers.push(ms); return later(f, ms >= 500 ? 5 : ms); };
const wait = (ms) => new Promise((r) => later(r, ms));
let answer = async () => ({ ok: true, said: 'saved' });
const newChrome = () => ({ runtime: { id: 'x', sendMessage: (m) => { sent.push(m); return answer(m); }, onMessage: { addListener() {} } } });
globalThis.chrome = newChrome();
function orphan() {
  const old = globalThis.chrome.runtime;
  old.id = undefined;
  old.sendMessage = () => { throw new Error('Extension context invalidated.'); };
}
// one script, or a list loaded in order as executeScript injects them (page.js and its parts)
const load = (paths) => { for (const path of [].concat(paths)) { delete require.cache[require.resolve(path)]; require(path); } };
let finished = false;
// a script that threw inside a handler leaves the loop empty: say so, instead of exiting with nothing to read
process.on('exit', () => { if (!finished) console.log(JSON.stringify({ errors, neverDone: true })); });
const done = (out) => { finished = true; console.log(JSON.stringify({ errors, ...out })); process.exit(0); };
"""


def run_js(tmp_path, body: str):
    js = tmp_path / "case.js"
    js.write_text(f"{PRELUDE}(async () => {{\n{body}\n}})();", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def job_page(text: str, hash_: str) -> str:
    """The globals of a LinkedIn job page whose address ends in `hash_`; `looks` counts the reads of its text."""
    return f"""let looks = 0, words = {json.dumps(text)};
globalThis.location = {{ href: 'https://www.linkedin.com/jobs/view/4000000001/{hash_}', hash: {json.dumps(hash_)}, pathname: '/jobs/view/4000000001/', search: '' }};
const banner = {{ style: {{}}, setAttribute() {{}}, attachShadow() {{ return {{ append() {{}} }}; }} }};
globalThis.document = {{ body: {{ get innerText() {{ looks += 1; return words; }} }}, querySelector: () => null, getElementById: () => null,
  createElement: () => banner, documentElement: {{ appendChild() {{}} }} }};
globalThis.history = {{ replaceState() {{}} }};
let closes = 0;
globalThis.window = {{ close() {{ closes += 1; }} }};
const SCRIPT = {json.dumps(str(EXT / 'read-posting.js'))};
"""


@needs_node
@pytest.mark.parametrize("hash_", ["#jobwatch-recheck", "#jobwatch-read"])
@pytest.mark.parametrize("text", ["Loading", REMOVED_LINKEDIN, LINKEDIN_PAGE.replace("Not currently accepting applications\n\n", "")],
                         ids=["still drawing", "settling a gone page", "settling an open page"])
def test_a_reload_while_the_page_is_being_read_ends_the_read_quietly(tmp_path, hash_, text):
    got = run_js(tmp_path, job_page(text, hash_) + """load(SCRIPT);
orphan();
await wait(60);
const after = [looks, timers.length];
await wait(60);
done({ sent, closes, still: [looks - after[0], timers.length - after[1]], banner: banner.textContent || '' });""")
    assert got["errors"] == [] and got["sent"] == [] and got["closes"] == 0
    assert got["still"] == [0, 0]  # no further look at the page, no further timer
    if hash_ == "#jobwatch-read":  # not left saying "reading this posting…"
        assert got["banner"] == "jobwatch: the extension was reloaded. Reload jobwatch's page and press Read posting again."
    else:
        assert got["banner"] == ""


@needs_node
def test_a_reload_while_jobwatch_is_still_answering_leaves_the_tab_open(tmp_path):
    got = run_js(tmp_path, job_page(LINKEDIN_PAGE, "#jobwatch-read") + """let fail;
answer = () => new Promise((_, reject) => { fail = reject; });
load(SCRIPT);
await wait(60);
orphan();
fail(new Error('A listener indicated an asynchronous response, but the message channel closed'));
await wait(60);
done({ sent: sent.map((m) => m.type), closes, banner: banner.textContent });""")
    assert got["errors"] == [] and got["sent"] == ["readPosting"] and got["closes"] == 0
    assert "the extension was reloaded" in got["banner"]


@needs_node
def test_a_reload_after_the_posting_was_saved_does_not_close_the_tab(tmp_path):
    got = run_js(tmp_path, job_page(LINKEDIN_PAGE, "#jobwatch-read") + """const fire = [];
globalThis.setTimeout = (f, ms) => (ms >= 2000 ? fire.push(f) : later(f, 1));  // the banner's 6 s: run by hand
load(SCRIPT);
await wait(60);
orphan();
for (const f of fire) f();
await wait(30);
done({ sent: sent.map((m) => m.type), closes, scheduled: fire.length });""")
    assert got == {"errors": [], "sent": ["readPosting"], "closes": 0, "scheduled": 1}


@needs_node
@pytest.mark.parametrize("text,kind", [(LINKEDIN_PAGE, "recheckPage"), (SIGN_IN, "readFailed")])
def test_a_fresh_copy_after_a_reload_answers_as_usual(tmp_path, text, kind):
    got = run_js(tmp_path, job_page("Loading", "#jobwatch-recheck") + f"""load(SCRIPT);
orphan();
await wait(40);
words = {json.dumps(text)};
globalThis.chrome = newChrome();
load(SCRIPT);
await wait(60);
done({{ sent: sent.map((m) => m.type) }});""")
    assert got == {"errors": [], "sent": [kind]}


@needs_node
def test_passive_mode_stops_watching_a_list_once_its_extension_is_gone(tmp_path):
    got = run_js(tmp_path, f"""let changed, watching = 0, reads = 0;
globalThis.setTimeout = (f) => {{ timers.push(f); return timers.length; }};
globalThis.document = {{ documentElement: {{}} }};
globalThis.location = {{ href: 'https://www.linkedin.com/jobs/collections/recommended' }};
globalThis.MutationObserver = class {{ constructor(f) {{ changed = f; }} observe() {{ watching += 1; }} disconnect() {{ watching -= 1; }} }};
globalThis.JW = {{ listMode: () => 'linkedin' }};
globalThis.JWList = {{ readList: () => {{ reads += 1; return [{{ source: 'linkedin', id: '1', title: 't', company: 'Initech' }}]; }} }};
globalThis.chrome.storage = {{ local: {{ get: async () => ({{ passiveOn: true }}) }} }};
load({json.dumps(str(EXT / 'passive.js'))});
orphan();
await timers[0]();                       // the first look, already waiting when the reload came
const after = {{ watching, reads, timers: timers.length }};
changed(); changed();                    // anything still delivered by the observer asks for nothing
const quiet = timers.length;
globalThis.chrome = {{ ...newChrome(), storage: {{ local: {{ get: async () => ({{ passiveOn: true }}) }} }} }};
load({json.dumps(str(EXT / 'passive.js'))});
await timers[timers.length - 1]();
done({{ after, quiet, sent: sent.map((m) => m.type), watching }});""")
    assert got == {"errors": [], "after": {"watching": 0, "reads": 0, "timers": 1}, "quiet": 1, "sent": ["passiveSeen"], "watching": 1}


BRIDGE_PAGE = """const listeners = new Set(), posted = [];
globalThis.window = { addEventListener: (t, f) => listeners.add(f), removeEventListener: (t, f) => listeners.delete(f),
  postMessage: (m) => posted.push(m) };
globalThis.location = { origin: 'http://jobwatch.localhost:8765' };
globalThis.document = { documentElement: { dataset: {} } };
const dataset = globalThis.document.documentElement.dataset;
answer = async (m) => (m.type === 'ping' ? { ok: true, capabilities: ['readInBackground'] } : { ok: true, paired: true, state: 'waiting' });
const ask = async (data) => { for (const f of [...listeners]) await f({ source: globalThis.window, data }); };
const read = { type: 'jobwatch:read-posting', key: 'k', url: 'https://www.linkedin.com/jobs/view/4000000001/' };
const status = { type: 'jobwatch:auto-read', command: 'status' };
"""


@needs_node
def test_an_orphaned_bridge_answers_what_the_page_is_waiting_for_once_and_takes_its_marks_off(tmp_path):
    bridge = json.dumps(str(EXT / "page-bridge.js"))
    got = run_js(tmp_path, BRIDGE_PAGE + f"""load({bridge});
await wait(10);
const before = {{ ...dataset }};
orphan();
sent.length = 0;
await ask(read);
const first = posted.splice(0);
await ask(read); await ask(status);
const then = {{ posted: posted.splice(0), listeners: listeners.size, marks: {{ ...dataset }} }};
globalThis.chrome = newChrome();         // the page reloaded: the new copy
load({bridge});
await wait(10);
await ask(status);
done({{ before, first, then, again: posted.map((m) => m.type), state: posted[0].status.state, marks: dataset, sent: sent.map((m) => m.type) }});""")
    assert got["errors"] == [] and got["before"] == {"jobwatchBridge": "1", "jobwatchCaps": "readInBackground"}
    assert got["first"] == [{"type": "jobwatch:read-posting-done", "key": "k", "ok": False,
                             "error": "the extension was reloaded. Reload this page, then press Read posting again."}]
    assert got["then"] == {"posted": [], "listeners": 0, "marks": {}}
    assert got["again"] == ["jobwatch:auto-read-status"] and got["state"] == "waiting"
    assert got["marks"] == got["before"] and got["sent"] == ["ping", "autoReadStatus"]


@needs_node
def test_an_orphaned_bridge_asked_for_the_status_says_there_is_none(tmp_path):
    got = run_js(tmp_path, BRIDGE_PAGE + f"""load({json.dumps(str(EXT / 'page-bridge.js'))});
await wait(10);
orphan();
await ask(status); await ask(status);
done({{ posted, listeners: listeners.size }});""")
    assert got == {"errors": [], "posted": [{"type": "jobwatch:auto-read-status", "status": None}], "listeners": 0}


FORM_PAGE = """const on = [];
let words = 'Apply for Platform Engineer';
globalThis.JW = { successPhrases: () => ({}), newConfirmation: (before, t) => /thank you/i.test(t), formReplaced: () => false, isSubmitLabel: (l) => /submit/i.test(l), pickSent: () => [], pageNames: () => ({ title: '', company: '' }), chooseTitle: (l) => l.find(Boolean) || '', applicationForm: () => true };
globalThis.location = { href: 'https://careers.initech.example/openings/1', hostname: 'careers.initech.example' };
globalThis.document = { title: '', body: { get innerText() { return words; } }, documentElement: { children: [] }, children: [],
  querySelector: () => null, querySelectorAll: () => [],
  addEventListener: (t, f) => on.push([t, f]), removeEventListener: (t, f) => { const i = on.findIndex((x) => x[0] === t && x[1] === f); if (i >= 0) on.splice(i, 1); } };
globalThis.window = { addEventListener: () => {}, removeEventListener: () => {} };
globalThis.window.parent = globalThis.window;
const PAGE = """ + json.dumps([str(EXT / n) for n in names("page.js")]) + """;
// the person presses Enter in the form's box, which sends it (only a press of theirs counts: page.js onSubmit)
const box = {}, form = { contains: (n) => n === box };
const submit = () => {
  for (const [t, f] of [...on]) if (t === 'keydown') f({ isTrusted: true, key: 'Enter', target: box });
  for (const [t, f] of [...on]) if (t === 'submit') f({ target: form });
};
"""


@needs_node
def test_a_form_watched_by_an_orphaned_copy_records_nothing_and_a_fresh_copy_takes_its_place(tmp_path):
    got = run_js(tmp_path, FORM_PAGE + """load(PAGE);
const first = globalThis.JWPage;
first.watch();
load(PAGE);                              // the button pressed again: the live copy stays
const kept = globalThis.JWPage === first;
orphan();
submit();
const afterSubmit = { listeners: on.length, sent: sent.length, timers: timers.length };
first.watch();                           // (listeners back on the orphan, as a copy that heard nothing yet)
globalThis.chrome = newChrome();         // the new extension's copy, in the same tab
load(PAGE);
const replaced = globalThis.JWPage !== first, left = on.length;
globalThis.JWPage.watch();
submit();
done({ kept, afterSubmit, replaced, left, listeners: on.length, sent: sent.map((m) => m.type) });""")
    assert got == {"errors": [], "kept": True, "afterSubmit": {"listeners": 0, "sent": 0, "timers": 0}, "replaced": True,
                   "left": 0, "listeners": 5, "sent": ["captured"]}  # submit, click, Enter, a file attached or dropped


@needs_node
def test_the_wait_for_a_thank_you_page_ends_when_the_extension_goes(tmp_path):
    got = run_js(tmp_path, FORM_PAGE + """load(PAGE);
globalThis.JWPage.watch();
submit();
orphan();
words = 'Thank you for applying';
await wait(60);
const count = timers.length;
await wait(60);
done({ sent: sent.map((m) => m.type), more: timers.length - count });""")
    assert got == {"errors": [], "sent": ["captured"], "more": 0}


@needs_node
def test_a_list_being_read_stops_scrolling_and_presses_nothing_once_the_extension_is_gone(tmp_path):
    got = run_js(tmp_path, f"""load({json.dumps(str(EXT / 'job-lists.js'))});
const box = {{ scrollTop: 0, clientHeight: 500, scrollHeight: 100000 }};
let sleeps = 0, pressed = 0;
const button = {{ disabled: false, getAttribute: () => null, click: () => {{ pressed += 1; }} }};
const doc = {{ scrollingElement: box, documentElement: box, body: {{}}, querySelector: (s) => (s.includes('pagination-page-next') ? button : null), querySelectorAll: () => [] }};
const opts = {{ doc, source: 'linkedin', sleep: async () => {{ sleeps += 1; orphan(); }} }};
await globalThis.JWList.readPage(opts);
const scrolled = sleeps;
globalThis.chrome = newChrome();
load({json.dumps(str(EXT / 'job-lists.js'))});
sleeps = 0;
const moved = await globalThis.JWList.next(opts);
done({{ scrolled, moved, sleeps, pressed }});""")
    assert got == {"errors": [], "scrolled": 1, "moved": False, "sleeps": 1, "pressed": 0}
