"""The videos' stories: each scene's narration and what the mouse does while it is said.

Short, plain sentences. Show the page and the side panel, never a command (the uv install is the one
exception, in the getting-started video). Scenes run on the made-up demo (scripts/demo/seed.py)."""

from __future__ import annotations

from common import Scene, Video, cue_times
from extension import dock, hover_essay_tag, list_url, one_press

ABOUT = "Senior software engineer. I want to build LLM products again, and I'd rather join a smaller company."


# -- finding things on the page --------------------------------------------------------------------------------------

def seg(label: str, option: str) -> str:
    """The option button of the segmented control under a hint reading `label` (Today's Narrow down chips)."""
    return f".hint:has-text('{label}') + .seg-ctl >> text='{option}'"


def btn(rec, name: str, scope: str | None = None, exact: bool = True):
    root = rec.page.locator(scope).first if scope else rec.page
    return root.get_by_role("button", name=name, exact=exact).first


def tab(rec, name: str):
    return rec.page.locator(f"#tabs button[data-tab='{name}']")


def in_card(rec, text: str, button: str):
    """The button reading `button` on the card that says `text`."""
    return rec.page.locator(f".card:has-text(\"{text}\") button:has-text(\"{button}\")").first


def said(rec, text: str):
    return rec.page.get_by_text(text).first


def sub(rec, name: str):
    """A Settings sub tab (the sticky bar under the header)."""
    return rec.page.get_by_role("tab", name=name)


def close(rec):
    rec.press("Escape", after=0.5)


# -- Today -----------------------------------------------------------------------------------------------------------

def today_ranked(rec, demo):
    """The best fits first, and what each says: why it fits, and what's missing."""
    rec.hold(1.8)
    rec.scroll_to(".card:has-text('Senior ML Platform Engineer')", margin=16)
    rec.point_at(said(rec, "Platform and Python work match"))
    rec.hold(1.4)
    rec.point_at(said(rec, "Hands-on GPU serving"))
    rec.hold(1.2)


def today_chips(rec, demo):
    """Today opens on Fit 80+ and a Top pay chip; the two Show/Hide switches keep the rest in reach."""
    rec.hold(1.4)
    rec.point_at(seg("Fit score", "80+"))
    rec.hold(0.4)
    rec.point_at(seg("Top pay", "$175K+"))
    rec.hold(0.4)
    rec.click(seg("No score yet", "Hide"), after=1.0)
    rec.click(seg("No pay clue", "Hide"), after=1.0)
    rec.click(seg("No score yet", "Show"), after=0.5)
    rec.click(seg("No pay clue", "Show"), after=0.5)


def triage(rec, demo):
    """Quick triage: one job at a time, Q queues it and S skips it."""
    rec.hold(0.5)
    rec.click(btn(rec, "Quick triage", exact=False), after=1.6)
    rec.press("q", after=1.4)
    rec.press("s", after=1.4)
    close(rec)


def triage_then_queue(rec, demo):
    triage(rec, demo)
    rec.click(tab(rec, "queue"), after=0.8)
    rec.point_at(".card:has(button:has-text('I applied'))")
    rec.hold(0.8)


def why_score(rec, demo):
    """Open Details: why it scored what it did."""
    rec.click(in_card(rec, "Senior Data Platform Engineer", "Details"), after=1.4)
    rec.wheel(380, at=(520, 520))
    rec.hold(0.6)
    close(rec)


def queue_one(rec, demo):
    rec.click(in_card(rec, "Senior Data Platform Engineer", "Queue"), after=1.2)
    rec.click(tab(rec, "queue"), after=1.0)
    rec.point_at(".card:has(button:has-text('I applied'))")


def queue_tab(rec, demo):
    rec.hold(1.0)
    rec.point_at(said(rec, "Ask for a referral"))
    rec.hold(0.8)
    rec.point_at(".card:has(button:has-text('I applied'))")
    rec.hold(0.8)


def i_applied(rec, demo):
    rec.hold(0.8)
    rec.click(btn(rec, "I applied", exact=False), after=1.4)
    rec.click(tab(rec, "applied"), after=1.0)


def add_a_job(rec, demo):
    rec.click(btn(rec, "Add a job", exact=False), after=0.6)
    rec.type(rec.page.get_by_placeholder("Company", exact=True), "Umbrella")
    rec.type(rec.page.get_by_placeholder("Job title", exact=True), "Staff Engineer")
    rec.hold(0.8)


# -- applications -----------------------------------------------------------------------------------------------------

def tracking(rec, demo):
    rec.hold(1.2)
    rec.point_at(said(rec, "Your move"))
    rec.hold(0.8)
    rec.point_at(".pipeline")
    rec.hold(0.6)
    rec.scroll(300)
    rec.hold(1.0)


