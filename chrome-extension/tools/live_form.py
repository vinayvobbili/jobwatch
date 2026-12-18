# ruff: noqa: E501  (page scripts)
"""The live form check: the extension on a real application form, pressed as a person presses it, field by field.

    python chrome-extension/tools/live_form.py start <apply-url>   # dev page + Chrome; waits for you to sign in
    python chrome-extension/tools/live_form.py fill                # the panel's buttons, then the report
    python chrome-extension/tools/live_form.py report              # the report again, without pressing anything
    python chrome-extension/tools/live_form.py next                # the page's Save and Continue (never Submit)
    python chrome-extension/tools/live_form.py refresh [--reload]  # this checkout's extension into the window
    python chrome-extension/tools/live_form.py structure <name>    # the step's structure, values masked (private folder)
    python chrome-extension/tools/live_form.py stop                # ends what start started, by PID

`start` runs a private jobwatch dev page on a copy of your data (live_session.py; never your store or the page on 8765)
and a Chrome window with this checkout's extension, paired to it, in a profile kept between runs. It opens the link and
waits until the application's steps show: you sign in yourself; nothing here sees, types or keeps a password.

`fill` opens the extension's real side panel (its toolbar button), presses Fill this application, then the panel's own
Fill or "Add N entries and fill them" when it offers one, waits until it is done and prints, per field: ok, wrong,
empty, kept, needs-you or suggested (live_report.py), with the panel's reasons, its Need you list and what the page
refused. No value of yours is printed: generic answers (Yes, No, a degree level) show, the rest only as a length.

`next` presses the page's own Save and Continue (or Next) and nothing else: never a button that says Submit, never
one while a consent, terms or signature box on the step is unticked (it stops and says so), and it never ticks one.
It works for any employer's site on that application system (data-automation-id names), and the rest for any form whose step button says so.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
import time
from pathlib import Path

import live_presses
import live_probe
import live_report
import live_session
import real_chrome

SIGN_IN_WAIT_S = 45 * 60
FILL_WAIT_S = 15 * 60
# the step the application is on: the page marks it in its progress bar; the step's own heading follows the job title
STEP = '[data-automation-id="progressBarActiveStep"], [data-automation-id="progressBar"] [aria-current="step"]'
STEP_HEADING = """() => { const hs = [...document.querySelectorAll('[data-automation-id="applyFlowPage"] h2, main h2')]
  .filter((h) => h.getClientRects().length).map((h) => h.innerText.trim()); return hs[1] || hs[0] || '?'; }"""
FLOW = '[data-automation-id="progressBar"], [data-automation-id="applyFlowPage"]'
NEXT_OK = re.compile(r"^(save and continue|continue|next)$", re.I)
NEVER = re.compile(r"submit|send|finish|sign", re.I)
CONSENT = re.compile(r"\b(agree|consent|terms|acknowledge|certify|attest|accept|signature|e-?sign)\b", re.I)


# ---- attaching to the window start opened

@contextlib.contextmanager
def attached(need_worker: bool = True):
    """(browser, context, worker, session) of the running window; worker None when not `need_worker`."""
    from playwright.sync_api import sync_playwright

    s = live_session.load()
    if not s or not live_session.alive(s.chrome_pid):
        raise SystemExit("no live window: run `live_form.py start <url>` first")
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{s.devtools_port}")
        context = browser.contexts[0]
        worker = real_chrome.extension_worker(context) if need_worker else None
        yield browser, context, worker, s


def extension_targets(browser, ext_id: str) -> list[str]:
    session = browser.new_browser_cdp_session()
    try:
        return [f"{t['type']}: {t['url'].split(ext_id, 1)[-1]}" for t in session.send("Target.getTargets")["targetInfos"]
                if ext_id in t["url"]]
    finally:
        session.detach()


def developer_mode(browser, s: live_session.Session) -> str:
    """Developer mode on, and the extension enabled: a reload of an unpacked extension (chrome.runtime.reload, or
    loading it again) with developer mode off leaves it disabled for DISABLE_UNSUPPORTED_DEVELOPER_EXTENSION, its
    worker gone and its pages "blocked by Chromium" (seen in the live window). Done through chrome://extensions' own
    API, as its developer-mode switch does. Returns what Chrome then says of it."""
    session = browser.new_browser_cdp_session()
    try:
        made = session.send("Target.createTarget", {"url": "chrome://extensions"})
    finally:
        session.detach()
    time.sleep(1.5)
    page = real_chrome.PanelPage(f"ws://127.0.0.1:{s.devtools_port}/devtools/page/{made['targetId']}", "")
    try:
        return page.evaluate("""async (id) => {
          await new Promise((r) => chrome.developerPrivate.updateProfileConfiguration({ inDeveloperMode: true }, r));
          await new Promise((r) => chrome.management.setEnabled(id, true, r));
          const info = await new Promise((r) => chrome.management.get(id, r));
          return `developer mode on; ${info.name} ${info.version} ${info.enabled ? 'enabled' : 'disabled: ' + info.disabledReason}`; }""",
                             s.extension_id)
    finally:
        session = browser.new_browser_cdp_session()
        with contextlib.suppress(Exception):
            session.send("Target.closeTarget", {"targetId": made["targetId"]})
        session.detach()


def cmd_status(args) -> int:
    """Whether the extension's worker runs; when it doesn't, developer mode is turned on and the extension enabled again
    (developer_mode), and the extension pages left over from earlier checks are closed."""
    with attached(need_worker=False) as (browser, context, _worker, s):
        targets = extension_targets(browser, s.extension_id)
        print("extension targets:", *targets or ["none"], sep="\n  ")
        for page in context.pages:
            if page.url.endswith("/options.html") or page.url.startswith("chrome-error://"):
                page.close()
        if not any(t.startswith("service_worker") for t in targets):
            print(developer_mode(browser, s))
            real_chrome.extension_worker(context)
            print("now:", *extension_targets(browser, s.extension_id), sep="\n  ")
    return 0


def form_page(context):
    """The tab with the application: the newest whose address is an application's (/apply), else the newest that isn't
    the extension's own or a blank one (a job page the person opened in the window later is not the form)."""
    pages = [p for p in context.pages if p.url.startswith("http")]
    if not pages:
        raise SystemExit("no form tab is open in the live window")
    applying = [p for p in pages if "/apply" in p.url]
    return (applying or pages)[-1]


