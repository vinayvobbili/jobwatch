"""live_form.py's page presses besides Save and Continue: `trash`, the page's own Delete of one EMPTY entry the person
agreed to take out (a blank Certification entry the form's list has nothing for; an entry holding anything is left
alone), `unpick`, which takes a wrong pick jobwatch made out of a search box, and `back`, the page's Back button, a step
at a time (never Submit)."""

# ruff: noqa: E501  (JS source)
from __future__ import annotations

import time

TRASH = """([label, n]) => {
  const groups = [...document.querySelectorAll('[role="group"][aria-labelledby]')]
    .filter((g) => g.getAttribute('aria-labelledby').toLowerCase().startsWith(label.toLowerCase().replace(/\\s+/g, '-'))
      && g.getAttribute('aria-labelledby').endsWith(`-${n}-panel`));
  if (groups.length !== 1) return `no single entry ${label} ${n} (${groups.length} found)`;
  const g = groups[0];
  const held = [...g.querySelectorAll('input:not([type=hidden]):not([type=file]), textarea')]
    .filter((b) => b.type !== 'checkbox' && b.value.trim() && !/^(mm|yyyy|dd)$/i.test(b.value.trim()));
  if (held.length || g.querySelector('[data-automation-id="selectedItem"]')) return 'the entry holds something: left alone';
  const del = [...g.querySelectorAll('button')].find((b) => b.textContent.trim() === 'Delete');
  if (!del) return 'no Delete button in it';
  del.click();
  return 'deleted'; }"""

UNPICK = """([label, n, start]) => {
  const groups = [...document.querySelectorAll('[role="group"][aria-labelledby]')]
    .filter((g) => g.getAttribute('aria-labelledby').toLowerCase().startsWith(label.toLowerCase().replace(/\\s+/g, '-'))
      && g.getAttribute('aria-labelledby').endsWith(`-${n}-panel`));
  if (groups.length !== 1) return `no single entry ${label} ${n} (${groups.length} found)`;
  const pills = [...groups[0].querySelectorAll('[data-automation-id="selectedItem"]')]
    .filter((p) => p.textContent.replace(/\\s+/g, ' ').trim().toLowerCase().startsWith(start.toLowerCase()));
  if (pills.length !== 1) return `no single chosen entry starting "${start}" (${pills.length} found)`;
  const x = pills[0].querySelector('[data-automation-id="DELETE_charm"], [aria-label*="delete" i], [aria-label*="remove" i]');
  if (!x) return 'the chosen entry has no remove button';
  ['mousedown', 'mouseup'].forEach((t) => x.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, view: window })));
  x.click();
  return 'removed'; }"""

BACK = '[data-automation-id="pageFooterBackButton"]'


def cmd_unpick(args) -> int:
    """Take a wrong pick jobwatch made out of one entry's search box: the chosen entry whose text starts with `start`,
    by its own remove button."""
    import live_form

    with live_form.attached(need_worker=False) as (_browser, context, _worker, _s):
        print(live_form.form_page(context).evaluate(UNPICK, [args.label, args.n, args.start]))
    return 0


def cmd_trash(args) -> int:
    """By the start of its section's name and its number."""
    import live_form  # the session's window; imported here, as live_form imports this module

    with live_form.attached(need_worker=False) as (_browser, context, _worker, _s):
        print(live_form.form_page(context).evaluate(TRASH, [args.label, args.n]))
    return 0


def cmd_back(args) -> int:
    """The page's Back, until the step's name starts with `to` (My Experience): a button that says only "Back"."""
    import live_form

    with live_form.attached(need_worker=False) as (_browser, context, _worker, _s):
        page = live_form.form_page(context)
        for _ in range(6):
            now = live_form.step_name(page)
            if args.to.lower() in now.lower():
                print(f"on step: {now}")
                return 0
            button = page.locator(BACK)
            if not button.count() or " ".join(button.first.inner_text().split()).lower() != "back":
                print(f"no Back button on {now}: stopped")
                return 1
            print(f"pressing: Back (on {now})")
            button.first.click()
            deadline = time.monotonic() + 60
            while live_form.step_name(page) in (now, "?") and time.monotonic() < deadline:
                time.sleep(1)
        print(f"never reached {args.to} (now on {live_form.step_name(page)})")
        return 1


def register(sub) -> None:
    p = sub.add_parser("trash", help="the page's Delete of one empty entry you agreed to take out")
    p.add_argument("label", help="the start of the section's name (Professional Certifications)")
    p.add_argument("n", type=int)
    p.set_defaults(func=cmd_trash)
    p = sub.add_parser("unpick", help="take a wrong pick jobwatch made out of one entry's search box")
    p.add_argument("label", help="the start of the section's name (Professional Certifications)")
    p.add_argument("n", type=int)
    p.add_argument("start", help="the start of the chosen entry's text")
    p.set_defaults(func=cmd_unpick)
    p = sub.add_parser("back", help="the page's Back, a step at a time, to a step by name")
    p.add_argument("to", help="the step's name (My Experience)")
    p.set_defaults(func=cmd_back)
