"""See what the extension makes of a real application form, without touching it.

    python chrome-extension/tools/live_check.py https://job-boards.greenhouse.io/<board>/jobs/<id> [more links]
    python chrome-extension/tools/live_check.py --sample    # one open job per kind of board, from your jobwatch

Opens each link in Chromium with the extension loaded and paired to the fake jobwatch (made-up details and
answers, see fake_server.py), scans the form as "Fill this application" does, and prints one line per field:
the question, what kind of control it is, where the value would come from, the value, and whether it is a sure
answer (x: Fill fills it as it stands; the rest wait to be checked or need the person). It never fills a field
and never presses a button, so nothing reaches the employer. Use it when a board changes its markup, or before
adding a system to page.js's ADAPTERS. Needs Playwright with Chromium.
"""

from __future__ import annotations

import argparse
import sys

from fake_server import TOKEN, fake_jobwatch
from harness import Stack, browser_with_extension, open_panel, pair, tab_id_for

WIDTH = 60


def row(item: dict) -> str:
    """One plan row as a line: tick, source, kind, question, value."""
    tick = "x" if item.get("checked") else " "
    filled = " (already filled)" if item.get("filled") else ""
    question = " ".join(str(item.get("question") or "?").split())
    question = question if len(question) <= WIDTH else question[: WIDTH - 1] + "…"
    value = " ".join(str(item.get("value") or "").split())[:40]
    options = f" [{len(item['options'])} options]" if item.get("options") else ""
    source, kind = item.get("source", "none"), item.get("kind", "")
    return f"[{tick}] {source:<8} {kind:<10} {question:<{WIDTH}} {value}{options}{filled}"


SELF_ID = ("gender", "race", "hispanic", "veteran", "disability")


def use_my_self_id() -> list[str]:
    """Match the voluntary self-identification questions against your own stored answers (in place of the made-up
    person's). Returns the ones you have stored. `report` never prints what they are."""
    import fake_server

    from jobwatch import config

    mine = config.load(None).applicant
    for key in SELF_ID:
        fake_server.APPLICANT[key] = getattr(mine, key, "")
    return [key for key in SELF_ID if fake_server.APPLICANT[key]]


def hidden(item: dict) -> dict:
    """A self-identification row with its answer replaced by whether there is one."""
    mine = item.get("key") in SELF_ID and item.get("value")
    return {**item, "value": "(your stored answer matches)"} if mine else item


def report(url: str, reply: dict) -> str:
    if not reply.get("ok"):
        return f"{url}\n  could not scan: {reply.get('error')}"
    info = reply.get("info") or {}
    items = reply.get("items") or []
    sources: dict[str, int] = {}
    for it in items:
        sources[it.get("source", "none")] = sources.get(it.get("source", "none"), 0) + 1
    counts = ", ".join(f"{n} {s}" for s, n in sorted(sources.items()))
    lines = [url, f"  {info.get('title') or '?'} at {info.get('company') or '?'}: {len(items)} fields ({counts})"]
    lines += [f"  {row(it)}" for it in items]
    return "\n".join(lines)


def samples(jobs) -> dict[str, str]:
    """One open application form per kind of board, from jobwatch's jobs: Greenhouse on its own site, Greenhouse
    embedded in a company's page, Lever and Ashby. The newest of each, as the Apply button would open it."""
    from jobwatch.sources import apply_url

    picked: dict[str, str] = {}
    for job in jobs:
        kind = {"lever": "lever", "ashby": "ashby"}.get(job.source)
        if job.source == "greenhouse":
            kind = "greenhouse" if "greenhouse.io" in job.url else "greenhouse embedded"
        if kind and job.url and kind not in picked:
            picked[kind] = apply_url(job.url)
    return picked


def stored_jobs():
    """The open jobs in the person's own jobwatch (its watchlist as `jobwatch` finds it), newest first."""
    from jobwatch import config
    from jobwatch.store import Store

    store = Store(config.load(None).state)
    try:
        return [job for job, _ in store.jobs()]
    finally:
        store.close()


def scan(stack: Stack, url: str, markup: str = "") -> dict:
    page = stack.context.new_page()
    try:
        response = page.goto(url, wait_until="networkidle", timeout=45000)
        if markup:  # what the board draws, for page.js to be taught: classes and structure, no styles
            for html in page.locator(markup).evaluate_all("(els) => els.map((e) => e.outerHTML)"):
                print(html[:3000], end="\n\n")
        if response and response.status >= 400:
            return {"ok": False, "error": f"the page answered HTTP {response.status}: the posting is likely gone"}
        ext = stack.extension_page()
        try:
            tab = tab_id_for(ext, page.url)
            opened = open_panel(ext, tab)
            if not opened.get("ok"):
                return opened
            return ext.evaluate("(tabId) => chrome.runtime.sendMessage({type: 'analyze', tabId})", tab)
        finally:
            ext.close()
    finally:
        page.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("urls", nargs="*", help="application form links (the page with the form on it)")
    parser.add_argument("--sample", action="store_true",
                        help="also check one open job per kind of board, picked from your jobwatch")
    parser.add_argument("--markup", default="", metavar="SELECTOR",
                        help="also print the HTML of what matches (for example fieldset)")
    parser.add_argument("--my-self-id", action="store_true",
                        help="match self-identification questions with your stored answers, without printing them")
    parser.add_argument("--show", action="store_true", help="show the browser window")
    args = parser.parse_args(argv)
    if args.sample:
        for kind, url in samples(stored_jobs()).items():
            print(f"{kind}: {url}")
            args.urls.append(url)
        print()
    if not args.urls:
        parser.error("give application links, or --sample")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw, fake_jobwatch() as (api_url, server), \
            browser_with_extension(pw, headless=not args.show, map_hosts=False) as (context, ext_id):
        stack = Stack(api_url=api_url, site_port=0, tls_port=0, server=server, context=context, extension_id=ext_id)
        server.know_every_page = True
        pair(stack, api_url, TOKEN)
        if args.my_self_id:
            print("self-identification answers stored:", ", ".join(use_my_self_id()) or "none")
        for url in args.urls:
            reply = scan(stack, url, args.markup)
            if args.my_self_id:
                reply["items"] = [hidden(it) for it in reply.get("items") or []]
            print(report(url, reply), end="\n\n")
        if server.submitted:  # can't happen: nothing is filled or pressed
            print("warning: something was recorded as submitted", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