def pair(worker, s: live_session.Session) -> None:
    worker.evaluate("(s) => chrome.storage.local.set({settings: s})", {"serverUrl": s.server, "token": live_session.dev_token()})


def step_name(page) -> str:
    with contextlib.suppress(Exception):
        if page.locator(STEP).count():
            return " ".join(page.locator(STEP).first.inner_text(timeout=3000).split())[:80]
    with contextlib.suppress(Exception):
        return " ".join(page.evaluate(STEP_HEADING).split())[:80]
    return "?"


# ---- the side panel

def panel_for(browser, worker, ext_id: str, page, port: int):
    """The extension's side panel for the form's tab: the one open, else opened with the toolbar button."""
    session = browser.new_browser_cdp_session()
    try:
        prefix = f"chrome-extension://{ext_id}/sidepanel.html"
        for t in session.send("Target.getTargets")["targetInfos"]:
            if t["type"] == "page" and t["url"].startswith(prefix):
                return real_chrome.PanelPage(f"ws://127.0.0.1:{port}/devtools/page/{t['targetId']}", t["url"])
        tabs = session.send("Target.getTargets", {"filter": [{"type": "tab"}]})["targetInfos"]
        tab = next(t["targetId"] for t in tabs if t["url"] == page.url)
        page.bring_to_front()
        session.send("Extensions.triggerAction", {"id": ext_id, "targetId": tab})
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            for t in session.send("Target.getTargets")["targetInfos"]:
                if t["type"] == "page" and t["url"].startswith(prefix):
                    panel = real_chrome.PanelPage(f"ws://127.0.0.1:{port}/devtools/page/{t['targetId']}", t["url"])
                    panel.wait_for_selector("body")
                    return panel
            time.sleep(0.2)
    finally:
        session.detach()
    raise SystemExit("the side panel never opened")


