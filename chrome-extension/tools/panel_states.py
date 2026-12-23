"""Screenshots of the side panel for each page it leads with, in light and dark, narrow and wide.

    python chrome-extension/tools/panel_states.py --out DIR

Runs the demo stack (see harness.py): the fake jobwatch with its made-up details and Chromium with the extension
loaded, one tab per kind of page (an application form, a LinkedIn conversation, a LinkedIn list of jobs, a job
posting, a page with nothing to do), and the panel pinned to each. Also a form's review with a question left blank for
you, what the panel says once your submit is recorded, the panel with jobwatch missing, and the settings page. Nothing
real is shown: Jordan Rivera, Initech, Dana Whitfield.

Needs Playwright with Chromium.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import harness

NARROW, WIDE, HEIGHT = 340, 640, 760
THEMES = ("light", "dark")

# (name, host, path): the demo site serves these addresses (harness.ROUTES); a posting is only an address to the panel
PAGES = [
    ("form", "job-boards.greenhouse.io", "/initech/jobs/4001"),
    ("thread", "www.linkedin.com", "/messaging/thread/2-abc/"),
    ("list", "www.linkedin.com", "/jobs/collections/recommended"),
    ("posting", "jobs.lever.co", "/initech/6f1b2c"),
    ("idle", None, "/generic.html"),
]


def capture(out_dir: Path, headless: bool = True, playwright=None) -> list[Path]:
    """Write one image per page kind, theme and width into `out_dir`; returns their paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if playwright is None:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            return capture(out_dir, headless, pw)
    written: list[Path] = []
    with harness.demo_stack(playwright, headless) as stack:
        stack.server.features = ["posting", "reply", "import-list", "ats", "cover", "list-ladders"]
        options = stack.extension_page("options.html")
        options.evaluate("() => chrome.storage.local.set({ passiveSeen: Object.fromEntries("
                         "[...Array(7).keys()].map((i) => ['job-' + i, { company: 'Initech' }])) })")
        pages = []
        for name, host, path in PAGES:
            url = stack.url(host, path) if host else f"http://127.0.0.1:{stack.site_port}{path}"
            page = stack.context.new_page()
            page.goto(url)
            pages.append((name, url, page))

        def shoot(name, url, theme, width):
            panel = harness.side_panel(stack, url)
            panel.emulate_media(color_scheme=theme)
            panel.set_viewport_size({"width": width, "height": HEIGHT})
            panel.wait_for_selector("#lead", timeout=20000)
            panel.wait_for_timeout(700)  # cards rise in; let them settle
            target = out_dir / f"panel-{name}-{theme}-{'wide' if width == WIDE else 'narrow'}.png"
            panel.screenshot(path=str(target))
            panel.close()
            written.append(target)

        for name, url, _ in pages:
            for theme in THEMES:
                shoot(name, url, theme, NARROW)
            shoot(name, url, "light", WIDE)

        # an application form reviewed (what is left blank for you), then what your own submit recorded
        url = stack.url("apply.workable.com", "/initech/j/AB12CD34EF/apply/")
        form = stack.context.new_page()
        form.goto(url)
        for theme in THEMES:
            panel = harness.side_panel(stack, url)
            panel.emulate_media(color_scheme=theme)
            panel.set_viewport_size({"width": NARROW, "height": HEIGHT})
            harness.press_fill_this_application(panel)
            panel.wait_for_selector("#blanks:not([hidden])", timeout=20000)
            panel.wait_for_timeout(700)
            panel.screenshot(path=str(out_dir / f"panel-review-{theme}-narrow.png"))
            written.append(out_dir / f"panel-review-{theme}-narrow.png")
            if theme == THEMES[-1]:
                form.locator("input[name=QA_2][value=true]").locator("xpath=..").click()  # the person's own answer
                form.click("button[type=submit]")
                panel.wait_for_selector("#recorded:not([hidden])", timeout=20000)
                panel.evaluate("() => { document.getElementById('toast')?.remove(); window.scrollTo(0, 0); }")
                for shade in THEMES:
                    panel.emulate_media(color_scheme=shade)
                    panel.wait_for_timeout(700)
                    panel.screenshot(path=str(out_dir / f"panel-recorded-{shade}-narrow.png"))
                    written.append(out_dir / f"panel-recorded-{shade}-narrow.png")
            panel.close()

        # jobwatch not running: today's behaviour, a note under the wordmark and no buttons
        harness.pair(stack, stack.api_url, "")
        panel = harness.side_panel(stack, pages[0][1])
        panel.set_viewport_size({"width": NARROW, "height": 420})
        panel.wait_for_selector("#pair.warn", timeout=20000)
        panel.wait_for_timeout(500)
        for theme in THEMES:
            panel.emulate_media(color_scheme=theme)
            panel.wait_for_timeout(200)
            panel.screenshot(path=str(out_dir / f"panel-not-paired-{theme}-narrow.png"))
            written.append(out_dir / f"panel-not-paired-{theme}-narrow.png")
        panel.close()
        harness.pair(stack, stack.api_url, harness.TOKEN)

        options.set_viewport_size({"width": 760, "height": 640})
        options.reload()
        options.wait_for_selector("#theme")
        options.click("#test")  # Pip answers a connection test
        options.wait_for_selector("#hello .mascot")
        for theme in THEMES:
            options.emulate_media(color_scheme=theme)
            options.wait_for_timeout(500)
            options.screenshot(path=str(out_dir / f"options-{theme}.png"))
            written.append(out_dir / f"options-{theme}.png")
    return written


