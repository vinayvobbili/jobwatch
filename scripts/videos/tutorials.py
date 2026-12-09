"""The seven tutorials: each two minutes or less, UI first. Narration is short and plain; a scene's clip is held as
long as its voice, so every line is said over the screen it describes."""

from __future__ import annotations

from common import Scene, Video
from extension import form_url, list_url
from stories import (
    APPLY_SAY,
    INSTALL,
    add_a_job,
    ai_chain,
    ai_tiles,
    ai_usage,
    ai_writers,
    bridge_scene,
    calendar_button,
    company_page,
    comps,
    edits_scene,
    ext_apply,
    ext_list,
    i_applied,
    interviews,
    onboard_about,
    onboard_ai,
    onboard_companies,
    onboard_jobs,
    open_prep,
    practised,
    prep_asks,
    queue_one,
    queue_tab,
    quiet,
    referrals,
    settings_alerts,
    sub,
    to_watch,
    today_chips,
    today_ranked,
    tracking,
    triage,
    what_you_sent,
    why_score,
)


def settings_people(rec, demo):
    demo.hide_path(rec.page)
    rec.click(sub(rec, "People & pay"), after=0.8)
    rec.point_at("#set-people h3")
    rec.hold(1.2)


def comps_rows(rec, demo):
    rec.scroll_to(rec.page.get_by_text("Include applications still at applied").first)
    rec.hold(0.8)
    rec.scroll_to(rec.page.get_by_text("Posted pay").first, margin=220)
    rec.point_at(rec.page.get_by_text("Posted pay").first)
    rec.hold(1.0)
    rec.point_at(rec.page.get_by_text("Total a year").first)
    rec.hold(1.0)


