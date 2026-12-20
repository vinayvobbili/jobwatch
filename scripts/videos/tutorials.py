"""The seven tutorials: each two minutes or less, UI first. Narration is short and plain; a scene's clip is held as
long as its voice, so every line is said over the screen it describes. Each opens warm (context first, one drawn
picture per part of the problem), bridges every change of place, and ends on what to do now and which video is next."""

from __future__ import annotations

from cards import bridge_card
from common import Scene, Video
from extension import form_url, list_url
from realpages import posting_scene
from stories import (
    APPLY_SAY,
    INSTALL,
    PREPARE_SAY,
    ai_chain,
    ai_tiles,
    ai_usage,
    ai_writers,
    apply_bridge,
    apply_button,
    calendar_button,
    company_page,
    comps,
    edits_scene,
    ext_apply,
    ext_list,
    in_card,
    interviews,
    mock_interview,
    onboard_about,
    onboard_ai,
    onboard_companies,
    onboard_jobs,
    open_prep,
    open_queue,
    open_settings_ai,
    practised,
    prep_asks,
    prepare_job,
    quiet,
    referral_first,
    referrals,
    ring,
    settings_alerts,
    sub,
    to_watch,
    today_chips,
    today_ranked,
    tracking,
    triage,
    what_you_sent,
)


def queue_press(rec, demo):
    """Today: Queue pressed on a card, staying on Today (the Queue has its own quarter hour next)."""
    button = in_card(rec, "Senior Data Platform Engineer", "Queue")
    ring(rec, button, hold=1.2)
    rec.click(button, after=1.6)


def triage_skip_first(rec, demo):
    """The first job up is at a company with one already queued, and its card says to hold off: so it is skipped."""
    triage(rec, demo, keys=("s", "q"))


def settings_people(rec, demo):
    demo.hide_path(rec.page)
    rec.click(sub(rec, "People"), after=0.8)
    rec.point_at("#set-people h3")
    rec.hold(1.2)


ROW_RING = """(el) => { const row = el.closest('tr, [role=row]') || el.parentElement;
  row.style.transition = 'box-shadow .3s'; row.style.outline = '4px solid #8b5cf6'; row.style.outlineOffset = '2px';
  row.style.boxShadow = '0 0 0 10px rgba(139,92,246,.2), 0 0 28px 6px rgba(139,92,246,.5)';
  row.style.background = 'rgba(139,92,246,.10)'; }"""


def comps_rows(rec, demo):
    """The long table, one row at a time: the posted pay, then the total a year, each ringed as it is named."""
    rec.scroll_to(rec.page.get_by_text("Include applications still at applied").first)
    rec.hold(0.6)
    for label in ("Posted pay", "Total a year"):
        row = rec.page.get_by_text(label).first
        rec.scroll_to(row, margin=300)
        row.evaluate(ROW_RING)
        rec.point_at(row)
        rec.hold(1.6)


def settings_then_writers(rec, demo):
    """From Today to the AI page, then the table of which model writes what."""
    open_settings_ai(rec, demo)
    ai_writers(rec, demo)


