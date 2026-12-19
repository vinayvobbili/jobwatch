"""Screenshot every tab of `jobwatch ui`, light and dark, at desktop widths, to check how the page looks.

    pip install playwright && python -m playwright install chromium
    python scripts/screenshots.py -c path/to/jobwatch.yaml -o shots/
    python scripts/screenshots.py -c path/to/jobwatch.yaml -o shots/ --tab settings --size laptop --size wide

Settings is also taken with every fold open (settings-open-*.png), then saved unchanged: a save the page refuses
is reported, as is a page that scrolls sideways. --pages takes each tab a screen at a time as well, for reading
a long page.

Opening Today marks its new jobs as seen, as in the browser: point -c at a copy of your watchlist (with its own
`state:`) to keep your real history as it is.

--demo takes the README demo video's scenes instead (see scripts/demo/README.md): one light page, 1280 px wide
at 2x, named for the slides that use them (today.png, chat.png, prep.png, ...).

--logo [SIZE] draws only the page's brand mark, as a square logo.png (512 px unless given), for a listing.

--headers cuts out every tab's header (the headline, with the mascot and its bubble at the top right) onto one contact
sheet for each size, and reports a header whose headline runs into the bubble or whose mascot is out of place.

--onboarding takes the first run's four steps (point -c at `scripts/demo/seed.py --fresh`'s watchlist), --width wide
and --width full at those page widths too. --filters takes the title and text filters in words (Settings' card and
Today's Filters dialog), with --width the same way.

--brief presses Play brief on Today and takes it being read, by the voice this computer gives it.

--styles takes Today (or --tab) in each of Settings → UI's styles, vivid, calm and mono, and reports text that calm or
mono made faint.

--chat takes the floating Ask Pip button, resting and hovered, and its panel: its greeting, thinking, a reply, moved,
expanded, in mono, on the Wide page and in a short window, then the chat in a job's details thinking and replied.

--table takes Today, Queue and Applications as tables (--width wide and --width full too), the Columns menu, and Today's
table in calm and mono; it reports a table that scrolls sideways.

The chat scenes show a canned reply (--reply FILE for your own): screenshots never call a model, and never
check the boards.
"""

from __future__ import annotations

import argparse
import base64
import os
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

from jobwatch import chat, llmorder
from jobwatch.config import STYLES
from jobwatch.web import serve

SIZES = {"ultrawide": (2560, 1440), "monitor": (2400, 1300),
         "wide": (1920, 1080), "laptop": (1600, 1000), "desktop": (1280, 900),
         "narrow": (860, 900),  # a desktop window dragged narrow
         "phone": (390, 844)}
TABS = ("today", "interviews", "queue", "applied", "comps", "coaching/resume", "coaching/profile", "coaching/skills",
        "coaching/roles", "settings")
SETTINGS_SUBS = ("search", "goals", "today", "ai", "people", "alerts", "apply", "ui")  # Settings' sub-pages: SET_GROUPS
ALL_TABS = (*TABS, "referrals", "company", "insights", "activity", *(f"settings/{s}" for s in SETTINGS_SUBS))
DEMO_VIEW = {"width": 1280, "height": 760}  # the demo's slides show it 1200 px wide, cropped from the top

CANNED = ("Three stand out:\n\n1. **The best fit** matches most of your must-haves.\n"
          "2. **The newest** was posted this week, so apply early.\n3. **The best-paid** lists the highest range.\n\n"
          "Want me to compare their gaps with your resume?")


def canned_chat(text: str = CANNED, wait: float = 0, status: str = "", every: float = 0):
    """Answer every chat with `text`, streamed a word at a time as a model would (`every` seconds apart, for a
    recording), after `wait` seconds (saying `status` while it waits, as the server says what it waits for). With
    llm.order in the watchlist, Claude passes
    (its cap spent) and the next cloud step answers, so the panel shows both; no model is called."""
    def reply(backend, system, messages, **settings):
        if status:
            yield {"status": status}
        time.sleep(wait)
        for word in text.split(" "):
            yield word + " "
            time.sleep(every)
        if backend == "claude":
            yield {"backend": "claude", "model": "claude-sonnet-5-5", "input_tokens": 3210,  # made-up usage
                   "output_tokens": 412, "tokens_per_sec": 61.5}

    def spent(cfg, model, prompt):
        raise llmorder.Skip("today's Claude cap of $5.00 (scoring.credit.daily_usd) is spent")
    chat.check = lambda backend, keychain="", key_command="": None
    chat.reply = reply
    llmorder._ask_claude = spent
    llmorder._ask_agy = lambda cfg, model, prompt: reply("agy", "", [])


@contextmanager
def serving(config: Path, band: bool = True):
    """`jobwatch ui` for this watchlist on a free port, without opening a browser: yields its URL. band=False: no
    strip saying it isn't the live page, for the public demo's screenshots and recordings."""
    server = serve(config, port=0, open_browser=False, band=band)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/"
    finally:
        server.shutdown()
        server.server_close()


def open_tab(page, url: str, tab: str, settle: int = 1200):
    page.goto("about:blank")  # a fresh page each time: the last form or dialog stays open otherwise
    page.goto(f"{url}#{tab}")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(settle)  # let entrance animations settle


def why_timed_out(e: PlaywrightTimeout) -> str:
    """A timeout's first line, with what it waited for and the last thing that stood in the way."""
    lines = [line.strip(" -") for line in e.message.splitlines() if line.strip()]
    said = [line for line in lines[1:] if line.startswith(("waiting for locator", "waiting for get_by"))
            or any(sign in line for sign in ("intercepts", "not stable", "not visible", "not enabled"))]
    return " | ".join([lines[0], *said[:1], *(said[-1:] if len(said) > 1 else [])])


