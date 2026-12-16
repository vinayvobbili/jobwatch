"""The extension's posting reader (chrome-extension/read-posting.js): the description of a LinkedIn or Indeed job page,
run with node against made-up pages, and the content script's own guard: it reads nothing unless jobwatch's Read posting
button opened the page."""
# ruff: noqa: E501  (page text as the sites write it)

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from jobwatch import filltext, text

from .test_filltext import INDEED_PAGE, LINKEDIN_PAGE, NOT_FOUND_INDEED, REAL_SHAPE, REMOVED_LINKEDIN, SIGN_IN

SCRIPT = Path(__file__).resolve().parent.parent / "chrome-extension" / "read-posting.js"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

LI = "https://www.linkedin.com/jobs/view/4000000001/#jobwatch-read"
IN = "https://www.indeed.com/viewjob?jk=9cf96221e712e37e"


def run_js(tmp_path, body: str):
    js = tmp_path / "case.js"
    js.write_text(f"const R = require({json.dumps(str(SCRIPT))});\n{body}", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_it_reads_a_linkedin_page_the_way_the_python_reader_does(tmp_path):
    got = run_js(tmp_path, f"""const doc = {{ body: {{ innerText: {json.dumps(LINKEDIN_PAGE)} }}, querySelector: (s) => s === 'h1' ? {{ innerText: 'Platform Engineer' }} : null }};
console.log(JSON.stringify(R.readPage(doc, {json.dumps(LI)})));""")
    py = filltext.posting_from_page("linkedin", LINKEDIN_PAGE)
    assert got["text"] == py.text and got["closed"] is True and py.closed
    assert (got["site"], got["id"], got["title"]) == ("linkedin", "4000000001", "Platform Engineer")


@needs_node
def test_it_reads_an_indeed_page_from_its_description_element_or_its_text(tmp_path):
    got = run_js(tmp_path, f"""const page = {json.dumps(INDEED_PAGE)};
const sel = {{ '#jobDescriptionText': {{ innerText: 'x'.repeat(300) }}, h1: {{ innerText: 'Platform Engineer' }},
  '[data-testid="inlineHeader-companyName"], [data-company-name="true"]': {{ innerText: 'Initech' }} }};
const withElement = {{ body: {{ innerText: page }}, querySelector: (s) => sel[s] || null }};
const textOnly = {{ body: {{ innerText: page }}, querySelector: () => null }};
console.log(JSON.stringify([R.readPage(withElement, {json.dumps(IN)}), R.readPage(textOnly, {json.dumps(IN)})]));""")
    element, text = got
    assert element["text"] == "x" * 300 and element["company"] == "Initech" and element["id"] == "9cf96221e712e37e"
    assert text["text"] == filltext.posting_from_page("indeed", INDEED_PAGE).text


# Indeed's page as drawn in late 2026: the pay in the header and in "Job details", none in the description, and no
# #jobDescriptionText element (made-up job, the layout's shape only)
INDEED_HEADER_PAY = """Skip to main content
Security Operations Engineer
Initech LLP
Remote
$150,000 - $160,000 a year
Full-time
Apply on company site
Job details
$150,000 - $160,000 a year
Health insurance, Dental insurance
Full-time
Remote
Full job description

Initech is looking for a Security Operations Engineer to join our team in our Boulder or Tempe offices. You will run
the detection pipeline, tune alerts and automate response for the firm. Initech offers competitive compensation and
benefits, including tuition reimbursement and a retirement contribution.

Report job
"""


@needs_node
def test_the_pay_an_indeed_page_shows_outside_its_description_is_kept_before_it(tmp_path):
    """The extension took the description alone, so a pay shown only in the header never reached jobwatch: the card
    said "pay not posted" for a posting that lists one. Indeed's own estimate is never taken for the posted pay."""
    estimated = INDEED_HEADER_PAY.replace("$150,000 - $160,000 a year", "Estimated $150,000 - $160,000 a year")
    hourly = INDEED_HEADER_PAY.replace("$150,000 - $160,000 a year", "Pay: $70 - $80 an hour")
    pages = [INDEED_HEADER_PAY, estimated, hourly]
    own = INDEED_HEADER_PAY.split("Full job description\n\n")[1].split("\n\nReport job")[0]
    got = run_js(tmp_path, f"""const pages = {json.dumps(pages)};
const doc = (t, own) => ({{ body: {{ innerText: t }}, querySelector: (s) => own && s === '#jobDescriptionText' ? {{ innerText: own }} : null }});
console.log(JSON.stringify([...pages.map(p => R.readPage(doc(p), {json.dumps(IN)}).text),
  R.readPage(doc(pages[0], {json.dumps(own)}), {json.dumps(IN)}).text]));""")
    py = [filltext.posting_from_page("indeed", p).text for p in pages]
    assert got[:3] == py  # the extension's reader and jobwatch's agree
    assert got[0].startswith("Pay: $150,000 - $160,000 a year\n\nInitech is looking for")
    assert got[1].startswith("Initech is looking for") and got[2].startswith("Pay: $70 - $80 an hour\n\n")
    assert got[3] == got[0]  # the description's own element: the header's pay comes along too
    assert text.parse_pay(got[0]) == (150000, 160000, "")
    # a description with a pay line of its own keeps its text as it was
    assert filltext.posting_from_page("indeed", INDEED_PAGE).text.startswith("About Initech")


@needs_node
def test_it_sees_the_closed_banner_of_a_real_page_on_both_sites(tmp_path):
    expired = INDEED_PAGE.replace("Job details\n", "Job details\nThis job has expired on Indeed\n")
    got = run_js(tmp_path, f"""const page = (t) => ({{ body: {{ innerText: t }}, querySelector: () => null }});
console.log(JSON.stringify([R.readPage(page({json.dumps(REAL_SHAPE)}), {json.dumps(LI)}).closed,
  R.readPage(page({json.dumps(expired)}), {json.dumps(IN)}).closed, R.readPage(page({json.dumps(INDEED_PAGE)}), {json.dumps(IN)}).closed]));""")
    assert got == [True, True, False]


@needs_node
def test_jobwatchs_page_may_ask_only_for_a_job_page_and_only_from_its_own_address(tmp_path):
    """Read posting from jobwatch's page: the tab opened is a LinkedIn or Indeed job's, with the reader's marker, and the
    asking page must be local and on the port the extension is paired with, whatever local name the person types."""
    got = run_js(tmp_path, """const ask = (o, s) => R.sameJobwatch(o, s);
console.log(JSON.stringify([
  R.readUrl('https://www.linkedin.com/jobs/view/4000000001/?refId=x'), R.readUrl('https://www.indeed.com/viewjob?jk=9cf96221e712e37e'),
  R.readUrl('https://www.linkedin.com/feed/'), R.readUrl('https://evil.example/jobs/view/4000000001/'), R.readUrl('nonsense'),
  ask('http://jobwatch.localhost:8765', 'http://127.0.0.1:8765'), ask('http://127.0.0.1:8765', 'http://127.0.0.1:8765'),
  ask('http://localhost:8765', 'http://jobwatch.localhost:8765'),
  ask('http://jobwatch.localhost:9000', 'http://127.0.0.1:8765'), ask('https://jobwatch.localhost:8765', 'http://127.0.0.1:8765'),
  ask('http://evil.example:8765', 'http://127.0.0.1:8765'), ask('http://localhost.evil.example:8765', 'http://127.0.0.1:8765'),
  ask('', 'http://127.0.0.1:8765')]));""")
    assert got == ["https://www.linkedin.com/jobs/view/4000000001/?refId=x#rp-read",
                   "https://www.indeed.com/viewjob?jk=9cf96221e712e37e#rp-read", "", "", "",
                   True, True, True, False, False, False, False, False]


@needs_node
def test_the_bridge_passes_on_only_the_fields_the_page_uses(tmp_path):
    bridge = SCRIPT.parent / "page-bridge.js"
    js = tmp_path / "bridge.js"
    js.write_text(f"""const B = require({json.dumps(str(bridge))});
console.log(JSON.stringify([B.doneMessage({{ key: 'k', ok: true, closed: true, has_text: true, said: 'done', token: 'secret', where: 'queue' }}),
  B.doneMessage({{ key: 'k', ok: false, error: 'no' }}), B.doneMessage({{ key: 'k', error: 'x' }}), B.doneMessage(null)]));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    done = "jobwatch:read-posting-done"
    assert json.loads(r.stdout) == [
        {"type": done, "key": "k", "ok": True, "closed": True, "has_text": True, "said": "done"},
        {"type": done, "key": "k", "ok": False, "error": "no"}, {"type": done, "key": "k", "ok": False, "error": "x"},
        {"type": done, "key": "", "ok": True}]


@needs_node
def test_the_bridge_tells_the_page_what_the_extension_can_do_and_an_old_one_can_do_nothing(tmp_path):
    """The ping's answer becomes the page's capability list; an extension from before `ping` says "unknown message"
    (ok: false), or nothing, which is an empty list, so the page reads the old way."""
    bridge = SCRIPT.parent / "page-bridge.js"
    js = tmp_path / "caps.js"
    js.write_text(f"""const B = require({json.dumps(str(bridge))});
console.log(JSON.stringify([B.capsText({{ ok: true, capabilities: ['readInBackground'] }}),
  B.capsText({{ ok: false, error: 'Something went wrong: unknown message ping' }}), B.capsText(undefined), B.capsText({{ ok: true }}),
  B.capsText({{ ok: true, capabilities: ['readInBackground', 'two words', 7] }})]));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == ["readInBackground", "", "", "", "readInBackground"]


@needs_node
def test_a_page_with_no_posting_says_why_and_other_pages_are_refused(tmp_path):
    got = run_js(tmp_path, f"""const wall = {{ body: {{ innerText: {json.dumps(SIGN_IN)} }}, querySelector: () => null }};
console.log(JSON.stringify([R.readPage(wall, {json.dumps(LI)}), R.readPage(wall, 'https://www.linkedin.com/feed/'),
  R.readPage(wall, 'https://www.linkedin.com/jobs/view/abc/'), R.siteOf('https://example.com/jobs/view/1/')]));""")
    wall, feed, noid, other = got
    assert "asks to sign in" in wall["error"]
    assert "isn't a LinkedIn or Indeed job page" in feed["error"]
    assert "which job" in noid["error"] and other == ""


@needs_node
def test_the_ids_come_from_the_address(tmp_path):
    got = run_js(tmp_path, """console.log(JSON.stringify([
  R.jobId('linkedin', 'https://www.linkedin.com/jobs/view/senior-engineer-at-initech-4000000001/?refId=x'),
  R.jobId('indeed', 'https://www.indeed.com/viewjob?jk=9cf96221e712e37e&from=x'),
  R.jobId('indeed', 'https://www.indeed.com/viewjob?jk=zzz'), R.siteOf('https://www.indeed.com/m/viewjob?jk=9cf96221e712e37e')]));""")
    assert got == ["4000000001", "9cf96221e712e37e", "", "indeed"]


@needs_node
def test_the_content_script_reads_nothing_unless_the_read_posting_button_opened_the_page(tmp_path):
    """On a LinkedIn job page opened any other way (no #jobwatch-read), the script sends no message at all; on a page the
    button opened it sends the description once, and the tab's address loses the marker."""
    def load(location_href, hash_):
        return f"""const sent = [];
globalThis.chrome = {{ runtime: {{ id: 'x', sendMessage: async (m) => {{ sent.push(m); return {{ ok: true, said: 'saved' }}; }} }} }};
globalThis.location = {{ href: {json.dumps(location_href)}, hash: {json.dumps(hash_)}, pathname: '/jobs/view/4000000001/', search: '' }};
const banner = {{ style: {{}}, setAttribute() {{}}, attachShadow() {{ return {{ append() {{}} }}; }} }};
globalThis.document = {{ body: {{ innerText: {json.dumps(LINKEDIN_PAGE)} }}, querySelector: () => null, getElementById: () => null,
  createElement: () => banner, documentElement: {{ appendChild() {{}} }} }};
globalThis.history = {{ replaceState(a, b, url) {{ globalThis.location.href = url; }} }};
globalThis.window = {{ close() {{ sent.push('closed'); }} }};
delete require.cache[require.resolve({json.dumps(str(SCRIPT))})];  // run_js loaded it once already, with no page
require({json.dumps(str(SCRIPT))});
setTimeout(() => {{ console.log(JSON.stringify({{ sent, banner: banner.textContent || null }})); process.exit(0); }}, 100);"""

    other_way = run_js(tmp_path, load("https://www.linkedin.com/jobs/view/4000000001/", ""))
    assert other_way == {"sent": [], "banner": None}  # no message, and not even its banner
    got = run_js(tmp_path, load(LI, "#jobwatch-read"))
    sent = got["sent"]
    assert got["banner"] == "jobwatch: saved", got
    assert len(sent) == 1 and sent[0]["type"] == "readPosting" and sent[0]["id"] == "4000000001"
    assert sent[0]["text"].startswith("We are hiring a Platform Engineer") and sent[0]["closed"] is True


# --- the tab closes itself once the posting is read: the service worker removes it (chrome.tabs.remove) -------------

EXT = SCRIPT.parent


def content_script_case(tmp_path, page_text: str, answers: dict):
    """read-posting.js on a page jobwatch's button opened, its banner delay cut to a few ms, `answers` the service
    worker's reply to each message type ("throw" makes the send fail). The messages it sent, and whether it closed itself."""
    return run_js(tmp_path, f"""const sent = [];
const answers = {json.dumps(answers)};
globalThis.chrome = {{ runtime: {{ id: 'x', sendMessage: async (m) => {{
  sent.push(m.type);
  const a = answers[m.type];
  if (a === 'throw') throw new Error('Extension context invalidated');
  return a; }} }} }};
globalThis.location = {{ href: {json.dumps(LI)}, hash: '#jobwatch-read', pathname: '/jobs/view/4000000001/', search: '' }};
const banner = {{ style: {{}}, setAttribute() {{}}, attachShadow() {{ return {{ append() {{}} }}; }} }};
globalThis.document = {{ body: {{ innerText: {json.dumps(page_text)} }}, querySelector: () => null, getElementById: () => null,
  createElement: () => banner, documentElement: {{ appendChild() {{}} }} }};
globalThis.history = {{ replaceState() {{}} }};
globalThis.window = {{ close() {{ sent.push('window.close'); }} }};
const later = globalThis.setTimeout;
globalThis.setTimeout = (f, ms) => later(f, ms >= 2000 ? 5 : ms);  // the banner's 2.5 s and 6 s
delete require.cache[require.resolve({json.dumps(str(SCRIPT))})];  // run_js loaded it once already, with no page
require({json.dumps(str(SCRIPT))});
later(() => {{ console.log(JSON.stringify({{ sent }})); process.exit(0); }}, 300);""")["sent"]


@needs_node
def test_a_read_posting_asks_the_service_worker_to_close_its_tab(tmp_path):
    sent = content_script_case(tmp_path, LINKEDIN_PAGE, {"readPosting": {"ok": True, "said": "saved"}, "closeReadTab": {"ok": True}})
    assert sent == ["readPosting", "closeReadTab"]  # the worker closed it: the page did not need to


@needs_node
@pytest.mark.parametrize("reply", [{"ok": False, "error": "no"}, None, "throw"])
def test_the_page_closes_itself_only_when_the_worker_does_not_answer_ok(tmp_path, reply):
    sent = content_script_case(tmp_path, LINKEDIN_PAGE, {"readPosting": {"ok": True, "said": "saved"}, "closeReadTab": reply})
    assert sent == ["readPosting", "closeReadTab", "window.close"]


@needs_node
def test_a_page_that_could_not_be_read_stays_open_for_the_person(tmp_path):
    """A sign-in wall: the failure is reported (the page that asked says so), and nothing closes the tab."""
    sent = content_script_case(tmp_path, SIGN_IN, {"readFailed": {"ok": True}})
    assert sent == ["readFailed"]


@needs_node
def test_a_posting_jobwatch_refused_stays_open(tmp_path):
    sent = content_script_case(tmp_path, LINKEDIN_PAGE, {"readPosting": {"ok": False, "error": "sign in first"}})
    assert sent == ["readPosting"]


JOB_TAB = {"id": 5, "url": "https://www.linkedin.com/jobs/view/4000000001/"}


def background_case(tmp_path, body: str):
    """background.js (the service worker) loaded in node with a fake chrome and fetch: `send(msg, tab)` delivers a message
    as a content script in `tab` would, and answers its reply; `closed` lists the tabs chrome.tabs.remove was given."""
    for name in ("background.js", "logic.js", "passive.js", "read-posting.js", "auto-read.js", "auto-reader.js", "grow-entries.js", "learn-keep.js", "lib.js"):
        shutil.copy(EXT / name, tmp_path / name)
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (tmp_path / "case.mjs").write_text(f"""const kept = {{}};
const closed = [];
const fetched = [];  // the addresses the worker sent to jobwatch
// the tabs a posting tab can have been opened from: the person's jobwatch page (each tab's opener unless a case says) and another site
const openers = {{ 1: {{ id: 1, url: 'http://127.0.0.1:8765/' }}, 2: {{ id: 2, url: 'https://elsewhere.example/jobs' }} }};
const installed = [];
let onMessage;
let jobwatchAnswers = {{ ok: true, status: 200, body: {{ where: 'queue', closed: false }} }};
const none = {{ addListener() {{}} }};
const keys = (k) => (Array.isArray(k) ? k : [k]);
globalThis.chrome = {{
  runtime: {{ onMessage: {{ addListener: (f) => {{ onMessage = f; }} }}, onInstalled: {{ addListener: (f) => installed.push(f) }}, onStartup: none, getURL: (p) => `chrome-extension://x/${{p}}` }},
  action: {{ onClicked: none }}, sidePanel: {{ setOptions: async () => {{}} }}, windows: {{ onRemoved: none }},
  alarms: {{ onAlarm: none, get: async () => ({{}}), create() {{}} }}, idle: {{ onStateChanged: none, setDetectionInterval() {{}} }},
  tabs: {{ onRemoved: none, onCreated: none, onUpdated: none, onActivated: none, remove: async (id) => {{ closed.push(id); }}, sendMessage: async () => {{}},
    get: async (id) => {{ const t = openers[id]; if (!t) throw new Error('No tab with id: ' + id); return t; }} }},
  storage: {{
    local: {{ get: async (k) => (k === 'settings' ? {{ settings: {{ serverUrl: 'http://127.0.0.1:8765', token: 'secret' }} }} : {{}}), set: async () => {{}} }},
    session: {{
      get: async (k) => Object.fromEntries(keys(k).filter((x) => x in kept).map((x) => [x, kept[x]])),
      set: async (o) => Object.assign(kept, o),
      remove: async (k) => keys(k).forEach((x) => delete kept[x]),
    }},
  }},
}};
const timeouts = [];  // the delays of every setTimeout: api() sets one to give up on jobwatch
const realSetTimeout = globalThis.setTimeout;
globalThis.setTimeout = (f, ms, ...rest) => {{ timeouts.push(ms); return realSetTimeout(f, ms >= 60000 ? 30 : ms, ...rest); }};  // a minute and a half takes 30 ms
globalThis.fetch = async (url, {{ signal }}) => {{
  fetched.push(String(url));
  if (jobwatchAnswers.hang) return new Promise((_, reject) => signal.addEventListener('abort', () => reject(Object.assign(new Error('aborted'), {{ name: 'AbortError' }}))));
  return {{ ok: jobwatchAnswers.ok, status: jobwatchAnswers.status, json: async () => jobwatchAnswers.body }};
}};
await import('./background.js');
const send = (msg, tab) => new Promise((resolve) => onMessage(msg, {{ tab: tab && 'openerTabId' in tab ? tab : tab && {{ ...tab, openerTabId: 1 }} }}, resolve));
const text = 'We are hiring a Platform Engineer. '.repeat(10);
const read = (tab) => send({{ type: 'readPosting', text, title: 'Platform Engineer', company: 'Initech', closed: false }}, tab);
{body}""", encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "case.mjs")], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_the_worker_closes_the_tab_once_its_posting_was_read_and_only_once(tmp_path):
    got = background_case(tmp_path, f"""const tab = {json.dumps(JOB_TAB)};
const before = await send({{ type: 'closeReadTab' }}, tab);
const readReply = await read(tab);
const first = await send({{ type: 'closeReadTab' }}, tab);
const again = await send({{ type: 'closeReadTab' }}, tab);
console.log(JSON.stringify({{ before, readOk: readReply.ok, first, again, closed }}));""")
    assert got["before"]["ok"] is False and "not read" in got["before"]["error"]  # nothing read yet: nothing closes
    assert got["readOk"] is True and got["first"] == {"ok": True}
    assert got["again"]["ok"] is False  # the permission is used up with the tab
    assert got["closed"] == [5]


@needs_node
@pytest.mark.parametrize("reason,closed", [("update", [7]), ("chrome_update", [])])
def test_a_reload_of_the_extension_drops_the_page_that_was_being_read(tmp_path, reason, closed):
    """onInstalled with 'update' (what reloading at chrome://extensions gives): the tab auto-read had open is closed."""
    url = "https://www.linkedin.com/jobs/view/4000000001/#jobwatch-recheck"
    got = background_case(tmp_path, f"""const state = {{ ...globalThis.JWAuto.freshState('d'),
  current: {{ tabId: 7, key: 'k', site: 'linkedin', id: '4000000001', kind: 'recheck', startedAt: Date.now() }} }};
chrome.storage.local.get = async (k) => (k === 'autoRead' ? {{ autoRead: state }} : {{}});
chrome.tabs.get = async () => ({{ id: 7, url: {json.dumps(url)} }});
chrome.action.setBadgeText = async () => {{}};
chrome.action.setTitle = async () => {{}};
for (const f of installed) f({{ reason: {json.dumps(reason)} }});
await new Promise((r) => realSetTimeout(r, 50));
console.log(JSON.stringify(closed));""")
    assert got == closed


@needs_node
def test_a_slow_jobwatch_gets_a_minute_and_a_half_before_the_read_gives_up(tmp_path):
    """jobwatch looks for the job's company board and scores it before it answers /ext/posting: more than api()'s default
    20 s. It waits 90 s, and when jobwatch still hasn't answered says what to do, leaving the tab."""
    got = background_case(tmp_path, f"""const tab = {json.dumps(JOB_TAB)};
await read(tab);
const slowEnough = timeouts.includes(90000) && !timeouts.includes(20000);
const hungTab = {{ id: 6, url: 'https://www.linkedin.com/jobs/view/4000000002/' }};
jobwatchAnswers = {{ hang: true }};
const hung = await read(hungTab);
const after = await send({{ type: 'closeReadTab' }}, hungTab);
console.log(JSON.stringify({{ slowEnough, hung, after: after.ok, closed }}));""")
    assert got["slowEnough"] is True
    assert got["hung"]["ok"] is False and "took too long" in got["hung"]["error"] and "Today" in got["hung"]["error"]
    assert got["after"] is False and got["closed"] == []  # the tab whose read timed out stays open

    """jobwatch refusing the text (a bad token), the page being a sign-in wall or a captcha (readFailed), or the text being
    too short: each leaves the tab open for the person."""
    got = background_case(tmp_path, f"""const tab = {json.dumps(JOB_TAB)};
jobwatchAnswers = {{ ok: false, status: 403, body: {{ error: 'no' }} }};
const refused = await read(tab);
const afterRefusal = await send({{ type: 'closeReadTab' }}, tab);
const wall = await send({{ type: 'readFailed', error: 'it asks to sign in.' }}, tab);
const afterWall = await send({{ type: 'closeReadTab' }}, tab);
const short = await send({{ type: 'readPosting', text: 'too short' }}, tab);
const afterShort = await send({{ type: 'closeReadTab' }}, tab);
console.log(JSON.stringify({{ refused: refused.ok, wall: wall.ok, short: short.ok,
  after: [afterRefusal.ok, afterWall.ok, afterShort.ok], closed }}));""")
    assert got["refused"] is False and got["short"] is False and got["wall"] is True
    assert got["after"] == [False, False, False] and got["closed"] == []


@needs_node
def test_the_worker_closes_only_the_tab_that_asks_and_that_was_read(tmp_path):
    """Another tab, a tab id named in the message, a page with no tab and a tab that has since gone elsewhere are all refused."""
    got = background_case(tmp_path, f"""const tab = {json.dumps(JOB_TAB)};
const other = {{ id: 6, url: 'https://www.linkedin.com/jobs/view/4000000002/' }};
const feed = {{ id: 5, url: 'https://www.linkedin.com/feed/' }};
const indeed = {{ id: 8, url: 'https://www.indeed.com/viewjob?jk=9cf96221e712e37e' }};
await read(tab);
const results = [
  await send({{ type: 'closeReadTab' }}, other),                  // a job tab nobody read
  await send({{ type: 'closeReadTab', tabId: 5 }}, other),        // naming the read tab does not help
  await send({{ type: 'closeReadTab', tabId: 5 }}, undefined),    // not from a tab at all
  await send({{ type: 'closeReadTab' }}, feed),                   // the read tab, now not a job page
  await send({{ type: 'closeReadTab' }}, {{ id: 9, url: 'https://example.com/jobs/view/4000000001/' }}),
  await send({{ type: 'closeReadTab' }}, indeed),                 // an Indeed job tab nobody read
];
const own = await send({{ type: 'closeReadTab' }}, tab);
console.log(JSON.stringify({{ refused: results.map((r) => r.ok), own: own.ok, closed }}));""")
    assert got == {"refused": [False] * 6, "own": True, "closed": [5]}


@needs_node
def test_a_posting_is_read_only_in_a_tab_jobwatch_asked_for(tmp_path):
    """#jobwatch-read on a link from another site, or typed in, reads nothing: the tab has to come from the person's own
    jobwatch page or have been opened by the extension for it (readInBackground)."""
    got = background_case(tmp_path, """const from = (openerTabId, id) => ({ id, url: `https://www.linkedin.com/jobs/view/400000000${id}/`, openerTabId });
const refused = [await read(from(2, 3)), await read(from(undefined, 4)), await read(from(99, 5))];  // another site, none, gone
const before = fetched.length;
await chrome.storage.session.set({ 'readTab:6': { from: 1, key: 'k' } });
const ours = await read(from(undefined, 6));
const page = await read(from(1, 7));
console.log(JSON.stringify({ refused: refused.map((r) => r.ok), before, ours: ours.ok, page: page.ok, error: refused[0].error }));""")
    assert got["refused"] == [False, False, False] and got["before"] == 0  # nothing reached jobwatch
    assert "didn't open this tab" in got["error"]
    assert got["ours"] is True and got["page"] is True


@needs_node
def test_an_indeed_posting_that_was_read_is_closed_too(tmp_path):
    got = background_case(tmp_path, """const tab = { id: 8, url: 'https://www.indeed.com/viewjob?jk=9cf96221e712e37e' };
await read(tab);
const r = await send({ type: 'closeReadTab' }, tab);
console.log(JSON.stringify({ ok: r.ok, closed }));""")
    assert got == {"ok": True, "closed": [8]}


@needs_node
def test_the_bridge_passes_the_pages_closed_answer_through_not_scored_and_scoring(tmp_path):
    """The bug of 11/28: the bridge dropped `not_scored` and `scoring`, so a card whose posting the server had found
    closed and not scored still said "Posting read: scoring it now…" and its spinner ran."""
    bridge = SCRIPT.parent / "page-bridge.js"
    js = tmp_path / "bridge.js"
    js.write_text(f"""const B = require({json.dumps(str(bridge))});
console.log(JSON.stringify([B.doneMessage({{ key: 'k', ok: true, closed: true, has_text: true, scoring: false, reopened: false,
  said: 'done', not_scored: {{ code: 'closed', text: 'Closed Dec 3: not scored.', said: 'the posting is closed (Dec 3), so it was not scored', token: 'x' }} }}),
  B.doneMessage({{ key: 'k', ok: true, not_scored: 'closed' }})]));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    done = "jobwatch:read-posting-done"
    assert json.loads(r.stdout) == [
        {"type": done, "key": "k", "ok": True, "closed": True, "has_text": True, "scoring": False, "reopened": False,
         "said": "done", "not_scored": {"code": "closed", "text": "Closed Dec 3: not scored.",
                                        "said": "the posting is closed (Dec 3), so it was not scored"}},
        {"type": done, "key": "k", "ok": True}]


@needs_node
def test_a_closed_notice_that_the_page_draws_a_moment_late_is_still_reported(tmp_path):
    """An open-looking page is read once more after a moment: the top card may be drawn after the description. The
    notice then goes to jobwatch as `closed: true` with its words, in the one message."""
    late = LINKEDIN_PAGE.replace("Not currently accepting applications\n\n", "")
    got = run_js(tmp_path, f"""const sent = [];
globalThis.chrome = {{ runtime: {{ id: 'x', sendMessage: async (m) => {{ sent.push(m); return {{ ok: true, said: 'saved' }}; }} }} }};
globalThis.location = {{ href: {json.dumps(LI)}, hash: '#jobwatch-read', pathname: '/jobs/view/4000000001/', search: '' }};
const banner = {{ style: {{}}, setAttribute() {{}}, attachShadow() {{ return {{ append() {{}} }}; }} }};
const doc = {{ body: {{ innerText: {json.dumps(late)} }}, querySelector: () => null, getElementById: () => null,
  createElement: () => banner, documentElement: {{ appendChild() {{}} }} }};
globalThis.document = doc;
globalThis.history = {{ replaceState() {{}} }};
globalThis.window = {{ close() {{}} }};
const later = globalThis.setTimeout;
globalThis.setTimeout = (f, ms) => later(f, ms >= 500 ? 5 : ms);
later(() => {{ doc.body.innerText = {json.dumps(LINKEDIN_PAGE)}; }}, 2);  // the banner arrives during the settle wait
delete require.cache[require.resolve({json.dumps(str(SCRIPT))})];
require({json.dumps(str(SCRIPT))});
later(() => {{ console.log(JSON.stringify(sent[0])); process.exit(0); }}, 300);""")
    assert got["closed"] is True and got["closed_text"] == "Not currently accepting applications"
    assert got["text"].startswith("We are hiring a Platform Engineer")


# --- the re-check (auto-read's second errand): only the closed notice is looked at and only the answer is sent ---------

RECHECK = "https://www.linkedin.com/jobs/view/4000000001/#jobwatch-recheck"
OPEN_LINKEDIN = LINKEDIN_PAGE.replace("Not currently accepting applications\n\n", "")


@needs_node
def test_a_re_check_gives_closed_or_open_with_the_notice_and_never_the_text(tmp_path):
    expired = INDEED_PAGE.replace("Job details\n", "Job details\nThis job has expired on Indeed\n")
    got = run_js(tmp_path, f"""const page = (t) => ({{ body: {{ innerText: t }}, querySelector: () => null }});
console.log(JSON.stringify([R.recheckPage(page({json.dumps(LINKEDIN_PAGE)}), {json.dumps(LI)}),
  R.recheckPage(page({json.dumps(OPEN_LINKEDIN)}), {json.dumps(LI)}),
  R.recheckPage(page({json.dumps(REAL_SHAPE)}), {json.dumps(LI)}),
  R.recheckPage(page({json.dumps(expired)}), {json.dumps(IN)}),
  R.recheckPage(page({json.dumps(INDEED_PAGE)}), {json.dumps(IN)}),
  R.recheckUrl({json.dumps(LI.replace("#jobwatch-read", ""))}), R.recheckUrl('https://example.com/jobs/view/4000000001/')]));""")
    closed, still_open, real, indeed_closed, indeed_open, url, other = got
    assert closed == {"site": "linkedin", "id": "4000000001", "closed": True, "closed_text": "Not currently accepting applications"}
    assert still_open == {"site": "linkedin", "id": "4000000001", "closed": False, "closed_text": ""}
    assert real["closed"] is True and real["closed_text"] == "No longer accepting applications"
    assert indeed_closed["closed"] is True and indeed_open["closed"] is False
    assert all("text" not in r for r in got[:5])  # the posting's text is never part of the answer
    assert url == "https://www.linkedin.com/jobs/view/4000000001/#rp-recheck" and other == ""


@needs_node
def test_a_re_check_never_takes_a_page_that_says_nothing_for_a_closed_one(tmp_path):
    """A sign-in wall, a security check and a page with no posting on it are errors, not closed postings."""
    from .test_filltext import CAPTCHA
    got = run_js(tmp_path, f"""const page = (t) => ({{ body: {{ innerText: t }}, querySelector: () => null }});
console.log(JSON.stringify([R.recheckPage(page({json.dumps(SIGN_IN)}), {json.dumps(LI)}),
  R.recheckPage(page({json.dumps(CAPTCHA)}), {json.dumps(LI)}),
  R.recheckPage(page('Something went wrong. Try again later.'), {json.dumps(LI)}),
  R.recheckPage(page(''), {json.dumps(LI)}), R.recheckPage(page({json.dumps(LINKEDIN_PAGE)}), 'https://www.linkedin.com/feed/')]));""")
    signin, captcha, blank, empty, feed = got
    assert signin["wall"] == "signin" and captcha["wall"] == "captcha" and blank["wall"] == "" and "no posting text" in blank["error"]
    assert all("closed" not in r for r in got) and empty["error"] and "isn't a LinkedIn" in feed["error"]


@needs_node
def test_a_closed_page_with_no_posting_left_on_it_is_closed_when_it_says_so_in_its_own_line(tmp_path):
    got = run_js(tmp_path, f"""const page = (t) => ({{ body: {{ innerText: t }}, querySelector: () => null }});
const top = {{ body: {{ innerText: 'Job' }}, querySelector: () => null, querySelectorAll: () => [{{ innerText: 'Platform Engineer\\nRemote · No longer accepting applications' }}] }};
console.log(JSON.stringify([R.recheckPage(page('This job has expired on Indeed\\n\\nFind similar jobs'), {json.dumps(IN)}),
  R.recheckPage(top, {json.dumps(LI)}),
  R.recheckPage(page('Related jobs: this job is no longer available is a phrase in a long page. ' + 'x '.repeat(3000)), {json.dumps(LI)})]));""")
    indeed, top, long_page = got
    assert indeed["closed"] is True and indeed["closed_text"] == "This job has expired on Indeed"
    assert top["closed"] is True and "No longer accepting applications" in top["closed_text"]
    assert "closed" not in long_page  # a long page with no posting and no notice line is no answer


def recheck_script_case(tmp_path, page_text: str, hash_: str = "#jobwatch-recheck", answers: dict | None = None):
    """read-posting.js on a page auto-read opened to re-check it: the messages it sent (type and the fields of the first)."""
    return run_js(tmp_path, f"""const sent = [];
const answers = {json.dumps(answers or {})};
globalThis.chrome = {{ runtime: {{ id: 'x', sendMessage: async (m) => {{ sent.push(m); return answers[m.type] || {{ ok: true }}; }} }} }};
globalThis.location = {{ href: {json.dumps(RECHECK.replace("#jobwatch-recheck", hash_))}, hash: {json.dumps(hash_)}, pathname: '/jobs/view/4000000001/', search: '' }};
const banner = {{ style: {{}}, setAttribute() {{}}, attachShadow() {{ return {{ append() {{}} }}; }} }};
globalThis.document = {{ body: {{ innerText: {json.dumps(page_text)} }}, querySelector: () => null, getElementById: () => null,
  createElement: () => banner, documentElement: {{ appendChild() {{}} }} }};
globalThis.history = {{ replaceState() {{}} }};
globalThis.window = {{ close() {{ sent.push({{ type: 'window.close' }}); }} }};
const later = globalThis.setTimeout;
globalThis.setTimeout = (f, ms) => later(f, ms >= 500 ? 5 : ms);
delete require.cache[require.resolve({json.dumps(str(SCRIPT))})];
require({json.dumps(str(SCRIPT))});
later(() => {{ console.log(JSON.stringify(sent)); process.exit(0); }}, 300);""")


@needs_node
def test_the_page_script_sends_one_answer_for_a_re_check_and_no_text(tmp_path):
    [closed] = recheck_script_case(tmp_path, LINKEDIN_PAGE)
    assert closed == {"type": "recheckPage", "site": "linkedin", "id": "4000000001", "closed": True,
                      "closed_text": "Not currently accepting applications"}
    [still_open] = recheck_script_case(tmp_path, OPEN_LINKEDIN)
    assert still_open["type"] == "recheckPage" and still_open["closed"] is False and "text" not in still_open


@needs_node
def test_a_wall_on_a_re_check_is_reported_as_a_failure_not_an_answer(tmp_path):
    [failed] = recheck_script_case(tmp_path, SIGN_IN)
    assert failed["type"] == "readFailed" and failed["wall"] == "signin"
    [captcha] = recheck_script_case(tmp_path, "Just a moment...\n\nVerify you are human by completing the action below.\n")
    assert captcha["type"] == "readFailed" and captcha["wall"] == "captcha"


@needs_node
def test_a_page_opened_any_other_way_is_not_re_checked(tmp_path):
    assert recheck_script_case(tmp_path, LINKEDIN_PAGE, hash_="") == []


@needs_node
def test_both_the_neutral_markers_and_the_older_ones_are_read(tmp_path):
    """jobwatch's page sends #rp-read only to an extension that says "neutralMarker"; an older page or build still sends
    #jobwatch-read, which this one keeps reading."""
    for hash_ in ("#rp-recheck", "#jobwatch-recheck"):
        [answer] = recheck_script_case(tmp_path, LINKEDIN_PAGE, hash_=hash_)
        assert answer["type"] == "recheckPage" and answer["closed"] is True, hash_
    got = run_js(tmp_path, "console.log(JSON.stringify(['#rp-read', '#jobwatch-read', '#rp-recheck', '#jobwatch-recheck', '#read', '']"
                           ".map(R.markerKind)));")
    assert got == ["read", "read", "recheck", "recheck", "", ""]


# --- a page that says its posting is gone (removed, not found): an answer about the job, never a wall ------------------


@needs_node
def test_a_removed_posting_is_gone_on_a_read_and_a_re_check_and_never_closed_or_a_wall(tmp_path):
    got = run_js(tmp_path, f"""const page = (t) => ({{ body: {{ innerText: t }}, querySelector: () => null, querySelectorAll: () => [] }});
console.log(JSON.stringify([R.readPage(page({json.dumps(REMOVED_LINKEDIN)}), {json.dumps(LI)}),
  R.recheckPage(page({json.dumps(REMOVED_LINKEDIN)}), {json.dumps(RECHECK)}),
  R.readPage(page({json.dumps(NOT_FOUND_INDEED)}), {json.dumps(IN)})]));""")
    read, recheck, indeed = got
    words = "Job id provided may not be valid or the job posting has been removed."
    assert read == {"error": f'the posting is gone: the page says "{words[:-1]}"', "wall": "", "gone": words}
    assert recheck == {"error": read["error"], "wall": "", "gone": words} and "closed" not in recheck
    assert indeed["gone"] == "We can’t find this page" and indeed["wall"] == ""


@needs_node
def test_a_404_with_no_posting_is_gone_but_a_wall_or_a_page_still_drawing_is_not(tmp_path):
    got = run_js(tmp_path, """const empty = { error: "the page has no posting text on it (is it the job's own page?)", wall: '' };
const wall = { error: 'it asks to sign in', wall: 'signin' };
console.log(JSON.stringify([R.goneOf(empty, 404), R.goneOf(empty, 410), R.goneOf(empty, 200), R.goneOf(empty, 0), R.goneOf(wall, 404),
  R.goneOf({ text: 'a posting' }, 404), R.failure(empty, 404), R.failure(empty, 200), R.failure(wall, 0)]));""")
    assert got[:6] == ["the site answered HTTP 404", "the site answered HTTP 410", "", "", "", ""]
    assert got[6] == {"error": "the posting is gone: the site answered HTTP 404.", "status": 404, "wall": "", "gone": "the site answered HTTP 404"}
    assert got[7] == {"error": "the page has no posting text on it (is it the job's own page?).", "status": 200, "wall": ""}
    assert got[8] == {"error": "it asks to sign in.", "status": 0, "wall": "signin"}


@needs_node
@pytest.mark.parametrize("hash_", ["#rp-read", "#rp-recheck", "#jobwatch-read", "#jobwatch-recheck"])
def test_the_page_script_reports_a_removed_posting_as_gone_once_and_leaves_the_tab(tmp_path, hash_):
    [failed] = recheck_script_case(tmp_path, REMOVED_LINKEDIN, hash_=hash_)
    assert failed["type"] == "readFailed" and failed["wall"] == ""
    assert failed["gone"] == "Job id provided may not be valid or the job posting has been removed."
    assert failed["error"].startswith("the posting is gone: the page says")
