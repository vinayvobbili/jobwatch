"""live_form.py trash: the page's own Delete of one EMPTY entry the person agreed to take out (a blank Certification
entry the form's list has nothing for). An entry holding anything is left alone."""

# ruff: noqa: E501  (JS source)
from __future__ import annotations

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


def cmd_trash(args) -> int:
    """By the start of its section's name and its number."""
    import live_form  # the session's window; imported here, as live_form imports this module

    with live_form.attached(need_worker=False) as (_browser, context, _worker, _s):
        print(live_form.form_page(context).evaluate(TRASH, [args.label, args.n]))
    return 0


def register(sub) -> None:
    p = sub.add_parser("trash", help="the page's Delete of one empty entry you agreed to take out")
    p.add_argument("label", help="the start of the section's name (Professional Certifications)")
    p.add_argument("n", type=int)
    p.set_defaults(func=cmd_trash)
