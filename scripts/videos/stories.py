"""The videos' stories: each scene's narration and what the mouse does while it is said.

Short, plain sentences. Show the page and the side panel, never a command: installing is named as two ways
(one file and one press, or a terminal). Scenes run on the made-up demo (scripts/demo/seed.py)."""

from __future__ import annotations

import cards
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


RING = """(el) => { el.style.transition = 'box-shadow .3s, outline-color .3s'; el.style.outline = '4px solid #8b5cf6';
  el.style.outlineOffset = '4px'; el.style.borderRadius = el.style.borderRadius || '12px';
  el.style.boxShadow = '0 0 0 12px rgba(139,92,246,.25), 0 0 30px 8px rgba(139,92,246,.55)'; }"""


def ring(rec, target, hold: float = 0.9):
    """Ring a control in violet, glide the cursor onto it and stay a moment: the viewer sees what is about to be
    pressed before the screen changes."""
    loc = rec.page.locator(target).first if isinstance(target, str) else target
    loc.evaluate(RING)
    rec.point_at(loc)
    rec.hold(hold)
    return loc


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
    rec.hold(0.6)
    rec.point_at(".card .ring")  # a score: how well the job fits your resume
    rec.hold(1.8)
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
    rec.hold(0.3)
    ring(rec, btn(rec, "Quick triage", exact=False), hold=1.0)
    rec.click(btn(rec, "Quick triage", exact=False), after=1.6)
    rec.press("q", after=1.4)
    rec.press("s", after=1.4)
    close(rec)


def triage_then_queue(rec, demo):
    triage(rec, demo)
    rec.click(tab(rec, "queue"), after=0.8)
    rec.point_at(".card:has(.prepare-go)")
    rec.hold(0.8)


def why_score(rec, demo):
    """Open Details: why it scored what it did."""
    ring(rec, in_card(rec, "Senior Data Platform Engineer", "Details"), hold=1.2)
    rec.click(in_card(rec, "Senior Data Platform Engineer", "Details"), after=1.8)
    rec.wheel(380, at=(520, 520))
    rec.hold(0.6)
    close(rec)


def queue_one(rec, demo):
    ring(rec, in_card(rec, "Senior Data Platform Engineer", "Queue"), hold=0.8)
    rec.click(in_card(rec, "Senior Data Platform Engineer", "Queue"), after=1.6)
    ring(rec, tab(rec, "queue"), hold=0.6)
    rec.click(tab(rec, "queue"), after=1.0)
    rec.point_at(".card:has(.prepare-go)")


def apply_button(rec, demo):
    """The Queue tab, held on the green Apply button while the line about it is read."""
    rec.hold(0.4)
    label = rec.page.get_by_text("Apply", exact=True).first  # the green link out to the posting
    button = label.locator("xpath=ancestor-or-self::*[self::a or self::button][1]")
    button.scroll_into_view_if_needed(timeout=5000)
    ring(rec, button, hold=2.2)


def queue_tab(rec, demo):
    rec.hold(1.0)
    rec.point_at(said(rec, "Ask for a referral"))
    rec.hold(0.8)
    rec.point_at(".card:has(.prepare-go)")
    rec.hold(0.8)


def recorded(rec, demo):
    """From the Queue to Applications, where a submitted application lands."""
    rec.hold(2.5)
    rec.click(tab(rec, "applied"), after=1.0)


def open_queue(rec, demo):
    """From Today: the Queue tab ringed and pressed, then what is on it."""
    ring(rec, tab(rec, "queue"), hold=0.9)
    rec.click(tab(rec, "queue"), after=0.8)
    queue_tab(rec, demo)


# -- applications -----------------------------------------------------------------------------------------------------

def tracking(rec, demo):
    """The four tiles, one at a time and nothing else: no scroll down into the cards' pay breakdowns."""
    rec.hold(1.0)
    for text in ("Your move", "In progress", "Awaiting reply"):
        rec.point_at(said(rec, text))
        rec.hold(0.9)
    rec.point_at(".pipeline")
    rec.hold(0.8)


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
    """The Company tab shown and pressed first, then its search box."""
    ring(rec, tab(rec, "company"), hold=1.0)
    rec.click(tab(rec, "company"), after=1.0)
    ring(rec, rec.page.locator("#jump"), hold=0.6)
    rec.click("#jump", after=0.3)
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
    """On camera: ring Details and press it, scroll down the dialog, ring Practice and press it."""
    ring(rec, in_card(rec, "Initech", "Details"), hold=1.0)
    rec.click(in_card(rec, "Initech", "Details"), after=1.4)
    rec.wheel(900, at=(520, 520))  # Practice is further down the dialog, which scrolls on its own
    btn(rec, "Practice").scroll_into_view_if_needed()
    ring(rec, btn(rec, "Practice"), hold=1.0)
    rec.click(btn(rec, "Practice"), after=after)