def wait_panel(panel, test: str, seconds: float, what: str):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if panel.evaluate(test):
            return
        time.sleep(0.5)
    raise SystemExit(f"timed out after {seconds:.0f}s waiting for {what}")


IDLE = "() => !document.querySelector('#fill.busy, #filling, #scan.busy') && !!document.querySelector('.row, .empty, #blanks')"

PANEL_STATE = """() => {
  const t = (s) => [...document.querySelectorAll(s)].map((e) => e.innerText.replace(/\\s+/g, ' ').trim()).filter(Boolean);
  return { summary: t('#summary-line'), next: t('#next'), need: t('#blanks li'), refused: t('#didnt-take li'),
    added: t('#added-entries li, #added-entries .warnline'), suggested: t('#jump-suggested .jump'),
    failures: t('#suggest-failed, .bad, .err, #toast.bad'), resume: t('#resume-card .meta, #resume-ats, #resume-score'),
    fill: t('#fill'), tab: +(new URLSearchParams(location.search).get('tab')) };
}"""


def panel_state(panel) -> dict:
    return panel.evaluate(PANEL_STATE)


def analyze(panel, tab: int) -> dict:
    """The extension's own reading of the form (its page scripts put in first, as Fill this application does)."""
    return panel.evaluate("async (tabId) => { await chrome.runtime.sendMessage({type: 'open', tabId});"
                          " return chrome.runtime.sendMessage({type: 'analyze', tabId}); }", tab) or {}


# the summary line drawn before a press is tagged; the press is done once a new one is drawn and nothing is busy
TAG_SUMMARY = "() => { const s = document.querySelector('#summary-line'); if (s) s.dataset.old = '1'; }"
REDRAWN = "() => !!document.querySelector('#summary-line:not([data-old])')"


def press(panel, selector: str, what: str) -> None:
    panel.evaluate(TAG_SUMMARY)
    panel.click(selector)
    wait_panel(panel, REDRAWN, 300, f"the panel to redraw after {what}")
    wait_panel(panel, IDLE, FILL_WAIT_S, f"{what} to finish")


PRESS_USE = """(q) => { const rows = [...document.querySelectorAll('.row[data-row]')]
    .filter((r) => (r.querySelector('.q') || {}).textContent?.startsWith(q));
  const b = rows.map((r) => [...r.querySelectorAll('button.use')].find((x) => !x.classList.contains('on'))).find(Boolean);
  if (b) { b.closest('details')?.setAttribute('open', ''); b.click(); }
  return b ? 'done' : `no Use button (${rows.length} rows)`; }"""


def press_fill(panel, say, use: tuple[str, ...] = (), suggest: bool = False) -> None:
    """Fill this application (or Rescan, on a panel that read the form already), then (`suggest`) the card's "Just this
    form" and the drafts it puts in, then a row's Use for each question in `use` (a suggestion the person accepts), then
    the panel's Fill / Add N entries and fill them while it offers one."""
    first = "#scan" if panel.locator("#scan").count() else "#rescan"
    say(f"pressing: {'Fill this application' if first == '#scan' else 'Rescan'}")
    press(panel, first, "reading the form")
    if suggest and panel.locator("#suggest-once").count():
        say("pressing: Just this form (suggest answers)")
        panel.locator("#suggest-once").click()
        time.sleep(1)
        wait_panel(panel, "() => !document.querySelector('.drafting')", 600, "the suggestions")
    for q in use:
        say(f"pressing: Use on {q}: {panel.evaluate(PRESS_USE, q)}")
    for _ in range(3):
        label = panel.evaluate("() => document.querySelector('#fill')?.textContent || ''")
        if not label:
            return
        say(f"pressing: {label}")
        press(panel, "#fill", label)


# ---- the commands

