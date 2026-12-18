"""The live form check's probes (live_form.py look, listprobe, searchprobe, searchtry): what the form tab shows and what
its lists hold, read straight from the page so a fix starts from the real markup. They print an employer's wording,
never a value, and pick nothing."""

from __future__ import annotations

import json
from pathlib import Path

LOOK = """() => { const t = (e) => (e.innerText || e.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim().slice(0, 90)
    .replace(/[\\w.+-]+@[\\w-]+\\.[\\w.]+/g, '‹email›');
  const on = (e) => e.getClientRects().length > 0;
  return { url: location.pathname, headings: [...document.querySelectorAll('h1, h2, h3, h4, [role=heading]')].filter(on).map(t).filter(Boolean),
    buttons: [...document.querySelectorAll('button, [role=button], a[data-automation-id]')].filter(on).map((b) => `${b.getAttribute('data-automation-id') || b.tagName.toLowerCase()}: ${t(b)}`),
    fields: document.querySelectorAll('input:not([type=hidden]), textarea, select').length }; }"""

LIST_PROBE = """async ([label, nth]) => {
  const buttons = [...document.querySelectorAll('[data-automation-id^="formField"] button[aria-haspopup="listbox"]')]
    .filter((b) => (b.getAttribute('aria-label') || '').toLowerCase().startsWith(label.toLowerCase()));
  const b = buttons[nth];
  if (!b) return { error: `no dropdown named ${label} #${nth} (of ${buttons.length})` };
  b.scrollIntoView({ block: 'center' });
  b.click();
  const out = [];
  for (const ms of [300, 1500]) {
    await new Promise((r) => setTimeout(r, ms));
    const box = document.getElementById(b.getAttribute('aria-controls') || '') || document.querySelector('[role="listbox"]');
    const opts = box ? [...box.querySelectorAll('[role="option"]')] : [];
    out.push({ after: ms, controls: b.getAttribute('aria-controls'), expanded: b.getAttribute('aria-expanded'),
      listbox: box ? `${box.tagName} ${box.getAttribute('data-automation-id') || ''} ${box.className.toString().slice(0, 60)}` : null,
      options: opts.length, texts: opts.slice(0, 60).map((o) => o.textContent.replace(/\\s+/g, ' ').trim()),
      scroll: box ? [box.scrollHeight, box.clientHeight] : null });
  }
  b.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', keyCode: 27, bubbles: true }));
  return out; }"""

QUESTIONS = """() => [...document.querySelectorAll('[data-automation-id^="formField"]')].filter((f) => f.getClientRects().length)
  .map((f) => (f.querySelector('legend, label')?.innerText || '').replace(/\\s+/g, ' ').trim()).filter(Boolean)"""

SEARCH_OPTIONS ="""() => [...document.querySelectorAll('[data-automation-id="promptOption"], [data-automation-id="promptLeafNode"], [role="option"]')]
  .filter((n) => n.getClientRects().length && !n.closest('[data-automation-id="selectedItem"]'))
  .map((n) => `${n.getAttribute('data-automation-id') || n.getAttribute('role')}: ${n.textContent.replace(/\\s+/g, ' ').trim().slice(0, 90)}`)"""

WHOLE_LIST = """async () => {
  const opts = () => [...document.querySelectorAll('[data-automation-id="promptOption"]')]
    .filter((n) => n.getClientRects().length && !n.closest('[data-automation-id="selectedItem"]'));
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  await wait(1500);
  const seen = new Set();
  const first = opts()[0];
  let pane = first && first.parentElement;
  while (pane && !(pane.scrollHeight > pane.clientHeight + 4)) pane = pane.parentElement;
  for (let i = 0; i < 200; i++) {
    const before = seen.size;
    opts().forEach((n) => seen.add(n.textContent.replace(/\\s+/g, ' ').trim()));
    if (!pane) break;
    pane.scrollTop += Math.max(60, pane.clientHeight - 40);
    await wait(250);
    if (seen.size === before && pane.scrollTop + pane.clientHeight >= pane.scrollHeight - 2) break;
  }
  return [...seen]; }"""