TUTORIALS: dict[str, Video] = {
    "jobwatch-01-getting-started": Video(
        "jobwatch-01-getting-started", "Getting started: from install to your first ranked jobs.",
        ["Which boards do I watch?", "Which titles count?", "Which companies come first?"],
        "Starting a job search can mean a lot of choices. Which boards do you watch? Which titles count? "
        "Which companies come first?",
        [Scene("Install uv, then install jobwatch with it, and open it.", html=INSTALL, seconds=7, name="install"),
         Scene("The first time, Pip asks a little about you, and for your resume. Every question is optional.",
               onboard_about, name="about"),
         Scene("Next, the jobs you want: titles, places and pay. Skip any step and come back later.",
               onboard_jobs, name="jobs"),
         Scene("Then where to look. jobwatch finds companies hiring for your titles. "
               "You can also add one by its name or a link.", onboard_companies, name="companies"),
         Scene("Last, two extras: fit scores with the chat, and your job-alert emails. Both can wait.", onboard_ai,
               name="rest"),
         Scene("Then you land on Today: your matches, ranked, with fit and pay. The filters start where you set them.",
               today_chips, demo="plain", name="today")],
        demo="empty", problem_cues=("Which boards", "Which titles", "Which companies"),
        problem_mood="😵‍💫"),
    "jobwatch-02-daily-routine": Video(
        "jobwatch-02-daily-routine", "Your daily routine: ten minutes a day.",
        ["Forty tabs open", "A spreadsheet you forgot to update", "Which job was I going to apply to?"],
        "A job search can turn into a mess. Forty tabs. A spreadsheet you forgot to update. "
        "Which job was I going to apply to?",
        [Scene("Start on Today. The best fits come first, each with why it fits and what's missing.", today_ranked,
               name="today"),
         Scene("Open Details to see why a job scored what it did.", why_score, name="why"),
         Scene("Press Queue on the ones worth applying to.", queue_one, name="queue"),
         Scene("Or use Quick triage, one job at a time. Press Q to queue, or S to skip.", triage, name="triage"),
         Scene("Apply on the company's own site. Then press I applied.", i_applied, start="queue", name="applied"),
         Scene("Every application keeps its stage, its next step, and when to follow up.", tracking,
               start="applied", name="track"),
         Scene("Before a call, open the prep sheet.", open_prep, start="applied", name="prep")],
        demo="more", problem_cues=("Forty tabs", "A spreadsheet", "Which job"), problem_mood="🤯"),
    "jobwatch-03-where-the-ai-runs": Video(
        "jobwatch-03-where-the-ai-runs", "Where the AI runs, and what leaves your computer.",
        ["Is my resume going to a cloud?", "Who sees the jobs I look at?", "What if the key runs out?"],
        "Fit scores and drafts need an AI model. Is your resume going to a cloud? Who sees the jobs you look at? "
        "And what if the key runs out?",
        [Scene("Fit scores, the chat and drafts need a model. Settings shows which model writes what, "
               "and whether anything may leave your computer.", ai_writers, start="settings/ai", name="writers"),
         Scene("Claude's API gives the strongest scores. Antigravity uses your own Google subscription. "
               "Or a model runs on your computer, free and private.", ai_tiles, start="settings/ai", name="choices"),
         Scene("Set a backup order. If one runs out of credit or is down, the next one scores the job.",
               ai_chain, start="settings/ai", name="chain"),
         Scene("The same page counts what each one has scored, and what it cost.", ai_usage,
               start="settings/ai", name="usage"),
         Scene("For drafts that may go to a cloud model, it lists exactly which details are sent.", ai_writers,
               start="settings/ai", name="sent")],
        problem_cues=("Is your resume", "Who sees", "And what if"), problem_mood="😬"),
    "jobwatch-04-applying": Video(
        "jobwatch-04-applying", "Applying: the queue, the extension, and jobs from elsewhere.",
        ["The same form, typed again and again", "Notice period. Salary. Why us?", "Forty applications, twenty hours"],
        "Applying can eat up the hours. The same form, typed again and again. Notice period, salary, why us? "
        "Forty applications, twenty hours of retyping.",
        [Scene("Found a job somewhere else? On Today, press Add a job, and give it a link, or the company and the "
               "title.", add_a_job, name="add"),
         Scene("Queued jobs wait on the Queue tab, in the order to apply to them.", queue_tab, start="queue",
               name="queue"),
         bridge_scene(),
         Scene(APPLY_SAY, ext_apply, start=form_url, side=True, name="apply"),
         edits_scene(),
         Scene("On a LinkedIn list, it reads the jobs and says which ones are new to jobwatch.", ext_list,
               start=list_url, name="list"),
         Scene("Companies whose jobs keep turning up, but whose board you don't watch, are suggested on Today.",
               to_watch, name="watch"),
         Scene("And job alerts can come in from your own mailbox.", settings_alerts,
               start="settings/alerts", name="alerts")],
        demo="more", extension=True,
        problem_cues=("The same form", "Notice period", "Forty applications"), problem_mood="😮‍💨"),
    "jobwatch-05-tracking": Video(
        "jobwatch-05-tracking", "Tracking applications: stages, follow-ups and what you sent.",
        ["Did they ever reply?", "When do I follow up?", "What did I tell them?"],
        "You've applied to a lot of places, and now you're waiting to hear back. Did they ever reply? "
        "When should you follow up? What did you even send them?",
        [Scene("Applications are grouped by whose move it is. Yours come first.", tracking, start="applied",
               name="stages"),
         Scene("One with no news for a couple of weeks goes quiet, with a check-in to send. jobwatch only suggests.",
               quiet, start="applied", name="quiet"),
         Scene("Add your follow-ups and interviews to your own calendar.", calendar_button, start="applied",
               name="calendar"),
         Scene("The Interviews tab lists what's coming up, with each round's prep sheet.", interviews,
               start="interviews", name="interviews"),
         Scene("Press the slash key, type a name, and see everything about that company.", company_page,
               name="company"),
         Scene("Each application keeps what you sent: the resume, your answers, and the posting as it read.",
               what_you_sent, start="applied", name="sent")],
        demo="more", problem_cues=("Did they", "When should", "What did you"),
        problem_mood="🤔"),
    "jobwatch-06-interview-prep": Video(
        "jobwatch-06-interview-prep", "Interview prep: a sheet, your own stories, and practice.",
        ["What did the posting ask for?", "Which story answers that question?", "What do I say about the gap?"],
        "An interview is coming up, and you want to be ready. What did the posting ask for? "
        "Which story answers that question? What do you say about the gap?",
        [Scene("Open an application's Details, and press Practice. The prep sheet opens, with a story finder "
               "and mock interviews.", open_prep, start="applied", name="open"),
         Scene("Each ask in the posting sits next to the closest line on your resume. Where nothing is close, "
               "it says so plainly.", prep_asks, start="applied", name="asks"),
         Scene("A mock interview asks one question at a time, and the answers you save come back on the sheet.",
               practised, start="applied", name="practised")],
        demo="more", problem_cues=("What did the posting", "Which story", "What do you say"),
        problem_mood="😰"),
    "jobwatch-07-comps-and-contacts": Video(
        "jobwatch-07-comps-and-contacts", "Comps and contacts: compare options, and ask the right person.",
        ["Which offer is really better?", "Who do I know there?", "Whom do I ask first?"],
        "The replies are coming in, and now you have choices to make. Which offer is really better? "
        "Who do you know there? Whom do you ask first?",
        [Scene("The Comps tab ranks the jobs you're still in the running for, and says why.", comps, start="comps",
               name="comps"),
         Scene("Below, stage, next step and pay a year sit side by side. The best figure gets a star.", comps_rows,
               start="comps", name="rows"),
         Scene("Your LinkedIn connections export, which you download from LinkedIn, shows who you know at each "
               "company. Mark whom to ask first.", referrals, start="referrals", name="referrals"),
         Scene("Your connections file goes in under Settings, People and pay. It stays on this computer.",
               settings_people, start="settings/people", name="people")],
        demo="more", problem_cues=("Which offer", "Who do you know", "Whom do you ask"),
        problem_mood="🤷"),
}