def quiet(rec, demo):
    rec.scroll_to("summary:has-text('Gone quiet')", margin=140)
    rec.click("summary:has-text('Gone quiet')", after=0.8)
    rec.scroll_to("summary:has-text('Gone quiet')", margin=24)
    rec.point_at(".quiet-bar")
    rec.hold(1.2)


def interviews(rec, demo):
    rec.hold(1.2)
    rec.point_at(said(rec, "Recruiter screen"))
    rec.hold(0.6)
    rec.point_at(said(rec, "Initech onsite"))
    rec.hold(0.8)


def company_page(rec, demo):
    rec.press("/", after=1.0)
    rec.type("#jump", "initech", delay=0.06, after=0.8)
    rec.press("ArrowDown", after=0.3)
    rec.press("Enter", after=1.4)
    rec.hold(0.6)


def what_you_sent(rec, demo):
    rec.click(in_card(rec, "Initech", "Details"), after=1.2)
    rec.page.get_by_role("heading", name="What you sent").first.scroll_into_view_if_needed()
    rec.hold(2.0)
    close(rec)


def calendar_button(rec, demo):
    rec.point_at(btn(rec, "Add to calendar", exact=False))
    rec.hold(0.8)


# -- prep, comps, contacts ----------------------------------------------------

def _prep(rec, after: float = 1.4):
    rec.click(in_card(rec, "Initech", "Details"), after=1.0)
    rec.wheel(900, at=(520, 520))  # Practice is further down the dialog, which scrolls on its own
    btn(rec, "Practice").scroll_into_view_if_needed()
    rec.click(btn(rec, "Practice"), after=after)


def open_prep(rec, demo):
    """Open the prep sheet and point at what it gives you."""
    _prep(rec)
    for name in ("Find a story", "Mock interview", "Voice interview"):
        rec.point_at(btn(rec, name, exact=False))
        rec.hold(0.5)


def prep_asks(rec, demo):
    """Their asks next to your closest resume line (the dialog scrolls, the buttons stay in view above)."""
    _prep(rec)
    rec.wheel(380, at=(768, 520))
    rec.hold(0.8)
    rec.wheel(380, at=(768, 520))
    rec.hold(0.8)


def practised(rec, demo):
    _prep(rec, after=1.2)
    rec.page.get_by_role("heading", name="Practised answers").first.scroll_into_view_if_needed()
    rec.hold(2.0)


def comps(rec, demo):
    rec.hold(1.2)
    rec.point_at(said(rec, "Strong career value."))
    rec.hold(0.6)
    rec.scroll_to(rec.page.get_by_text("Include applications still at applied").first)
    rec.hold(1.0)


def referrals(rec, demo):
    rec.hold(1.0)
    rec.point_at(said(rec, "Maya Okafor"))
    rec.hold(0.8)
    rec.click(rec.page.get_by_role("button", name="Priya Raman: no preference", exact=False).first, after=1.2)


# -- settings and AI ---------------------------------------------------------------------------------------------------

def ai_writers(rec, demo):
    demo.hide_path(rec.page)
    rec.scroll_to("#set-writers")
    rec.hold(1.2)
    rec.point_at("#set-writers >> text=Stays on this computer")
    rec.hold(1.0)
    rec.point_at("#set-writers >> text=May leave this computer")
    rec.hold(1.2)


def ai_tiles(rec, demo):
    demo.hide_path(rec.page)
    rec.scroll_to(".ai-tiles")
    tiles = rec.page.locator(".ai-tile")
    for i in range(tiles.count()):
        rec.point_at(tiles.nth(i))
        rec.hold(0.9)


def ai_chain(rec, demo):
    demo.hide_path(rec.page)
    rec.scroll_to(".ai-chain", margin=160)
    rec.hold(0.8)
    rec.point_at(".ai-chain")
    rec.hold(1.0)


def ai_usage(rec, demo):
    demo.hide_path(rec.page)
    rec.scroll_to(".use-order", margin=160)
    rec.point_at(".use-order")
    rec.hold(1.2)


def settings_alerts(rec, demo):
    demo.hide_path(rec.page)
    rec.hold(1.0)
    rec.point_at("#set-alerts h3")
    rec.hold(1.2)


# -- onboarding ---------------------------------------------------------------

def onboard_about(rec, demo):
    rec.hold(1.2)
    rec.click(btn(rec, "Let's start", exact=False), after=1.0)
    rec.type(rec.page.get_by_placeholder("e.g. Eight years", exact=False), ABOUT, delay=0.02)
    from demo.seed import RESUME

    rec.click("summary:has-text('Paste the text instead')", after=0.5)
    box = rec.page.get_by_placeholder("Paste the text of your resume", exact=False)
    box.fill(RESUME)
    rec.click(btn(rec, "Use this text"), after=0.8)
    rec.click(btn(rec, "Save and continue", exact=False), after=1.0)