SEARCH_TRY = """async ([field, nth, text]) => {
  const boxes = [...document.querySelectorAll(`[data-automation-id="formField-${field}"] [data-automation-id="multiSelectContainer"] input`)];
  if (!boxes[nth]) return { error: `no box ${nth} of ${boxes.length}` };
  const t0 = Date.now();
  const r = await globalThis.JWWorkday.search(boxes[nth], text);
  return { ...r, choices: (r.choices || []).length, first: (r.choices || []).slice(0, 5), ms: Date.now() - t0 }; }"""


def _form():
    import live_form  # the session's window; imported here, as live_form imports this module
    return live_form.attached, live_form.form_page


def cmd_look(args) -> int:
    """Where the form tab is: its headings and buttons (an employer's wording, never a value), pressing nothing."""
    attached, form_page = _form()
    with attached() as (_browser, context, _worker, _s):
        got = form_page(context).evaluate(LOOK)
        print(f"path: {got['url']}\nfields: {got['fields']}")
        for h in got["headings"]:
            print(f"heading: {h}")
        for b in got["buttons"][:60]:
            print(f"button: {b}")
    return 0


def cmd_questions(args) -> int:
    """Each field's question in full, as its label or legend says it (the report cuts them short), pressing nothing."""
    attached, form_page = _form()
    with attached() as (_browser, context, _worker, _s):
        for i, q in enumerate(form_page(context).evaluate(QUESTIONS), 1):
            print(f"{i}. {q}")
    return 0


def cmd_details(args) -> int:
    """Which of your applicant details jobwatch holds for the form (their names only, never a value): why a question
    has nothing to fill it with."""
    import live_form

    attached, form_page = _form()
    with attached(need_worker=False) as (_browser, context, _worker, _s):
        url = form_page(context).url
    held = (live_form.context(url).get("applicant") or {})
    print("set:", ", ".join(sorted(k for k, v in held.items() if v not in ("", None, [], {}))) or "nothing")
    print("empty:", ", ".join(sorted(k for k, v in held.items() if v in ("", None, [], {}))) or "nothing")
    for key in args.show or ():  # your console only, as report --reveal
        print(f"{key}: {held.get(key)!r}")
    return 0


HIDDEN = {"value", "current", "listed", "earlier", "matched", "kept", "pick"}  # what could hold a value of yours


def cmd_row(args) -> int:
    """The extension's plan row of each question starting so (its key, source, note, choices), never its value: why a
    row has nothing to fill."""
    import live_form

    with live_form.attached() as (browser, context, worker, s):
        panel = live_form.panel_for(browser, worker, s.extension_id, live_form.form_page(context), s.devtools_port)
        for it in live_form.analyze(panel, live_form.panel_state(panel)["tab"]).get("items") or []:
            if str(it.get("question", "")).lower().startswith(args.question.lower()):
                print(json.dumps({k: v for k, v in it.items() if k not in HIDDEN}, indent=1))
    return 0


def cmd_listprobe(args) -> int:
    """Open one of the step's dropdowns (by the start of its name; the nth of them) and print its list as the page draws
    it, then close it: what a scan has to read from. Picks nothing."""
    attached, form_page = _form()
    with attached() as (_browser, context, _worker, _s):
        print(json.dumps(form_page(context).evaluate(LIST_PROBE, [args.label, args.nth]), indent=1))
    return 0


