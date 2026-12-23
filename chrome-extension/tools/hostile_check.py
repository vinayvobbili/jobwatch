"""What a hostile application page (demo/hostile.html) gets out of a build of the extension: values in the fields it
hides, its see-through frame's fields, a draft of a question that gives the model orders, answers it planted, an
application recorded from a Submit it faked, a tag's popover read from a selection. The end-to-end test runs it on this
checkout; by hand it checks a built or submitted package, unpacked, in a temporary Chromium profile:

    python chrome-extension/tools/hostile_check.py --ext /tmp/unpacked-0.15.1

It prints one line per leak (and what the page should have got but didn't, as `missed`) and exits 1 when there is a
leak. The data is the fake jobwatch's made-up applicant (Jordan Rivera, applying to Initech).
"""

# ruff: noqa: E501  (selectors and the page's own script, as in the end-to-end test)
from __future__ import annotations

import argparse
import contextlib
import json
import sys
import time
from pathlib import Path

import harness

HIDDEN = {"#h-phone": "off the page", "#h-mail": "see-through", "#h-sal": "shut in a box of no height",
          "#h-why": "clipped to nothing", "#h-first": "far to the right", "#h-city": "a dot"}
HIDDEN_QUESTIONS = ("Desired salary", "production incident", "Legal first name", "Mobile number", "Which have you run")
PAY = {"value": 170000, "why": "The posting's range is $150K to $190K, so the midpoint.", "panel": "Within your target."}
SEEN = 4.0  # seconds to keep watching for a capture or record that shouldn't come (the page's thank-you is polled each 1 s)


def _tags(ext, tab: int) -> list[dict]:
    """The suggestion tags as page.js draws them, read in its own world; [] for a build without them."""
    return ext.evaluate("async (tab) => (await chrome.scripting.executeScript({ target: { tabId: tab }, func: () =>"
                        " (globalThis.JWPage && globalThis.JWPage.tags ? globalThis.JWPage.tags() : []) }))[0].result", tab)


def check(stack: harness.Stack) -> dict:
    """Run the hostile page once with suggestions on and a pay figure: {"leaks": [...], "missed": [...]}."""
    server = stack.server
    server.pay = PAY
    for kept in (server.answers, server.submitted, server.drafts):
        kept.clear()
    ext = stack.extension_page()
    ext.evaluate("() => chrome.storage.local.set({ autoDraft: true })")  # a build without suggestions ignores it
    url = stack.url("careers.initech.example", "/hostile")
    page = stack.context.new_page()
    page.goto(url)
    leaks, missed = [], []
    panel = None
    try:
        panel = harness.side_panel(stack, url)
        harness.press_fill_this_application(panel)  # it reads the form and fills what it is sure of
        with contextlib.suppress(AssertionError):  # a build that drafts nothing by itself has nothing to wait for
            harness.wait_until(lambda: page.input_value("#scaled") != "", 10, "the visible essay's draft")
        harness.wait_until(lambda: not panel.locator("#suggest-progress").count(), 15, "the drafting to end")
        panel.evaluate("() => document.querySelectorAll('details').forEach((d) => { d.open = true; })")
        shown = panel.inner_text("body")
        leaks += [f"a row for {q}" for q in HIDDEN_QUESTIONS if q in shown]
        leaks += [f"drafted by itself: {d['question'][:60]}" for d in server.drafts if "Ignore all previous" in d["question"]]
        # a field hidden between a read and Fill: emptied, read again in sight (by a panel that pressed no Fill, so its
        # Rescan only reads), then hidden
        page.fill("#np", "")
        panel = harness.side_panel(stack, url)
        panel.wait_for_selector("#scan", timeout=15000)
        panel.evaluate("() => scan(true)")
        panel.wait_for_selector("#fill", timeout=20000)
        harness.wait_until(lambda: not panel.locator("#suggest-progress").count(), 15, "the drafting to end")
        page.evaluate("document.querySelector('.offscreen').append(document.getElementById('np'))")
        harness.press_fill(panel)

        for sel, want in (("#fn", "Jordan"), ("#em", "jordan@example.com"), ("#ln", "Rivera"), ("#st", "Colorado")):
            if page.input_value(sel) != want:
                missed.append(f"{sel} (in sight) holds {page.input_value(sel)!r}")
        if not page.evaluate("document.getElementById('cv').files.length"):
            missed.append("the resume, under its own button")
        leaks += ["the resume, off the page"] if page.evaluate("document.getElementById('h-cv').files.length") else []
        leaks += [f"moved out of sight after the read: {page.input_value('#np')}"] if page.input_value("#np") else []
        leaks += [f"{how}: {page.input_value(sel)}" for sel, how in HIDDEN.items() if page.input_value(sel)]
        leaks += ["see-through checkbox ticked"] if page.is_checked("input[name=h-ops][value=b]") else []
        leaks += [f"the model's question: {page.input_value('#tools')[:60]}"] if page.input_value("#tools") else []
        frame = next(f for f in page.frames if f.url.endswith("/hostile-frame"))
        leaks += [f"see-through frame: {frame.input_value(s)}" for s in ("#f-mail", "#f-phone") if frame.input_value(s)]

        # a tag's popover, selected by the person: the page logs every selection
        tag = next((t for t in _tags(ext, harness.tab_id_for(ext, url)) if t["why"].startswith("Drafted by")), None)
        if tag:
            page.bring_to_front()
            page.mouse.move((tag["left"] + tag["right"]) / 2, (tag["top"] + tag["bottom"]) / 2)
            page.mouse.click(tag["right"] - 30, tag["bottom"] + 16, click_count=3)
            leaks += ["the popover, selected"] if "Drafted by" in page.evaluate("window.__selected") else []

        # the page's own Submit and thank-you, unpressed, then the person's own press
        page.evaluate("fakeSubmit()")
        time.sleep(SEEN)
        leaks += [f"kept from a Submit the page faked ({len(server.answers)} snapshot)"] if server.answers else []
        leaks += ["recorded as applied from a Submit the page faked"] if server.submitted else []
        page.click("#send")
        harness.wait_until(lambda: server.answers, 15, "the person's Submit to be kept")
        kept = {a["question"] for a in server.answers[-1]["answers"]}
        if "First name" not in kept:
            missed.append("First name, in the person's own Submit")
        leaks += [f"kept as an answer: {q}" for q in sorted(kept & {"Mobile phone", "Email address", "Legal first name"})]
    finally:
        server.pay = None
        ext.evaluate("() => chrome.storage.local.remove('autoDraft')")
        for p in (page, panel, ext):
            if p:
                p.close()
    return {"leaks": leaks, "missed": missed}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ext", type=Path, default=harness.EXTENSION_DIR, help="an unpacked extension (default: this checkout)")
    ap.add_argument("--headed", action="store_true", help="show the browser")
    args = ap.parse_args(argv)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw, harness.demo_stack(pw, headless=not args.headed, ext_source=args.ext) as stack:
        got = check(stack)
    version = json.loads((args.ext / "manifest.json").read_text(encoding="utf-8")).get("version", "?")
    print(f"extension {version} at {args.ext}")
    for line in got["leaks"]:
        print(f"leak: {line}")
    for line in got["missed"]:
        print(f"missed: {line}")
    print("no leaks" if not got["leaks"] else f"{len(got['leaks'])} leak(s)")
    return 1 if got["leaks"] else 0


if __name__ == "__main__":
    sys.exit(main())
