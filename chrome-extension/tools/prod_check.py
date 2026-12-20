# ruff: noqa: E501  (long selectors and page scripts)
"""Drive a packed extension against the person's own running jobwatch and a real application form, never submitting.

    .venv/bin/python chrome-extension/tools/prod_check.py <unpacked-extension-dir> <form-url> <out-dir> [--server URL] [--show]

The extension in <unpacked-extension-dir> (a zip from dist/, unzipped by you) is loaded into Chromium with host
access (a toolbar click can't be automated), paired with the jobwatch at --server (default
http://jobwatch.localhost:8765) using the token file in ~/.local/share/jobwatch (the token is never printed), and its side
panel is opened beside the form's tab. Then: Fill, the cover letter row's Draft and Attach as a PDF, and Back to the
form, with a screenshot and the panel's text after each step into <out-dir>, the time each took, and every console
error of the extension. The Submit button is never pressed. The form's job must already be tracked in that jobwatch.
"""

from __future__ import annotations

import argparse
import contextlib
import shutil
import sys
import tempfile
import time
from pathlib import Path

import harness
from harness import Stack, browser_with_extension, tab_id_for

DEFAULT_SERVER = "http://jobwatch.localhost:8765"
# what the form holds, a line per control: text boxes' values, ticked choices, list picks and attached files
FORM_STATE = """() => [...document.querySelectorAll('input, textarea, select')].flatMap((e) => {
  const name = e.name || e.id || e.type;
  if (e.type === 'hidden') return [];
  if (e.type === 'file') return e.files.length ? [`${name} = file ${[...e.files].map((f) => f.name)}`] : [];
  if (e.type === 'radio' || e.type === 'checkbox') return e.checked ? [`${name} = ticked ${e.value.slice(0, 60)}`] : [];
  if (e.tagName === 'SELECT') return e.value ? [`${name} = ${e.selectedOptions[0].textContent.trim().slice(0, 60)}`] : [];
  return e.value ? [`${name} = ${e.value.slice(0, 60)}`] : []; })"""


def served_token(state_dir: Path) -> str:
    """The extension token, read from the file jobwatch keeps beside its history. Returned, never printed."""
    return (state_dir / "extension-token").read_text().strip()


def panel_text(panel) -> str:
    panel.evaluate("() => document.querySelectorAll('details.tier').forEach((d) => { d.open = true; })")
    return " ".join(panel.inner_text("body").split())


def shot(page, out: Path, name: str, selector: str | None = None) -> None:
    target = page.locator(selector).first if selector else page
    target.screenshot(path=str(out / f"{name}.png"))


class Timer:
    def __init__(self) -> None:
        self.start = time.time()

    def lap(self) -> float:
        return round(time.time() - self.start, 1)


