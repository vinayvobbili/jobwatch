"""Screenshots of the green and orange "Check" tags on a demo form, to look at where they sit.

    python chrome-extension/tools/tag_shots.py --out DIR [--dark]

Chromium with the extension in a throwaway profile (see harness.py) opens demo/suggest.html, and page.js marks a long
essay, a one-line answer, a radio group, checkboxes and a select (added here: the demo form has none) as suggested, at
a wide and a narrow window. Prints each tag's box. Made-up data only.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import harness

WIDTHS = (1200, 700, 390)
SENTENCE = "At Globex I ran the release pipeline and the on-call rotation, and I would bring both to Initech."
ESSAY = " ".join(f"({i}) {SENTENCE}" for i in range(1, 13))
ANSWERS = {"Desired salary": "180000", "Why Initech?": ESSAY,
           "Which have you run? Select all that apply.": "On-call rotations.",
           "Which way of working suits you best?": "Remote", "How many years have you run production systems?": "8",
           "Notice period": "Two weeks"}
ADD_SELECT = """() => { const d = document.createElement('div'); d.className = 'ashby-application-form-field-entry';
  d.innerHTML = '<label class="ashby-application-form-question-title" for="notice">Notice period</label>'
    + '<select id="notice" style="width:100%;font:inherit;padding:8px">'
    + '<option value="">Select</option><option value="2">Two weeks</option></select>';
  document.querySelector('[type=submit]').before(d); }"""
MARK = """async ([tab, answers]) => {
  await chrome.scripting.executeScript({ target: { tabId: tab }, files: ['logic.js', 'page.js'] });
  const [res] = await chrome.scripting.executeScript({ target: { tabId: tab }, args: [answers], func: async (a) => {
    const fields = (await JWPage.scan()).fields.filter((f) => f.question in a);
    return JWPage.fill(fields.map((f) => {
      // an essay quotes no fact
      const draft = { source: 'draft', fact: f.kind === 'textarea' ? '' : 'ran the on-call rotation' };
      return { id: f.id, kind: f.kind, value: a[f.question],
        suggest: { fact: draft.fact, tone: JW.markTone(draft), essay: f.kind === 'textarea',
          cites: draft.fact ? [{ kind: 'resume' }, { kind: 'story', id: 'on-call' }] : [] } };
    }));
  } });
  return res.result;
}"""
TAGS = ("async (tab) => (await chrome.scripting.executeScript("
        "{ target: { tabId: tab }, func: () => JWPage.tags() }))[0].result")


# the demo form has no dark theme: an employer's dark page, to see the tags and outlines on one
DARK = """:root{color-scheme:dark}body,.top,form,input,textarea,select,._yesno_ button,.drop-zone{
  background:#12151c!important;color:#e6edf3!important;border-color:#3d4656!important}"""


def capture(out_dir: Path, dark: bool = False) -> list[Path]:
    from playwright.sync_api import sync_playwright

    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    with sync_playwright() as pw, harness.demo_stack(pw) as stack:
        url = stack.url("jobs.ashbyhq.com", "/initech/5d1a/application")
        form = stack.context.new_page()
        form.set_viewport_size({"width": WIDTHS[0], "height": 900})
        if dark:
            form.emulate_media(color_scheme="dark")
        form.goto(url)
        form.evaluate(ADD_SELECT)
        if dark:
            form.add_style_tag(content=DARK)
        ext = stack.extension_page()
        tab = harness.tab_id_for(ext, url)
        print(ext.evaluate(MARK, [tab, ANSWERS]))
        form.bring_to_front()

        def shoot(name: str) -> None:
            form.wait_for_timeout(300)
            written.append(out_dir / f"{name}.png")
            form.screenshot(path=str(written[-1]), full_page=name.startswith("full"))

        for width in WIDTHS:
            form.set_viewport_size({"width": width, "height": 900})
            shoot(f"full-{width}")
            for tag in ext.evaluate(TAGS, tab):
                print(width, {k: round(tag[k]) for k in ("left", "top", "right", "bottom")}, tag["tone"])
        # the essay scrolled inside its box and the page scrolled, then a tag opened by the pointer
        form.locator("#why").evaluate("(e) => { e.scrollTop = e.scrollHeight; e.scrollIntoView({ block: 'center' }); }")
        shoot("scrolled-390")
        why = form.locator("#why").bounding_box()
        near = min(ext.evaluate(TAGS, tab), key=lambda t: abs(t["top"] - why["y"]))
        form.mouse.move(near["right"] - 8, (near["top"] + near["bottom"]) / 2)
        shoot("hover-390")
        # and a green one (it quotes its fact) at the wide size
        form.mouse.move(2, 2)
        form.set_viewport_size({"width": WIDTHS[0], "height": 900})
        form.locator("#notice").evaluate("(e) => e.scrollIntoView({ block: 'center' })")
        form.wait_for_timeout(300)
        green = next(t for t in reversed(ext.evaluate(TAGS, tab)) if t["tone"] == "green")
        form.mouse.move((green["left"] + green["right"]) / 2, (green["top"] + green["bottom"]) / 2)
        shoot("hover-green")
        # the salary's tag opened: its popover goes over the tags below it
        form.mouse.move(2, 2)
        form.locator("#why").evaluate("(e) => window.scrollTo(0, e.getBoundingClientRect().top + scrollY - 300)")
        form.wait_for_timeout(300)
        above = min((t for t in ext.evaluate(TAGS, tab) if t["top"] > 0), key=lambda t: t["top"])
        form.mouse.move((above["left"] + above["right"]) / 2, (above["top"] + above["bottom"]) / 2)
        shoot("hover-over-next")
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dark", action="store_true", help="on a dark page")
    args = parser.parse_args()
    for path in capture(args.out, args.dark):
        print(path)


if __name__ == "__main__":
    main()