def cmd_start(args) -> int:
    s = live_session.load()
    if s and live_session.alive(s.chrome_pid):
        raise SystemExit("a live window is already open (`live_form.py stop` first)")
    if args.fresh_data:
        live_session.copy_data()
    dev = live_session.start_dev(args.port, online=args.online)
    pid, port = live_session.start_chrome(args.url)
    s = live_session.Session(chrome_pid=pid, devtools_port=port, dev_pid=dev, dev_port=args.port)
    live_session.save(s)
    print(f"dev page pid {dev} on {s.server}; Chrome pid {pid}", flush=True)
    with attached() as (_browser, context, worker, s):
        s.extension_id = worker.url.split("/")[2]
        live_session.save(s)
        pair(worker, s)
        enter_form(form_page(context))
    return 0


def enter_form(page) -> None:
    """Wait for the application's steps. Signed in on the page that asks how to apply, press Apply Manually (it opens
    the draft already saved; Autofill with Resume would upload a file, so it is never pressed)."""
    def signed_out() -> bool:  # the site's Sign In button, or the flow's own sign-in step
        return bool(page.locator('[data-automation-id="utilityButtonSignIn"]').count()) or "sign in" in step_name(page).lower()

    def ready() -> bool:
        return bool(page.locator(FLOW).count()) and not signed_out()

    if not ready():
        print("WAITING FOR SIGN-IN: sign in in the live window; this waits until the application's steps show", flush=True)
    deadline = time.monotonic() + SIGN_IN_WAIT_S
    while not ready():
        if time.monotonic() > deadline:
            raise SystemExit("no sign-in after the wait: run start again")
        manual = page.locator('[data-automation-id="applyManually"]')
        if not signed_out() and manual.count() and manual.first.is_visible():
            print("signed in: pressing Apply Manually (opens the saved draft)", flush=True)
            manual.first.click()
            page.wait_for_selector(FLOW, timeout=60_000)
            continue
        page.wait_for_timeout(2000)
    print(f"SIGNED IN: on step {step_name(page)}", flush=True)


def cmd_enter(args) -> int:
    """After a sign-in in the open window: into the application's steps (enter_form)."""
    with attached(need_worker=False) as (_browser, context, _worker, _s):
        enter_form(form_page(context))
    return 0


def cmd_fill(args) -> int:
    with attached() as (browser, context, worker, s):
        pair(worker, s)
        page = form_page(context)
        print(f"step: {step_name(page)}")
        panel = panel_for(browser, worker, s.extension_id, page, s.devtools_port)
        wait_panel(panel, "() => !!document.querySelector('#scan, #rescan')", 60, "the panel to be ready")
        started = time.monotonic()
        press_fill(panel, print, tuple(args.use or ()), args.suggest)
        print(f"filled in {time.monotonic() - started:.0f}s")
        return print_report(panel, page, args.only, args.reveal)


