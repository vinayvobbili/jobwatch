"""Which job a tab was opened for (chrome-extension/apply-bind.js): the Apply press on a card and the tab Chrome opens
for it arrive in either order, only the tab opened by the page that pressed is bound, and a tab nobody pressed Apply
for is bound to nothing. Run with node against a stand-in for chrome.storage and chrome.tabs."""

# ruff: noqa: E501  (the JS stand-in and its steps)
import json
import shutil
import subprocess
from pathlib import Path

import pytest

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

CASE = """
const kept = {};
const listeners = { created: [], removed: [] };
globalThis.chrome = {
  storage: { session: {
    get: async (k) => (typeof k === 'string' ? { [k]: kept[k] } : Object.fromEntries(k.map((x) => [x, kept[x]]))),
    set: async (o) => { Object.assign(kept, o); },
    remove: async (k) => { for (const x of [].concat(k)) delete kept[x]; } } },
  tabs: { onCreated: { addListener: (f) => listeners.created.push(f) }, onRemoved: { addListener: (f) => listeners.removed.push(f) } },
};
const bind = await import(%(module)s);
const opened = (id, from, windowId = 1) => listeners.created.forEach((f) => f({ id, openerTabId: from, windowId }));
const out = {};
%(steps)s
console.log(JSON.stringify(out));
"""


def run(tmp_path, steps: str) -> dict:
    js = tmp_path / "case.mjs"
    js.write_text(CASE % {"module": json.dumps((EXT / "apply-bind.js").as_uri()), "steps": steps}, encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_the_press_and_the_tab_pair_up_in_either_order_and_only_for_the_page_that_pressed(tmp_path):
    got = run(tmp_path, """
await bind.applyPressed('ashby:initech:c1', 5);   // the press first, then its tab (opened by tab 5)
opened(11, 5); await new Promise((r) => setTimeout(r, 20));
opened(12, 5); await new Promise((r) => setTimeout(r, 20));   // a later tab of the same page: not the press's
opened(21, 5); await new Promise((r) => setTimeout(r, 20));   // the tab first, then the press
await bind.applyPressed('lever:globex:aaaa', 5);
opened(31, 9); await new Promise((r) => setTimeout(r, 20));   // another page's tab
await bind.applyPressed('ashby:umbrella:u1', 6);  // a press whose tab was opened by another page
out.first = await bind.jobFor(11); out.later = await bind.jobFor(12); out.second = await bind.jobFor(21);
out.other = await bind.jobFor(31); out.none = await bind.jobFor(99);
""")
    assert got == {"first": "ashby:initech:c1", "later": "", "second": "lever:globex:aaaa", "other": "", "none": ""}


@needs_node
def test_a_link_written_noopener_names_no_opener_so_its_tab_is_the_presss_by_window_and_moment(tmp_path):
    got = run(tmp_path, """
opened(40, 0, 1); await new Promise((r) => setTimeout(r, 20));   // a tab that was there before the press
await bind.applyPressed('ashby:initech:c1', 5, 1);
opened(41, 0, 2); await new Promise((r) => setTimeout(r, 20));   // no opener, another window: not it
opened(42, 0, 1); await new Promise((r) => setTimeout(r, 20));   // no opener, the pressing page's window, just after
out.before = await bind.jobFor(40); out.elsewhere = await bind.jobFor(41); out.here = await bind.jobFor(42);
""")
    assert got == {"before": "", "elsewhere": "", "here": "ashby:initech:c1"}


@needs_node
def test_a_binding_goes_with_its_tab_and_lapses_after_hours(tmp_path):
    got = run(tmp_path, """
await bind.applyPressed('ashby:initech:c1', 5); opened(11, 5); await new Promise((r) => setTimeout(r, 20));
out.bound = await bind.jobFor(11);
listeners.removed.forEach((f) => f(11)); await new Promise((r) => setTimeout(r, 20));
out.closed = await bind.jobFor(11);
await bind.applyPressed('ashby:initech:c1', 5); opened(12, 5); await new Promise((r) => setTimeout(r, 20));
kept['opened:12'].at -= bind.BOUND_MS + 1000;
out.old = await bind.jobFor(12);
""")
    assert got == {"bound": "ashby:initech:c1", "closed": "", "old": ""}