SUGGEST_FORM = ("jobs.ashbyhq.com", "/initech/7b2e/application")  # radios, checkboxes, Yes/No buttons and an essay


def drafting_done(panel) -> bool:
    """Whether the panel has stopped drafting: a draft shown, nothing still drafting, no progress line."""
    return panel.evaluate("() => !!document.querySelector('.badge.draft')"
                          " && !document.querySelector('.drafting, #suggest-progress')")


def imported(out_dir: Path, headless: bool = True) -> list[Path]:
    """The panel after Read the jobs on this list (the demo Ladders list), in both themes."""
    from playwright.sync_api import sync_playwright

    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    with sync_playwright() as pw, harness.demo_stack(pw, headless) as stack:
        stack.server.features = ["posting", "reply", "import-list", "list-ladders"]
        url = stack.url("www.theladders.com", "/recommended")
        stack.context.new_page().goto(url)
        panel = harness.side_panel(stack, url)
        panel.set_viewport_size({"width": NARROW, "height": HEIGHT})
        panel.click("#lead-go")
        panel.wait_for_selector(".row .badge", state="attached", timeout=60000)
        for theme in THEMES:
            panel.emulate_media(color_scheme=theme)
            panel.wait_for_timeout(700)
            written.append(out_dir / f"panel-imported-{theme}-narrow.png")
            panel.screenshot(path=str(written[-1]))
    return written