def fill_package(page):
    """Open the first application's details, attach a sample resume and save one answer, as a person would."""
    page.get_by_role("button", name="Cards", exact=True).click(timeout=5000)  # the table's shot leaves it a table
    page.get_by_role("button", name="Details").first.click(timeout=5000)
    page.locator(".sent input[type=file]").set_input_files(
        {"name": "Resume_Sample.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4 sample"}, timeout=5000)
    page.locator(".file").first.wait_for(timeout=5000)
    page.locator(".sent-head button").click()
    page.locator(".qa-edit input").first.fill("Salary expectation")
    page.locator(".qa-edit textarea").first.fill("Open, based on the full package")
    page.get_by_role("button", name="Save", exact=True).click()
    page.locator(".qa dt").first.wait_for(timeout=5000)
    page.wait_for_timeout(400)


def ask_first_suggestion(page, open_with: str | None):
    """Open a chat with this button, click its first suggested question and wait for the reply."""
    if open_with:
        page.get_by_role("button", name=open_with).first.click(timeout=5000)
    page.locator(".cd-suggest button").first.click(timeout=5000)
    page.wait_for_function("document.querySelectorAll('.cd-msg.cd-bot').length && !document.querySelector('.cd-stop')",
                           timeout=10000)
    page.wait_for_timeout(400)


def hide_folder(page, folder: Path):
    """Show paths in the watchlist's folder as ~/..., not wherever it happens to live; also in what the page draws
    later, until it loads another document."""
    page.evaluate("""p => { const hide = () => {
          const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
          while (w.nextNode()) if (w.currentNode.nodeValue.includes(p))
            w.currentNode.nodeValue = w.currentNode.nodeValue.replaceAll(p, '~/'); };
        hide();
        new MutationObserver(hide).observe(document.body, {subtree: true, childList: true, characterData: true}); }""",
                  str(folder) + os.sep)