def run(ext_dir: Path, url: str, out: Path, server: str, show: bool, draft_wait: float = 300, fill_only: bool = False,
        values: bool = False) -> int:
    from playwright.sync_api import sync_playwright

    out.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(ext_dir, Path(tmp) / "ext")
        with browser_with_extension(pw, headless=not show, map_hosts=False, ext_source=Path(tmp) / "ext") as (ctx, ext_id):
            stack = Stack(api_url=server, site_port=0, tls_port=0, server=None, context=ctx, extension_id=ext_id)
            settings = ctx.new_page()
            settings.goto(f"chrome-extension://{ext_id}/options.html")
            settings.evaluate("(s) => chrome.storage.local.set({settings: s})",
                              {"serverUrl": server, "token": served_token(Path.home() / ".local/share/jobwatch")})
            settings.close()
            ctx.on("console", lambda m: errors.append(f"console {m.type}: {m.text}") if m.type == "error" else None)
            form = ctx.new_page()
            form.set_viewport_size({"width": 1300, "height": 1400})
            form.goto(url, wait_until="load", timeout=60000)
            with contextlib.suppress(Exception):  # some forms' pages never go quiet: take them as they are
                form.wait_for_load_state("networkidle", timeout=15000)
            panel = stack.extension_page("sidepanel.html")
            panel.on("console", lambda m: errors.append(f"panel {m.type}: {m.text}") if m.type == "error" else None)
            panel.on("pageerror", lambda e: errors.append(f"panel pageerror: {e}"))
            panel.goto(f"chrome-extension://{ext_id}/sidepanel.html?tab={tab_id_for(panel, form.url)}")
            panel.set_viewport_size({"width": 520, "height": 1400})
            brand = panel.evaluate("""() => { const b = document.querySelector('.brand'), w = b.querySelector('b');
                return {text: b.textContent, brand: getComputedStyle(b).color, watch: getComputedStyle(w).color}; }""")
            print("wordmark:", brand)
            shot(panel, out, "1-wordmark", ".brand")
            t = Timer()
            try:
                harness.press_fill_this_application(panel, timeout=60000)  # reads the form and fills in one press
            except Exception:  # no form here (a sign-in wall): say what the panel and the page show
                print("no form read; panel says:", panel_text(panel)[:1500])
                shot(panel, out, "2-no-form")
                form.screenshot(path=str(out / "2-page.png"), full_page=True)
                print("console errors:", errors or "none")
                return 1
            print(f"scan and fill {t.lap()}s")
            print("after scan:", panel_text(panel)[:2500])
            shot(panel, out, "2-scanned")
            t = Timer()
            harness.press_fill(panel, timeout=90000)  # only what the press left (an older extension: everything)
            print(f"fill {t.lap()}s; toast:", panel.inner_text("#toast") if panel.locator("#toast").count() else "")
            form.wait_for_timeout(2000)
            print("after fill:", panel_text(panel)[:None if values else 2500])
            shot(panel, out, "3-filled")
            form.screenshot(path=str(out / "3-form-filled.png"), full_page=True)
            if values:  # for a made-up profile: everything the form holds now
                print("form state:", *form.evaluate(FORM_STATE), sep="\n  ")
            if fill_only:  # no personal values printed, no cover letter: just which Yes/No buttons are pressed
                print("pressed:", form.evaluate("""() => [...document.querySelectorAll('button[aria-pressed="true"]')].map(
                    (b) => b.textContent.trim() + ' <- ' + (b.closest('[data-field-path]') || b.parentElement).textContent.slice(0, 70))"""))
                print("console errors:", errors or "none")
                return 0
            print("form values:", form.evaluate("""() => [...document.querySelectorAll('input,textarea')].filter(
                (i) => i.type !== 'file' && i.value).map((i) => (i.name || i.id) + '=' + i.value.slice(0, 40))"""))
            print("form files:", form.evaluate("""() => [...document.querySelectorAll('input[type=file]')].map(
                (i) => [i.name || i.id, [...i.files].map((f) => f.name)])"""))
            panel.locator("#row-cover").click()
            t = Timer()
            try:
                panel.wait_for_selector("#cover-text", timeout=int(draft_wait * 1000))
            except Exception:  # the draft did not come: say what the panel shows instead
                print(f"draft FAILED after {t.lap()}s; panel says:", panel_text(panel)[:1500])
                shot(panel, out, "4-draft-failed")
                print("console errors:", errors or "none")
                return 1
            print(f"draft {t.lap()}s")
            print("letter:", panel.input_value("#cover-text"))
            print("where:", " ".join(panel.inner_text("#cover-where").split()) if panel.locator("#cover-where").count() else "")
            shot(panel, out, "4-draft")
            t = Timer()
            panel.locator("#cover-attach").click()
            form.wait_for_function("() => [...document.querySelectorAll('input[type=file]')].some(i => [...i.files].some(f => /cover/i.test(f.name)))", timeout=90000)
            print(f"attach {t.lap()}s")
            print("form files:", form.evaluate("""() => [...document.querySelectorAll('input[type=file]')].map(
                (i) => [i.name || i.id, [...i.files].map((f) => f.name)])"""))
            form.wait_for_timeout(1000)
            form.screenshot(path=str(out / "5-form-attached.png"), full_page=True)
            shot(panel, out, "5-attached")
            panel.locator("#cover-back").click()
            panel.wait_for_selector(".row", state="attached", timeout=20000)
            print("back to the form:", panel_text(panel)[:1200])
            shot(panel, out, "6-back")
            print("console errors:", errors or "none")
            panel.close()
            form.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("extension", type=Path, help="the unpacked extension directory (untrusted: only read)")
    parser.add_argument("url", help="the application form's link")
    parser.add_argument("out", type=Path, help="where screenshots go")
    parser.add_argument("--server", default=DEFAULT_SERVER)
    parser.add_argument("--show", action="store_true", help="show the browser window")
    parser.add_argument("--draft-wait", type=float, default=300, help="seconds to wait for the cover letter draft")
    parser.add_argument("--fill-only", action="store_true", help="stop after Fill (no cover letter draft), printing only the pressed Yes/No buttons")
    parser.add_argument("--values", action="store_true", help="print what the form holds after Fill (made-up profiles only)")
    args = parser.parse_args(argv)
    return run(args.extension, args.url, args.out, args.server, args.show, args.draft_wait, args.fill_only, args.values)


if __name__ == "__main__":
    sys.exit(main())