def prep_open_already(rec):
    """Off camera: the prep sheet opened, so a later scene starts on it instead of repeating the clicks."""
    in_card(rec, "Initech", "Details").click()
    rec.page.wait_for_timeout(800)
    btn(rec, "Practice").scroll_into_view_if_needed()
    btn(rec, "Practice").click()
    rec.page.wait_for_timeout(1200)
    rec.begin()


def open_prep(rec, demo):
    """Open the prep sheet and point at what it gives you."""
    _prep(rec)
    for name in ("Find a story", "Mock interview"):
        rec.point_at(btn(rec, name, exact=False))
        rec.hold(0.9)


def prep_asks(rec, demo):
    """Their asks next to your closest resume line (the sheet is already open; it scrolls, the buttons stay above)."""
    prep_open_already(rec)
    rec.wheel(380, at=(640, 420))
    rec.hold(0.8)
    rec.wheel(380, at=(640, 420))
    rec.hold(1.2)


def mock_interview(rec, demo):
    """A mock interview: one question, and an answer typed as you would say it."""
    prep_open_already(rec)
    ring(rec, btn(rec, "Mock interview", exact=False), hold=0.8)
    rec.click(btn(rec, "Mock interview", exact=False), after=1.4)
    rec.type(rec.page.get_by_placeholder("Your answer, as you'd say it"),
             "I built the serving layer for our models, in Python, over five years.", delay=0.03, after=0.6)


def practised(rec, demo):
    prep_open_already(rec)
    rec.page.get_by_role("heading", name="Practised answers").first.scroll_into_view_if_needed()
    rec.hold(2.5)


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
    pill = rec.page.get_by_role("button", name="Priya Raman: no preference", exact=False).first
    ring(rec, pill, hold=1.0)
    rec.click(pill, after=1.4)
    ask = rec.page.locator("[role=dialog]").get_by_text("Ask first", exact=True).first
    ring(rec, ask, hold=1.0)  # the choice itself: Ask first
    rec.click(ask, after=1.6)


# -- settings and AI ---------------------------------------------------------------------------------------------------

def open_settings_ai(rec, demo):
    """From Today: ring the Settings tab, press it, then its AI & fit scores sub tab, so the page has a source."""
    ring(rec, tab(rec, "settings"), hold=0.9)
    demo.hide_path(rec.page)  # before the click: the Settings header shows the path as soon as it is drawn
    rec.click(tab(rec, "settings"), after=0.8)
    ring(rec, rec.page.locator("#set-tab-ai"), hold=0.8)
    rec.click(rec.page.locator("#set-tab-ai"), after=0.8)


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
    counts = rec.page.locator(".use-counts").first  # what a backend has scored: today, last 7 days, this month
    rec.scroll_to(counts, margin=200)
    rec.point_at(counts)
    rec.hold(1.0)
    rec.point_at(rec.page.locator(".use-price").first)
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
             "The extension attaches the resume tailored for this job. "
             "If you haven't prepared one, it builds one while it fills. "
             "Your pay figure waits for your click. "
             "Press Submit, and jobwatch records it for you.")
APPLY_CUES = ("The rest", "Essays", "The extension attaches", "Your pay figure", "Press Submit")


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
    both.hold_until(at["The extension attaches"])
    form.page.mouse.move(2, 2)

    panel = both.panel_side()
    panel.point_at(panel.page.get_by_text("Jordan_Rivera_Resume").first)
    both.hold_until(at["Your pay figure"])
    panel.click("#waiting .put", after=0.8)
    both.hold_until(at["Press Submit"] - 0.8)

    form = both.page_side()
    form.scroll_to("label[for=years]", margin=60)
    form.click("._yesno_[data-name=flux] button:nth-child(2)", after=0.5)
    form.click("button[type=submit]", after=1.0)

    # The extension sees the confirmation and records it: show it saying so.
    panel = both.panel_side()
    recorded = panel.page.get_by_text("Recorded in jobwatch as applied").first
    recorded.wait_for(timeout=15000)
    panel.point_at(recorded)
    panel.hold(1.5)


EDITS_SAY = "Change an answer before you send it, and jobwatch drafts your next one from your version."


def edits_card(playwright, work) -> str:
    """"Your edits teach the next draft", from close-ups of the real extension (a headless window): the on-form
    suggestions video's own card, at this reel's size."""
    import suggest_video as film

    work.mkdir(parents=True, exist_ok=True)
    return film.usp_html(film.edit_stills(work, playwright), size=(1920, 1080))


APPLY_BRIDGE = "To apply to a job, click Apply."
BOARD_SAY = ("It opens the posting on the company's own job board. "
             "To fill the form quickly, use the jobwatch Chrome extension.")