TUTORIALS: dict[str, Video] = {
    "jobwatch-01-getting-started": Video(
        "jobwatch-01-getting-started", "Getting started: from install to your first ranked jobs.",
        [("resume", "Resume"), ("titles", "Job titles"), ("boards", "Boards")],
        "Job hunting has a lot of choices. Which version of your resume to send, which job titles to search, "
        "and which of many job boards to check.",
        [Scene("There are two ways to get it. The first takes three steps. Download the jobwatch file. In the Claude "
               "desktop app, drag it onto the Extensions page, and press Install. Then say, open jobwatch, and it "
               "opens in your browser. The second, without Claude, is a terminal: install uv, then jobwatch.",
               html=INSTALL, seconds=23, name="install"),
         Scene("Setup takes about two minutes. You share your resume, pick the job titles you want, and choose "
               "where to look. Pip, jobwatch's mascot, asks a little about you first. Every question is optional.",
               onboard_about, name="about"),
         Scene("Next, the jobs you want: titles, places and pay. Skip any step and come back later.",
               onboard_jobs, name="jobs"),
         Scene("Then where to look. jobwatch finds companies hiring for your titles. "
               "You can also add one by its name or a link.", onboard_companies, name="companies"),
         Scene("Last, two extras: help from an AI model, and your job-alert emails. Both can wait.", onboard_ai,
               name="rest"),
         Scene("Then you land on Today: your matches, ranked. This number says how well a job fits your resume. "
               "The filters start where you set them.", today_chips, demo="plain", name="today")],
        demo="empty", problem_cues=("Which version", "which job titles", "which of many"), bed="sunrise",
        tagline="Finds jobs. Ranks them. You review and submit!",
        turn_say="Meet jobwatch. It finds jobs and ranks them for you. You review, and you submit!",
        closing=("You are set up. Now make it a habit.", "Next: Your daily routine"),
        closing_say="You are set up. Next, watch Your daily routine."),
    "jobwatch-02-daily-routine": Video(
        "jobwatch-02-daily-routine", "Your daily routine: 30 minutes a day.",
        [("tabs", "Many tabs"), ("spreadsheet", "Old sheet")],
        "A job search goes better with a daily rhythm. "
        "Without one, jobs spread across a dozen tabs, and a spreadsheet falls behind.",
        [Scene("First, 15 minutes on Today.", html=bridge_card("15 minutes on Today"), seconds=2.5,
               name="today-bridge"),
         Scene("The best fits come first. Read why each fits and what's missing. Details has more.", today_ranked,
               name="today"),
         Scene("Press Queue on the ones worth applying to. Skip the rest; every skip has an Undo.", queue_press,
               name="queue"),
         Scene("Or use Quick triage, one job at a time. Press S to skip, or Q to queue.", triage_skip_first,
               name="triage"),
         Scene("Now give your Queue tab the other 15 minutes.", html=bridge_card("Then 15 minutes on Queue"),
               seconds=2.5, name="queue-bridge"),
         Scene("Your short list, in the order to apply. The steps on the left are for each job.", open_queue,
               name="open-queue"),
         Scene("Know someone there? Ask them for a referral first.", referral_first, start="queue", name="referral"),
         Scene(PREPARE_SAY, prepare_job, start="queue", name="prepare"),
         Scene("To apply, press Apply.", apply_button, start="queue", name="apply-button"),
         posting_scene("It opens the company's own job board. You press Submit there, and the jobwatch extension "
                       "records it."),
         Scene("Applications keeps each one's stage and next step.", tracking, start="applied", name="track")],
        demo="apply", extension=True,  # the job applied to is queued, and its posting is the page that opens
        bed="pulse",
        problem_cues=("a dozen tabs", "a spreadsheet"),
        turn_say="Meet jobwatch. Your job hunt shouldn't be a full-time job. Here is a 30-minute routine.",
        closing=("Tomorrow morning, give it 30 minutes.", "Next: Where the AI runs"),
        closing_say="Tomorrow: 15 minutes on Today, 15 on Queue. Next, watch Where the AI runs."),
    "jobwatch-03-where-the-ai-runs": Video(
        "jobwatch-03-where-the-ai-runs", "Where the AI runs, and what leaves your computer.",
        [("laptop", "Your computer"), ("cloud", "Cloud AI")],
        "You decide where the AI runs. Fit scores and drafts need a model, "
        "and it can run on your own computer, or in the cloud.",
        [Scene("Open Settings, then AI and fit scores. It shows which model writes what, "
               "and whether anything may leave your computer.", settings_then_writers, name="writers"),
         Scene("Claude's API gives the strongest scores. Antigravity uses your own Google subscription. "
               "Or a model runs on your computer, free and private.", ai_tiles, start="settings/ai", name="choices"),
         Scene("Set a backup order. If one runs out of credit or is down, the next one scores the job.",
               ai_chain, start="settings/ai", name="chain"),
         Scene("The same page counts what each one has scored, and what it cost.", ai_usage,
               start="settings/ai", name="usage"),
         Scene("For drafts that may go to a cloud model, it lists exactly which details are sent.", ai_writers,
               start="settings/ai", name="sent")],
        demo="more", problem_cues=("on your own computer", "in the cloud"), bed="bounce",
        closing=("Not sure? Start with the computer option. It is free and private.", "Next: Applying"),
        closing_say="Not sure? Start with the computer option. Next, watch Applying."),
    "jobwatch-04-applying": Video(
        "jobwatch-04-applying", "Applying: the queue, the extension, and jobs from elsewhere.",
        [("form", "Same form")],
        "Applying has a lot of steps. "
        "Most forms ask for the same details, again and again.",
        [Scene("Jobs you queue on Today wait on the Queue tab, in the order to apply to them. "
               "The steps on the left are the routine for each job.", open_queue, name="queue"),
         Scene("Know someone there? Ask for a referral before you apply. It beats a cold application.",
               referral_first, start="queue", name="referral"),
         *apply_bridge(),
         Scene(APPLY_SAY, ext_apply, start=form_url, side=True, name="apply"),
         edits_scene(),
         Scene("On a job list page, the extension reads the jobs and says which ones are new to jobwatch.",
               ext_list, start=list_url, name="list", address="jobs.example/search"),
         Scene("Companies whose jobs keep turning up, but whose board you don't watch, are suggested on Today.",
               to_watch, name="watch"),
         Scene("And job alerts can come in from your own mailbox. Setup is a one-time step, covered in the docs.",
               settings_alerts, start="settings/alerts", name="alerts")],
        demo="apply", extension=True, problem_cues=("the same details",), bed="spark",
        closing=("Try it now: open your Queue, and press Prepare on one job.", "Next: Tracking"),
        closing_say="Try Prepare on one queued job. Next, watch Tracking."),
    "jobwatch-05-tracking": Video(
        "jobwatch-05-tracking", "Tracking applications: stages, follow-ups and what you sent.",
        [("inbox", "Replies"), ("calendar", "Follow-ups"), ("papers", "Sent files")],
        "You have sent your applications. "
        "Now there are the replies to watch, the follow-ups to remember, and what you sent to keep straight.",
        [Scene("When you press Submit, the extension records it. It's in Applications, grouped by whose move it is. "
               "Yours come first.", tracking, start="applied", name="stages"),
         Scene("One with no news for a couple of weeks goes quiet, with a check-in to send. jobwatch only suggests.",
               quiet, start="applied", name="quiet"),
         Scene("Add your follow-ups and interviews to your own calendar.", calendar_button, start="applied",
               name="calendar"),
         Scene("The Interviews tab lists what's coming up, with each round's prep sheet.", interviews,
               start="interviews", name="interviews"),
         Scene("The Company tab puts everything about one company in one place. Open it, and type a name.",
               company_page, start="applied", name="company"),
         Scene("Each application keeps what you sent: the resume, your answers, and the posting as it read.",
               what_you_sent, start="applied", name="sent")],
        demo="more", problem_cues=("the replies", "the follow-ups", "what you sent"), bed="sunrise",
        closing=("Apply, and let jobwatch keep track.", "Next: Interview prep"),
        closing_say="Let jobwatch keep track. Next, watch Interview prep."),
    "jobwatch-06-interview-prep": Video(
        "jobwatch-06-interview-prep", "Interview prep: a sheet, your own stories, and practice.",
        [("desk", "The posting"), ("stories", "Your stories")],
        "An interview on the calendar is good news. "
        "Getting ready means working out what the posting asked for, and finding your own stories to answer it.",
        [Scene("Open an application's Details, and press Practice. The prep sheet opens, with a story finder "
               "and mock interviews. Stories come from your own saved answers.", open_prep, start="applied",
               name="open"),
         Scene("Each ask in the posting sits next to the closest line on your resume. Where nothing is close, "
               "it says so plainly.", prep_asks, start="applied", name="asks"),
         Scene("A mock interview asks one question at a time, and you answer as you would say it.",
               mock_interview, start="applied", name="mock"),
         Scene("The answers you save come back on the sheet, under Practised answers.", practised,
               start="applied", name="practised")],
        demo="more", problem_cues=("what the posting", "your own stories"), bed="pulse",
        closing=("Before your next interview, open Details and press Practice.", "Next: Comps and contacts"),
        closing_say="Try Practice before your next interview. Next, watch Comps and contacts."),
    "jobwatch-07-comps-and-contacts": Video(
        "jobwatch-07-comps-and-contacts", "Comps and contacts: compare options, and ask the right person.",
        [("balance", "Offers"), ("people", "Contacts")],
        "Good news: you have options. "
        "Now the hard part is how to compare offers, and who can get you in.",
        [Scene("It ranks the jobs you're still in the running for, and says why.", comps,
               start="comps", name="comps"),
         Scene("Below, stage, next step and pay a year sit side by side. The best figure gets a star.", comps_rows,
               start="comps", name="rows"),
         Scene("Next, who can help. A referral is someone inside putting in a word for you. Ask before you apply: "
               "it beats a cold application. Your LinkedIn connections export, which you download from LinkedIn, "
               "shows who you know at each company. "
               "Mark whom to ask first.", referrals, start="referrals", name="referrals"),
         Scene("Your connections file goes in under Settings, People and pay. It stays on this computer.",
               settings_people, start="settings/people", name="people")],
        demo="more", problem_cues=("compare offers", "who can get you in"), bed="bounce",
        turn_say="Meet jobwatch. Your job hunt shouldn't be a full-time job. "
                 "Comps means comparisons: your opportunities, side by side.",
        closing=("That is the tour. Open jobwatch, and press Let's start.", "Or start again: Getting started"),
        closing_say="That is the tour. Press Let's start in jobwatch."),
}