def screens(page, out: Path, name: str, most: int = 12):
    """The page a screen at a time, scrolled as a person would (name-p1.png, -p2...): a long phone page is too tall
    to read as one picture. Sticky bars show on each, as they do on the phone."""
    tall = page.evaluate("document.documentElement.scrollHeight")
    high = page.viewport_size["height"]
    for n in range(min(most, -(-tall // high))):
        page.evaluate(f"window.scrollTo(0, {n * high})")
        page.wait_for_timeout(150)
        page.screenshot(path=out / f"{name}-p{n + 1}.png")
    page.evaluate("window.scrollTo(0, 0)")


def save_unchanged(page) -> str:
    """Press Save on Settings without changing anything, as a check that what the page shows saves as it is:
    "" when it did, else what the page said."""
    page.locator(".snav .btn.primary").click(timeout=5000)
    page.wait_for_function("!/^(Saving…|$)/.test(document.querySelector('.snav span[role=status]').textContent)",
                           timeout=10000)  # while it saves the status counts seconds: "Saving… 0s"
    said = page.locator(".snav span[role=status]").text_content()
    return "" if said == "Saved." else said


def sideways(page) -> int:
    """How far the page scrolls sideways: 0 when it fits the window, as it must on a phone."""
    return page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")


# The dialogs and forms that only open on a click (or a few, in order): (tab, buttons, name).
CLICKS = (("applied", ("Add an application",), "applied-add"),
          # a card's notes: a dated timeline in a large dialog. Before Table, which the page keeps as the view.
          ("applied", ("Notes",), "applied-notes"),
          ("applied", ("Edit",), "applied-edit"),  # a card's form: title, next step, follow-up, notes
          ("applied", ("Table",), "applied-table"),
          ("today", ("Show all",), "today-all"),
          ("today", ("Show all", "Next →"), "today-page2"),
          ("today", ("Filters",), "today-filters"),
          ("today", ("Details",), "details"),
          ("settings", ("Edit",), "settings-company"))  # the first watched company, being edited
# Settings with its folded editors open (the prompts, the IMAP account), the whole page.
SETTINGS_OPEN = "for (const d of document.querySelectorAll('main details')) d.open = true"


def shoot(config: Path, out: Path, themes=("light", "dark"), sizes=tuple(SIZES), full_page: bool = True,
          reply: str = CANNED, tabs=TABS, pages: bool = False, widths=("standard",), band: bool = True) -> int:
    """Each of `tabs` in each theme and size (and each of `widths`, the page's Standard / Wide / Full setting), with
    the dialogs, forms and chats that open on those tabs.
    pages: each tab a screen at a time as well (see screens). Returns how many script errors and console errors
    (a failed request among them) the page had, each printed."""
    out.mkdir(parents=True, exist_ok=True)
    folder = config.expanduser().resolve().parent
    canned_chat(reply)
    found = 0
    with serving(config, band=band) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in themes:
            for size in sizes:
                w, h = SIZES[size]
                page = browser.new_page(viewport={"width": w, "height": h}, color_scheme=theme,
                                        device_scale_factor=2 if size == "phone" else 1)
                errors = []
                page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                page.on("console", lambda m, errors=errors: errors.append(f"console: {m.text} ({m.location['url']})")
                        if m.type == "error" else None)
                for tab in tabs:
                    page.goto(f"{url}#{tab}")
                    page.wait_for_load_state("networkidle")
                    page.wait_for_timeout(1200)  # let entrance animations settle
                    # the demo watchlist says `theme: light`, which beats the browser's colour scheme: set the theme
                    # asked for, or every "dark" shot is a light page
                    page.evaluate(LOOK_JS, [theme, "standard"])
                    hide_folder(page, folder)
                    name = tab.replace("/", "-")  # "coaching/profile" is coaching-profile-...png
                    page.screenshot(path=out / f"{name}-{theme}-{size}.png", full_page=full_page)
                    for width in (w for w in widths if w != "standard"):  # TAB-THEME-SIZE-WIDTH.png
                        page.evaluate(LOOK_JS, [theme, width])
                        page.wait_for_timeout(1600)  # cards drawn at their size (the Sankey) rise in again
                        page.screenshot(path=out / f"{name}-{theme}-{size}-{width}.png", full_page=full_page)
                        if wide := sideways(page):
                            print(f"{theme}/{size}/{width}: {tab} scrolls sideways by {wide}px")
                        page.evaluate(LOOK_JS, [theme, "standard"])
                    if pages:
                        screens(page, out, f"{tab}-{theme}-{size}")
                    if wide := sideways(page):
                        print(f"{theme}/{size}: {tab} scrolls sideways by {wide}px")
                    if tab == "settings":
                        page.evaluate(SETTINGS_OPEN)
                        page.wait_for_timeout(300)
                        page.screenshot(path=out / f"settings-open-{theme}-{size}.png", full_page=full_page)
                        if said := save_unchanged(page):
                            print(f"{theme}/{size}: saving Settings as they are said: {said}")
                for tab, buttons, name in CLICKS:
                    if tab not in tabs:
                        continue
                    open_tab(page, url, tab, settle=0)
                    try:
                        for button in buttons:
                            page.get_by_role("button", name=button).first.click(timeout=5000)
                    except PlaywrightTimeout:
                        continue  # nothing to open, e.g. no jobs today, or no more than today's picks
                    page.wait_for_timeout(600)
                    page.screenshot(path=out / f"{name}-{theme}-{size}.png")
                # What you sent, on an application's page: attach a file and save an answer through the page.
                if "applied" in tabs:
                    open_tab(page, url, "applied", settle=0)
                    try:
                        fill_package(page)
                        page.screenshot(path=out / f"applied-sent-{theme}-{size}.png")
                    except PlaywrightTimeout as e:
                        print(f"{theme}/{size}: skipped applied-sent: {why_timed_out(e)}")
                # Chat: Today's floating panel, then the column in a job's details, each after one question.
                for name, button in (("chat-home", "Ask Pip"), ("chat-job", "Details")) if "today" in tabs else ():
                    open_tab(page, url, "today", settle=0)
                    try:
                        ask_first_suggestion(page, button)
                    except PlaywrightTimeout as e:
                        print(f"{theme}/{size}: skipped {name}: {e.message.splitlines()[0]}")
                        continue
                    page.screenshot(path=out / f"{name}-{theme}-{size}.png")
                for e in errors:
                    print(f"{theme}/{size}: page error: {e}")
                found += len(errors)
                page.close()
        browser.close()
    print(f"Wrote screenshots to {out}")
    return found


def demo(config: Path, out: Path, reply: str = CANNED):
    """The demo video's scenes, from the seeded demo watchlist (scripts/demo/seed.py): every tab, a job's details,
    the chat after one question, and the interviewing application's prep sheet."""
    out.mkdir(parents=True, exist_ok=True)
    config = config.expanduser().resolve()
    canned_chat(reply)
    with serving(config, band=False) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport=DEMO_VIEW, color_scheme="light", device_scale_factor=2)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        for tab in ("settings", "today", "queue", "applied", "skills"):
            open_tab(page, url, tab)
            if tab == "settings":
                hide_folder(page, config.parent)
            page.screenshot(path=out / f"{tab}.png")

        open_tab(page, url, "today")  # the top job's details: fit score, gaps, skills
        page.get_by_role("button", name="Details").first.click(timeout=5000)
        page.wait_for_timeout(900)
        page.screenshot(path=out / "details.png")

        open_tab(page, url, "today")  # the chat panel, after one suggested question
        ask_first_suggestion(page, "Ask Pip")
        page.wait_for_timeout(200)
        page.screenshot(path=out / "chat.png")

        open_tab(page, url, "applied")  # the interviewing application, and its prep sheet
        page.get_by_role("button", name="Details").nth(1).click(timeout=5000)
        page.wait_for_timeout(900)
        page.screenshot(path=out / "applied-details.png")
        with page.expect_popup() as opened:  # "Prep sheet ↗" opens the sheet in a new tab
            page.get_by_text("Prep sheet ↗").first.click(timeout=5000)
        sheet = opened.value
        sheet.wait_for_selector("h2:has-text(\"They'll likely ask\")", timeout=15000)
        sheet.wait_for_timeout(1200)
        sheet.screenshot(path=out / "prep.png")
        sheet.get_by_role("heading", name="They'll likely ask").scroll_into_view_if_needed()
        sheet.evaluate("document.evaluate(\"//h3[contains(., 'honest')]\", document, null, 9, null)"
                       ".singleNodeValue?.scrollIntoView({block: 'start'})")
        sheet.wait_for_timeout(500)
        sheet.screenshot(path=out / "prep-questions.png")
        sheet.close()
        for e in errors:
            print("page error:", e)
        browser.close()
    print(f"Wrote the demo's screenshots to {out}")


HEAD_TABS = ("today", "interviews", "queue", "applied", "company", "comps", "referrals", "coaching", "activity",
             "settings")
HEAD = "main .pagehead.pip-head"
# In the page: every one of the mascot's poses, named, in place of the page.
POSES_JS = """theme => {
  document.documentElement.dataset.theme = theme;
  const cell = name => {
    const d = document.createElement('div');
    d.style.cssText = 'display:grid;justify-items:center;gap:4px';
    d.append(mascot(name, 128), Object.assign(document.createElement('span'), { textContent: name }));
    return d;
  };
  const grid = document.createElement('div');
  grid.style.cssText = 'display:grid;grid-template-columns:repeat(5,1fr);gap:14px;padding:16px';
  grid.append(...Object.keys(PIP_MOODS).map(cell));
  document.body.replaceChildren(grid);
  document.body.style.cssText = 'margin:0;min-height:0';
}"""


HEAD_CHECK_JS = """() => {
  const box = s => document.querySelector(s)?.getBoundingClientRect();
  const head = 'main .pagehead.pip-head ';
  const pip = box(head + '.pip-spot'), say = box(head + '.pip-say');
  const title = box(head + 'h1'), info = box('#tabInfoBtn');
  if (!pip?.width || !say?.width) return [];  // the mascot is hidden
  const wrong = [];
  if (title.right > say.left + 1) wrong.push('the headline runs into the bubble');
  if (say.right > pip.left + 1) wrong.push('the bubble is not left of the mascot');
  const end = [...document.querySelector(head + 'h1').getClientRects()].at(-1);  // the title's last line
  if (end.right > info.left + 1 || info.right > say.left + 1) wrong.push('the "i" is not between title and bubble');
  if (pip.right > document.documentElement.clientWidth) wrong.push('the corner runs past the window');
  return wrong;
}"""


def headers(config: Path, out: Path, themes=("light", "dark"), sizes=("desktop",), tabs=HEAD_TABS):
    """Every tab's header (the headline, with Pip at the top right) cut out and laid on one contact sheet for each
    size, pip-tabs-SIZE.png: how the mascot looks from tab to tab without reading twenty pages. Company shows the first
    watched company. pip-tabs-poses.png has every pose, whatever the data shows today. A header out of place
    (HEAD_CHECK_JS; not on a phone, whose layout differs) is reported."""
    out.mkdir(parents=True, exist_ok=True)
    folder = config.expanduser().resolve().parent
    with serving(config) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for size in sizes:
            w, h = SIZES[size]
            if size != "phone":
                w = 900  # a window narrow enough that two headers read side by side
            shots = []
            for theme in themes:
                page = browser.new_page(viewport={"width": w, "height": h}, color_scheme=theme)
                page.goto(url)
                page.wait_for_selector(HEAD)
                company = page.evaluate("(c => c.name || c.board || '')(settings.companies[0] || {})")
                for tab in tabs:
                    open_tab(page, url, f"company/{company}" if tab == "company" else tab, settle=0)
                    page.wait_for_selector(f'{HEAD}[data-pip="{tab}"]:not([data-state="loading"])')
                    page.wait_for_load_state("networkidle")
                    # the bubble out, as the pointer on Pip has it, so its line is on the sheet
                    page.evaluate("s => { const say = document.querySelector(s); if (say) say.dataset.open = ''; }",
                                  f"{HEAD} .pip-say")
                    page.wait_for_timeout(1100)
                    hide_folder(page, folder)
                    # the theme asked for, whatever the watchlist says
                    page.evaluate("t => { document.documentElement.dataset.theme = t; }", theme)
                    for wrong in page.evaluate(HEAD_CHECK_JS) if size != "phone" else ():
                        print(f"{theme}/{size}: {tab} header: {wrong}")
                    box = page.locator(HEAD).bounding_box()
                    clip = {"x": 0, "y": max(0, box["y"] - 10), "width": w, "height": box["height"] + 20}
                    shots.append((theme, tab, page.screenshot(clip=clip, animations="disabled")))
                page.close()
            if size != "phone":  # one tab a row, its themes side by side
                shots.sort(key=lambda s: tabs.index(s[1]))
            _sheet(browser, shots, out / f"pip-tabs-{size}.png", w, columns=5 if size == "phone" else len(themes))
        poses = []
        for theme in themes:
            page = browser.new_page(viewport={"width": 900, "height": 200}, color_scheme=theme)
            page.goto(url)
            page.wait_for_selector(HEAD)
            page.wait_for_load_state("networkidle")
            page.evaluate(POSES_JS, theme)
            poses.append((theme, "every pose", page.locator("body").screenshot(animations="disabled")))
            page.close()
        _sheet(browser, poses, out / "pip-tabs-poses.png", 900, columns=1)
        browser.close()
    print(f"Wrote the header sheets to {out}")


ONBOARD_STEPS = ("about", "jobs", "where", "rest")
# The "where" step's look for companies (/api/discover), partway through, on made-up companies: a shot never reads a
# real board, and shows the run as it goes.
FAKE_DISCOVER = {"running": True, "seconds": 23, "error": "", "why": "", "progress": {
    "total": 40, "done": 17, "companies": 6, "matching": 14, "watching": 6, "failed": 0, "finished": False,
    "skipped": 0,
    "found": [{"company": c, "jobs": n, "board": "greenhouse:example"} for c, n in (
        ("Globex Health", 4), ("Initech", 2), ("Umbrella Clinics", 3), ("Hooli", 1), ("Vandelay Care", 3),
        ("Soylent Labs", 1))]}}
# In the page: first-run step n, in theme t at page width w, from its top.
ONBOARD_STEP_JS = """([n, t, w]) => {
  remember('onboarded', ''); onboarding.step = n; renderOnboarding();
  document.documentElement.dataset.theme = t; document.documentElement.dataset.width = w;
  scrollTo({ top: 0 });
}"""


def onboarding(config: Path, out: Path, themes=("light", "dark"), sizes=("desktop",), widths=("standard",)):
    """The first run's four steps (renderOnboarding), each the whole page, in each theme, size and page width:
    onboarding-STEP-THEME-SIZE[-WIDTH].png. Point -c at a first-run watchlist (scripts/demo/seed.py --fresh) so the
    steps show what a stranger sees. A script error is printed."""
    out.mkdir(parents=True, exist_ok=True)
    folder = config.expanduser().resolve().parent
    with serving(config) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in themes:
            for size in sizes:
                w, h = SIZES[size]
                page = browser.new_page(viewport={"width": w, "height": h}, color_scheme=theme)
                errors = []
                page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                page.route("**/api/discover", lambda route: route.fulfill(json=FAKE_DISCOVER))
                page.goto(url)
                page.wait_for_load_state("networkidle")
                for width in widths:
                    for n, step in enumerate(ONBOARD_STEPS):
                        page.evaluate(ONBOARD_STEP_JS, [n, theme, width])
                        page.wait_for_load_state("networkidle")
                        page.wait_for_timeout(1200)  # let entrance animations settle
                        hide_folder(page, folder)
                        tail = "" if width == "standard" else f"-{width}"
                        page.screenshot(path=out / f"onboarding-{step}-{theme}-{size}{tail}.png", full_page=True)
                for e in errors:
                    print(f"{theme}/{size}: page error: {e}")
                page.close()
        browser.close()
    print(f"Wrote the first run's screenshots to {out}")


LOOK_JS = "([t, w]) => { document.documentElement.dataset.theme = t; document.documentElement.dataset.width = w; }"


def filters(config: Path, out: Path, themes=("light", "dark"), sizes=("desktop",), widths=("standard",)):
    """The title and text filters in words: Settings' "What you're looking for" card (filters-settings-...png, with a
    title tried and an advanced rule's examples in) and Today's Filters dialog (filters-dialog-...png), in each theme,
    size and page width. A script error is printed."""
    out.mkdir(parents=True, exist_ok=True)
    folder = config.expanduser().resolve().parent
    with serving(config) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in themes:
            for size in sizes:
                w, h = SIZES[size]
                page = browser.new_page(viewport={"width": w, "height": h}, color_scheme=theme)
                errors = []
                page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                for width in widths:
                    tail = f"{theme}-{size}" + ("" if width == "standard" else f"-{width}")
                    page.set_viewport_size({"width": w, "height": 2800})  # the card whole, under the sticky header
                    open_tab(page, url, "settings/search")
                    page.evaluate(LOOK_JS, [theme, width])
                    card = page.locator("#set-filters")
                    card.get_by_label("Try a job title").fill("Platform Engineer Intern")
                    page.wait_for_load_state("networkidle")
                    page.wait_for_timeout(900)
                    hide_folder(page, folder)
                    card.screenshot(path=out / f"filters-settings-{tail}.png")
                    page.set_viewport_size({"width": w, "height": h})
                    open_tab(page, url, "today")
                    page.evaluate(LOOK_JS, [theme, width])
                    page.locator(".fbar .fbtn").click()
                    page.wait_for_timeout(600)
                    page.locator(".filters-dialog").screenshot(path=out / f"filters-dialog-{tail}.png")
                for e in errors:
                    print(f"{theme}/{size}: page error: {e}")
                page.close()
        browser.close()
    print(f"Wrote the filters' screenshots to {out}")


BRIEF = ".card.brief"
HEARD_WITHIN = 200_000  # ms: the voice being made (a first download included), then the brief read to its end


def briefs(config: Path, out: Path, themes=("light", "dark")):
    """Today with the morning brief started, in each theme (brief-THEME.png), read by the voice this computer gives
    it. The first is played to its end, and each prints its state and voice: a check of the real sound path, though the
    browser is headless and nothing is heard."""
    out.mkdir(parents=True, exist_ok=True)
    folder = config.expanduser().resolve().parent
    with serving(config) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for n, theme in enumerate(themes):
            w, h = SIZES["desktop"]
            page = browser.new_page(viewport={"width": w, "height": h}, color_scheme=theme)
            errors = []
            page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
            open_tab(page, url, "today")
            page.evaluate("t => { document.documentElement.dataset.theme = t; }", theme)
            page.locator("button.brief-play").click()
            page.wait_for_selector(f"{BRIEF}:not([data-state=writing]):not([data-state=preparing])",
                                   timeout=HEARD_WITHIN)
            page.wait_for_timeout(1200)
            hide_folder(page, folder)
            page.screenshot(path=out / f"brief-{theme}.png")
            box = page.locator(BRIEF)
            state = box.get_attribute("data-state")
            said = " ".join(box.locator(".brief-voice, .brief-note:visible").all_inner_texts()).strip()
            if state == "playing" and not n:
                page.wait_for_selector(f"{BRIEF}:not([data-state=playing])", timeout=HEARD_WITHIN)
                state = f"playing, then {box.get_attribute('data-state')}"
            print(f"{theme}: {state}: {said}")
            for error in errors:
                print(f"{theme}: script error: {error}")
            page.close()
        browser.close()
    print(f"Wrote the brief's screenshots to {out}")


# In the page: each visible run of text and its contrast against the flat colors behind it, as painted through the
# root's filter (the style's saturate or grayscale). Text over a gradient or a picture is not measured.
CONTRAST_JS = """() => {
  const ink = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgba = c => { ink.clearRect(0, 0, 1, 1); ink.fillStyle = c; ink.fillRect(0, 0, 1, 1);
    const d = ink.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const filter = getComputedStyle(document.documentElement).filter;
  const grey = /grayscale/.test(filter), sat = grey ? 0 : Number((/saturate\\(([\\d.]+)/.exec(filter) || [0, 1])[1]);
  const W = [.2126, .7152, .0722];
  const seen = c => { const y = c[0] * W[0] + c[1] * W[1] + c[2] * W[2];
    return [0, 1, 2].map(i => Math.max(0, Math.min(255, y + sat * (c[i] - y)))); };
  const lum = c => seen(c).reduce((sum, v, i) => { v /= 255;
    return sum + W[i] * (v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); }, 0);
  const over = (top, under) => [0, 1, 2].map(i => top[i] * top[3] + under[i] * (1 - top[3]));
  const page = rgba(getComputedStyle(document.documentElement).getPropertyValue("--bg"));
  const behind = el => { const layers = [];
    for (let e = el; e && e !== document.body; e = e.parentElement) {
      const s = getComputedStyle(e), c = rgba(s.backgroundColor);
      if (/url\\(|gradient\\(\\d+deg, rgb/.test(s.backgroundImage) && c[3] < .5) return null;
      if (c[3]) layers.push(c);
      if (c[3] >= .99) break;
    }
    return layers.reverse().reduce((under, top) => over(top, under), page); };
  const out = [];
  for (const el of document.querySelectorAll("body *")) {
    const text = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.nodeValue).join("").trim();
    if (!/[A-Za-z0-9]/.test(text) || !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
    if (el.closest("svg, [disabled]")) continue;
    const box = el.getBoundingClientRect(), s = getComputedStyle(el), bg = behind(el), fg = rgba(s.color);
    if (!box.width || !bg || !fg[3]) continue;
    const [a, b] = [lum(over(fg, bg)), lum(bg)].sort((x, y) => y - x);
    out.push({ what: el.tagName.toLowerCase() + [...el.classList].map(c => "." + c).join(""), text: text.slice(0, 40),
      ratio: Math.round((a + .05) / (b + .05) * 100) / 100 });
  }
  return out;
}"""
FAINT = 4.0   # a style's text under this contrast is reported, when it is also this much under what vivid gives it
LOST = 0.6


def faint(vivid: list, styled: list) -> list:
    """The text a style made hard to read: under FAINT:1 and at least LOST under the same text in vivid, one line for
    each kind of element, the faintest first."""
    was = {(t["what"], t["text"]): t["ratio"] for t in vivid}
    worst: dict = {}
    for t in styled:
        before = was.get((t["what"], t["text"]))
        if before is None or t["ratio"] >= FAINT or before - t["ratio"] < LOST:
            continue
        if t["what"] not in worst or t["ratio"] < worst[t["what"]][0]:
            worst[t["what"]] = (t["ratio"], before, t["text"])
    return sorted((ratio, before, what, text) for what, (ratio, before, text) in worst.items())


def styles(config: Path, out: Path, themes=("light", "dark"), sizes=("desktop",), tabs=("today",)):
    """Each of `tabs` in each of Settings → UI's styles (style-TAB-STYLE-THEME-SIZE.png), the part in view, reporting
    text that calm or mono made faint (faint). The style and theme are set on the page, not saved: the watchlist stays
    as it is."""
    out.mkdir(parents=True, exist_ok=True)
    folder = config.expanduser().resolve().parent
    with serving(config) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in themes:
            for size in sizes:
                w, h = SIZES[size]
                page = browser.new_page(viewport={"width": w, "height": h}, color_scheme=theme)
                page.on("pageerror", lambda e: print(f"page error: {e}"))
                for tab in tabs:
                    open_tab(page, url, tab)
                    vivid = []
                    for style in STYLES:  # vivid first: what the others are measured against
                        page.evaluate("d => applyDisplay(d)", {"theme": theme, "style": style})
                        if "/" not in tab:  # drawn again, as on coming to the tab: words follow the style too
                            page.evaluate("t => go(t)", tab)
                        page.wait_for_timeout(1200)
                        hide_folder(page, folder)
                        page.screenshot(path=out / f"style-{tab}-{style}-{theme}-{size}.png", animations="disabled")
                        texts = page.evaluate(CONTRAST_JS)
                        vivid = vivid or texts
                        for ratio, before, what, text in faint(vivid, texts):
                            print(f"{theme}/{size}: {tab} in {style}: {ratio}:1 (vivid {before}) {what} {text!r}")
                page.close()
        browser.close()
    print(f"Wrote the styles' screenshots to {out}")


def chat_panel(config: Path, out: Path, themes=("light", "dark"), sizes=("desktop",), reply: str = CANNED):
    """The floating Ask Pip panel (chat-panel-SCENE-THEME-SIZE.png): greeting on Queue, thinking, replied, still open
    on Settings, dragged elsewhere, expanded, in the mono style, on the Wide page, in a short window, and the chat
    in a job's details thinking and replied."""
    out.mkdir(parents=True, exist_ok=True)
    folder = config.expanduser().resolve().parent
    canned_chat(reply, wait=6, status="Reading about 900 words of your data")
    with serving(config) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in themes:
            for size in sizes:
                w, h = SIZES[size]
                page = browser.new_page(viewport={"width": w, "height": h}, color_scheme=theme)
                page.on("pageerror", lambda e: print(f"page error: {e}"))

                def snap(scene, page=page, name=f"{theme}-{size}"):
                    page.wait_for_timeout(700)
                    hide_folder(page, folder)
                    page.screenshot(path=out / f"chat-panel-{scene}-{name}.png")

                open_tab(page, url, "queue")
                page.evaluate("d => applyDisplay(d)", {"theme": theme, "style": "vivid"})  # whatever is saved
                corner = {"x": w - 360, "y": h - 120, "width": 360, "height": 120}
                page.wait_for_timeout(900)
                page.screenshot(path=out / f"chat-button-rest-{theme}-{size}.png", clip=corner)
                page.locator(".cd-fab").hover()
                page.wait_for_timeout(1100)  # the label has rolled out
                page.screenshot(path=out / f"chat-button-hover-{theme}-{size}.png", clip=corner)
                page.locator(".cd-fab").click()
                snap("greeting")
                page.locator(".cd-pop .cd-suggest button").first.click()
                page.wait_for_timeout(3000)
                snap("thinking")
                done = "!document.querySelector('.cd-stop')"
                page.wait_for_function(done, timeout=20000)
                snap("replied")
                page.evaluate("t => go(t)", "settings")
                page.wait_for_load_state("networkidle")
                snap("settings")
                title = page.locator(".cd-pop .cd-title").bounding_box()
                page.mouse.move(title["x"] + 8, title["y"] + 8)
                page.mouse.down()
                page.mouse.move(w * .3, h * .3, steps=5)
                page.mouse.up()
                snap("moved")
                page.get_by_role("button", name="Expand to a large view").click()
                snap("expanded")
                page.keyboard.press("Escape")
                page.evaluate("d => applyDisplay(d)", {"theme": theme, "style": "mono"})
                page.locator(".cd-pop [aria-label='Start over']").click()
                snap("mono")
                page.locator(".cd-pop .cd-suggest button").first.click()
                page.wait_for_timeout(600)
                snap("mono-thinking")
                page.wait_for_function(done, timeout=20000)
                page.evaluate("d => applyDisplay(d)", {"theme": theme, "style": "vivid", "width": "wide"})
                page.evaluate("t => go(t)", "today")
                page.wait_for_load_state("networkidle")
                snap("wide")
                page.get_by_role("button", name="Back to the corner").click()
                page.set_viewport_size({"width": w, "height": 620})  # a short window
                page.locator(".cd-pop [aria-label='Start over']").click()
                page.locator(".cd-pop .cd-suggest button").first.click()
                page.wait_for_timeout(2000)
                snap("short-thinking")
                page.wait_for_function(done, timeout=20000)
                snap("short-replied")
                page.set_viewport_size({"width": w, "height": h})
                page.locator(".cd-pop [aria-label='Start over']").click()
                page.locator(".cd-pop [aria-label='Close']").click()
                page.get_by_role("button", name="Details").first.click(timeout=5000)
                page.locator(".job-chat .cd-suggest button").first.click()
                page.wait_for_timeout(3000)
                snap("job-thinking")
                page.wait_for_function(done, timeout=20000)
                snap("job-replied")
                page.close()
        browser.close()
    print(f"Wrote the chat panel's screenshots to {out}")


TABLE_TABS = ("today", "queue", "applied")
# In the page: the lists as tables, in this style, theme and page width, without saving any of it.
AS_TABLE_JS = """d => { settings.display = { ...(settings.display || {}), list: "table" };
  applyDisplay({ ...settings.display, ...d }); }"""


def tables(config: Path, out: Path, themes=("light", "dark"), sizes=("laptop",), widths=("standard",),
           tabs=TABLE_TABS):
    """Today, Queue and Applications as tables (table-TAB-THEME-SIZE-WIDTH.png), then Today with the Columns menu open
    and in the calm and mono styles. The watchlist stays as it is. A table or page scrolling sideways is reported."""
    out.mkdir(parents=True, exist_ok=True)
    folder = config.expanduser().resolve().parent
    with serving(config) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in themes:
            for size in sizes:
                w, h = SIZES[size]
                page = browser.new_page(viewport={"width": w, "height": h}, color_scheme=theme)
                page.on("pageerror", lambda e: print(f"page error: {e}"))

                def take(tab, width, style="vivid", name="", menu=False, page=page, theme=theme, at=f"{theme}-{size}"):
                    open_tab(page, url, tab, settle=0)
                    page.evaluate(AS_TABLE_JS, {"theme": theme, "width": width, "style": style})
                    page.evaluate("t => go(t)", tab)
                    page.wait_for_load_state("networkidle")
                    page.wait_for_timeout(1200)
                    if menu:
                        page.locator(".sh-cols summary").click()
                        page.wait_for_timeout(300)
                    hide_folder(page, folder)
                    page.screenshot(path=out / f"table-{name or tab}-{at}-{width}.png", animations="disabled")
                    if over := sideways(page):
                        print(f"{at}/{width}: {name or tab} scrolls sideways by {over}px")
                    inner = page.evaluate("() => [...document.querySelectorAll('.apps-wrap')]"
                                          ".map(e => e.scrollWidth - e.clientWidth).find(n => n > 0) || 0")
                    if inner:
                        print(f"{at}/{width}: {name or tab}'s table scrolls sideways by {inner}px")

                for width in widths:
                    for tab in tabs:
                        take(tab, width)
                take("today", widths[0], name="columns", menu=True)
                for style in ("calm", "mono"):
                    take("today", widths[0], style=style, name=style)
                page.close()
        browser.close()
    print(f"Wrote the tables' screenshots to {out}")


def _sheet(browser, shots, path: Path, width: int, columns: int):
    """The cut-outs ((theme, name, png) each) as one picture, each under its name, `columns` to a row."""
    cells = "".join(f'<figure><figcaption>{tab} · {theme}</figcaption><img src="data:image/png;base64,'
                    f'{base64.b64encode(png).decode()}" width="{width}"></figure>' for theme, tab, png in shots)
    page = browser.new_page(viewport={"width": columns * (width + 12) + 12, "height": 200})
    page.set_content('<style>body{margin:0;padding:12px;background:#767b8c;font:600 12px system-ui;color:#fff;'
                     f'display:grid;gap:12px;grid-template-columns:repeat({columns},{width}px);align-items:start}}'
                     'figure{margin:0}figcaption{padding:0 0 3px}img{display:block;border-radius:8px}</style>' + cells)
    page.screenshot(path=path, full_page=True)
    page.close()


def logo(out: Path, size: int = 512):
    """The page's brand mark (the first <svg> in its header) as a square PNG, logo.png in out: for a listing or
    an avatar, drawn from the page itself so it never drifts from it."""
    out.mkdir(parents=True, exist_ok=True)
    page_html = (Path(__file__).parent.parent / "jobwatch" / "static" / "index.html").read_text(encoding="utf-8")
    mark = page_html[page_html.index("<svg", page_html.index('class="brand"')):]
    mark = mark[:mark.index("</svg>") + len("</svg>")]
    mark = mark.replace('width="28" height="28"', f'width="{size}" height="{size}"', 1)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": size, "height": size})
        page.set_content(f'<body style="margin:0;background:transparent">{mark}</body>')
        page.locator("svg").screenshot(path=out / "logo.png", omit_background=True)
        browser.close()
    print(f"Wrote {out / 'logo.png'} ({size}x{size})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-c", "--config", type=Path)
    ap.add_argument("-o", "--out", type=Path, default=Path("shots"))
    ap.add_argument("--theme", choices=["light", "dark"], action="append")
    ap.add_argument("--size", choices=list(SIZES), action="append")
    ap.add_argument("--viewport", action="store_true", help="only the visible part, not the whole page")
    ap.add_argument("--no-band", action="store_true", help="leave off the strip that says it's a demo or copy: "
                    "for a store listing's screenshots (of made-up data only)")
    ap.add_argument("--tab", choices=ALL_TABS, action="append", help="only this tab (and what opens on it)")
    ap.add_argument("--pages", action="store_true", help="each tab a screen at a time too (TAB-THEME-SIZE-p1.png...)")
    ap.add_argument("--demo", action="store_true", help="the README demo video's scenes (scripts/demo)")
    ap.add_argument("--reply", type=Path, metavar="FILE", help="what the chat answers, instead of a generic reply")
    ap.add_argument("--headers", action="store_true", help="every tab's header, with the mascot, on one contact "
                    "sheet for each size (pip-tabs-SIZE.png; sizes: desktop unless given), reporting one out of place")
    ap.add_argument("--logo", type=int, nargs="?", const=512, metavar="SIZE",
                    help="only the brand mark, as a SIZE-pixel square logo.png (default 512); needs no watchlist")
    ap.add_argument("--brief", action="store_true", help="Today with the morning brief being read, with this "
                    "computer's voice (brief-THEME.png), the first one played to its end")
    ap.add_argument("--onboarding", action="store_true", help="the first run's four steps, whole pages "
                    "(onboarding-STEP-THEME-SIZE.png; sizes: desktop unless given), from a --fresh demo watchlist")
    ap.add_argument("--filters", action="store_true", help="the title and text filters in words: Settings' card and "
                    "Today's Filters dialog (filters-*-THEME-SIZE.png; sizes: desktop unless given)")
    ap.add_argument("--width", choices=["standard", "wide", "full"], action="append",
                    help="with --onboarding, --filters or --table: the page-width setting to take it at (standard "
                    "unless given)")
    ap.add_argument("--table", action="store_true", help="Today, Queue and Applications as tables, the Columns menu, "
                    "calm and mono (table-TAB-THEME-SIZE-WIDTH.png; sizes: laptop unless given)")
    ap.add_argument("--styles", action="store_true", help="Today (or --tab) in each of Settings → UI's styles "
                    "(style-TAB-STYLE-THEME-SIZE.png; sizes: desktop unless given)")
    ap.add_argument("--chat", action="store_true", help="the floating chat panel: greeting, thinking, replied, "
                    "moved, expanded, mono, Wide, a short window and a job's details "
                    "(chat-panel-SCENE-THEME-SIZE.png; sizes: desktop unless given)")
    ap.add_argument("--strict", action="store_true", help="exit 1 if the page had a script error or a console error "
                    "(a failed request among them) on any tab, dialog or chat it took")
    args = ap.parse_args()
    if args.logo:
        return logo(args.out, args.logo)
    if not args.config:
        ap.error("-c/--config is required (except with --logo)")
    reply = args.reply.read_text(encoding="utf-8").strip() if args.reply else CANNED
    if args.brief:
        return briefs(args.config, args.out, tuple(args.theme or ("light", "dark")))
    if args.headers:
        return headers(args.config, args.out, tuple(args.theme or ("light", "dark")),
                       tuple(args.size or ("desktop",)))
    if args.onboarding:
        return onboarding(args.config, args.out, tuple(args.theme or ("light", "dark")),
                          tuple(args.size or ("desktop",)), tuple(args.width or ("standard",)))
    if args.styles:
        return styles(args.config, args.out, tuple(args.theme or ("light", "dark")),
                      tuple(args.size or ("desktop",)), tuple(args.tab or ("today",)))
    if args.table:
        return tables(args.config, args.out, tuple(args.theme or ("light", "dark")), tuple(args.size or ("laptop",)),
                      tuple(args.width or ("standard",)), tuple(args.tab or TABLE_TABS))
    if args.chat:
        return chat_panel(args.config, args.out, tuple(args.theme or ("light", "dark")),
                          tuple(args.size or ("desktop",)), reply)
    if args.filters:
        return filters(args.config, args.out, tuple(args.theme or ("light", "dark")),
                       tuple(args.size or ("desktop",)), tuple(args.width or ("standard",)))
    if args.demo:
        return demo(args.config, args.out, reply)
    sizes = tuple(args.size or ("wide", "desktop"))  # ultrawide and phone only when asked for
    errors = shoot(args.config, args.out, tuple(args.theme or ("light", "dark")), sizes, full_page=not args.viewport,
                   reply=reply, tabs=tuple(args.tab or TABS), pages=args.pages,
                   widths=tuple(args.width or ("standard",)), band=not args.no_band)
    if args.strict and errors:
        print(f"{errors} page or console errors")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
