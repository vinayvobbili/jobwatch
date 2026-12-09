"""Look at the demo's page while writing a scene: do a few steps, take a picture after each, and list what is there to
click.

    python scripts/videos/probe.py OUT --demo more applied "click:.card >> text=Details" list shot wheel:400
    python scripts/videos/probe.py OUT --demo empty today list

The first word is the tab to open; then steps: `click:SELECTOR` (Playwright's selectors), `to:SELECTOR` (scroll to
it), `wheel:PIXELS`, `press:KEY`, `fill:SELECTOR=TEXT`, `list` (buttons, headings, fields and section ids in view, or in
the open dialog) and `shot` (a picture; one is also taken at the end). The same made-up demo and window as the videos.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from common import VIEW, demo_running

LIST_JS = """() => {
  const dialogs = [...document.querySelectorAll('[role=dialog], dialog[open], #dialog')].filter((e) => e.offsetWidth);
  const root = dialogs.length ? dialogs[dialogs.length - 1] : document.body;
  const seen = [], out = [];
  const pick = 'button, [role=tab], h1, h2, h3, h4, summary, input, textarea, select, [id^=set-]';
  for (const e of root.querySelectorAll(pick)) {
    const r = e.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const text = (e.placeholder || e.getAttribute('aria-label') || e.innerText || '').trim().replace(/\\s+/g, ' ');
    const line = `${e.tagName.toLowerCase()}${e.id ? '#' + e.id : ''} ${text.slice(0, 60)}`;
    if (seen.includes(line)) continue;
    seen.push(line);
    out.push(`${r.top >= 0 && r.bottom <= innerHeight ? ' ' : '~'} ${line}`);
  }
  return out.join('\\n');
}"""


def parse(step: str) -> tuple[str, str]:
    """("click", "text=Details") from "click:text=Details"; ("list", "") from "list"."""
    verb, _, rest = step.partition(":")
    if verb not in {"click", "to", "wheel", "press", "fill", "list", "shot"}:
        raise SystemExit(f"no such step: {step}")
    return verb, rest


def run(page, steps: list[str], out: Path) -> None:
    count = 0

    def shot() -> None:
        nonlocal count
        count += 1
        path = out / f"{count:02d}.png"
        page.screenshot(path=str(path))
        print(path)

    for verb, rest in map(parse, steps):
        if verb == "click":
            page.locator(rest).first.click(timeout=8000)
        elif verb == "to":
            page.locator(rest).first.scroll_into_view_if_needed(timeout=8000)
        elif verb == "wheel":
            page.mouse.move(768, 500)
            page.mouse.wheel(0, float(rest))
        elif verb == "press":
            page.keyboard.press(rest)
        elif verb == "fill":
            selector, _, text = rest.rpartition("=")
            page.locator(selector).first.fill(text, timeout=8000)
        elif verb == "list":
            print(page.evaluate(LIST_JS))
        else:
            shot()
        page.wait_for_timeout(700)
    shot()


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("tab", help='a tab, such as "today" or "settings/ai"')
    ap.add_argument("steps", nargs="*")
    ap.add_argument("--demo", choices=["plain", "more", "empty"], default="more")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    with demo_running(more=args.demo == "more", empty=args.demo == "empty") as demo:
        context = demo.browser.new_context(**VIEW)
        page = context.new_page()
        page.goto(f"{demo.url}#{args.tab}")
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(1500)
        run(page, args.steps, args.out)
        context.close()


if __name__ == "__main__":
    main()