ICON_SAY = "Click the jobwatch icon in your toolbar to open the panel."


PREPARE_SAY = ("Before you apply, press Prepare. It can build a resume tailored to this job from facts you've "
               "confirmed, check it against the posting, and draft a cover letter for you to edit. "
               "Tailoring needs the resume-kit add-on.")
PREPARE_CUES = ("It can build", "check it", "draft a cover")


def prepare_job(rec, demo):
    """Prepare on a queued card: the dialog builds the tailored resume, checks its keywords and drafts the letter."""
    at = dict(zip(PREPARE_CUES, cue_times(PREPARE_SAY, PREPARE_CUES), strict=True))
    button = rec.page.locator(".prepare-go").first
    button.scroll_into_view_if_needed(timeout=5000)
    ring(rec, button, hold=0.8)
    rec.click(button, after=0.6)
    dialog = rec.page.locator(".prep-dialog")
    for step, cue in zip(("tailor", "ats", "cover"), PREPARE_CUES, strict=True):
        rec.hold_until(at[cue])
        ready = dialog.locator(f"[data-run='{step}']:enabled")
        ready.wait_for(timeout=15000)  # the buttons are off while the step before runs
        # clear of the dialog's pinned foot, which would otherwise take the click
        ready.evaluate("el => el.scrollIntoView({ block: 'center', behavior: 'smooth' })")
        rec.hold(0.5)
        rec.click(ready, after=0.6)
    letter = dialog.locator("textarea[aria-label='Cover letter']")
    letter.wait_for(timeout=15000)
    letter.evaluate("el => el.scrollIntoView({ block: 'center', behavior: 'smooth' })")
    rec.hold(0.6)
    rec.point_at(letter)
    rec.hold(1.5)


def apply_bridge() -> list[Scene]:
    """Where the extension's scene comes from (the Queue to the company's form is the jump the viewer lost): the Queue
    held on Apply while the first line is read, the company's job board opening, then the toolbar icon and the panel
    sliding in. The next scene opens on the real panel."""
    return [Scene(PREPARE_SAY, prepare_job, start="queue", name="prepare"),
            Scene(APPLY_BRIDGE, apply_button, start="queue", name="apply-bridge"),
            Scene(BOARD_SAY, html=cards.jobboard_card(), seconds=6.0, name="jobboard"),
            Scene(ICON_SAY, html=cards.toolbar_card(), seconds=5.0, name="toolbar")]


def edits_scene() -> Scene:
    return Scene(EDITS_SAY, html=edits_card, seconds=7.0, name="edits")


def _passive_on(rec, demo):
    helper = demo.extra.get("helper") or demo.stack.extension_page("options.html")
    demo.extra["helper"] = helper
    demo.stack.server.features = ["posting", "import-list"]
    rec.page.reload()
    rec.page.wait_for_timeout(800)


NEUTRAL_LIST = """() => {
  document.title = 'Open jobs (demo)';
  document.querySelector('header').textContent = 'Open jobs';
  document.querySelector('h1').textContent = 'Jobs near you';
  const s = document.createElement('style');
  s.textContent = `body { background: #f4f1ff !important; font-family: -apple-system, 'Helvetica Neue', sans-serif !important; }
    header { background: linear-gradient(135deg, #7c5cff, #c55cff) !important; color: #fff !important; border: 0 !important; }
    .t { color: #5b3fd0 !important; } .card { border-color: #d9d3ff !important; border-radius: 14px !important; }`;
  document.head.append(s);
}"""


def ext_list(rec, demo):
    _passive_on(rec, demo)
    rec.page.evaluate(NEUTRAL_LIST)  # a job list in jobwatch's own colours: never a lookalike of a real site's page
    rec.begin()
    panel = dock(rec, demo)
    panel.locator("#import-list").wait_for(state="visible", timeout=20000)
    rec.hold(0.8)
    rec.click(panel.locator("#import-list"), after=0.5)
    panel.locator(".row .badge").first.wait_for(timeout=30000)
    rec.hold(2.0)


def to_watch(rec, demo):
    rec.scroll_to(rec.page.get_by_text("Companies to watch").first)
    rec.hold(1.2)


# -- the install card (two ways: one file and one press, or a terminal) ----------------------------------------------

STEPS = (("Download", "jobwatch.mcpb", 3.6), ("Press Install", "in Claude Desktop", 6.2),
         ("Say", "“open jobwatch”", 11.0))  # (the step, what with, when it pops in: in step with the narration)
