"""The extension's scenes: Chrome's side panel docked beside a page, as it sits in the browser.

Automation can't click the toolbar button that opens the real side panel, so the panel's own page is framed on the
right of the tab (the same code and the same stand-in jobwatch as chrome-extension/tools), pinned to that tab. The
cursor is the recorder's, over both. The forms and the LinkedIn list are the demo pages in chrome-extension/demo,
served under the boards' addresses; every name in them is made up.
"""

from __future__ import annotations

import re

PANEL_WIDTH = 440
FORM_URL = ("jobs.ashbyhq.com", "/initech/5d1a/application")  # demo/suggest.html: sure answers and suggestions
LIST_URL = ("www.linkedin.com", "/jobs/collections/recommended")


def form_url(demo) -> str:
    return demo.stack.url(*FORM_URL)


def list_url(demo) -> str:
    return demo.stack.url(*LIST_URL)


def helper(demo):
    """An extension page kept open off camera, to ask Chrome for a tab's id and to read what is drawn on it."""
    page = demo.extra.get("helper")
    if page is None:
        page = demo.extra["helper"] = demo.stack.extension_page("options.html")
    return page


def prepare_suggestions(demo) -> None:
    """The stand-in jobwatch's answers for the demo application (the on-form suggestions video's: a made-up person,
    company and round figures), with suggestions turned on and the job's own tailored resume kept with it, which the
    one press attaches. Settings > Wait for my click is left as it comes."""
    import suggest_video as film  # chrome-extension/tools, on the path since demo_running(extension=True)

    server = demo.stack.server
    server.tailored, server.auto_draft = True, False  # tailored by the person: not an auto draft
    server.pay = {"value": film.PAY, "why": film.PAY_WHY, "panel": film.PAY_PANEL}
    server.draft_answer = film.ESSAY
    server.draft_rules = {"how many years": film.YEARS_DRAFT}
    server.draft_delay = 0.4  # a model takes a moment: the progress line shows
    helper(demo).evaluate("() => chrome.storage.local.set({ autoDraft: true })")


def tags(demo, rec) -> list:
    """The "check" tags on the form, as drawn (their roots are closed to the page): where each is, and why."""
    import harness

    tab = harness.tab_id_for(helper(demo), rec.page.url)
    return helper(demo).evaluate(
        "async (tab) => (await chrome.scripting.executeScript({ target: { tabId: tab },"
        " func: () => globalThis.JWPage.tags() }))[0].result", tab) or []


def wait_for_tags(demo, rec, count: int, seconds: float = 30) -> list:
    """Hold until the form carries `count` "check" tags."""
    for _ in range(int(seconds * 5)):
        found = tags(demo, rec)
        if len(found) >= count:
            return found
        rec.page.wait_for_timeout(200)
    raise AssertionError(f"only {len(tags(demo, rec))} of {count} suggestions reached the form")


def one_press(demo, both, panel) -> None:
    """Press Fill this application, which reads the form and puts the sure answers in, and hold until every suggestion
    is on the form too; fails the scene when the answers did not go in."""
    panel.click("#lead-go", after=0.8)
    panel.page.get_by_text(re.compile(r"\d+ filled")).first.wait_for(timeout=20000)
    wait_for_tags(demo, both.form, 4)


def hover_essay_tag(demo, rec) -> None:
    """Glide onto the drafted essay's tag, so its line shows (the one tag that quotes neither a fact nor the pay)."""
    essay = next(t for t in tags(demo, rec) if "Based on" not in t["why"] and "midpoint" not in t["why"])
    rec.glide(essay["left"] + 40, (essay["top"] + essay["bottom"]) / 2)


def dock(rec, demo, width: int = PANEL_WIDTH):
    """Frame the side panel on the right of the page, as Chrome docks it (for a list page; an application's form goes
    through beside.py, so its tags are laid out in the form); returns its frame locator."""
    stack = demo.stack
    import harness  # chrome-extension/tools, on the path since demo_running(extension=True)

    page = rec.page
    tab = harness.tab_id_for(helper(demo), page.url)
    src = f"chrome-extension://{stack.extension_id}/sidepanel.html?tab={tab}"
    page.evaluate("""([src, w]) => {
        document.documentElement.style.cssText += "margin-right:" + w + "px";
        const f = document.createElement("iframe");
        f.id = "jw-panel"; f.src = src;
        f.style.cssText = "position:fixed;top:0;right:0;width:" + w + "px;height:100vh;border:0;" +
          "background:#fff;box-shadow:-8px 0 30px rgba(20,18,43,.18);z-index:2147483000";
        document.body.appendChild(f);
    }""", [src, width])
    calm(rec)
    return panel(rec)


def calm(rec) -> None:
    """Leave out the panel's card about reading postings in the background, which no scene uses (it shows whenever
    the panel is paired). Nothing else of the panel is changed."""
    rec.page.frame_locator("#jw-panel").locator("body").evaluate(
        "() => { const s = document.createElement('style');"
        " s.textContent = '#auto-read { display: none !important; }'; document.head.append(s); }")


def panel(rec):
    return rec.page.frame_locator("#jw-panel")