def suggestions(out_dir: Path, headless: bool = True, playwright=None, extension: Path | None = None,
                tag: str = "after", text_size: str = "default") -> list[Path]:
    """The review of a made-up form with suggested answers turned on: the panel (light and dark) and the form, full
    page. Before that, the panel's first-time question, when the extension asks one. `extension` is another copy of
    the extension (an older checkout, for a before and after); `tag` names the files; `text_size` is Settings > Text
    size (default, large, larger)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if playwright is None:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            return suggestions(out_dir, headless, pw, extension, tag, text_size)
    written: list[Path] = []
    with harness.demo_stack(playwright, headless, ext_source=extension) as stack:
        url = stack.url(*SUGGEST_FORM)
        form = stack.context.new_page()
        form.set_viewport_size({"width": 900, "height": HEIGHT})
        form.goto(url)
        panel = harness.side_panel(stack, url)
        panel.set_viewport_size({"width": NARROW, "height": HEIGHT})
        panel.evaluate("(size) => chrome.storage.local.set({ textSize: size })", text_size)
        harness.press_fill_this_application(panel)
        panel.wait_for_timeout(700)
        asked =panel.locator("#suggest-ask").count() > 0
        if asked:
            written.append(out_dir / f"{tag}-panel-ask-light.png")
            panel.screenshot(path=str(written[-1]))
        options = stack.extension_page("options.html")
        options.evaluate("() => chrome.storage.local.set({ autoDraft: true })")
        options.close()
        if not asked:  # an extension that drafts only when the form is read
            panel.click("#rescan")
        harness.wait_until(lambda: drafting_done(panel), 30, "the drafts")
        panel.wait_for_timeout(700)
        for theme in THEMES:
            panel.emulate_media(color_scheme=theme)
            panel.wait_for_timeout(300)
            written.append(out_dir / f"{tag}-panel-{theme}.png")
            panel.screenshot(path=str(written[-1]))
        written.append(out_dir / f"{tag}-form.png")
        form.screenshot(path=str(written[-1]), full_page=True)
    return written


STEP_FORM = ("initech.wd5.myworkdayjobs.com",
                "/en-US/Careers/job/Boulder/Platform-Engineer---Finance_R1/apply/applyManually")


def next_step(out_dir: Path, headless: bool = True, playwright=None, extension: Path | None = None) -> list[Path]:
    """The review of a made-up application step titled "Role – Team", on a tall panel: as read and after Fill, in
    light and dark. With `extension` (an older checkout), also one image with its panel beside this one's."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if playwright is None:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            return next_step(out_dir, headless, pw, extension)
    written: list[Path] = []
    for tag, source in ([("before", extension)] if extension else []) + [("after", None)]:
        with harness.demo_stack(playwright, headless, ext_source=source) as stack:
            url = stack.url(*STEP_FORM)
            form = stack.context.new_page()
            form.goto(url)
            form.evaluate("() => { document.title = 'Platform Engineer – Finance'; }")
            panel = harness.side_panel(stack, url)
            panel.set_viewport_size({"width": 400, "height": 900})
            harness.press_fill_this_application(panel)
            panel.wait_for_selector("#summary-line", timeout=20000)
            for state in ("read", "filled"):
                if state == "filled":  # this extension filled on the first press; an older one fills on Fill
                    harness.press_fill(panel)
                    panel.evaluate("() => document.getElementById('toast')?.remove()")
                for theme in THEMES:
                    panel.emulate_media(color_scheme=theme)
                    panel.wait_for_timeout(700)
                    written.append(out_dir / f"{tag}-{state}-{theme}.png")
                    panel.screenshot(path=str(written[-1]))
    if extension:
        sheet = out_dir / "next-step.html"
        shots = (("before-read", "Before"), ("after-read", "After: read"), ("after-filled", "After: filled"))
        sheet.write_text('<body style="margin:0;padding:12px;display:flex;gap:16px;background:#778;color:#fff;'
                         'font:bold 18px sans-serif;width:max-content">' + "".join(
                             f'<figure style="margin:0">{label}<br><img src="{name}-light.png"></figure>'
                             for name, label in shots), encoding="utf-8")
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1260, "height": 940})
        page.goto(sheet.resolve().as_uri())
        written.append(out_dir / "before-after.png")
        page.screenshot(path=str(written[-1]), full_page=True)
        browser.close()
    return written


def cover_card(out_dir: Path, headless: bool = True, playwright=None) -> list[Path]:
    """The Cover letter card on a made-up careers form with a cover letter box: while Fill drafts the letter (its
    seconds), and once it is in the form, in light and dark."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if playwright is None:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            return cover_card(out_dir, headless, pw)
    written: list[Path] = []
    with harness.demo_stack(playwright, headless) as stack:
        stack.server.cover_delay = 4.0
        url = stack.url("careers.initech.example", "/openings/platform-engineer")
        form = stack.context.new_page()
        form.goto(url)
        panel = harness.side_panel(stack, url)
        panel.set_viewport_size({"width": 400, "height": 900})
        panel.wait_for_selector("#lead", timeout=20000)
        panel.click("#scan")
        for state, ready in (("drafting", "#cover-working .elapsed"), ("placed", "#cover-letter")):
            panel.wait_for_selector(ready, timeout=30000)
            for theme in THEMES:
                panel.emulate_media(color_scheme=theme)
                panel.wait_for_timeout(500)
                written.append(out_dir / f"cover-{state}-{theme}.png")
                panel.screenshot(path=str(written[-1]))
    return written


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="output directory")
    parser.add_argument("--headed", action="store_true", help="show the browser while capturing")
    parser.add_argument("--only", choices=["suggested", "next-step", "imported", "cover"],
                        help="only this state: the review with suggested answers, a form step's next step, a job "
                             "list just imported, or the Cover letter card drafting and filled")
    parser.add_argument("--extension", type=Path, help="with --only: another copy of the extension (an older checkout)")
    parser.add_argument("--tag", default="after", help="with --only: the files' name prefix (before, after)")
    parser.add_argument("--text-size", default="default", choices=["default", "large", "larger"],
                        help="with --only: Settings > Text size")
    args = parser.parse_args(argv)
    if args.only == "suggested":
        paths = suggestions(args.out, not args.headed, extension=args.extension, tag=args.tag,
                            text_size=args.text_size)
    elif args.only == "next-step":
        paths = next_step(args.out, not args.headed, extension=args.extension)
    elif args.only == "imported":
        paths = imported(args.out, not args.headed)
    elif args.only == "cover":
        paths = cover_card(args.out, not args.headed)
    else:
        paths = capture(args.out, headless=not args.headed)
    for path in paths:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