def context(page_url: str) -> dict:
    """What the dev page's /ext/context answers for the form (the profile's entries), as the extension reads it."""
    import urllib.parse
    import urllib.request

    s = live_session.load()
    req = urllib.request.Request(f"{s.server}/ext/context?{urllib.parse.urlencode({'url': page_url})}",
                                 headers={"X-Jobwatch-Extension": live_session.dev_token(), "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def print_report(panel, page, only: str = "", reveal: bool = False) -> int:
    state = panel_state(panel)
    reply = analyze(panel, state["tab"])
    items = reply.get("items") or []
    if not reply.get("items"):
        print(f"could not read the form: {reply.get('error') or reply}")
        return 1
    live_report.expect(items, context(page.url))
    suggested = {q for q in (it.get("question") for it in items)
                 if any(live_report.norm(chip)[2:] and live_report.norm(q).startswith(live_report.norm(chip)) for chip in state["suggested"])}
    text, counts = live_report.report(items, suggested, only=set(filter(None, only.split(","))), reveal=reveal)
    hidden = live_report.secrets(items)
    print(f"step: {step_name(page)}")
    print(text)
    print("counts: " + ", ".join(f"{n} {k}" for k, n in sorted(counts.items())))
    for key in ("summary", "next", "fill", "need", "refused", "added", "suggested", "failures", "resume"):
        for entry in state[key]:
            print(f"panel {key}: {live_report.mask(entry, hidden)}")
    return 0


def cmd_report(args) -> int:
    with attached() as (browser, context, worker, s):
        page = form_page(context)
        panel = panel_for(browser, worker, s.extension_id, page, s.devtools_port)
        return print_report(panel, page, args.only, args.reveal)


# the boxes the page marked wrong after a press: their field's label and the section's heading, never a value
INVALID = """() => [...document.querySelectorAll('[aria-invalid="true"]')].filter((n) => n.getClientRects().length).map((n) => {
  const f = n.closest('[data-automation-id^="formField"]');
  const label = f && f.querySelector('label') ? f.querySelector('label').textContent : n.getAttribute('aria-label') || '?';
  const sec = n.closest('[role="group"], fieldset, section');
  const head = sec && sec.querySelector('h3, h4, legend') ? sec.querySelector('h3, h4, legend').textContent : '';
  return `marked invalid: ${head ? head.trim() + ' / ' : ''}${label.replace(/\\s+/g, ' ').trim()}`; })"""


def consent_left(page) -> list[str]:
    """The step's consent, terms or signature boxes that are not ticked (their labels), for any form."""
    boxes = page.evaluate("""() => [...document.querySelectorAll('input[type=checkbox]')].filter((b) => !b.checked && b.getClientRects().length).map((b) => {
      const l = (b.labels && b.labels[0]) || b.closest('label') || b.closest('[data-automation-id="formField"], fieldset, div');
      return (l ? l.innerText : '').replace(/\\s+/g, ' ').trim().slice(0, 160); })""")
    return [b for b in boxes if CONSENT.search(b)]


def cmd_next(args) -> int:
    with attached() as (_browser, context, _worker, _s):
        page = form_page(context)
        before = step_name(page)
        button = page.locator('[data-automation-id="pageFooterNextButton"], button').filter(has_text=re.compile(r"^\s*(save and continue|continue|next)\s*$", re.I)).first
        if not button.count():
            print(f"no Save and Continue on step {before}: stopped")
            return 1
        name = " ".join(button.inner_text().split())
        if NEVER.search(name) or not NEXT_OK.match(name):
            print(f"refused to press {name!r}: only Save and Continue or Next")
            return 1
        left = consent_left(page)
        if left:
            print(f"STOPPED on {before}: these need your own tick, and are never ticked here:")
            for b in left:
                print(f"  - {b}")
            return 2
        print(f"pressing: {name} (on {before})")
        button.click()
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            time.sleep(1)
            # the page's own errors only: an upload's "Successfully Uploaded!" is a role=alert too, naming the file
            errors = page.locator('[data-automation-id="errorMessage"], [data-automation-id="errorBanner"]').all_inner_texts()
            errors = [" ".join(e.split()) for e in errors if e.strip()] + page.evaluate(INVALID)
            now = step_name(page)
            if now != before and now != "?":
                print(f"now on step: {now}")
                return 0
            if errors:
                print(f"the page refused to go on from {before}:")
                for e in errors[:20]:
                    print(f"  - {e[:200]}")
                return 1
        print(f"no new step after 60s (still {step_name(page)})")
        return 1


def cmd_refresh(args) -> int:
    if args.server:  # this checkout's server code too: the dev page started again on the same copy of your data
        s = live_session.load()
        live_session.stop_pid(s.dev_pid)
        if args.fresh_data:  # the window stays open: only the dev page's copy changes
            live_session.copy_data()
        s.dev_pid =live_session.start_dev(s.dev_port, online=args.online)
        live_session.save(s)
        print(f"dev page restarted (pid {s.dev_pid})")
    with attached() as (browser, context, worker, s):
        print(developer_mode(browser, s))  # else the reload below leaves the unpacked extension disabled
        live_session.copy_extension()
        with contextlib.suppress(Exception):  # the worker goes away as it reloads
            worker.evaluate("() => chrome.runtime.reload()")
        time.sleep(2)
        worker = real_chrome.extension_worker(context)
        pair(worker, s)
        version = worker.evaluate("() => chrome.runtime.getManifest().version")
        print(f"extension reloaded from this checkout (version {version})")
        if args.reload:
            page = form_page(context)
            page.reload(wait_until="domcontentloaded")
            page.wait_for_selector(FLOW, timeout=60000)
            print(f"form reloaded, on step {step_name(page)}")
    return 0


def cmd_structure(args) -> int:
    """The step's structure (structure.js) with every value of yours that the scan holds masked too, into the private
    folder: the start of a fixture, checked by eye before any of it goes into a repo."""
    with attached() as (browser, context, worker, s):
        page = form_page(context)
        panel = panel_for(browser, worker, s.extension_id, page, s.devtools_port)
        tab = panel_state(panel)["tab"]
        got = panel.evaluate("(tabId) => chrome.runtime.sendMessage({type: 'structure', tabId})", tab) or {}
        items = analyze(panel, tab).get("items") or []
        text = live_report.mask(got.get("text") or "", live_report.secrets(items, args.mask or []))
        out = live_session.home() / "structures" / f"{args.name}.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"saved {len(text)} characters to {out}")
    return 0


def cmd_panel(args) -> int:
    """The side panel's whole text, every value the scan holds masked."""
    with attached() as (browser, context, worker, s):
        page = form_page(context)
        panel = panel_for(browser, worker, s.extension_id, page, s.devtools_port)
        panel.evaluate("() => document.querySelectorAll('details').forEach((d) => { d.open = true; })")
        text = panel.evaluate("() => document.body.innerText")
        items = analyze(panel, panel_state(panel)["tab"]).get("items") or []
        print(live_report.mask(text, live_report.secrets(items)))
    return 0


def cmd_stop(args) -> int:
    s = live_session.load()
    if not s:
        print("nothing was started")
        return 0
    for what, pid in (("Chrome", s.chrome_pid), ("dev page", s.dev_pid)):
        print(f"{what} (pid {pid}): {'stopped' if live_session.stop_pid(pid) else 'was not running'}")
    (live_session.home() / "session.json").unlink(missing_ok=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start", help="the dev page and the window; waits for your sign-in")
    p.add_argument("url")
    p.add_argument("--port", type=int, default=live_session.DEV_PORT)
    p.add_argument("--online", action="store_true", help="let the dev page reach cloud models (its model order)")
    p.add_argument("--fresh-data", action="store_true", help="copy your data again first")
    p.set_defaults(func=cmd_start)
    for name, func, text in (("fill", cmd_fill, "press the panel's buttons, then report"),
                             ("report", cmd_report, "the report, pressing nothing")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--only", default="", help="verdicts to list, comma-separated (wrong,empty,needs-you)")
        p.add_argument("--reveal", action="store_true", help="print a wrong row's two values (your console only)")
        p.add_argument("--use", action="append", help="fill: press Use on the row of this question first (repeatable)")
        p.add_argument("--suggest", action="store_true", help="fill: press the card's Just this form, wait for drafts")
        p.set_defaults(func=func)
    live_presses.register(sub)
    sub.add_parser("enter", help="after a sign-in in the open window: into the application's steps").set_defaults(
        func=cmd_enter)
    sub.add_parser("next", help="the page's Save and Continue, never Submit").set_defaults(func=cmd_next)
    p = sub.add_parser("refresh", help="load this checkout's extension into the window")
    p.add_argument("--reload", action="store_true", help="reload the form's page too")
    p.add_argument("--server", action="store_true", help="restart the dev page on this checkout's code too")
    p.add_argument("--online", action="store_true", help="with --server: let it reach cloud models")
    p.add_argument("--fresh-data", action="store_true", help="with --server: copy your data again first")
    p.set_defaults(func=cmd_refresh)
    p = sub.add_parser("structure", help="save the step's structure, values masked, in the private folder")
    p.add_argument("name")
    p.add_argument("--mask", action="append", help="more words to mask (an employer's name)")
    p.set_defaults(func=cmd_structure)
    sub.add_parser("panel", help="the side panel's text, values masked").set_defaults(func=cmd_panel)
    live_probe.register(sub)
    sub.add_parser("status", help="whether the extension's worker runs, and why not").set_defaults(func=cmd_status)
    sub.add_parser("stop", help="end what start started").set_defaults(func=cmd_stop)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