def skip_to(rec, target):
    """Onboarding's place isn't kept when the page reloads, so a scene that opens on a later step gets there first,
    skipping ahead until `target` shows, off the recording (begin() restarts the clip's start)."""
    for _ in range(4):
        if target.count():
            break
        btn(rec, "Skip for now").click()
        rec.page.wait_for_timeout(900)
    rec.begin()


def onboard_jobs(rec, demo):
    title = rec.page.get_by_placeholder("e.g. Data Engineer", exact=False)
    skip_to(rec, title)
    rec.hold(1.0)
    rec.point_at(title)
    rec.hold(0.8)
    rec.click(btn(rec, "Remote only", exact=False), after=1.2)
    rec.scroll_to(rec.page.get_by_text("Pay you'd like").first, margin=120)
    rec.hold(1.0)


def onboard_companies(rec, demo):
    box = rec.page.get_by_placeholder("Company name, or paste a link", exact=False)
    skip_to(rec, box)
    rec.hold(1.0)
    rec.point_at(said(rec, "Finding companies for you"))
    rec.hold(1.4)
    rec.click("summary:has-text('Add one yourself')", after=0.6)
    rec.point_at(box)
    rec.hold(1.2)


def onboard_ai(rec, demo):
    skip_to(rec, rec.page.get_by_text("Two extras"))
    rec.hold(1.0)
    rec.point_at(said(rec, "Fit scores and the chat"))
    rec.hold(1.2)
    rec.point_at(said(rec, "Job-alert emails"))
    rec.hold(1.2)


# -- the extension -----------------------------------------------------------

APPLY_SAY = ("On the company's own form, the extension needs one press: Fill this application. "
             "Your sure answers go straight in. "
             "The rest it suggests, writes onto the form, and tags to check. "
             "Essays are drafted from your resume and stories. "
             "The side panel says what to do next, and your pay figure waits for your click. "
             "You press Submit. jobwatch never does.")
APPLY_CUES = ("The rest", "Essays", "The side panel", "your pay figure", "You press Submit")


def ext_apply(both, demo):
    """The application with the side panel beside it: one button in the spotlight, one press that fills, the
    suggestions tagged "check", the drafted essay, "Next:", the answer that waits for a click, and the person's own
    Submit."""
    import suggest_video as film  # chrome-extension/tools: the spotlight on the panel's one button

    at = dict(zip(APPLY_CUES, cue_times(APPLY_SAY, APPLY_CUES), strict=True))
    panel = both.panel_side()
    panel.page.locator("#lead-go").wait_for(timeout=20000)
    panel.hold(0.8)
    panel.page.evaluate(film.SPOTLIGHT, "#lead-go")
    panel.hold(3.4)
    panel.page.evaluate(film.SPOTLIGHT, "")
    panel.hold(0.4)
    one_press(demo, both, panel)

    form = both.page_side()
    both.hold_until(at["The rest"])
    form.scroll_to("label[for=sal]", margin=24)
    both.hold_until(at["Essays"])
    hover_essay_tag(demo, form)
    both.hold_until(at["The side panel"])
    form.page.mouse.move(2, 2)

    panel = both.panel_side()
    panel.point_at("#next")
    both.hold_until(at["your pay figure"])
    panel.click("#waiting .put", after=0.8)
    both.hold_until(at["You press Submit"] - 0.8)

    form = both.page_side()
    form.scroll_to("label[for=years]", margin=60)
    form.click("._yesno_[data-name=flux] button:nth-child(2)", after=0.5)
    form.click("button[type=submit]", after=1.0)


EDITS_SAY = "Change an answer before you send it, and jobwatch drafts your next one from your version."


def edits_card(playwright, work) -> str:
    """"Your edits teach the next draft", from close-ups of the real extension (a headless window): the on-form
    suggestions video's own card, at this reel's size."""
    import suggest_video as film

    work.mkdir(parents=True, exist_ok=True)
    return film.usp_html(film.edit_stills(work, playwright), size=(1920, 1080))


def bridge_card(playwright, work) -> str:
    """A short transition, before the extension's scene: where the next scene is."""
    import cards

    return cards.bridge_card("Now, on the application page itself")


def bridge_scene() -> Scene:
    return Scene("Now, on the application page itself.", html=bridge_card, seconds=2.5, name="bridge")


def edits_scene() -> Scene:
    return Scene(EDITS_SAY, html=edits_card, seconds=7.0, name="edits")