def cmd_searchprobe(args) -> int:
    """Type `text` into the nth empty search box of a field (by the page's field id, formField-<field>) with real key
    presses, press Enter, print what the page lists, then empty the box and close the list. Picks nothing."""
    attached, form_page = _form()
    with attached() as (_browser, context, _worker, _s):
        page = form_page(context)
        boxes = page.locator(f'[data-automation-id="formField-{args.field}"] [data-automation-id="multiSelectContainer"] input')
        print(f"{boxes.count()} search boxes in formField-{args.field}")
        box = boxes.nth(args.nth)
        box.scroll_into_view_if_needed()
        box.click()
        box.press_sequentially(args.text, delay=60)
        box.press("Enter")
        for ms in (800, 2500):
            page.wait_for_timeout(ms)
            print(f"after {ms} ms:", *(page.evaluate(SEARCH_OPTIONS)[:args.limit] or ["nothing listed"]), sep="\n  ")
        box.fill("")
        box.press("Escape")
    return 0


def cmd_wholelist(args) -> int:
    """Open the nth search box of a field (formField-<field>) without typing and scroll its list to the end: every entry
    the list holds, one per line (a long list draws only the rows in view). Picks nothing; closes the list."""
    attached, form_page = _form()
    with attached() as (_browser, context, _worker, _s):
        page = form_page(context)
        box = page.locator(f'[data-automation-id="formField-{args.field}"] [data-automation-id="multiSelectContainer"] input').nth(args.nth)
        box.scroll_into_view_if_needed()
        box.click()
        got = page.evaluate(WHOLE_LIST)
        print(f"{len(got)} entries", *got, sep="\n  ")
        box.press("Escape")
    return 0


def cmd_searchtry(args) -> int:
    """The extension's own search (workday.js, loaded into the page) on the nth search box of a field, for `text`, which
    should be no entry's whole name: prints what it gives back (the entries it saw, or why none), picking nothing."""
    source = (Path(__file__).resolve().parents[1] / "workday.js").read_text(encoding="utf-8")
    attached, form_page = _form()
    with attached() as (_browser, context, _worker, _s):
        page = form_page(context)
        page.evaluate(f"() => {{ {source} }}")
        print(json.dumps(page.evaluate(SEARCH_TRY, [args.field, args.nth, args.text]), indent=1))
    return 0


def register(sub) -> None:
    """Add the probes to live_form.py's commands."""
    sub.add_parser("look", help="the form tab's headings and buttons, pressing nothing").set_defaults(func=cmd_look)
    p = sub.add_parser("row", help="the plan row of a question, never its value")
    p.add_argument("question", help="the start of the question")
    p.set_defaults(func=cmd_row)
    p = sub.add_parser("details",help="which applicant details jobwatch holds (names only)")
    p.add_argument("--show", action="append", help="print this one detail's value (your console only; repeatable)")
    p.set_defaults(func=cmd_details)
    sub.add_parser("questions",help="each field's question in full, pressing nothing").set_defaults(func=cmd_questions)
    p = sub.add_parser("listprobe",help="open a dropdown, print its list as drawn, close it")
    p.add_argument("label", help="the start of the dropdown's name (Degree)")
    p.add_argument("nth", type=int, nargs="?", default=0)
    p.set_defaults(func=cmd_listprobe)
    p = sub.add_parser("searchprobe", help="type into a search box, print its list, empty it again")
    p.add_argument("field", help="the page's field id after formField- (certification, fieldOfStudy, school)")
    p.add_argument("text")
    p.add_argument("nth", type=int, nargs="?", default=0)
    p.add_argument("--limit", type=int, default=40, help="lines of the list to print (a whole list: 1000)")
    p.set_defaults(func=cmd_searchprobe)
    p = sub.add_parser("wholelist", help="every entry of a search box's list, scrolled to the end, picking nothing")
    p.add_argument("field")
    p.add_argument("nth", type=int, nargs="?", default=0)
    p.set_defaults(func=cmd_wholelist)
    p = sub.add_parser("searchtry", help="the extension's own search on a box, for a text that is no entry's name")
    p.add_argument("field")
    p.add_argument("text")
    p.add_argument("nth", type=int, nargs="?", default=0)
    p.set_defaults(func=cmd_searchtry)
