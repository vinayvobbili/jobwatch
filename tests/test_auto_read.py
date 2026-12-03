"""Reading postings by itself, the extension's half: the scheduler's rules (chrome-extension/auto-read.js, pure functions) and
the worker that carries them out (auto-reader.js, run against a fake chrome with a clock the test moves). Run with node
on made-up pages and a fake jobwatch; nothing ever reaches LinkedIn or Indeed."""
# ruff: noqa: E501  (JavaScript cases in strings)

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from jobwatch import config

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def run_pure(tmp_path, body: str):
    """`body` with `A` (auto-read.js) in scope; it prints one JSON value."""
    js = tmp_path / "pure.js"
    js.write_text(f"const A = require({json.dumps(str(EXT / 'auto-read.js'))});\n{body}", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# --- the limits ------------------------------------------------------------------------------------------------------


@needs_node
def test_the_extensions_limits_are_the_servers(tmp_path):
    """The two halves enforce the same numbers: the defaults and the hard ceilings."""
    got = run_pure(tmp_path, "console.log(JSON.stringify(A.LIMITS));")
    assert (got["DAILY_DEFAULT"], got["DAILY_MAX"], got["TOTAL_MAX"]) == (config.AUTOREAD_PER_DAY, config.AUTOREAD_DAILY_MAX, config.AUTOREAD_DAILY_MAX)
    assert (got["PAUSE_MIN"], got["PAUSE_MAX"], got["PAUSE_FLOOR"], got["SPREAD"]) == (
        config.AUTOREAD_PAUSE_MIN, config.AUTOREAD_PAUSE_MAX, config.AUTOREAD_PAUSE_FLOOR, config.AUTOREAD_SPREAD)
    assert (got["DAILY_DEFAULT"], got["DAILY_MAX"], got["PAUSE_MIN"], got["PAUSE_MAX"]) == (25, 50, 120, 180)


@needs_node
def test_no_answer_from_jobwatch_goes_past_the_ceilings(tmp_path):
    got = run_pure(tmp_path, """console.log(JSON.stringify([
  A.limitsFrom(undefined), A.limitsFrom({ limits: { per_day: 500, pause_min: 1, pause_max: 2 } }),
  A.limitsFrom({ limits: { per_day: -4, pause_min: 'soon', pause_max: null } }), A.limitsFrom({ limits: { per_day: 5, pause_min: 600, pause_max: 900 } }),
  A.limitsFrom({ limits: { per_day: 10, pause_min: 99999, pause_max: 99999 } })]));""")
    assert got == [
        {"perDay": 25, "pauseMin": 120, "pauseMax": 180},
        {"perDay": 50, "pauseMin": 60, "pauseMax": 90},    # ceiling on reads, floor on the pause, a spread kept
        {"perDay": 1, "pauseMin": 120, "pauseMax": 180},
        {"perDay": 5, "pauseMin": 600, "pauseMax": 900},   # tighter is fine
        {"perDay": 10, "pauseMin": 7200, "pauseMax": 7230},
    ]


@needs_node
def test_each_pause_is_a_random_time_from_two_to_three_minutes(tmp_path):
    got = run_pure(tmp_path, """const L = A.limitsFrom();
const lows = [0, 0.25, 0.5, 0.75, 0.999999999].map((r) => A.pauseMs(L, () => r));
const many = Array.from({ length: 2000 }, () => A.pauseMs(L));
console.log(JSON.stringify({ lows, min: Math.min(...many), max: Math.max(...many), distinct: new Set(many).size }));""")
    assert got["lows"][0] == 120000 and got["lows"][2] == 150000 and 179990 <= got["lows"][4] <= 180000
    assert 120000 <= got["min"] and got["max"] <= 180000
    assert got["distinct"] > 1000  # never a fixed interval


# --- the day's counters ----------------------------------------------------------------------------------------------


@needs_node
def test_each_site_has_its_cap_and_both_together_never_pass_the_ceiling(tmp_path):
    got = run_pure(tmp_path, """const L = A.limitsFrom();
const s = (li, ind) => ({ ...A.freshState('2026-11-28'), linkedin: li, indeed: ind });
const big = A.limitsFrom({ limits: { per_day: 50 } });
console.log(JSON.stringify([A.remaining(s(0, 0), L), A.remaining(s(25, 3), L), A.remaining(s(25, 25), L), A.remaining(s(20, 25), big),
  A.remaining(s(30, 19), big), A.remaining(s(50, 0), big), A.remaining(s(0, 0), big)]));""")
    assert got == [
        {"linkedin": 25, "indeed": 25},
        {"linkedin": 0, "indeed": 22},   # LinkedIn used up its own 25
        {"linkedin": 0, "indeed": 0},
        {"linkedin": 5, "indeed": 5},    # 45 read: only 5 more of the 50, even though Indeed's own cap is 50
        {"linkedin": 1, "indeed": 1},
        {"linkedin": 0, "indeed": 0},
        {"linkedin": 50, "indeed": 50},
    ]


@needs_node
def test_a_new_calendar_day_starts_the_counters_again_and_ends_the_stop(tmp_path):
    got = run_pure(tmp_path, """const L = A.limitsFrom();
let s = { ...A.freshState('2026-11-28'), linkedin: 25, indeed: 4, tried: ['a'], noText: 1 };
s = A.afterRead({ ...s, current: { site: 'linkedin' } }, { kind: 'trouble', site: 'linkedin', trouble: { kind: 'signin', why: 'LinkedIn asked for a sign-in' } }, 1000, L);
const same = A.rollDay(s, '2026-11-28');
const next = A.rollDay(s, '2026-11-29');
console.log(JSON.stringify({ sameStopped: same.pausedDay, next: [next.linkedin, next.indeed, next.tried, next.noText, next.pausedDay, next.day],
  localDay: A.localDay(new Date(2026, 0, 5, 23, 59)), midnight: A.localDay(new Date(2026, 11, 31, 0, 0)) }));""")
    assert got["sameStopped"] == "2026-11-28"
    assert got["next"] == [0, 0, [], 0, "", "2026-11-29"]
    assert got["localDay"] == "2026-01-05" and got["midnight"] == "2026-12-31"


@needs_node
def test_the_next_job_is_one_with_reads_left_that_was_not_opened_today(tmp_path):
    got = run_pure(tmp_path, """const L = A.limitsFrom();
const readUrl = (u) => (u.startsWith('https://www.') ? u : '');
const jobs = [{ key: 'a', site: 'linkedin', url: 'https://www.linkedin.com/jobs/view/4000000001/' }, { key: 'b', site: 'indeed', url: 'https://www.indeed.com/viewjob?jk=9cf96221e712e37e' },
  { key: 'c', site: 'linkedin', url: 'http://evil.example/x' }, { key: 'd', site: 'twitter', url: 'https://www.twitter.com/x' }];
const s = (o) => ({ ...A.freshState('d'), ...o });
console.log(JSON.stringify([A.pick(jobs, s({}), L, readUrl).key, A.pick(jobs, s({ tried: ['a'] }), L, readUrl).key,
  A.pick(jobs, s({ linkedin: 25 }), L, readUrl).key, A.pick(jobs, s({ linkedin: 25, indeed: 25 }), L, readUrl),
  A.pick(jobs.slice(2), s({}), L, readUrl), A.pick(undefined, s({}), L, readUrl)]));""")
    assert got == ["a", "b", "b", None, None, None]


# --- what to do now ----------------------------------------------------------------------------------------------------


DECIDE = """const L = A.limitsFrom();
const base = { ...A.freshState('d'), nextAt: 1000 };
const ctx = (o = {}) => ({ now: 5000, day: 'd', limits: L, active: { onSite: false, idle: 'active' }, haveWindow: true, ...o });
const d = (s, c) => A.decide({ ...base, ...s }, ctx(c)).action;
"""


@needs_node
def test_it_reads_only_when_on_not_stopped_not_busy_under_the_caps_and_the_pause_is_over(tmp_path):
    got = run_pure(tmp_path, DECIDE + """console.log(JSON.stringify({
  go: d({}), off: d({ mode: 'off' }), paused: d({ mode: 'paused' }), stopped: d({ pausedDay: 'd' }), yesterdaysStop: d({ pausedDay: 'c' }),
  busy: d({ current: { tabId: 1, startedAt: 4000 } }), stale: d({ current: { tabId: 1, startedAt: 1 } }, { now: 100000 }),
  capped: d({ linkedin: 25, indeed: 25 }), oneSiteCapped: d({ linkedin: 25 }), wait: d({ nextAt: 9000 }), waitUntil: A.decide({ ...base, nextAt: 9000 }, ctx()).until }));""")
    assert got == {"go": "read", "off": "off", "paused": "paused", "stopped": "stopped", "yesterdaysStop": "read", "busy": "busy",
                   "stale": "stale", "capped": "capped", "oneSiteCapped": "read", "wait": "wait", "waitUntil": 9000}


@needs_node
def test_never_two_pages_at_once_the_page_being_read_blocks_everything_else(tmp_path):
    got = run_pure(tmp_path, DECIDE + """const reading = { current: { tabId: 7, startedAt: 4900 } };
console.log(JSON.stringify([d(reading), d({ ...reading, nextAt: 0 }), d({ ...reading, nextAt: 0 }, { now: 4900 + A.LIMITS.TAB_MS - 1 }),
  d({ ...reading, nextAt: 0 }, { now: 4900 + A.LIMITS.TAB_MS })]));""")
    assert got == ["busy", "busy", "busy", "stale"]  # past its time it is ended as one with no text, never given a neighbour


@needs_node
def test_it_does_not_read_while_the_person_is_active_on_linkedin_or_indeed(tmp_path):
    got = run_pure(tmp_path, DECIDE + """const on = (idle) => ({ active: { onSite: true, idle } });
console.log(JSON.stringify({ activeOnSite: A.decide({ ...base }, ctx(on('active'))), idleOnSite: d({}, on('idle')), lockedOnSite: d({}, on('locked')),
  activeElsewhere: d({}, { active: { onSite: false, idle: 'active' } }), noWindow: A.decide({ ...base }, ctx({ haveWindow: false })).why,
  sites: ['https://www.linkedin.com/feed/', 'https://uk.indeed.com/jobs?q=x', 'https://example.com/linkedin.com', 'nonsense', 'https://notlinkedin.com/'].map(A.onJobSite) }));""")
    assert got["activeOnSite"] == {"action": "defer", "until": 5000 + 30000, "why": "busy"}
    assert (got["idleOnSite"], got["lockedOnSite"], got["activeElsewhere"]) == ("read", "read", "read")  # the person's idle, or elsewhere
    assert got["noWindow"] == "no window"
    assert got["sites"] == [True, True, False, False, False]


# --- the first sign of trouble ------------------------------------------------------------------------------------------


@needs_node
@pytest.mark.parametrize("seen, kind, words", [
    ({"wall": "signin"}, "signin", "LinkedIn asked for a sign-in"),
    ({"wall": "captcha"}, "captcha", "LinkedIn showed a security check"),
    ({"wall": "restricted"}, "restricted", "account notice"),
    ({"wall": "blocked"}, "blocked", "too many requests"),
    ({"status": 429}, "blocked", "HTTP 429"),
    ({"status": 999}, "blocked", "HTTP 999"),
    ({"status": 403, "wall": ""}, "blocked", "HTTP 403"),
])
def test_each_sign_of_trouble_from_the_page_is_named(tmp_path, seen, kind, words):
    got = run_pure(tmp_path, f"console.log(JSON.stringify(A.troubleFromPage('linkedin', {json.dumps(seen)})));")
    assert got["kind"] == kind and words in got["why"]


@needs_node
def test_a_page_that_is_only_empty_is_not_trouble_and_ordinary_statuses_are_fine(tmp_path):
    got = run_pure(tmp_path, """console.log(JSON.stringify([A.troubleFromPage('linkedin', { wall: '', status: 200 }), A.troubleFromPage('indeed', { status: 404 }),
  A.troubleFromPage('indeed', {}), A.troubleFromPage('indeed', undefined)]));""")
    assert got == [None, None, None, None]


@needs_node
@pytest.mark.parametrize("url, kind", [
    ("https://www.linkedin.com/authwall?trk=x&sessionRedirect=y", "signin"),
    ("https://www.linkedin.com/login?session_redirect=x", "signin"),
    ("https://www.linkedin.com/uas/login?x=1", "signin"),
    ("https://www.linkedin.com/checkpoint/challenge/abc", "captcha"),
    ("https://secure.indeed.com/auth?continue=x", "signin"),
    ("https://www.indeed.com/account/login", "signin"),
    ("https://www.linkedin.com/jobs/view/4000000001/", None),
    ("https://www.indeed.com/viewjob?jk=9cf96221e712e37e", None),
    ("https://www.linkedin.com/feed/", None),
    ("nonsense", None),
])
def test_a_tab_sent_to_a_sign_in_or_security_page_is_trouble(tmp_path, url, kind):
    got = run_pure(tmp_path, f"console.log(JSON.stringify(A.troubleFromUrl({json.dumps(url)})));")
    assert (got and got["kind"]) == kind


@needs_node
def test_trouble_stops_the_day_with_a_message_naming_the_site_and_the_way_back(tmp_path):
    got = run_pure(tmp_path, """const L = A.limitsFrom();
const s = { ...A.freshState('d'), current: { tabId: 1, key: 'k', site: 'linkedin', startedAt: 1 } };
const after = A.afterRead(s, { kind: 'trouble', site: 'linkedin', trouble: { kind: 'signin', why: 'LinkedIn asked for a sign-in' } }, 10000, L, () => 0);
console.log(JSON.stringify({ after, decide: A.decide(after, { now: 10000000, day: 'd', limits: L, active: {}, haveWindow: true }).action,
  next: A.decide(after, { now: 10000000, day: 'e', limits: L, active: {}, haveWindow: true }).action }));""")
    after = got["after"]
    assert after["pausedReason"] == "Auto-read paused: LinkedIn asked for a sign-in. Resumes tomorrow, or press Resume after you check LinkedIn."
    assert after["pausedDay"] == "d" and after["pausedKind"] == "signin" and after["current"] is None and after["nextAt"] == 10000 + 120000
    assert got["decide"] == "stopped" and got["next"] == "read"  # tomorrow it would read again, once the day rolls over


@needs_node
def test_two_pages_in_a_row_with_no_posting_stop_the_day_and_a_read_between_them_does_not(tmp_path):
    got = run_pure(tmp_path, """const L = A.limitsFrom();
const go = (s, kind) => A.afterRead({ ...s, current: { site: 'indeed' } }, { kind, site: 'indeed' }, 0, L);
const s0 = A.freshState('d');
const one = go(s0, 'no_text'), two = go(one, 'no_text');
const broken = go(go(go(s0, 'no_text'), 'read'), 'no_text');
const cancelled = go(go(go(s0, 'no_text'), 'cancelled'), 'error');
console.log(JSON.stringify({ one: [one.noText, one.pausedDay], two: [two.noText, two.pausedDay, two.pausedKind, two.pausedReason], broken: [broken.noText, broken.pausedDay],
  cancelled: [cancelled.noText, cancelled.pausedDay] }));""")
    assert got["one"] == [1, ""]
    assert got["two"][:3] == [2, "d", "no_text"] and "2 pages in a row had no posting text" in got["two"][3] and "Indeed" in got["two"][3]
    assert got["broken"] == [1, ""]
    assert got["cancelled"] == [1, ""]  # a closed tab or jobwatch being down neither counts nor clears


# --- the person's controls and what they see -------------------------------------------------------------------------------


@needs_node
def test_pause_resume_and_off_and_resume_clears_the_stop_after_a_fresh_pause(tmp_path):
    got = run_pure(tmp_path, """const L = A.limitsFrom();
let s = { ...A.freshState('d'), nextAt: 5, noText: 1, linkedin: 3 };
const stoppedS = A.afterRead({ ...s, current: { site: 'linkedin' } }, { kind: 'trouble', site: 'linkedin', trouble: { kind: 'blocked', why: 'x' } }, 0, L);
const paused = A.command(s, 'pause', 1000, L), off = A.command(s, 'off', 1000, L);
const resumed = A.command(stoppedS, 'resume', 1000, L, () => 0), on = A.command(off, 'on', 1000, L, () => 0.5);
let bad = ''; try { A.command(s, 'shout', 1, L); } catch (e) { bad = e.message; }
console.log(JSON.stringify({ paused: paused.mode, off: off.mode, resumed: [resumed.mode, resumed.pausedDay, resumed.noText, resumed.nextAt, resumed.linkedin],
  on: [on.mode, on.nextAt], bad }));""")
    assert got["paused"] == "paused" and got["off"] == "off"
    assert got["resumed"] == ["on", "", 0, 1000 + 120000, 3]  # the stop is cleared; today's count stays
    assert got["on"] == ["on", 1000 + 150000] and "unknown command" in got["bad"]


STATUS = """const L = A.limitsFrom();
const V = (o, day = 'd') => A.view({ ...A.freshState('d'), serverOn: true, ...o }, { limits: L, day });
const line = (o, now = 0, day = 'd') => A.statusLine(V(o, day), now);
"""


@needs_node
def test_the_status_line_says_how_many_today_and_when_the_next_read_is(tmp_path):
    got = run_pure(tmp_path, STATUS + """console.log(JSON.stringify([
  line({ linkedin: 2, indeed: 1, queued: 9, nextAt: 120000 }), line({ linkedin: 2, indeed: 1, queued: 9, nextAt: 45000 }, 0), line({ linkedin: 3, queued: 99, nextAt: 130000 }),
  line({ linkedin: 3, queued: 0, nextAt: 10 }), line({ linkedin: 3, queued: 4, current: { tabId: 1, startedAt: 1 } }),
  line({ linkedin: 25, indeed: 25, queued: 5 }), line({ linkedin: 1, queued: 3, deferred: true }),
  line({ mode: 'paused' }), line({ mode: 'off' }), line({ serverOn: false }), line({ pausedDay: 'd', pausedReason: 'Auto-read paused: x.' }), line({ pausedDay: 'c', queued: 2, nextAt: 60000 })]));""")
    assert got == [
        "Reading postings: 3 of 12 today · next in 2m",
        "Reading postings: 3 of 12 today · next in 45s",
        "Reading postings: 3 of 50 today · next in 3m",   # what is waiting is capped by what the day still allows
        "Reading postings: 3 today · nothing waiting",
        "Reading postings: 3 of 7 today · reading one now",
        "Reading postings: 50 today · done for today, back tomorrow",
        "Reading postings: 1 of 4 today · waiting until you leave LinkedIn or Indeed",
        "Reading postings is paused. Press Resume to continue.",
        "Auto-read is off in this browser.",
        "Reading postings is off in jobwatch's Settings.",
        "Auto-read paused: x.",
        "Reading postings: 0 of 2 today · next in 1m",    # yesterday's stop is over
    ]


@needs_node
def test_the_buttons_follow_the_state(tmp_path):
    got = run_pure(tmp_path, STATUS + """console.log(JSON.stringify({ waiting: V({ queued: 2 }).buttons, paused: V({ mode: 'paused' }).buttons, off: V({ mode: 'off' }).buttons,
  stopped: V({ pausedDay: 'd', pausedReason: 'x' }).buttons, disabled: V({ serverOn: false }).buttons, states: [V({}).state, V({ queued: 1 }).state, V({ mode: 'paused' }).state] }));""")
    assert got == {"waiting": ["pause", "off"], "paused": ["resume", "off"], "off": ["on"], "stopped": ["resume", "off"], "disabled": [],
                   "states": ["empty", "waiting", "paused"]}


@needs_node
def test_a_re_check_counts_against_the_same_daily_caps_as_a_read_and_the_status_counts_both(tmp_path):
    got = run_pure(tmp_path, STATUS + """const L3 = A.limitsFrom({ limits: { per_day: 3 } });
let s = A.freshState('d');
for (const [kind, n] of [['read', 1], ['recheck', 2], ['recheck', 3]]) {
  s = A.opened(s, { key: `k${n}`, site: 'linkedin', id: String(n), kind }, n, 1000, L3, () => 0);
  s = A.afterRead(s, { kind: kind === 'read' ? 'read' : 'recheck', site: 'linkedin' }, 2000, L3, () => 0);
}
const status = A.view({ ...s, serverOn: true }, { limits: L3, day: 'd' });
console.log(JSON.stringify({ left: A.remaining(s, L3), count: [s.linkedin, s.rechecks], noText: s.noText,
  picked: A.pick([{ key: 'z', site: 'linkedin', url: 'u', kind: 'recheck' }], s, L3, (u) => u), status: [status.state, status.done, status.reads, status.rechecks, status.cap],
  fresh: [A.rollDay(s, 'e').rechecks, A.freshState('d').rechecks], current: s.current, tried: s.tried }));""")
    assert got["left"] == {"linkedin": 0, "indeed": 3} and got["count"] == [3, 2]  # LinkedIn is used up: one budget
    assert got["picked"] is None and got["fresh"] == [0, 0]
    assert got["status"] == ["empty", 3, 1, 2, 6] and got["noText"] == 0
    assert got["tried"] == ["k1", "k2", "k3"]


@needs_node
def test_a_re_check_in_progress_is_known_by_its_kind_and_a_state_from_before_has_none(tmp_path):
    got = run_pure(tmp_path, STATUS + """const s = A.opened(A.freshState('d'), { key: 'a', site: 'indeed', id: 'x', kind: 'recheck' }, 5, 10, L, () => 0);
const plain = A.opened(A.freshState('d'), { key: 'b', site: 'indeed', id: 'y' }, 5, 10, L, () => 0);
const old = { ...A.freshState('d') }; delete old.rechecks;
console.log(JSON.stringify([s.current.kind, plain.current.kind, A.view({ ...old, linkedin: 4 }, { limits: L, day: 'd' }).rechecks,
  A.view({ ...old, linkedin: 4 }, { limits: L, day: 'd' }).reads, A.opened(old, { key: 'c', site: 'indeed', kind: 'recheck' }, 1, 1, L).rechecks]));""")
    assert got == ["recheck", "read", 0, 4, 1]


# --- the worker, with a fake chrome and a clock the test moves --------------------------------------------------------------


def worker_case(tmp_path, body: str):
    """auto-reader.js loaded in node with a fake chrome (storage, alarms, idle, tabs, windows, action), a fake clock (`clock`,
    moved with `at(ms)`) and a fake jobwatch (`jobwatch.queue`, `.answers`, with every request in `calls`). `lastTab` is the
    newest tab opened; `read(tab)` delivers what read-posting.js would send from it. Prints what `body` prints."""
    for name in ("auto-reader.js", "auto-read.js", "read-posting.js", "lib.js"):
        shutil.copy(EXT / name, tmp_path / name)
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (tmp_path / "case.mjs").write_text(f"""let clock = Date.UTC(2026, 10, 28, 15, 0, 0);
Date.now = () => clock;
const kept = {{}}, session = {{}}, tabs = [], removed = [], focused = [], alarms = [], calls = [], badge = [];
let idleState = 'idle', activeTab = {{ id: 1, url: 'https://example.com/' }}, windows = true;
const jobwatch = {{ enabled: true, limits: {{ per_day: 25, pause_min: 120, pause_max: 180 }}, jobs: [], waiting: 0, postingAnswer: {{ ok: true, status: 200, body: {{ where: 'today', has_text: true }} }} }};
const keys = (k) => (Array.isArray(k) ? k : [k]);
globalThis.chrome = {{
  storage: {{ local: {{
    get: async (k) => (k === 'settings' ? {{ settings: {{ serverUrl: 'http://127.0.0.1:8765', token: 'secret' }} }} : Object.fromEntries(keys(k).filter((x) => x in kept).map((x) => [x, structuredClone(kept[x])]))),
    set: async (o) => Object.assign(kept, structuredClone(o)) }},
    session: {{ get: async (k) => Object.fromEntries(keys(k).filter((x) => x in session).map((x) => [x, structuredClone(session[x])])),
      set: async (o) => Object.assign(session, structuredClone(o)), remove: async (k) => {{ for (const x of keys(k)) delete session[x]; }} }} }},
  alarms: {{ create: (name, info) => alarms.push([name, info]), get: async () => null }},
  idle: {{ queryState: async () => idleState, setDetectionInterval() {{}} }},
  tabs: {{ query: async () => (activeTab ? [activeTab] : []), create: async (o) => {{ const t = {{ id: 100 + tabs.length, windowId: 9, ...o }}; tabs.push(t); return t; }},
    get: async (id) => {{ const t = tabs.find((x) => x.id === id && !x.gone); if (!t) throw new Error('No tab with id'); return {{ ...t }}; }},
    update: async (id, props) => {{ focused.push(['tab', id, props]); return {{ id }}; }},
    remove: async (id) => {{ removed.push(id); const t = tabs.find((x) => x.id === id); if (t) t.gone = true; }} }},
  windows: {{ getLastFocused: async () => {{ if (!windows) throw new Error('none'); return {{ id: 9 }}; }},
    update: async (id, props) => {{ focused.push(['window', id, props]); return {{ id }}; }} }},
  action: {{ setBadgeText: async (o) => badge.push(o.text), setBadgeBackgroundColor: async () => {{}}, setTitle: async () => {{}} }},
}};
globalThis.fetch = async (url, init = {{}}) => {{
  const path = url.replace('http://127.0.0.1:8765', '');
  const body = init.body ? JSON.parse(init.body) : null;
  calls.push({{ path, method: init.method || 'GET', body }});
  let answer = {{ ok: true, status: 200, body: {{ ok: true }} }};
  if (path.startsWith('/ext/read-queue')) answer = {{ ok: true, status: 200, body: {{ enabled: jobwatch.enabled, limits: jobwatch.limits, waiting: jobwatch.waiting, jobs: jobwatch.jobs }} }};
  if (path === '/ext/posting') answer = jobwatch.postingAnswer;
  return {{ ok: answer.ok, status: answer.status, json: async () => answer.body }};
}};
await import('./auto-read.js');
await import('./read-posting.js');
const A = await import('./auto-reader.js');
const at = (ms) => {{ clock += ms; }};
const li = (n, extra = {{}}) => ({{ key: `manual:umbrella:job-${{n}}`, site: 'linkedin', url: `https://www.linkedin.com/jobs/view/${{4000000000 + n}}/`, title: `Job ${{n}}`, company: 'Umbrella', ...extra }});
const ind = (n) => ({{ key: `manual:hooli:job-${{n}}`, site: 'indeed', url: `https://www.indeed.com/viewjob?jk=${{String(n).padStart(16, 'a')}}`, title: `Indeed ${{n}}`, company: 'Hooli' }});
const TEXT = 'We are hiring a platform engineer to build services in Python. '.repeat(8);
const sender = (tab) => ({{ tab: {{ id: tab.id, url: tab.url.replace(/#jobwatch-(?:read|recheck)/, '') }} }});
const rc = (n, extra = {{}}) => li(n, {{ kind: 'recheck', ...extra }});   // a job to re-check, as jobwatch hands it over
const recheck = async (tab, extra = {{}}) => {{
  const mine = await A.owns(sender(tab));
  return mine ? A.onRecheck({{ closed: false, closed_text: '', ...extra }}, sender(tab)) : null;
}};
const read = async (tab, extra = {{}}) => {{
  const onSite = await A.owns(sender(tab));
  return onSite ? A.onPosting({{ text: TEXT, title: 'Job', company: 'Umbrella', closed: false, ...extra }}, sender(tab)) : null;
}};
const state = () => structuredClone(kept.autoRead);
const posts = () => calls.filter((c) => c.path === '/ext/posting');
const reports = () => calls.filter((c) => c.path === '/ext/read-report').map((c) => c.body);
const queries = () => calls.filter((c) => c.path.startsWith('/ext/read-queue')).map((c) => c.path);
const lastTab = () => tabs[tabs.length - 1];
// the first tick only sets the first pause; the clock then moves past the pause so the next one reads
const ready = async () => {{ await A.tick(); at(181000); }};
{body}""", encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "case.mjs")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_a_read_opens_one_inactive_tab_with_the_readers_marker_and_closes_it_once_the_text_is_copied(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [li(1), li(2)]; jobwatch.waiting = 2;
await A.tick();                       // the very first tick: only the first pause is set, nothing is opened
const none = tabs.length;
at(181000); await A.tick();
const opened = { ...lastTab() }, count = tabs.length;
await A.tick(); at(60000); await A.tick();         // the page is still being read (within its time): no second one
const afterWait = tabs.length;
await read(lastTab());
console.log(JSON.stringify({ none, opened, count, afterWait, posting: posts()[0].body, removed, state: state(), query: queries()[0] }));""")
    assert got["none"] == 0 and got["count"] == 1 and got["afterWait"] == 1  # never two tabs at once
    assert got["opened"]["active"] is False and got["opened"]["windowId"] == 9
    assert got["opened"]["url"] == "https://www.linkedin.com/jobs/view/4000000001/#jobwatch-read"
    assert got["posting"] == {"linkedin": "4000000001", "company": "Umbrella", "title": "Job", "text": got["posting"]["text"], "closed": False,
                               "closed_text": "", "auto": True}
    assert got["removed"] == [100]  # closed right after the text was copied
    assert (got["state"]["linkedin"], got["state"]["indeed"], got["state"]["current"]) == (1, 0, None)
    assert got["query"] == "/ext/read-queue?linkedin=25&indeed=25&limit=5&recheck=1"  # it knows the re-check kind


@needs_node
def test_the_pause_after_a_read_is_two_to_three_minutes_and_the_next_page_waits_for_it(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [li(1), li(2), li(3)]; jobwatch.waiting = 3;
await ready(); await A.tick(); await read(lastTab());
const first = state(), readAt = clock;
at(100000); await A.tick();                   // 100 s after the read: too soon
const soon = tabs.length;
at(81000); await A.tick();                    // 181 s: past the longest pause
console.log(JSON.stringify({ pause: first.nextAt - readAt, soon, later: tabs.length, alarms: alarms.filter((a) => a[0] === 'autoread-next').length > 0 }));""")
    assert 120000 <= got["pause"] <= 180000 and got["soon"] == 1 and got["later"] == 2 and got["alarms"]


@needs_node
def test_the_daily_cap_stops_it_for_the_day_and_a_new_day_starts_it_again(tmp_path):
    got = worker_case(tmp_path, """jobwatch.limits = { per_day: 3, pause_min: 120, pause_max: 180 };
jobwatch.jobs = Array.from({ length: 9 }, (_, i) => li(i + 1)); jobwatch.waiting = 9;
await ready();
for (let i = 0; i < 6; i++) { await A.tick(); if (tabs.length > i) await read(lastTab()); at(181000); }
const today = { tabs: tabs.length, state: state() };
const queriesToday = queries().length;
await A.tick(); const noMoreQuery = queries().length === queriesToday;  // capped: jobwatch is not even asked
at(24 * 3600 * 1000); await A.tick();
console.log(JSON.stringify({ today: today.tabs, count: today.state.linkedin, noMoreQuery, tomorrow: tabs.length, tomorrowCount: state().linkedin }));""")
    assert got["today"] == 3 and got["count"] == 3 and got["noMoreQuery"] is True
    assert got["tomorrow"] == 4 and got["tomorrowCount"] == 1  # the counters started again with the new day


@needs_node
def test_both_sites_together_never_pass_fifty_a_day_whatever_jobwatch_says(tmp_path):
    got = worker_case(tmp_path, """jobwatch.limits = { per_day: 500, pause_min: 1, pause_max: 2 };   // a jobwatch asking for the impossible
for (let i = 1; i <= 40; i++) jobwatch.jobs.push(li(i), ind(i));
jobwatch.waiting = 80;
await ready();
for (let i = 0; i < 70; i++) {
  await A.tick();
  if (tabs.length > i) await read(lastTab());
  at(91000);                                           // longer than the longest pause jobwatch's answer is clamped to
}
const s = state();
console.log(JSON.stringify({ tabs: tabs.length, linkedin: s.linkedin, indeed: s.indeed, status: (await A.status()).state }));""")
    assert got["tabs"] == 50 and got["linkedin"] + got["indeed"] == 50  # 50 and not one more, though jobwatch offered 80 jobs and 500 a site
    assert got["status"] == "capped"


@needs_node
def test_a_pause_never_goes_under_the_floor_however_small_jobwatch_says_it_is(tmp_path):
    got = worker_case(tmp_path, """jobwatch.limits = { per_day: 25, pause_min: 1, pause_max: 2 };
jobwatch.jobs = [li(1), li(2)]; jobwatch.waiting = 2;
await ready(); await A.tick(); await read(lastTab());
const pause = state().nextAt - clock;
await A.tick();
console.log(JSON.stringify({ pause }));""")
    assert 60000 <= got["pause"] <= 90000


@needs_node
def test_nothing_is_read_while_it_is_off_paused_or_jobwatchs_setting_is_off(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [li(1)]; jobwatch.waiting = 1;
await ready();
await A.command('off'); at(181000); await A.tick(); const off = tabs.length;
await A.command('on'); await A.command('pause'); at(181000); await A.tick(); const paused = tabs.length;
await A.command('resume'); jobwatch.enabled = false; at(181000); await A.tick(); const disabled = tabs.length;
const s = await A.status();
console.log(JSON.stringify({ off, paused, disabled, state: s.state, reports: reports().map((r) => r.event) }));""")
    assert (got["off"], got["paused"], got["disabled"]) == (0, 0, 0)
    assert got["state"] == "disabled"
    assert got["reports"] == ["off", "on", "paused", "resumed"]


@needs_node
def test_it_does_not_read_while_the_person_is_active_on_linkedin_and_reads_when_they_go_idle_or_switch_tab(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [li(1)]; jobwatch.waiting = 1;
await ready();
activeTab = { id: 5, url: 'https://www.linkedin.com/feed/' }; idleState = 'active';
await A.tick(); const busy = tabs.length;
at(31000); await A.tick(); const stillBusy = tabs.length;
const deferred = state().deferred, status = (await A.status()).state;
idleState = 'idle'; await A.tick(); const idleReads = tabs.length;
console.log(JSON.stringify({ busy, stillBusy, deferred, status, idleReads }));""")
    assert (got["busy"], got["stillBusy"], got["deferred"], got["status"], got["idleReads"]) == (0, 0, True, "deferred", 1)


@needs_node
def test_a_tab_switch_away_from_linkedin_lets_it_read(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [li(1)]; jobwatch.waiting = 1;
await ready();
activeTab = { id: 5, url: 'https://www.linkedin.com/feed/' }; idleState = 'active';
await A.tick(); const before = tabs.length;
activeTab = { id: 6, url: 'https://news.example/' };      // the person switches to another tab
await A.tick();
console.log(JSON.stringify({ before, after: tabs.length }));""")
    assert got == {"before": 0, "after": 1}


@needs_node
@pytest.mark.parametrize("failure, reason_part", [
    ({"error": "the page doesn't show the posting: it asks to sign in.", "wall": "signin"}, "LinkedIn asked for a sign-in"),
    ({"error": "captcha", "wall": "captcha"}, "LinkedIn showed a security check"),
    ({"error": "refused", "status": 429, "wall": "blocked"}, "HTTP 429"),
    ({"error": "refused", "status": 999}, "HTTP 999"),
    ({"error": "refused", "status": 403}, "HTTP 403"),
    ({"error": "notice", "wall": "restricted"}, "account notice"),
])
def test_the_first_sign_of_trouble_stops_the_day_shows_a_badge_tells_jobwatch_and_leaves_the_tab(tmp_path, failure, reason_part):
    got = worker_case(tmp_path, f"""jobwatch.jobs = [li(1), li(2)]; jobwatch.waiting = 2;
await ready(); await A.tick();
const owns = await A.owns(sender(lastTab()));
await A.onFailed({json.dumps(failure)}, sender(lastTab()));
const s = state(), badgeNow = badge[badge.length - 1];
at(4 * 3600 * 1000); await A.tick();                  // hours later, the same day
const status = await A.status();
console.log(JSON.stringify({{ owns, stopped: s.pausedDay === s.day, reason: s.pausedReason, badge: badgeNow, tabs: tabs.length, removed, reports: reports(), status }}));""")
    assert got["owns"] is True and got["stopped"] is True
    assert got["reason"].startswith("Auto-read paused: ") and reason_part in got["reason"] and "Resumes tomorrow, or press Resume after you check LinkedIn." in got["reason"]
    assert got["badge"] == "!" and got["tabs"] == 1 and got["removed"] == []  # nothing more opened, the tab is the person's to look at
    assert got["status"]["state"] == "stopped" and got["status"]["buttons"] == ["resume", "off"] and got["status"]["reason"] == got["reason"]
    kinds = [(r.get("outcome"), r.get("event")) for r in got["reports"]]
    assert kinds == [("trouble", None), (None, "paused")] and got["reports"][1]["reason"] == got["reason"]


@needs_node
def test_a_tab_sent_to_the_authwall_stops_the_day_and_stays_open(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [li(1)]; jobwatch.waiting = 1;
await ready(); await A.tick();
const tab = lastTab();
await A.onTabUpdated(tab.id, { url: 'https://www.linkedin.com/authwall?trk=x' }, { id: tab.id, url: 'https://www.linkedin.com/authwall?trk=x' });
const s = state();
console.log(JSON.stringify({ kind: s.pausedKind, stopped: s.pausedDay === s.day, removed, current: s.current }));""")
    assert got == {"kind": "signin", "stopped": True, "removed": [], "current": None}


@needs_node
def test_a_tab_that_goes_somewhere_else_is_a_page_with_no_text_and_two_of_them_stop_the_day(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [li(1), li(2), li(3)]; jobwatch.waiting = 3;
await ready();
const outcomes = [];
for (let i = 0; i < 3; i++) {
  await A.tick();
  if (tabs.length > i) { const t = lastTab(); await A.onTabUpdated(t.id, { status: 'complete' }, { id: t.id, url: 'https://www.linkedin.com/jobs/collections/recommended/' }); }
  outcomes.push(state().noText + ':' + (state().pausedDay === state().day));
  at(181000);
}
console.log(JSON.stringify({ outcomes, tabs: tabs.length, removed, reports: reports().map((r) => r.outcome || r.event) }));""")
    assert got["outcomes"] == ["1:false", "2:true", "2:true"]
    assert got["tabs"] == 2 and got["removed"] == [100]  # an empty page is closed; the second stops the day, so its tab stays for the person
    assert got["reports"] == ["no_text", "no_text", "paused"]


@needs_node
def test_a_page_with_no_posting_is_closed_and_the_job_is_not_tried_again_today(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [li(1), li(2)]; jobwatch.waiting = 2;
await ready(); await A.tick();
await A.onFailed({ error: 'the page has no posting text on it', wall: '' }, sender(lastTab()));
const one = state(); at(181000);
await A.tick(); const second = lastTab().url;
console.log(JSON.stringify({ removed, noText: one.noText, stopped: one.pausedDay === one.day, tried: one.tried, second, report: reports()[0] }));""")
    assert got["removed"] == [100] and got["noText"] == 1 and got["stopped"] is False
    assert got["tried"] == ["manual:umbrella:job-1"] and got["second"].endswith("4000000002/#jobwatch-read")
    assert got["report"] == {"outcome": "no_text", "key": "manual:umbrella:job-1", "site": "linkedin", "reason": "the page has no posting text on it"}


@needs_node
def test_a_tab_the_person_closes_is_no_trouble_and_a_page_that_never_answers_counts_as_no_text(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [li(1), li(2), li(3)]; jobwatch.waiting = 3;
await ready(); await A.tick();
await A.onTabRemoved(lastTab().id);
const closed = { noText: state().noText, stopped: state().pausedDay === state().day, current: state().current, reports: reports().map((r) => r.outcome) };
at(181000); await A.tick();                                  // the next page opens... and never answers
at(76000); await A.tick();                                   // past its time: ended, and its tab closed
const hung = { noText: state().noText, removed, current: state().current };
console.log(JSON.stringify({ closed, hung }));""")
    assert got["closed"] == {"noText": 0, "stopped": False, "current": None, "reports": ["cancelled"]}
    assert got["hung"] == {"noText": 1, "removed": [101], "current": None}


@needs_node
def test_a_jobwatch_that_is_not_running_is_no_trouble_and_opens_nothing(tmp_path):
    got = worker_case(tmp_path, """globalThis.fetch = async () => { throw new Error('refused'); };
await ready(); await A.tick();
const s = state();
console.log(JSON.stringify({ tabs: tabs.length, stopped: s.pausedDay === s.day, wait: s.nextAt - clock }));""")
    assert got["tabs"] == 0 and got["stopped"] is False and got["wait"] > 0


@needs_node
def test_a_page_that_is_not_the_job_asked_for_is_refused_and_nothing_is_sent(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [li(1)]; jobwatch.waiting = 1;
await ready(); await A.tick();
const t = lastTab();
let refused = '';
try { await A.onPosting({ text: TEXT, title: 'x', company: 'y' }, { tab: { id: t.id, url: 'https://www.linkedin.com/jobs/view/4000000077/' } }); } catch (e) { refused = e.message; }
console.log(JSON.stringify({ refused, posts: posts().length, noText: state().noText, removed }));""")
    assert "doesn't show the job's posting" in got["refused"] and got["posts"] == 0 and got["noText"] == 1 and got["removed"] == [100]


@needs_node
def test_only_the_page_being_read_belongs_to_the_auto_reader(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [li(1)]; jobwatch.waiting = 1;
await ready(); const before = await A.owns(sender({ id: 100, url: 'https://www.linkedin.com/jobs/view/4000000001/' }));
await A.tick(); const t = lastTab();
const mine = await A.owns(sender(t));
const other = await A.owns(sender({ id: 7, url: t.url }));
const none = await A.owns({});
const page = await A.owns({ tab: undefined });
console.log(JSON.stringify({ before, mine, other, none, page }));""")
    assert got == {"before": False, "mine": True, "other": False, "none": False, "page": False}


@needs_node
def test_the_status_is_what_the_popup_and_page_show(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [li(1), li(2), li(3), li(4)]; jobwatch.waiting = 4;
await ready(); await A.tick(); await read(lastTab());
const s = await A.status();
console.log(JSON.stringify({ s, pause: clock }));""")
    s = got["s"]
    assert (s["paired"], s["state"], s["done"], s["planned"], s["buttons"]) == (True, "waiting", 1, 4, ["pause", "off"])
    assert 120000 <= s["nextAt"] - got["pause"] <= 180000
    assert (s["reads"], s["rechecks"], s["cap"]) == (1, 0, 50)


# --- re-checking jobs already read for a closed posting ----------------------------------------------------------------


@needs_node
def test_a_re_check_opens_the_page_with_its_own_marker_and_answers_with_closed_or_open_and_no_text(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [rc(1), rc(2)]; jobwatch.waiting = 2;
await ready(); await A.tick();
const opened = { ...lastTab() }, midway = state().current;
const closedAnswer = await recheck(lastTab(), { closed: true, closed_text: 'No longer accepting applications', text: 'SHOULD NOT TRAVEL' });
const after = state(); at(181000); await A.tick();
await recheck(lastTab(), { closed: false });
console.log(JSON.stringify({ opened, midway, closedAnswer, after, removed, posts: posts().length, reports: reports(), state: state(), status: await A.status() }));""")
    assert got["opened"]["url"] == "https://www.linkedin.com/jobs/view/4000000001/#jobwatch-recheck" and got["opened"]["active"] is False
    assert got["midway"]["kind"] == "recheck" and got["closedAnswer"] == {"ok": True}
    assert got["after"]["current"] is None and got["after"]["noText"] == 0 and got["removed"] == [100, 101]
    assert got["posts"] == 0  # a re-check never saves a posting, whatever the page sends
    assert got["reports"] == [
        {"key": "manual:umbrella:job-1", "site": "linkedin", "reason": "", "kind": "recheck", "checked": True, "closed": True,
         "closed_text": "No longer accepting applications"},
        {"key": "manual:umbrella:job-2", "site": "linkedin", "reason": "", "kind": "recheck", "checked": True, "closed": False,
         "closed_text": ""}]
    assert (got["state"]["linkedin"], got["state"]["rechecks"]) == (2, 2)
    assert (got["status"]["reads"], got["status"]["rechecks"], got["status"]["done"]) == (0, 2, 2)


@needs_node
def test_reads_and_re_checks_share_one_daily_cap_and_one_pause(tmp_path):
    got = worker_case(tmp_path, """jobwatch.limits = { per_day: 3, pause_min: 120, pause_max: 180 };
jobwatch.jobs = [rc(1), li(2), rc(3), li(4), rc(5)]; jobwatch.waiting = 5;
await ready();
const kinds = [];
for (let i = 0; i < 5; i++) {
  const before = tabs.length;
  await A.tick();
  if (tabs.length > before) {
    const t = lastTab(); kinds.push(t.url.endsWith('#jobwatch-recheck') ? 'recheck' : 'read');
    if (kinds[kinds.length - 1] === 'recheck') await recheck(t); else await read(t);
  }
  if (i === 0) { at(60000); await A.tick(); }      // inside the pause after the first: nothing opens
  at(181000);
}
const s = state();
console.log(JSON.stringify({ kinds, tabs: tabs.length, count: s.linkedin, rechecks: s.rechecks }));""")
    assert got["kinds"] == ["recheck", "read", "recheck"] and got["tabs"] == 3  # three pages in all, then LinkedIn is capped
    assert (got["count"], got["rechecks"]) == (3, 2)  # (the status stays "waiting": Indeed has its own pages left)


@needs_node
def test_a_posting_message_from_a_re_check_page_is_refused_and_nothing_is_saved(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [rc(1)]; jobwatch.waiting = 1;
await ready(); await A.tick();
let refused = '';
try { await read(lastTab()); } catch (e) { refused = e.message; }
console.log(JSON.stringify({ refused, posts: posts().length, removed, reports: reports().map((r) => [r.outcome, r.kind]), noText: state().noText }));""")
    assert "only being re-checked" in got["refused"] and got["posts"] == 0 and got["removed"] == [100]
    assert got["reports"] == [["no_text", "recheck"]] and got["noText"] == 1


@needs_node
def test_only_the_page_being_re_checked_may_answer_a_re_check(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [li(1), rc(2)]; jobwatch.waiting = 2;
await ready(); await A.tick();
let onRead = '';
try { await A.onRecheck({ closed: true }, sender(lastTab())); } catch (e) { onRead = e.message; }   // a page being read answers nothing to it
const stillReading = state().current !== null && state().current.kind === 'read';
await read(lastTab()); at(181000); await A.tick();
let wrongJob = '';
const t = lastTab();
try { await A.onRecheck({ closed: true }, { tab: { id: t.id, url: 'https://www.linkedin.com/jobs/view/4000000077/' } }); } catch (e) { wrongJob = e.message; }
at(181000); await A.tick();
console.log(JSON.stringify({ onRead, stillReading, wrongJob, reports: reports().map((r) => [r.outcome, r.checked, r.closed]) }));""")
    assert "not being re-checked" in got["onRead"] and got["stillReading"] is True
    assert "doesn't show the job's posting" in got["wrongJob"]
    assert got["reports"] == [["no_text", None, None]]  # the wrong page is a failure, never a closed answer; the real read sent none


@needs_node
def test_an_answer_that_is_not_closed_or_open_is_a_failure_not_a_guess(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [rc(1)]; jobwatch.waiting = 1;
await ready(); await A.tick();
let refused = '';
try { await recheck(lastTab(), { closed: 'maybe' }); } catch (e) { refused = e.message; }
console.log(JSON.stringify({ refused, reports: reports().map((r) => [r.outcome, r.kind, r.checked]), noText: state().noText }));""")
    assert "doesn't show the job's posting" in got["refused"]
    assert got["reports"] == [["no_text", "recheck", None]] and got["noText"] == 1


@needs_node
@pytest.mark.parametrize("failure, kind", [
    ({"error": "the page doesn't show the posting: it asks to sign in.", "wall": "signin"}, "trouble"),
    ({"error": "captcha", "wall": "captcha"}, "trouble"),
    ({"error": "refused", "status": 429, "wall": "blocked"}, "trouble"),
    ({"error": "notice", "wall": "restricted"}, "trouble"),
])
def test_a_sign_in_or_security_page_on_a_re_check_stops_the_day_and_reports_nothing_closed(tmp_path, failure, kind):
    got = worker_case(tmp_path, f"""jobwatch.jobs = [rc(1), rc(2)]; jobwatch.waiting = 2;
await ready(); await A.tick();
await A.onFailed({json.dumps(failure)}, sender(lastTab()));
const s = state();
at(4 * 3600 * 1000); await A.tick();
console.log(JSON.stringify({{ stopped: s.pausedDay === s.day, tabs: tabs.length, removed, reports: reports() }}));""")
    assert got["stopped"] is True and got["tabs"] == 1 and got["removed"] == []  # the tab stays for the person
    trouble, paused = got["reports"]
    assert trouble["outcome"] == kind and trouble["kind"] == "recheck" and "closed" not in trouble and "checked" not in trouble
    assert paused["event"] == "paused"


@needs_node
def test_two_re_checks_in_a_row_that_could_not_tell_stop_the_day_like_two_reads_do(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [rc(1), rc(2), rc(3)]; jobwatch.waiting = 3;
await ready();
const noText = [];
for (let i = 0; i < 3; i++) {
  await A.tick();
  if (tabs.length > i) await A.onFailed({ error: 'the page has no posting text on it', wall: '' }, sender(lastTab()));
  noText.push(state().noText + ':' + (state().pausedDay === state().day));
  at(181000);
}
console.log(JSON.stringify({ noText, tabs: tabs.length, closedReports: reports().filter((r) => r.closed === true).length }));""")
    assert got["noText"] == ["1:false", "2:true", "2:true"] and got["tabs"] == 2 and got["closedReports"] == 0


@needs_node
def test_a_re_check_that_worked_between_two_failures_starts_the_count_again(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [rc(1), rc(2), rc(3)]; jobwatch.waiting = 3;
await ready();
await A.tick(); await A.onFailed({ error: 'no posting text', wall: '' }, sender(lastTab())); at(181000);
await A.tick(); await recheck(lastTab(), { closed: true }); const afterAnswer = state().noText; at(181000);
await A.tick(); await A.onFailed({ error: 'no posting text', wall: '' }, sender(lastTab()));
console.log(JSON.stringify({ afterAnswer, noText: state().noText, stopped: state().pausedDay === state().day }));""")
    assert got == {"afterAnswer": 0, "noText": 1, "stopped": False}


@needs_node
def test_the_tab_the_person_closes_during_a_re_check_is_a_cancelled_try_not_an_answer(tmp_path):
    got = worker_case(tmp_path, """jobwatch.jobs = [rc(1)]; jobwatch.waiting = 1;
await ready(); await A.tick();
await A.onTabRemoved(lastTab().id);
console.log(JSON.stringify({ reports: reports(), stopped: state().pausedDay === state().day }));""")
    assert got["reports"] == [{"outcome": "cancelled", "key": "manual:umbrella:job-1", "site": "linkedin", "reason": "the tab was closed",
                               "kind": "recheck"}] and got["stopped"] is False


# --- a pause that needs a person leaves the tab open for them ----------------------------------------------------------------

SIGNIN = "{ error: 'the page asks to sign in.', wall: 'signin' }"
# three ways the day can stop for a person, each ending with the last tab the reader opened (`lastTab()`) as the one to keep
PAUSES = {
    "signin": f"await A.tick(); await A.onFailed({SIGNIN}, sender(lastTab()));",
    "authwall": "await A.tick(); { const w = lastTab(); await A.onTabUpdated(w.id, { url: 'https://www.linkedin.com/authwall?trk=x' }, { id: w.id, url: 'https://www.linkedin.com/authwall?trk=x' }); }",
    "no_text": "for (let i = 0; i < 2; i++) { await A.tick(); await A.onFailed({ error: 'no posting text', wall: '' }, sender(lastTab())); at(181000); }",
}
JOBS = "jobwatch.jobs = [li(1), li(2), li(3)]; jobwatch.waiting = 3; await ready();"


@needs_node
def test_the_pure_helpers_name_the_site_by_host_and_know_which_tab_is_still_ours(tmp_path):
    got = run_pure(tmp_path, """const rec = { tabId: 7 };
console.log(JSON.stringify({
  hosts: ['https://www.linkedin.com/authwall?x=1', 'https://secure.indeed.com/auth', 'https://news.example/linkedin.com', 'nonsense', ''].map(A.siteOfHost),
  owned: [A.ownedTab('linkedin', rec, { id: 7, url: 'https://www.linkedin.com/checkpoint/challenge' }), A.ownedTab('linkedin', rec, { id: 7, url: 'https://news.example/' }),
    A.ownedTab('linkedin', rec, { id: 8, url: 'https://www.linkedin.com/feed/' }), A.ownedTab('linkedin', rec, null), A.ownedTab('linkedin', undefined, { id: 7, url: 'https://www.linkedin.com/' }),
    A.ownedTab('indeed', rec, { id: 7, url: 'https://www.linkedin.com/' })],
  site: [A.afterRead({ ...A.freshState('d'), current: { site: 'indeed' } }, { kind: 'trouble', site: 'indeed', trouble: { kind: 'signin', why: 'x' } }, 0, A.limitsFrom()).pausedSite,
    A.command({ ...A.freshState('d'), pausedSite: 'indeed', pausedDay: 'd' }, 'resume', 1, A.limitsFrom()).pausedSite, A.rollDay({ ...A.freshState('d'), pausedSite: 'indeed' }, 'e').pausedSite],
  front: A.FRONT_PAGES }));""")
    assert got["hosts"] == ["linkedin", "indeed", "", "", ""]
    assert got["owned"] == [True, False, False, False, False, False]  # moved away, another tab, no record, another site: not ours
    assert got["site"] == ["indeed", "", ""] and got["front"] == {"linkedin": "https://www.linkedin.com/", "indeed": "https://www.indeed.com/"}


@needs_node
@pytest.mark.parametrize("how, closed", [("signin", []), ("authwall", []), ("no_text", [100])])
def test_a_pause_that_needs_a_person_keeps_the_last_tab_open_without_taking_focus_and_records_it(tmp_path, how, closed):
    got = worker_case(tmp_path, f"""{JOBS}
{PAUSES[how]}
const t = lastTab(), s = state(), status = await A.status();
console.log(JSON.stringify({{ id: t.id, active: t.active, url: t.url, removed, focused, kept: session.autoReadKept, stopped: s.pausedDay === s.day, site: s.pausedSite, status: status.kept }}));""")
    assert got["stopped"] is True and got["site"] == "linkedin"
    assert got["removed"] == closed  # an earlier empty page is closed as before; the one that stopped the day is not
    assert got["id"] not in got["removed"] and got["url"].endswith("#jobwatch-read")  # not closed, not navigated away
    assert got["active"] is False and got["focused"] == []  # opened behind, never brought forward by itself
    assert list(got["kept"]) == ["linkedin"] and got["kept"]["linkedin"]["tabId"] == got["id"]
    assert got["status"] == {"site": "linkedin", "name": "LinkedIn", "open": True}


@needs_node
def test_a_good_read_keeps_no_tab_and_the_panel_has_nothing_to_open(tmp_path):
    got = worker_case(tmp_path, f"""{JOBS}
await A.tick(); await read(lastTab());          // a good read: the tab closes, nothing is kept
console.log(JSON.stringify({{ removed, kept: session.autoReadKept || null, status: (await A.status()).kept, opened: await A.openKept(false), tabs: tabs.length }}));""")
    assert got["removed"] == [100] and got["kept"] is None and got["status"] is None
    assert got["opened"] == {"opened": False} and got["tabs"] == 1


@needs_node
def test_open_the_tab_brings_the_kept_tab_and_its_window_forward_and_keeps_the_record(tmp_path):
    got = worker_case(tmp_path, f"""{JOBS}
{PAUSES['signin']}
const id = lastTab().id;
const opened = await A.openKept(false);
console.log(JSON.stringify({{ id, opened, focused, removed, kept: session.autoReadKept }}));""")
    assert got["opened"] == {"opened": True, "front": False}
    assert got["focused"] == [["window", 9, {"focused": True}], ["tab", got["id"], {"active": True}]]
    assert got["removed"] == [] and list(got["kept"]) == ["linkedin"]


@needs_node
@pytest.mark.parametrize("gone", ["moved", "closed"])
def test_open_the_tab_says_when_the_tab_was_moved_or_closed_and_then_opens_the_front_page(tmp_path, gone):
    leave = "lastTab().url = 'https://news.example/inbox';" if gone == "moved" else "await A.onTabRemoved(lastTab().id); lastTab().gone = true;"
    got = worker_case(tmp_path, f"""{JOBS}
{PAUSES['signin']}
{leave}
const status = await A.status();
const tried = await A.openKept(false), none = focused.length;
const front = await A.openKept(true);
console.log(JSON.stringify({{ status: status.kept, tried, none, front, focused, kept: session.autoReadKept || {{}}, tabs: tabs.map((t) => [t.url, t.active]), removed, stopped: state().pausedDay === state().day }}));""")
    assert got["status"] == {"site": "linkedin", "name": "LinkedIn", "open": False}
    assert got["tried"] == {"opened": False} and got["none"] == 0  # nothing is focused that is not ours
    assert got["front"] == {"opened": True, "front": True}
    assert got["tabs"][-1] == ["https://www.linkedin.com/", True]  # the site's front page, in a new tab, because the person asked
    assert got["focused"] == [["window", 9, {"focused": True}]] and got["kept"] == {}
    assert got["removed"] == [] and got["stopped"] is True  # a tab the person moved is never closed; the day is still stopped


@needs_node
def test_open_the_tab_is_refused_when_nothing_is_stopped_for_a_person(tmp_path):
    got = worker_case(tmp_path, """await A.tick();
const front = await A.openKept(true);
console.log(JSON.stringify({ front, tabs: tabs.length, focused }));""")
    assert got == {"front": {"opened": False}, "tabs": 0, "focused": []}


@needs_node
@pytest.mark.parametrize("how", ["resume", "next_day"])
def test_resume_or_the_next_day_closes_the_kept_tab_but_no_other_linkedin_tab(tmp_path, how):
    again = "await A.command('resume');" if how == "resume" else "at(24 * 3600 * 1000); await A.tick();"
    got = worker_case(tmp_path, f"""{JOBS}
tabs.push({{ id: 500, windowId: 9, url: 'https://www.linkedin.com/feed/' }});   // the person's own LinkedIn tab, never ours
{PAUSES['signin']}
const id = lastTab().id;
const before = {{ removed: [...removed], kept: session.autoReadKept }};
{again}
console.log(JSON.stringify({{ id, before, removed, kept: session.autoReadKept || null, stopped: state().pausedDay === state().day }}));""")
    assert got["before"]["removed"] == [] and got["before"]["kept"]["linkedin"]["tabId"] == got["id"]
    assert got["removed"] == [got["id"]] and got["kept"] is None and got["stopped"] is False


@needs_node
@pytest.mark.parametrize("how", ["resume", "next_day"])
def test_a_kept_tab_the_person_took_somewhere_else_is_never_closed(tmp_path, how):
    again = "await A.command('resume');" if how == "resume" else "at(24 * 3600 * 1000); await A.tick();"
    got = worker_case(tmp_path, f"""{JOBS}
{PAUSES['signin']}
lastTab().url = 'https://mail.example/inbox';                      // the person went on to their own page in that tab
{again}
console.log(JSON.stringify({{ removed, kept: session.autoReadKept || null }}));""")
    assert got == {"removed": [], "kept": None}


@needs_node
def test_a_tab_with_no_record_is_not_ours_even_on_the_same_site(tmp_path):
    got = worker_case(tmp_path, f"""{JOBS}
{PAUSES['signin']}
delete session.autoReadKept;                                       // e.g. the browser restarted: session storage is gone
await A.command('resume');
console.log(JSON.stringify({{ removed }}));""")
    assert got["removed"] == []


@needs_node
def test_the_person_closing_the_kept_tab_forgets_it(tmp_path):
    got = worker_case(tmp_path, f"""{JOBS}
{PAUSES['signin']}
await A.onTabRemoved(lastTab().id);
const record = session.autoReadKept;
await A.command('resume');
console.log(JSON.stringify({{ record, removed }}));""")
    assert got == {"record": {}, "removed": []}


@needs_node
@pytest.mark.parametrize("older_moved", [False, True])
def test_at_most_one_kept_tab_for_a_site_a_second_pause_replaces_the_record_and_closes_the_older_tab_it_owns(tmp_path, older_moved):
    got = worker_case(tmp_path, f"""{JOBS}
{PAUSES['signin']}
const first = lastTab();
if ({str(older_moved).lower()}) first.url = 'https://mail.example/inbox';
// a second pause without the first having been closed: a read is open again (state set up by hand, as no tick may run between)
const pauseAgain = async (site, url) => {{
  const t = {{ id: 600 + tabs.length, windowId: 9, active: false, url }};
  tabs.push(t);
  kept.autoRead = {{ ...kept.autoRead, pausedDay: '', pausedKind: '', pausedSite: '', pausedReason: '', current: {{ tabId: t.id, key: 'k' + t.id, site, id: '', kind: 'read', startedAt: clock }} }};
  await A.onFailed({SIGNIN}, sender(t));
  return t;
}};
const second = await pauseAgain('linkedin', 'https://www.linkedin.com/jobs/view/4000000009/#jobwatch-read');
const afterSecond = {{ removed: [...removed], kept: structuredClone(session.autoReadKept) }};
const indeed = await pauseAgain('indeed', 'https://www.indeed.com/viewjob?jk=aaaaaaaaaaaaaaaa#jobwatch-read');
console.log(JSON.stringify({{ first: first.id, second: second.id, indeed: indeed.id, afterSecond, kept: session.autoReadKept, removed }}));""")
    assert got["afterSecond"]["removed"] == ([] if older_moved else [got["first"]])  # the older tab closes only if it is still ours
    assert list(got["afterSecond"]["kept"]) == ["linkedin"] and got["afterSecond"]["kept"]["linkedin"]["tabId"] == got["second"]
    assert sorted(got["kept"]) == ["indeed", "linkedin"]  # one for each site, the other's untouched
    assert got["kept"]["linkedin"]["tabId"] == got["second"] and got["kept"]["indeed"]["tabId"] == got["indeed"]
    assert got["removed"] == got["afterSecond"]["removed"]


# --- a page that says its posting is gone, and the pages a stop lists ---------------------------------------------------

REMOVED = "Job id provided may not be valid or the job posting has been removed."


@needs_node
def test_a_removed_posting_is_an_answer_it_never_counts_toward_the_stop_and_starts_the_count_again(tmp_path):
    got = run_pure(tmp_path, """const L = A.limitsFrom();
const cur = (n) => ({ site: 'linkedin', url: `https://www.linkedin.com/jobs/view/${4000000000 + n}/`, title: `Job ${n}`, company: 'Umbrella' });
const go = (s, kind, n, reason = 'no text') => A.afterRead({ ...s, current: cur(n) }, { kind, site: 'linkedin', reason }, 0, L);
const s0 = A.freshState('d');
const gones = go(go(go(s0, 'gone', 1), 'gone', 2), 'gone', 3);
const between = go(go(go(s0, 'no_text', 1), 'gone', 2), 'no_text', 3);
console.log(JSON.stringify({ gones: [gones.noText, gones.pausedDay, gones.noTextPages], between: [between.noText, between.pausedDay, between.noTextPages.map((p) => p.title)] }));""")
    assert got["gones"] == [0, "", []]
    assert got["between"] == [1, "", ["Job 3"]]


@needs_node
def test_a_stop_keeps_the_pages_behind_it_with_why_and_resume_or_a_new_day_forgets_them(tmp_path):
    got = run_pure(tmp_path, """const L = A.limitsFrom();
const cur = (n) => ({ site: 'linkedin', url: `https://www.linkedin.com/jobs/view/${4000000000 + n}/`, title: `Job ${n}`, company: 'Umbrella' });
const go = (s, outcome, n) => A.afterRead({ ...s, current: cur(n) }, { site: 'linkedin', ...outcome }, 0, L);
const s0 = A.freshState('d');
const two = go(go(s0, { kind: 'no_text', reason: "the page didn't show a posting in time" }, 1), { kind: 'no_text', reason: 'the page went somewhere else' }, 2);
const wall = go(s0, { kind: 'trouble', trouble: { kind: 'signin', why: 'LinkedIn asked for a sign-in' } }, 4);
const view = (s) => A.view(s, { limits: L, day: 'd' }).pages;
console.log(JSON.stringify({ two: view(two), wall: view(wall), running: view(go(s0, { kind: 'no_text', reason: 'x' }, 1)),
  resumed: A.command(two, 'resume', 1, L), tomorrow: A.rollDay(two, 'e'), before: A.view({ ...two, pausedPages: undefined }, { limits: L, day: 'd' }).pages }));""")
    assert got["two"] == [
        {"site": "linkedin", "url": "https://www.linkedin.com/jobs/view/4000000001/", "title": "Job 1", "company": "Umbrella", "reason": "the page didn't show a posting in time"},
        {"site": "linkedin", "url": "https://www.linkedin.com/jobs/view/4000000002/", "title": "Job 2", "company": "Umbrella", "reason": "the page went somewhere else"},
    ]
    assert got["wall"] == [{"site": "linkedin", "url": "https://www.linkedin.com/jobs/view/4000000004/", "title": "Job 4", "company": "Umbrella", "reason": "LinkedIn asked for a sign-in"}]
    assert got["running"] == []  # no stop: nothing listed
    for s in (got["resumed"], got["tomorrow"]):
        assert s["pausedPages"] == [] and s["noTextPages"] == [] and s["noText"] == 0 and s["pausedDay"] == ""
    assert got["before"] == []  # a state saved by an older version has no pages: none, not an error


@needs_node
def test_the_worker_reports_a_removed_posting_closes_its_tab_and_reads_on(tmp_path):
    got = worker_case(tmp_path, f"""jobwatch.jobs = [li(1), li(2), li(3)]; jobwatch.waiting = 3;
await ready();
for (let i = 0; i < 2; i++) {{ await A.tick(); await A.onFailed({{ error: 'the posting is gone.', wall: '', gone: {json.dumps(REMOVED)} }}, sender(lastTab())); at(181000); }}
await A.tick();
const s = state();
console.log(JSON.stringify({{ removed, tabs: tabs.length, stopped: s.pausedDay === s.day, noText: s.noText, badge: badge[badge.length - 1], reports: reports(), kept: session.autoReadKept || null }}));""")
    assert got["removed"] == [100, 101] and got["tabs"] == 3  # both closed, and the third page opened: no stop
    assert got["stopped"] is False and got["noText"] == 0 and got["badge"] == "" and got["kept"] is None
    assert got["reports"][0] == {"outcome": "gone", "key": "manual:umbrella:job-1", "site": "linkedin", "reason": "the posting is gone.", "gone_text": REMOVED}
    assert [r.get("outcome") or r.get("event") for r in got["reports"]] == ["gone", "gone"]


@needs_node
def test_a_removed_posting_on_a_re_check_says_it_is_a_re_check(tmp_path):
    got = worker_case(tmp_path, f"""jobwatch.jobs = [rc(1)]; jobwatch.waiting = 1;
await ready(); await A.tick();
await A.onFailed({{ error: 'gone.', wall: '', gone: {json.dumps(REMOVED)} }}, sender(lastTab()));
console.log(JSON.stringify(reports()));""")
    assert got == [{"outcome": "gone", "key": "manual:umbrella:job-1", "site": "linkedin", "reason": "gone.", "kind": "recheck", "gone_text": REMOVED}]


@needs_node
@pytest.mark.parametrize("job", ["li(1)", "rc(1)"])
def test_a_page_being_read_across_a_reload_is_dropped_its_tab_closed_and_nothing_counted(tmp_path, job):
    """The script in that tab belongs to the old extension and never answers: the new one closes the tab it opened,
    counts no page with no text, tells jobwatch nothing and reads the next job after a pause."""
    got = worker_case(tmp_path, f"""jobwatch.jobs = [{job}, li(2)]; jobwatch.waiting = 2;
await ready(); await A.tick();
await A.dropOrphaned();
const after = {{ removed: [...removed], current: state().current, noText: state().noText, pause: state().nextAt - clock, reports: reports() }};
await A.dropOrphaned();                      // nothing being read: nothing to drop
at(181000); await A.tick();
console.log(JSON.stringify({{ after, removed, tabs: tabs.length }}));""")
    assert got["after"]["removed"] == [100] and got["after"]["current"] is None and got["after"]["noText"] == 0
    assert got["after"]["reports"] == [] and 120000 <= got["after"]["pause"] <= 180000
    assert got["removed"] == [100] and got["tabs"] == 2


@needs_node
@pytest.mark.parametrize("url", [
    "https://www.linkedin.com/jobs/view/4000000001/",                    # the marker is gone: the person may have opened it
    "https://www.linkedin.com/jobs/view/4000000009/#jobwatch-recheck",   # another job
    "https://www.linkedin.com/jobs/view/4000000001/#jobwatch-read",      # a read the person asked for, not the re-check
    "https://www.linkedin.com/feed/",
    "https://example.com/",
])
def test_a_tab_that_is_not_as_the_reader_opened_it_is_never_closed_after_a_reload_or_a_restart(tmp_path, url):
    got = worker_case(tmp_path, f"""jobwatch.jobs = [rc(1)]; jobwatch.waiting = 1;
await ready(); await A.tick();
lastTab().url = {json.dumps(url)};           // taken elsewhere, or the id now names a tab of the person's
await A.startup();
console.log(JSON.stringify({{ removed, current: state().current, noText: state().noText }}));""")
    assert got == {"removed": [], "current": None, "noText": 0}


@needs_node
def test_the_status_of_a_stop_lists_its_pages_and_the_kept_tab(tmp_path):
    got = worker_case(tmp_path, f"""{JOBS}
{PAUSES['no_text']}
console.log(JSON.stringify(await A.status()));""")
    assert got["state"] == "stopped" and got["kept"] == {"site": "linkedin", "name": "LinkedIn", "open": True}
    assert [(p["url"], p["title"], p["company"], p["reason"]) for p in got["pages"]] == [
        ("https://www.linkedin.com/jobs/view/4000000001/", "Job 1", "Umbrella", "no posting text"),
        ("https://www.linkedin.com/jobs/view/4000000002/", "Job 2", "Umbrella", "no posting text"),
    ]  # the job's own address, without the reader's marker: opening it reads nothing