INSTALL = """<!doctype html><meta charset="utf-8"><style>
* { margin: 0; box-sizing: border-box } body { width: 1920px; height: 1080px; overflow: hidden; position: relative;
  font-family: -apple-system, sans-serif; color: #f4f3ff;
  background: radial-gradient(1500px 900px at 85% -10%, #4b2bb8 0%, transparent 60%), #0e0d1f }
.steps { position: absolute; left: 90px; right: 90px; top: 170px; display: flex; gap: 40px }
.lead, .way { position: absolute; left: 90px; right: 90px; text-align: center }
.lead { top: 40px; font-size: 56px; font-weight: 750; line-height: 1.3 }
.lead span { display: block; font-size: 36px; font-weight: 600; color: #7ee2a8 }
.step { flex: 1; text-align: center; padding: 44px 20px; border-radius: 34px; background: rgba(255,255,255,.09);
  border: 2px solid rgba(255,255,255,.16); opacity: 0; animation: pop .6s cubic-bezier(.2,1.4,.4,1) forwards }
.step b { display: grid; place-items: center; width: 96px; height: 96px; margin: 0 auto 28px; border-radius: 50%;
  font-size: 52px; background: linear-gradient(135deg, #7c5cff, #c55cff) }
.step span { display: block; white-space: nowrap; font-size: 56px; font-weight: 750; line-height: 1.3 }
.step span + span { font-size: 44px; font-weight: 600; color: #cfcbe8 }
.browser { position: absolute; left: 460px; top: 550px; width: 1000px; height: 345px; border-radius: 22px;
  background: #fff; box-shadow: 0 30px 70px rgba(0,0,0,.45); overflow: hidden; color: #2a2150; opacity: 0;
  animation: pop .7s 13s cubic-bezier(.2,1,.3,1) forwards }
.top { background: #e9e6fb; padding: 18px 24px; font-size: 28px; color: #5b5380 }
.top span { background: #fff; border-radius: 22px; padding: 8px 22px; display: inline-block }
h2 { font-size: 70px; margin-top: 84px; text-align: center; letter-spacing: -.02em }
p { font-size: 36px; margin-top: 22px; text-align: center; color: #6a6296 }
.way { bottom: 96px; font-size: 40px; color: #7ee2a8; opacity: 0; animation: pop .6s 14.5s forwards }
@keyframes pop { from { opacity: 0; transform: translateY(50px) scale(.9) } to { opacity: 1; transform: none } }
</style><div class="lead">Two ways to install<span>Option A: with Claude Desktop</span></div><div class="steps">""" + "".join(
    f'<div class="step" style="animation-delay:{at}s"><b>{n}</b><span>{what}</span><span>{with_}</span></div>'
    for n, (what, with_, at) in enumerate(STEPS, 1)) + """</div>
<div class="browser"><div class="top"><span>jobwatch.localhost:8765</span></div><h2>Welcome to jobwatch</h2>
<p>It opens in your browser.</p></div>
<p class="way">Option B: in a terminal, install uv (with curl on Mac or Linux), then jobwatch.</p>"""


# -- the videos --------------------------------------------------------------

VIDEOS: dict[str, Video] = {
    "jobwatch-demo": Video(
        "jobwatch-demo", "New roles at the companies you watch, ranked for you.",
        [("boards", "Job boards"), ("spreadsheet", "Spreadsheet"), ("form", "Same form")],
        "Job hunting has a lot of moving parts. Here is how jobwatch keeps them in one place. "
        "You might check a dozen job boards every day, keep a spreadsheet, and type the same form again and again.",
        [Scene("Every morning, Today ranks the new roles at the companies you watch. "
               "Each one says why it fits, and what's missing.", today_ranked, name="today"),
         Scene("Quick triage: one key queues a job, another skips it. The queue is your short list.",
               triage_then_queue, name="triage"),
         *apply_bridge(),
         Scene(APPLY_SAY, ext_apply, start=lambda demo: demo.stack.url("jobs.ashbyhq.com",
                                                                       "/initech/5d1a/application"),
               side=True, name="apply"),
         Scene("Your application shows up in Applications, with your next move first.", tracking, start="applied",
               name="tracking"),
         Scene("Interviews shows what's next, with your prep sheet.", interviews,
               start="interviews", name="interviews")],
        demo="more", extension=True, max_seconds=135,
        problem_cues=("a dozen job boards", "keep a spreadsheet", "the same form"), problem_hero="gears",
        closing=("jobwatch: find, apply, track, prepare", "Next: the tour, Getting started",
                 ("Download jobwatch.mcpb, press Install in Claude Desktop, say “open jobwatch”.",
                  "In a terminal: install uv (with curl on Mac or Linux), then jobwatch.")),
        closing_say="There are two ways to get it. Download one file and press Install in Claude Desktop. "
                    "Or, in a terminal, install uv, then jobwatch. Then watch the tour."),
}

__all__ = ["APPLY_SAY", "INSTALL", "VIDEOS", "apply_bridge", "ext_apply", "ext_list", "list_url"]