def _passive_on(rec, demo):
    helper = demo.extra.get("helper") or demo.stack.extension_page("options.html")
    demo.extra["helper"] = helper
    demo.stack.server.features = ["posting", "import-list"]
    rec.page.reload()
    rec.page.wait_for_timeout(800)


def ext_list(rec, demo):
    _passive_on(rec, demo)
    panel = dock(rec, demo)
    panel.locator("#import-list").wait_for(state="visible", timeout=20000)
    rec.hold(0.8)
    rec.click(panel.locator("#import-list"), after=0.5)
    panel.locator(".row .badge").first.wait_for(timeout=30000)
    rec.hold(2.0)


def to_watch(rec, demo):
    rec.scroll_to(rec.page.get_by_text("Companies to watch").first)
    rec.hold(1.2)


# -- the terminal card (the one command) ----------------------------------------------------------------------------

INSTALL = """<!doctype html><meta charset="utf-8"><style>
* { margin: 0; box-sizing: border-box } body { width: 1920px; height: 1080px; background: #0e0d1f; display: grid;
  place-items: center; font-family: -apple-system, sans-serif; color: #f4f3ff;
  background: radial-gradient(1500px 900px at 85% -10%, #4b2bb8 0%, transparent 60%), #0e0d1f }
.term { width: 1200px; border-radius: 22px; overflow: hidden; box-shadow: 0 40px 100px rgba(0,0,0,.55);
  border: 1px solid rgba(255,255,255,.14) }
.bar { background: #24223a; padding: 16px 22px; display: flex; gap: 10px }
.bar i { width: 16px; height: 16px; border-radius: 50%; background: #ff5f57 }
.bar i:nth-child(2) { background: #febc2e }
.bar i:nth-child(3) { background: #28c840 }
.body { background: #14131f; padding: 48px 60px; font: 40px/1.5 "SF Mono", Menlo, monospace; color: #7ee2a8;
  height: 330px }
.ln { display: block; white-space: nowrap }
.cmd { display: inline-block; overflow: hidden; white-space: nowrap; width: 0; vertical-align: bottom;
  color: #e6e4f5 }
.c1 { animation: t1 1.6s steps(39) .5s forwards } .c2 { animation: t2 1.2s steps(24) 2.6s forwards }
.c3 { animation: t3 .8s steps(11) 4.4s forwards }
.cur { display: inline-block; width: 20px; height: 40px; background: #b9a8ff; vertical-align: bottom;
  animation: blink .8s steps(1) infinite }
@keyframes t1 { to { width: 39ch } } @keyframes t2 { to { width: 24ch } } @keyframes t3 { to { width: 11ch } }
@keyframes blink { 50% { opacity: 0 } }
</style><div class="term"><div class="bar"><i></i><i></i><i></i></div>
<div class="body"><span class="ln">$ <span class="cmd c1">curl -LsSf astral.sh/uv/install.sh | sh</span></span>
<span class="ln">$ <span class="cmd c2">uv tool install jobwatch</span></span>
<span class="ln">$ <span class="cmd c3">jobwatch ui</span><span class="cur"></span></span></div></div>"""


# -- the videos --------------------------------------------------------------

PROBLEM_TOUR = ["Twelve job boards, checked by hand", "Forty tabs and a spreadsheet you forgot to update",
                "The same form, typed again and again"]

VIDEOS: dict[str, Video] = {
    "jobwatch-demo": Video(
        "jobwatch-demo", "New roles at the companies you watch, ranked for you.", PROBLEM_TOUR,
        "Job hunting by hand is a grind. You check a dozen job boards every day. You end up with forty tabs, and a "
        "spreadsheet you forgot to update. Then you type the same form, again and again.",
        [Scene("Every morning, Today ranks the new roles at the companies you watch. "
               "Each one says why it fits, and what's missing.", today_ranked, name="today"),
         Scene("Quick triage goes one job at a time: a key queues it, another skips it. "
               "The queue is your short list.", triage_then_queue, name="triage"),
         Scene(APPLY_SAY, ext_apply, start=lambda demo: demo.stack.url("jobs.ashbyhq.com",
                                                                       "/initech/5d1a/application"),
               side=True, name="apply"),
         edits_scene(),
         Scene("Then every application is tracked, with your next move first.", tracking, start="applied",
               name="tracking"),
         Scene("Interviews shows what's coming up, with your prep sheet one click away.", interviews,
               start="interviews", name="interviews"),
         Scene("And compare your real options side by side.", comps, start="comps", name="comps")],
        demo="more", extension=True, max_seconds=100,
        problem_cues=("You check", "You end up with forty", "Then you type"), problem_mood="😩"),
}

__all__ = ["APPLY_SAY", "INSTALL", "VIDEOS", "bridge_scene", "ext_apply", "ext_list", "list_url"]
