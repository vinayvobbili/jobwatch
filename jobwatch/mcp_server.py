"""MCP server exposing jobwatch to an AI assistant: find boards, fetch, digest, and track applications."""

from __future__ import annotations

import importlib.util
import json
import os
import time
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver import AcceptedElicitation, Context, Elicit, ElicitationResult, MCPServer, Resolve
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from . import (
    __version__,
    alerts,
    answers,
    applylimit,
    applynext,
    appstatus,
    askedpay,
    ats,
    company,
    comps,
    config,
    contacts,
    dupes,
    estimate,
    followup,
    inbox,
    joblist,
    knockout,
    lca,
    learn,
    levels,
    origin,
    outreach,
    package,
    pagelaunch,
    paysources,
    prep,
    profile,
    quiet,
    referrals,
    reminders,
    report,
    searchsettings,
    slots,
    sources,
    stillopen,
    stories,
    storyfind,
    suggest,
    tailor,
    timeline,
    travel,
    variants,
    watch,
)
from .boardfirst import alert_link
from .company import mark_staffing as mark_company_staffing
from .filters import staffing_firm
from .score import resume_id
from .store import Store, closed_state
from .tls import use_system_trust
from .watch import build_digest, fetch_all, load_contacts, queue, save_job, set_link, unscored_reason, watched_name

server = MCPServer(
    "jobwatch",
    # Claude Code cuts instructions at 4,096 characters, so a test holds these well under: what one tool does belongs
    # in that tool's description; here go the rules and the order the tools are used in.
    instructions=(
        "Finds jobs and tracks applications. Its watchlist file names the boards it checks: company job boards "
        "(Greenhouse, Lever, Ashby, Workable, Workday, Eightfold, Jibe, Rippling, Google Careers, Amazon, Oracle "
        "Recruiting Cloud, SmartRecruiters, Avature, iCIMS, Jobvite, Taleo, careers sites with a job sitemap and "
        "others), "
        "Hacker News' monthly \"Ask HN: Who is hiring?\" thread (one job per company's post) and VC funds' portfolio "
        "job boards (each job under its own company).\n\n"
        "Rules:\n"
        "- jobwatch never applies to or sends anything. The person reviews and submits every application, and every "
        "email or note it drafts is only a draft for them to send. Record applied only after they have submitted.\n"
        "- An email about an application goes to read_status_emails first, which only proposes. Show what would "
        "change and end your turn asking: call mark_job only after the person says yes to it. \"Update my tracker\" "
        "with an email is not that yes, nor is your own reading when it differs from the proposal.\n"
        "- Record only what the person told you, or what you looked up and can source: never invent a round, a story, "
        "a contact or a figure. In answers, state as fact only what a tool result says (an unrecorded figure is "
        "unknown, not zero); say the rest is not recorded, or mark it plainly as your guess.\n"
        "- The same opening can be tracked twice, under different titles. Before drafting a referral request or an "
        "application, check get_job's duplicate_of and list_queued_jobs' warnings. strong means the same req or "
        "posting id (already applied: don't apply or ask for a referral again); otherwise only the title matches, so "
        "check it's a different opening. find_duplicates lists such pairs.\n"
        "- Privacy: jobwatch never fetches linkedin.com and never needs a mail password. Read mail with a mail "
        "connector, and LinkedIn pages in the person's own browser, and pass in what you read.\n\n"
        "Workflow:\n"
        "- Setup: set_search (the job titles, places, pay and resume the person wants), then find_board and add_board "
        "for each employer; list_suggested_boards for more.\n"
        "- Find jobs: fetch_jobs, then get_digest; get_job for one posting in full. Jobs from elsewhere: "
        "add_application (a link or pasted text), import_job_alerts (alert emails), import_job_list (a job list page "
        "open in the browser).\n"
        "- Apply: check_postings, list_queued_jobs (ask people the person knows there for a referral first), "
        "find_contact, tailor_resume (needs resume-kit; then set_keyword for each missing keyword the person decides "
        "on), find_past_answers for form questions; after they submit, "
        "mark_job and save_application_package.\n"
        "- After applying: read_status_emails, list_applications, get_rounds and set_round, get_interview_prep (then "
        "save_story for its story_gaps), draft_followup, set_comp, set_company_health and get_comps.\n"
        "- Also: get_company (everything at one company), mark_company_jobs, set_company_staffing, set_company_limit, "
        "add_contact, "
        "rate_contact, remove_contact, read_profile, list_skill_gaps; open_page for \"open jobwatch\" (its page)."
    ),
    version=__version__,
    website_url="https://github.com/vinayvobbili/jobwatch",
)


def _hints(read_only: bool = False, destructive: bool = False, idempotent: bool = False,
           web: bool = False) -> ToolAnnotations:
    """What a tool does, for clients that ask before running one: whether it changes the person's records,
    can overwrite something in them, is safe to repeat, and reads job boards on the internet."""
    return ToolAnnotations(read_only_hint=read_only, destructive_hint=destructive,
                           idempotent_hint=read_only or idempotent, open_world_hint=web)


READ = _hints(read_only=True)

# Kept in step with store.STATUSES and config.TIMELINES (tests check), so clients see the allowed values.
Status = Literal["new", "shown", "queued", "applied", "screening", "interviewing", "offer", "rejected", "withdrawn",
                 "closed", "skipped", "snoozed"]
# What mark_company_jobs may set: not the application stages, which need the proof mark_job asks for, one job at a time
BulkStatus = Literal["new", "shown", "queued", "skipped"]
Timeline = Literal["week", "month", "quarter", "any"]
# Kept in step with rounds.ROUNDS (a test checks); "" clears the round.
Round = Literal["recruiter_screen", "coding_assessment", "hiring_manager", "technical", "system_design", "panel",
                "executive", "hr", "informal", "offer_call", ""]

Key = Annotated[str, Field(description=(
    "The job: its key as other tools return it (source:board:posting id, e.g. greenhouse:acme:4012345), just "
    "the posting id, or the company's name when that names one job (the one queued or applied to there). "
    "When it matches several, the error lists their keys."))]
Entry = Annotated[str, Field(description=(
    "The board as source:board, the way find_board and list_boards give it (e.g. greenhouse:stripe)."))]
Day = Field(description="A day: YYYY-MM-DD, or +N for N days from today. An empty string clears it.")


_STARTED = time.time()


def _code_dirs() -> list[Path]:
    """Where the code this server runs lives: jobwatch, and shortlist-ai's scorer when it's installed."""
    dirs = [Path(__file__).parent]
    if spec := importlib.util.find_spec("shortlist_ai"):
        dirs += [Path(p) for p in spec.submodule_search_locations or ()]
    return dirs


def _changed_since_start() -> str | None:
    """A module changed (updated or edited) after this server started, when one has: the server still runs the
    old code, so its tools can fail or answer wrongly until it starts again."""
    for d in _code_dirs():
        for f in d.glob("*.py"):
            if f.stat().st_mtime > _STARTED:
                return f"{d.name}/{f.name}"
    return None


def _config() -> config.Config:
    if changed := _changed_since_start():  # a ToolError, so the model reads what to do
        raise ToolError(f"jobwatch's code changed after this MCP server started ({changed}), so it would run "
                        "the old code: restart the server (in Claude Code: /mcp, jobwatch, Reconnect)")
    explicit = os.environ.get("JOBWATCH_CONFIG")
    if not config.locate(explicit).is_file():  # a first run (the desktop extension has no `jobwatch init` to run)
        raise ToolError(f"there's no watchlist yet ({config.locate(explicit)}): ask what job titles and places the "
                        "person wants and which employers to watch, then set_search, and find_board and add_board "
                        "for each employer (either creates the file)")
    return config.load(explicit)


def _open():
    cfg = _config()
    return cfg, Store(cfg.state, education=cfg.education, story_fit=cfg.story_fit, gap_rules=cfg.gap_rules)


def _tracked(job, rec: dict) -> dict:
    """A job's tracking record as the tools give it: its columns, with where it came from said (origin.fields)."""
    return {**{k: v for k, v in rec.items() if k != "seen_from"}, **origin.fields(job, rec)}


def _pay(result, job) -> dict:
    """expected_pay, only when the watchlist turns Levels.fyi pay on (see levels.py)."""
    return {} if result is None else {"expected_pay": levels.as_dict(result, job)}


def _lca(est) -> dict:
    """lca_pay: base pay filed for H-1B hires at the company for this kind of job, once `jobwatch lca update`
    has made the cache (see lca.py); not total compensation."""
    return {"lca_pay": lca.as_dict(est)} if est else {}


def _boards(cfg: config.Config) -> list[dict]:
    return [{"entry": b.entry, "name": b.name, "careers": sources.careers_url(b.source, b.board),
             "careers_link": b.careers, **({"search_words": list(b.search_words)} if b.search_words else {})}
            for b in cfg.boards]


@server.tool(annotations=_hints(read_only=True, web=True))
def find_board(
    company: Annotated[str, Field(description=(
        "A company name (\"Stripe\"), or a link to one of its job postings or its careers page."))],
    try_variants: Annotated[bool, Field(description=(
        "Try the name's variants in turn until one finds a board (without Inc, LLC, Corp, Ltd or Holding, split into "
        "words, cut to its first words), instead of only the name as given. Each entry then says found_as: the "
        "variant that found it."))] = False,
) -> list[dict]:
    """Find a company's job board by name or by a job/careers link. Returns entries for the watchlist.
    A guessed board name can belong to another company: check the sample titles before adding one.
    Google (with YouTube and DeepMind) is one board, google:google (its US roles; google:google/any for all).
    So is Amazon (with AWS), amazon:amazon (its US roles; amazon:amazon/any for all).
    A Workday, Oracle Recruiting Cloud or Jibe board that isn't found by name is found from a link to a job on it.
    An Avature careers portal is host/portal (avature:careers.initech.example/careers); a name finds one only at
    name.avature.net/careers, so give a job link from any other.
    An iCIMS careers site is icims:<company> (careers-<company>.icims.com), or the whole host for another
    (icims:jobs-acme.icims.com); a name finds one at careers-<name>.icims.com.
    A Jobvite careers site is jobvite:<company> (jobs.jobvite.com/<company>); a name finds one there.
    A Taleo career section is taleo:<company>/<section> (<company>.taleo.net/careersection/<section>); a name finds
    one only under a common section name, so give a link from any other.
    A Gem job board is gem:<company> (jobs.gem.com/<company>); a name finds one there.
    A Recruitee careers site is recruitee:<company> (<company>.recruitee.com); a name finds one there.
    A name that fits no board is looked up on the company's own site (<name>.com, .ai, .io at /careers or /jobs),
    whose careers page links its board.
    A Comeet careers page is comeet:<company>/<uid> (comeet.com/jobs/initech/12.345); a link to it or a job on it
    finds it, a name doesn't (the uid is only in the link).
    A careers site that lists its job pages in a sitemap (their pages carrying schema.org JobPosting markup) is
    sitemap:<host>, like sitemap:careers.example.com; a link to its careers page or a job on it finds it, a name
    doesn't.
    Hacker News' "Who is hiring?" thread is one board, hn:whoishiring (hn:whoishiring/N: the last N months'),
    found by "Hacker News" or the news.ycombinator.com/submitted?id=whoishiring link.
    A VC fund's portfolio job board (Consider, Getro, or the fund's own page) isn't found here: pass add_board
    vc:<host of its jobs page>, like vc:jobs.example.vc (vc:host/path when the list isn't at /jobs).
    try_variants looks up a name written as "Initech Holdings, Inc." under the shorter names a board may go by
    ("Initech"), one call instead of several.
    Use it before add_board; to track one job from its link, use add_application instead."""
    try:
        found_as, found = (company, sources.probe(company)) if not try_variants else variants.probe(company)[:2]
    except sources.SourceError as e:  # a ToolError, so the model reads why (a link's board answered 401, say)
        raise ToolError(str(e)) from None
    return [{"entry": f"{s}:{b}", "open_roles": sources.open_roles(jobs), "careers": sources.careers_url(s, b),
             "sample_titles": [j.title for j in jobs[:5]], **({"found_as": found_as} if try_variants else {})}
            for s, b, jobs in found]


@server.tool(annotations=READ)
def list_boards() -> dict:
    """The boards on the watchlist (entry, display name, careers: the board's own page, careers_link: the
    company's own careers site when the watchlist gives one, search_words when it has them), search (the titles,
    places, pay and keywords jobs are filtered and ranked by, and the resume) and where the watchlist file is.
    Use it to see what fetch_jobs checks; add_board, remove_board and set_search change it."""
    cfg = _config()
    return {"watchlist": str(cfg.path), "boards": _boards(cfg), "search": searchsettings.view(cfg)}


@server.tool(annotations=_hints(destructive=True, idempotent=True))
def set_search(
    titles: Annotated[list[str] | None, Field(description=(
        "Job titles to look for, as employers write them, e.g. [\"registered nurse\", \"RN\"]; a job's title must "
        "hold every word of one, in any order (\"backend engineer\" finds \"Software Engineer, Backend\"); a title in "
        "double quotes only as written. Replaces the list; [] means any title; omit to leave it."))] = None,
    exclude_titles: Annotated[list[str] | None, Field(description=(
        "Words that rule a title out, e.g. [\"travel\", \"manager\"]. Replaces the list; [] clears it; omit to "
        "leave it."))] = None,
    locations: Annotated[list[str] | None, Field(description=(
        "Where the person will work: \"remote\" and/or towns or states as postings write them, e.g. "
        "[\"remote\", \"Portland\"]. Replaces the list; [] means anywhere; omit to leave it."))] = None,
    remote_country: Annotated[str | None, Field(description=(
        "Where a remote job must be open: \"US\" (the default), \"any\", or the country the person lives in, by "
        "name or code (\"Canada\", \"UK\", \"IN\", \"EU\"). Omit to leave it."))] = None,
    min_salary: Annotated[int | None, Field(ge=0, description=(
        "The least pay a year (an hourly rate times 2080), in the currency of remote_country's country (USD for "
        "the US or any, CAD for Canada, EUR for Germany...); a posting in another currency is converted at an "
        "approximate rate. Jobs that list no pay still pass. 0 means any pay; omit to leave it."))] = None,
    keywords: Annotated[list[str] | None, Field(description=(
        "Skills, licenses or topics that rank a job higher, e.g. [\"ICU\", \"BLS\", \"charting\"]. Replaces the "
        "list; [] clears it; omit to leave it."))] = None,
    resume_text: Annotated[str | None, Field(description=(
        "The person's resume as plain text, when they paste or attach it and want it kept: their own words, nothing "
        "rewritten or added. Saved on their computer beside the watchlist; omit to leave it."))] = None,
) -> dict:
    """Set what the person is looking for: job titles, places, pay, keywords and their resume. Give only what they
    told you, and only what changes; what you omit stays. Use it during setup, and when they say the digest shows
    the wrong jobs; add_board adds the employers to watch. Plain words are fine. Creates the watchlist when there
    is none yet. Returns the search as it now stands (with nothing given, as it is)."""
    try:
        cfg = searchsettings.update(config.locate(os.environ.get("JOBWATCH_CONFIG")), titles, exclude_titles,
                                    locations, remote_country, min_salary, keywords, resume_text)
    except config.ConfigError as e:
        raise ToolError(str(e)) from None
    return {"watchlist": str(cfg.path), "boards": len(cfg.boards), "search": searchsettings.view(cfg)}


@server.tool(annotations=_hints(idempotent=True))
def add_board(
    entry: Entry,
    name: Annotated[str, Field(description=(
        "The company's name as it should show, when the board's own name isn't it (e.g. a Workday tenant id)."))]
    = "",
    careers: Annotated[str, Field(description=(
        "The company's own careers site (https://...), for a board whose hosted job pages are offline (fetch_jobs "
        "warns about those): its jobs then link there."))] = "",
    search_words: Annotated[list[str] | None, Field(description=(
        "Words the board's own search is asked for too, one search each, for a board with more roles than one read "
        "returns (fetch_jobs says its read was cut), e.g. [\"robotics\", \"compiler engineer\"]. Workday, "
        "Eightfold, Oracle, Amazon and SmartRecruiters boards only; at most 10. They replace the board's words; "
        "[] takes them off; omit to leave them."))] = None,
) -> dict:
    """Add a company's board to the watchlist, so fetch_jobs checks it from now on. Find the entry with
    find_board first and check its sample titles: a guessed board name can belong to another company
    (list_suggested_boards gives entries for companies whose jobs keep coming in from alerts or HN). Adding
    one that's already there only updates its name, careers link and search words. For Google, leave name empty:
    each role keeps its own employer (Google, YouTube, DeepMind). Creates the watchlist when there is none yet.
    The watchlist is rewritten (a copy of the old one is kept as .bak; comments and layout in a hand-written file
    are kept)."""
    cfg = config.add_board(config.locate(os.environ.get("JOBWATCH_CONFIG")), entry, name, careers, search_words)
    return {"watchlist": str(cfg.path), "boards": _boards(cfg)}


@server.tool(annotations=_hints(destructive=True, idempotent=True))
def remove_board(entry: Entry) -> dict:
    """Take a board off the watchlist, so fetch_jobs stops checking it. Jobs and applications already recorded
    from it are kept. The watchlist is rewritten, with a copy of the old one kept as .bak."""
    cfg = config.remove_board(config.find_config(os.environ.get("JOBWATCH_CONFIG")), entry)
    return {"watchlist": str(cfg.path), "boards": _boards(cfg)}


@server.tool(annotations=_hints(idempotent=True, web=True))
def list_suggested_boards(
    limit: Annotated[int | None, Field(ge=1, description=(
        "The most companies to return, best first. Omit for the watchlist's suggestions.limit (10 unless "
        "set)."))] = None,
    look_up_boards: Annotated[bool, Field(description=(
        "Look for the board of each listed company that hasn't been looked for yet, the way find_board does "
        "(once per company; what's found is kept). False makes no requests."))] = True,
    rescan: Annotated[bool, Field(description=(
        "First note the companies of the HN posts already kept (still open) that pass the filters: after the "
        "filters change, or for posts fetched before they were noted. Reads nothing from the web; safe to "
        "repeat."))] = False,
) -> list[dict]:
    """Companies to watch: those whose jobs came in from job-alert emails (import_job_alerts), add_application or
    posts in HN's Who is hiring thread (fetch_jobs, when it's watched) while their board isn't on the watchlist,
    ranked by how many of their jobs pass the watchlist's filters, recent ones counting more. Each: company,
    matching_jobs, last_seen, board (source:board, or null), board_found (posting: one of its jobs is on that
    board, or its HN post links to it; name: found under its name, so check with
    find_board's sample titles that it's theirs), careers, sample_titles, and add_board: the arguments to pass to
    add_board to watch it (null when no board was found: find_board with a link to its careers page may find
    one). dismiss_suggested_board stops suggesting one. rescan picks up HN posts kept before (see its
    description). Suggest; let the person decide which to add."""
    cfg, store = _open()
    try:
        if rescan:
            suggest.rescan(cfg, store)
        return [s.to_dict() for s in suggest.suggestions(cfg, store, limit=limit, look=look_up_boards)]
    finally:
        store.close()


@server.tool(annotations=_hints(idempotent=True))
def dismiss_suggested_board(
    company: Annotated[str, Field(description=(
        "The company as list_suggested_boards names it (any case; Inc, LLC and the like aside), or its board."))],
) -> str:
    """Stop suggesting a company in list_suggested_boards, when the person doesn't want to watch it. Its jobs
    stay tracked. To watch one instead, use add_board with its add_board arguments."""
    _, store = _open()
    try:
        return f"{suggest.dismiss(store, company).name} won't be suggested again."
    finally:
        store.close()


@server.tool(annotations=_hints(idempotent=True, web=True))
def fetch_jobs() -> str:
    """Check every board in the watchlist and record new roles. Returns counts, each board that failed to load
    (skipped; the rest are still recorded), warnings: a board whose hosted job pages are offline while its
    jobs are still listed, which needs the company's careers site (add_board with careers), and cuts: a board with
    more roles than one read returns, which search words would help (add_board with search_words). Run it before
    get_digest, which lists the new roles themselves."""
    cfg, store = _open()
    try:
        return report.fetch_summary(fetch_all(cfg, store))
    finally:
        store.close()


@server.tool(annotations=_hints(web=True))
def get_digest(
    score_top: Annotated[int, Field(ge=0, description=(
        "How many of the most relevant unscored jobs to fit-score against the resume with shortlist-ai first. "
        "0 (the default) skips scoring; each job takes minutes on the local backend, so keep it small."))] = 0,
    include_seen: Annotated[bool, Field(description=(
        "Also include jobs already shown in an earlier digest, not just new ones."))] = False,
    limit: Annotated[int | None, Field(ge=1, description=(
        "The most jobs to return, best first. Default: the watchlist's display.today (10 unless set; 25 when "
        "it's 0, for every match)."))] = None,
    mark_shown: Annotated[bool, Field(description=(
        "Mark the returned jobs as shown, so the next digest leaves them out. False to peek without "
        "changing anything."))] = True,
    company: Annotated[str, Field(description=(
        "Only this company's jobs (its name or board), best first: to pick among one company's roles, e.g. when "
        "it limits how many you can apply to. Empty: every company."))] = "",
) -> dict:
    """New jobs that pass the watchlist's filters, best first (fit score when scored, then keyword relevance),
    with people the user knows at each company. Call fetch_jobs first to pick up today's postings. This is for
    finding jobs to consider; for jobs already queued use list_queued_jobs, and for applications use
    list_applications. total is how many matched before the limit (jobs left out stay new for the next
    digest). not_scored, when set, says why a job is never fit-scored (a Hacker News post listing several
    roles). pace, unless the user turned it off: applications sent today against how many they aim for a day
    (daily) and the most (max); once met, suggest the rest wait for tomorrow, but never refuse to help. knockouts:
    matches left out of jobs because the posting states a must-have the user's own files say they'd answer No to
    (years managing people, a tool they have 0 years of), each with the posting's words: say how many, and don't
    suggest them unless the user asks."""
    cfg, store = _open()
    try:
        d = build_digest(cfg, store, include_seen=include_seen, score_top=score_top,
                         limit=limit or cfg.today or 25, company=company)
        if mark_shown:
            store.set_status([k for e in d.entries for k in e.keys], "shown")
        return {**json.loads(report.to_json(d)), "pace": watch.pace(cfg, store)}
    finally:
        store.close()


@server.tool(annotations=READ)
def get_job(key: Key) -> dict:
    """Everything about one job, by key or posting id: the full posting text, pay, tracking (status, note, next
    step, follow-up), its fit score against the resume (score, must-haves met, gaps, and requirements: each
    requirement with its verdict, met/partial/not_met, and the resume's words backing it; scores saved
    before jobwatch kept these have none), people the user knows there plus a LinkedIn search for a
    referral, skills it asks for that the resume doesn't show, what was
    sent with the application, and candidate_home: the company's page where the person signs in to see the
    application's status (Workday only; each company has its own account). ingested is when jobwatch first
    recorded the job (UTC, with the time; not the posting's own date), and sources every way it has been seen,
    the first first: {kind (board, hn, vc, alert, list, link, pasted, hand or you), label ("Workday board",
    "LinkedIn alert", "Indeed list", "Added by link", "Pasted"), at (null when no time was kept) and url}.
    link_note, when set, says the board's
    hosted job pages are offline and where to apply instead (url is then the company's careers site, when the
    watchlist gives one). travel: the posting's figure; ceiling means "up to"; null is unknown. With no fit score,
    unscored_reason
    says why ({code, text}: no_text means it needs its posting, a link via mark_job(url=) or the text pasted;
    queued means it's in the page's background scorer's line; many_roles, a post listing several roles, is never
    scored). stale: made under an older resume, or marked to be scored again. duplicate_of is the job already
    applied to, queued or skipped that this one is (maybe) the same opening as: key, title, status, date, why, strong (a
    shared req or posting id; false: the same title only, so check it's a different opening), reposted, and
    text, the warning to heed; null when there's none. Check it before drafting a referral request or an
    application. staffing_firm, when the posting is from a staffing or recruiting agency (one the person marked with
    set_company_staffing, or one guessed from the posting), is the warning to heed (ask the client's name, and
    full-time vs contract); null otherwise. staffing says which: marked (by the person), via (the client is named:
    the job's company is the client's and agency is the firm it came through, so the warning is only "via <agency>:
    ask full-time vs contract") or guessed (from the posting's wording). pay_sources has one entry per pay source,
    in order: posted (the posting's range), levels (Levels.fyi), lca (H-1B filings), recruiter (what set_comp kept),
    glassdoor (only what the person typed in: never fetched) and ask (the base to ask for); each is {label, value,
    reason, blank, ...}: value is null when the source has nothing, and reason says why (blank is TBD when it will be
    known later, none or off). When the posting lists its pay, only posted, recruiter and ask are there: levels, lca
    and glassdoor are estimates, kept for a job with no posted pay. pay_estimate, only when the posting lists no pay,
    is a guess at the base from what set_comp kept, H-1B filings or Levels.fyi ({estimate: true, low, mid, high,
    basis, label, detail}): say it's an estimate and give its basis.
    lca_pay, once `jobwatch lca update` has been run and only for a job whose posting lists no pay, is the base pay
    the company filed for H-1B
    hires in titles like this one (median, 25th-75th percentile, count, wage levels, examples; U.S. DOL LCA
    disclosures): base only, not total compensation. Use it to tailor a resume or decide whether to apply; for
    only what was sent use get_application_package, and for a call or interview use get_interview_prep."""
    cfg, store = _open()
    try:
        job, rec = store.find(key)
        known = load_contacts(cfg)
        fit = (store.score(job.key, resume_id(cfg.resume, cfg.prompts, cfg.context_id))
               if cfg.resume and cfg.resume.is_file() else None)
        same = dupes.check(store, job.key)
        result, est = levels.for_one_job(cfg, store, job), lca.for_one_job(cfg, job, unposted_only=True)
        return {"key": job.key, "company": job.display_company, "title": job.title,
                "posted_as": job.posted_as or None, "url": job.url, "link_note": job.link_note or None,
                "pay": job.pay(), "pay_per": job.pay_per or None,
                "pay_sources": paysources.as_dict(paysources.gather(cfg, store, job, result, est)),
                "pay_estimate": guess.to_dict() if (guess := estimate.for_job(cfg, store, job, filings=est,
                                                                              result=result)) else None,
                "locations": job.places, "text": job.to_text(), **_tracked(job, rec),
                "duplicate_of": same.to_dict() if same else None,
                "staffing_firm": staffing_firm(job, cfg.staffing_firms, cfg.not_staffing_firms),
                "staffing": cfg.staffing(job),
                "agency": job.agency or None, "fit": fit, "travel": travel.as_dict(job, cfg.filters_for(job), fit),
                "unscored_reason": None if fit else unscored_reason(cfg, store, job, record=rec),
                "contacts": known.at(job.display_company, job.company) if known else [],
                "find_referral": contacts.linkedin_search(job.display_company),
                "candidate_home": store.candidate_home(job),
                "skill_gaps": learn.job_gaps(cfg, store, job), "package": store.package(job.key).data(),
                **_pay(result, job), **_lca(est)}
    finally:
        store.close()


class SubmissionProof(BaseModel):
    """The form mark_job shows before it records an application as applied."""

    proof: Annotated[Literal["confirmation page seen", "confirmation email seen", "not yet"], Field(
        title="Did you see a confirmation page or email for this application?")]
    note: Annotated[str | None, Field(title="Note (optional)", description=(
        "Anything worth keeping with it: the email's subject, a confirmation number."))] = None


# What _ask_proof answers when it doesn't ask: the status isn't applied (or already was, or the person said they
# saw proof), or the client can't show a form, so mark_job goes on as it always did (and warns, for the latter).
_NO_QUESTION, _NO_FORMS = "no question", "client can't ask"


def _ask_proof(key: str, status: str | None, proof_seen: bool, ctx: Context) -> Elicit[SubmissionProof] | str:
    """Ask for proof of submission before a job is recorded as applied (the person's rule: a profile update or a
    form left open is not an application)."""
    if status != "applied" or proof_seen:
        return _NO_QUESTION
    try:
        _, store = _open()
        try:
            if store.find(key)[1]["status"] == "applied":  # already recorded: only its other fields change
                return _NO_QUESTION
        finally:
            store.close()
    except Exception:  # an unknown key or a missing watchlist: mark_job says so itself
        return _NO_QUESTION
    asked = ctx.client_capabilities.elicitation if ctx.client_capabilities else None
    if asked is None or (asked.form is None and asked.url is not None):
        return _NO_FORMS
    return Elicit("Before jobwatch records this as applied: did you see a confirmation page or email for it?",
                  SubmissionProof)


def _judge_proof(key: str, proof: ElicitationResult[SubmissionProof] | None) ->tuple[str, str, str]:
    """What the person's answer means for mark_job: (the reply that stops it, or ""; the dated note that records
    the proof; a warning to end the reply with)."""
    if proof is None:  # a direct call (not through a client) asks nothing
        return "", "", ""
    answer = proof.data if isinstance(proof, AcceptedElicitation) else None
    if answer == _NO_QUESTION:
        return "", "", ""
    if answer == _NO_FORMS:
        return "", "", (" Warning: proof of submission was not confirmed, because this client can't ask the "
                        "person. Check the company's confirmation page or email, and if none came, set the "
                        "job back to queued.")
    if isinstance(answer, SubmissionProof) and answer.proof != "not yet":
        note = (answer.note or "").strip()
        return "", f"Applied: {answer.proof}" + (f" ({note})" if note else ""), ""
    why = ("the person has not seen a confirmation page or email yet" if answer
           else f"the person {proof.action}d the question" if proof.action == "decline"
           else "the person cancelled the question")
    return (f"{key}: not marked applied, and nothing was changed, because {why}. Keep it queued; check for the "
            "confirmation page or the company's \"thank you for applying\" email (search the mailbox the same "
            "day), and call mark_job again once one is seen."), "", ""


@server.tool(annotations=_hints(destructive=True, idempotent=True, web=True))
def mark_job(
    key: Key,
    status: Annotated[Status | None, Field(description=(
        "The new status; omit to keep it and only update the rest. applied only after the person has submitted "
        "the application themselves."))] = None,
    note: Annotated[str | None, Field(description=(
        "Sets the note of a job that has none yet. Refused when the job already has a note (its dated history): use "
        "add_note for news. To replace one, the person must ask for it, and replace_note must be true."))] = None,
    add_note: Annotated[str | None, Field(description=(
        "A line to add to the note, dated today, keeping what's there (\"recruiter replied: onsite only\"). The "
        "normal way to record news."))]
    = None,
    note_from: Annotated[Literal["you", "email"], Field(description=(
        "Where add_note's news came from: \"email\" when it is from a status email (read_status_emails' proposals "
        "say so), else \"you\" (what the person told you). It tags the entry on the page's notes timeline."))] = "you",
    replace_note: Annotated[bool, Field(description=(
        "Lets note replace a note that's there (the old one is kept; `jobwatch notes KEY --undo` brings it back). "
        "Set it true only when the person asked to replace or rewrite the note. Never set it yourself to record "
        "news: that is add_note."))] = False,
    next_step: Annotated[str | None, Field(description=(
        "What happens next (\"recruiter screen Tuesday\"). An empty string clears it."))] = None,
    round: Annotated[Round | None, Field(description=(
        "Which interview the next step is: recruiter_screen, coding_assessment (a take-home or timed online coding "
        "test such as CodeSignal or HackerRank), hiring_manager, technical, system_design, panel "
        "(onsite or loop), executive (VP, director, CXO), hr, informal (coffee, in-person talk, referral chat) "
        "or offer_call. Set it with a next step that has a date and time: it makes the step a meeting on the "
        "Interviews tab and in the calendar feed, whatever its words. An empty string clears it."))] = None,
    length: Annotated[str | None, Field(description=(
        "How long the meeting lasts, when the next step gives no end time (\"15m\", \"45 min\", \"1h\", \"1h30m\"). "
        "Set it for a short call such as a 15-minute recruiter intro; without it the step's own words "
        "(\"15-minute\", \"30 minutes\", \"1 hour\") are read, else 30 minutes for a recruiter screen or informal "
        "chat and an hour for any other round. An empty string clears it."))] = None,
    follow_up: Annotated[str | None, Day] = None,
    applied_on: Annotated[str | None, Field(description="The day applied (YYYY-MM-DD), if not today.")] = None,
    url: Annotated[str | None, Field(description=(
        "The link of a job added by hand: its posting, or the company's careers site once the posting is "
        "gone."))] = None,
    text: Annotated[str | None, Field(description=(
        "The posting's text, pasted (found later, or a copy once the posting is gone), so it can be scored and "
        "prepped."))] = None,
    proof_seen: Annotated[bool, Field(description=(
        "Set it true only when the person has told you they saw the confirmation page or email for this "
        "application: it skips the question. Never set it yourself."))] = False,
    proof: Annotated[ElicitationResult[SubmissionProof], Resolve(_ask_proof)] = None,
) -> str:
    """Record a job's status: new, shown, queued (to apply to next), applied, screening, interviewing, offer,
    rejected, withdrawn or skipped (omit status to keep it and only update the rest). key is the job's key, its
    posting id, or its company's name when that names one job (the one queued or applied to there); when it
    names several, nothing changes and the error lists them. Use applied only after
    the person has submitted the application themselves. add_note adds a dated line to the note, keeping what's
    there: always use it for news ("recruiter replied: onsite only"). note is for a job with no note yet: it is
    refused when the job has one (the note is the application's dated history), unless the person asked to replace
    it and replace_note is true; the replaced note is kept and can be brought back. next_step says
    what happens next ("recruiter screen Tuesday"), with its date and time; round says which interview it is
    (see its description), so it counts as a meeting without depending on its words; length says how long it
    lasts (a 15-minute intro call: "15m"), as the page and calendar show its end; a next step with a date and
    time is also kept as a round of the application (get_rounds, set_round), done once its time has passed and
    the step is replaced; follow_up is the day to
    act (YYYY-MM-DD or +N days); applied_on is the day applied, if not today. url sets the link of a job
    added by hand (its posting, or the company's careers site once the posting is gone); when the job has no
    posting text and the link is to one job on a supported board, the posting is read from it (text, pay,
    places), so it can be scored. text sets its posting's text, pasted (found later, or from a copy once the
    posting is gone), so it can be scored and prepped. An empty string clears a field.
    For a job jobwatch doesn't track yet, use add_application; to give every job at one company a status at once,
    mark_company_jobs.
    Queuing a job that's (maybe) the same opening as one applied to or queued still queues it, and the reply
    ends with the warning: tell the person.
    Before a job is recorded as applied, the person is asked whether they saw a confirmation page or email (a
    form in clients that can ask; proof_seen skips it). Without proof, "not yet", declining or cancelling, nothing
    is changed and the job stays as it was: say so, and keep it queued until the proof shows. A client that can't
    ask gets the reply with a warning that the proof was not confirmed: pass it on."""
    stop, proof_note, warning = _judge_proof(key, proof) if status == "applied" else ("", "", "")
    if stop:
        return stop
    cfg, store = _open()
    said = ""
    try:
        job, rec = store.find(key)
        lost = store.would_replace(job.key, note)
        if lost and not replace_note:
            raise ToolError(f"{job.key} has a {lost:,}-character note, and note would replace all of it. Nothing was "
                            "changed. To record news, call mark_job again with add_note instead; set replace_note "
                            "only if the person asked to replace the note.")
        if text is not None:
            store.set_description(job.key, text)
        if status:
            store.set_status([job.key], status, note, on=applied_on)
        else:
            store.track(job.key, note=note, applied=applied_on)
        store.track(job.key, next_step=next_step, follow_up=follow_up, round=round, length=length)
        if url is not None:
            said = f" ({set_link(store, job.key, url)})"
        if add_note:
            store.add_note(job.key, add_note, source=note_from)
        if proof_note:
            store.add_note(job.key, proof_note, source="jobwatch")
        reminders.refresh(cfg, store, [job.key])
        same = dupes.check(store, job.key) if status == "queued" else None
        kept = (f" Replaced a {lost:,}-character note; `jobwatch notes {job.key} --undo` brings it back." if lost
                else "")
        early = (" " + appstatus.follow_warning(store, job.key).strip()) if follow_up else ""
        return (f"{job.key}: {status or rec['status']}{said}" + (f". Check: {same.line}" if same else "") + kept
                + early + warning)
    finally:
        store.close()


@server.tool(annotations=_hints(destructive=True, idempotent=True))
def mark_company_jobs(
    name: Annotated[str, Field(description=(
        "The company's name (\"Initech\"), as get_company takes it: its exact name, or one that matches no other "
        "company."))],
    status: Annotated[BulkStatus, Field(description="The status to give its jobs.")],
    only_status: Annotated[list[Status] | None, Field(description=(
        "Only the jobs now in one of these statuses (e.g. [\"new\"]: the roles not acted on yet). Omit for every "
        "job at the company."))] = None,
    add_note: Annotated[str | None, Field(description=(
        "A line to add to each job's note, dated today, keeping what's there."))] = None,
    include_active: Annotated[bool, Field(description=(
        "Also change the jobs the person applied to (applied, screening, interviewing, offer, rejected, withdrawn, "
        "closed), which are left alone otherwise. Only when they asked for it."))] = False,
    dry_run: Annotated[bool, Field(description="Say what would change, and change nothing.")] = False,
) -> dict:
    """Give every job at one company a status in one call ("skip everything at Initech", "queue all of Globex's
    new roles"), instead of one mark_job per job. A job the person applied to is left alone unless include_active
    (a status like skipped would drop its applied day), and one already in the status is left as it is. Returns
    company, status, dry_run, changed (key, title, was: its status before), left_alone (the applied jobs held
    back) and already. Run it with dry_run first when the company has many jobs, and get_company with status shows
    them. For one job, or an application's stage (applied, screening...), use mark_job."""
    cfg, store = _open()
    try:
        try:
            r = company.mark_all(store, name, status, tuple(only_status or ()), include_active, dry_run,
                                 add_note=add_note)
        except ValueError as e:  # a ToolError, so the model reads why (no such company, several match)
            raise ToolError(str(e)) from None
        if r["changed"] and not dry_run:
            reminders.refresh(cfg, store, [c["key"] for c in r["changed"]])
        return r
    finally:
        store.close()


@server.tool(annotations=_hints(web=True))
def add_application(
    company: Annotated[str, Field(description="The company; may be left out when url is a job link it can read.")]
    = "",
    title: Annotated[str, Field(description="The job title; may be left out when url is a job link it can read.")]
    = "",
    url: Annotated[str, Field(description=(
        "A link to the job: Greenhouse, Lever, Ashby, Workable, Workday, Rippling, Google Careers, amazon.jobs, "
        "Oracle Recruiting Cloud, SmartRecruiters, Avature, iCIMS, Jobvite, Taleo, "
        "a careers site's job page (JobPosting markup) or LinkedIn are read in full; "
        "any other link is just kept."))] = "",
    status: Annotated[str, Field(description=(
        "applied (the default; only once the person has applied themselves), new to just track a job as a "
        "fresh find to judge later (it shows in get_digest, nothing applied), queued for one they're "
        "considering, or a later stage such as interviewing."))] = "applied",
    applied_on: Annotated[str, Field(description="The day applied (YYYY-MM-DD), if not today.")] = "",
    note: Annotated[str | None, Field(description="A note: who referred them, how they found it...")] = None,
    next_step: Annotated[str | None, Field(description="What happens next (\"hiring manager call Friday\").")]
    = None,
    follow_up: Annotated[str | None, Day] = None,
    text: Annotated[str, Field(description=(
        "The posting's text, pasted, when the link can't be read, so it can be scored and prepped."))] = "",
) -> str:
    """Add a job jobwatch didn't find (a referral, a recruiter, LinkedIn...), so everything is in one place: an
    application (only after the person has applied themselves), or status queued for one they're considering.
    A url to one job on Greenhouse, Lever, Ashby, Workable, Workday, Rippling, Google Careers (a
    .../jobs/results/<id> link), amazon.jobs (a .../jobs/<id> link), Oracle Recruiting Cloud (an
    ...oraclecloud.com/.../sites/<site>/job/<id> link), SmartRecruiters (a jobs.smartrecruiters.com/<company>/<id>
    link), an Avature portal (a .../JobDetail/<title>/<id> link) or
    iCIMS (a .../jobs/<id>/<title>/job link), Jobvite (a jobs.jobvite.com/<company>/job/<id> link), Taleo (a
    .../careersection/<section>/jobdetail.ftl?job=<number> link) or a careers
    site's job page (a .../jobs/<id>/<title> link whose page has JobPosting markup) is read in full (company and
    title may be left out). A LinkedIn job link is never read (LinkedIn's robots.txt disallows it): give company
    and title with it (and text to score it), and it's tracked on the company's own board when the same job is
    found there. Otherwise give company and title, and text (the posting, pasted) so it can be scored.
    For a job jobwatch already tracks (it came from get_digest or get_job), use mark_job instead; for the jobs in
    job-alert emails, import_job_alerts. When it's (maybe) the same opening as one already applied to, queued or
    skipped, the reply ends with that warning: tell the person."""
    cfg, store = _open()
    try:
        job, read = save_job(store, url, company or watched_name(cfg, url), title, text, status=status, note=note,
                             applied=applied_on or None, boards=cfg.boards)
        store.track(job.key, next_step=next_step, follow_up=follow_up)
        reminders.refresh(cfg, store, [job.key])
        same = dupes.check(store, job.key)
        offer = suggest.watch_offer(cfg, job, url, suggest.declined(store))
        return f"{job.key}: {status} ({job.display_company}, {job.title}; " \
               f"{'read from the link' if read else 'text given' if text.strip() else 'title only'})" + \
               (f". Check: {same.line}" if same else "") + \
               (f". Its board isn't watched: ask the person whether to watch {offer['company']} for new roles "
                "(find_board, then add_board)" if offer else "")
    finally:
        store.close()


@server.tool(annotations=_hints(idempotent=True, web=True))
def import_job_alerts(
    emails: Annotated[list[str], Field(description=(
        "The alert emails, one string each: the raw message (RFC822, as a mail connector's raw format gives it, "
        "base64url-encoded as from Gmail's API is fine too; best, since it names the sender) or just its HTML or "
        "plain-text body."))],
    follow_links: Annotated[bool, Field(description=(
        "Look for each job that passes the filters on the company's own board, and read links robots.txt "
        "allows. False tracks each job as the email has it, with no requests."))] = True,
    dry_run: Annotated[bool, Field(description="Say what would be tracked, and record nothing.")] = False,
) -> dict:
    """Track the jobs in job-alert emails (LinkedIn, Built In, Indeed, Jobright; other senders with a generic reader).
    Search the person's mail for them first, e.g. from:jobalerts-noreply@linkedin.com, from:builtin.com,
    from:jobalert.indeed.com, from:match.indeed.com (Indeed's job matches, as its app notifies them),
    from:noreply@jobright.ai (Jobright's instant alerts and daily digests), and pass
    each message in; jobwatch never needs a mail password. Links lose their
    tracking parameters. Each job whose title, place and pay pass the watchlist's filters is looked for on the
    company's own board (a link to a supported board is read from there); job sites' pages are read only when
    their robots.txt allows (LinkedIn's and Indeed's don't, so the email's details are used). Jobs already tracked
    are left alone (known); new ones show up in get_digest, with via saying where they came from. Returns
    counts and each job: key, result (new, known, duplicate: twice in these emails), how (board, posting, page or
    email), filtered (why the filters leave it out of the digest, or null) and duplicate_of (the job applied to,
    queued or skipped that it's maybe the same opening as, as get_job gives it, or null). For emails about the
    person's applications (confirmations, rejections, interviews), use read_status_emails."""
    cfg, store = _open()
    try:
        r = alerts.intake(cfg, store, [alerts.message(e) for e in emails if e.strip()], follow=follow_links,
                          dry_run=dry_run)
        return alerts.to_dict(r)
    finally:
        store.close()


@server.tool(annotations=_hints(web=True))
def import_job_list(
    records: Annotated[list[dict], Field(description=(
        "The jobs on a LinkedIn, Indeed, Ladders or MyGreenhouse job list page, as the extractor returns them: "
        "{source, id, title, company, location, pay, posted} each (a Ladders one also has url, a MyGreenhouse one "
        "board; a record of MyGreenhouse's Applications page has kind \"application\", status and applied). Run "
        "the extractor (`jobwatch import-list --script` prints it) on the list's tab with the browser's "
        "JavaScript tool, its text followed by `await JWList.readAll()` (every page of a LinkedIn or MyGreenhouse "
        "list in one call; on Indeed or Ladders, `await JWList.readPage()` a page at a time, going to the link "
        "`JWList.next()` gives), and pass the records here."))],
    dry_run: Annotated[bool, Field(description="Say what would be tracked, and record nothing.")] = False,
    add_applications: Annotated[bool, Field(description=(
        "For MyGreenhouse's Applications page: also track the applications jobwatch is missing as applied, on the "
        "day worked out from the page's \"Last week\" and so on (approximate, said so in the note). False only "
        "reports them."))] = False,
) -> dict:
    """Take in a LinkedIn, Indeed, Ladders or MyGreenhouse job list the person had open ("Jobs based on your
    preferences", "Jobs that match your profile", "Jobs for you", Ladders' "Recommended Jobs", MyGreenhouse's
    search results or "Recommended jobs", a search's results), read in their own browser; jobwatch never fetches
    linkedin.com, indeed.com, theladders.com or my.greenhouse.io. A MyGreenhouse job is the company's own
    Greenhouse posting (read from its board, watched or not): the result's unwatched lists the boards that aren't
    on the watchlist (add_board with the entry, or list_suggested_boards). MyGreenhouse's Applications page
    (my.greenhouse.io/applications) is a reconciliation, not tracked as jobs: the result's applications says which
    applications jobwatch has the same, under another status (other) or is missing (missing, each with applied_on,
    the day worked out; approximate unless under a week), and with add_applications adds the missing ones as
    applied. A Ladders job's page is only a
    reference, kept in a note: the person applies on the company's own site, never through Ladders (not its
    Apply4Me), and the job's link is the company's board posting when it's found. Each job is matched to a tracked
    one (its link on the site, or its company and title); each new one is looked for on the company's own board and
    tracked there as new, whatever the filters say (they decide what get_digest shows); one not found there is
    tracked from the list's text and comes back as unplaced, with why (no board found, or not on it): find its
    board with find_board and watch it, and the alerts backfill fills it in. One whose "company" is a job site
    (Ladders, Jobgether) comes back as repost instead: it has no board to find, so look for the real employer's
    posting. Each company counts toward list_suggested_boards. Returns counts (seen, tracked: jobwatch had it,
    earlier: an earlier import added it, added, unplaced, repost)
    and coverage (jobwatch's own share: tracked over seen, 0-1; jobs an earlier import added count
    as missed), with a note when most of the list was imported before ("Same list as before: nothing new"),
    overall and by_source, and each job with its outcome and key. Every run is kept: `jobwatch import-list
    --history` shows the trend per site. list_unplaced_jobs lists every job the imports tracked from the list's
    text alone, with why."""
    cfg, store = _open()
    try:
        return joblist.take(cfg, store, joblist.records(records), dry_run=dry_run,
                            add_applications=add_applications).to_dict()
    finally:
        store.close()


@server.tool(annotations=READ)
def list_unplaced_jobs(
    source: Annotated[str | None, Field(description=(
        "Only this site's jobs: linkedin, indeed or ladders. Omit for all."))] = None,
    since: Annotated[str | None, Field(description=(
        "Only jobs first seen on or after this day: YYYY-MM-DD, today, yesterday or -N for N days ago."))] = None,
) -> list[dict]:
    """The jobs the job-list imports (import_job_list) tracked from the list's text alone, because they weren't
    found on the company's own board, newest first. Each: company, title, location, source (the site), key, why (no
    board found under its name, or not on its board; or that the lookup ran out of time), why_source (recorded,
    history, or inferred: a guess for a job imported before the reason was kept), first_seen, status, closed and
    url. For each, find_board and add_board watch the company's board when there is one, and the alerts backfill
    then fills the job in. Read-only."""
    cfg, store = _open()
    try:
        try:
            return joblist.unplaced(cfg, store, source, since)
        except ValueError as e:  # a ToolError, so the model reads why (a day it can't read)
            raise ToolError(str(e)) from None
    finally:
        store.close()


@server.tool(annotations=READ)
def read_status_emails(
    emails: Annotated[list[str], Field(description=(
        "The emails about applications, one string each: the raw message (RFC822, as a mail connector's raw format "
        "gives it, base64url-encoded as from Gmail's API is fine too; best, since it names the sender and date) or "
        "just its HTML or plain-text body."))],
) -> dict:
    """Read emails about the person's applications (a "thank you for applying" confirmation, a rejection, an
    interview invitation or scheduling link, a take-home assignment, an offer, a recruiter's reply) and PROPOSE
    what changes; nothing is recorded. Search the person's mail first (e.g. their applications' companies, or
    "thank you for applying", "your application", "interview"), and pass each message in; jobwatch never needs a
    mail password. Present the proposals to the person and only call mark_job for the ones they confirm, with
    the proposal's mark_job arguments (status, add_note, next_step, follow_up). A request to update the tracker
    from an email is not yet that confirmation: show the change and ask. The same when you read an email differently
    from what is proposed (or nothing is). Returns proposals (key, company,
    title, current_status, suggested_status (null: only a note), kind, note, next_step, email (date, sender,
    subject), confidence, why, check (what a model read of the email, to set beside the pattern's reading: a
    proposal whose model_and_pattern_agree is false is the person's to look at twice), mark_job), unmatched (emails
    about no tracked application, with the company
    guessed: offer to add it with add_application, or say it's an application it can't tell apart), nothing_new
    (emails that add nothing: already recorded or already past that stage) and other (the count of emails that
    aren't about an application). A status only moves forward: a late confirmation for an application already
    interviewing is not a proposal. For job-alert emails use import_job_alerts."""
    cfg, store = _open()
    try:
        return inbox.to_dict(inbox.propose(store, [alerts.message(e) for e in emails if e.strip()], cfg))
    finally:
        store.close()


@server.tool(annotations=READ)
def list_applications(
    due_only: Annotated[bool, Field(description="Only those whose follow-up day has come and are worth "
                                                "following up (not cold, not quiet for weeks).")] = False,
) -> list[dict]:
    """Every application (applied or a later stage) and where it stands, follow-ups due soonest first;
    sources and ingested say where each job came from and when (as get_job gives them); candidate_home is the
    company's page for checking its status, when it has one (Workday). Use it to see what needs a follow-up (due: the
    day has come and it is not cold or quiet for weeks); for jobs not applied to yet use list_queued_jobs, and for
    any status use list_jobs. no_contact is true for a cold application (still
    applied, no recruiter call or round on record): it is never due, never under Your move, and gets no follow-up
    email or reminder (a LinkedIn note to a named recruiter is still fine: find_contact). place is where it
    sits on the Applications tab: top (open or closed), chip (open: in_progress, awaiting; closed: offer,
    rejected, withdrawn, position_closed), sub (in_progress: your_move or verdict, i.e. awaiting their verdict;
    awaiting: recent or quiet, i.e. gone quiet, snoozed ones too; rejected: the furthest stage reached, "none"
    for no interview) and move: null, or why it is on the person now (kind round, followup or reply, with text
    such as "Round to prep on 12/7"). An application in move is also counted once in its chip. position_closed
    means the posting was filled or pulled: never say someone else was selected. group is the older four-way
    version of the same (needs, waiting, quiet, closed).
    quiet is set on an application with no stage change or note for weeks (the watchlist's quiet: days per
    stage): days, since, posting_open, long (quiet so long that it sorts below the fresher ones), cold (still
    applied with no reply for the watchlist's quiet.cold days, nobody involved and no follow-up day ahead: it is
    no follow-up due, so don't chase it; a note, a stage change or a follow-up day ahead brings it back), move
    (nudge: a short check-in to the recruiter or a contact; cold: let it go; or close: likely closed, ask the
    person whether to mark it rejected or withdrawn; never change it on your own), advice, and contacts the
    person knows there. rounds is
    null for an application with no interview rounds, else said (rounds done, the next and whether it is final,
    how many are left or that this is not recorded: quote it), chip ("Round 3 of ? · next: Panel Mon Nov 30"), done,
    held, number, typical, total (the number of rounds when the last one is flagged final: "Round 3 of 3 ·
    final"), dots (each round's state) and next (kind, label, day, time, length, final); get_rounds has the whole
    timeline."""
    cfg, store = _open()
    try:
        fields = ("status", "applied_at", "status_at", "next_step", "round", "length", "follow_up", "note", "closed")
        rows = store.applications()
        found = watch.quiet_applications(cfg, store, rows)
        on_rounds = timeline.summaries(store, rows)
        places = appstatus.for_store(store, rows, found)
        return [{"key": j.key, "company": j.display_company, "title": j.title, "posted_as": j.posted_as or None,
                 "url": j.url, "alert_url": alert_link(rec) or None, "pay": j.pay(), **origin.fields(j, rec),
                 "candidate_home": store.candidate_home(j), "due": report.follow_up_due(rec, found.get(j.key)),
                 "no_contact": quiet.uncontacted(rec), "quiet": found.get(j.key),
                 "group": report.group_of(rec, found.get(j.key)), "place": places[j.key],
                 "closed_state": closed_state(rec),
                 "rounds": on_rounds.get(j.key) and {"said": timeline.in_words(on_rounds[j.key]),
                                                     **on_rounds[j.key]},
                 **{k: rec.get(k) for k in fields}}
                for j, rec in quiet.order(rows, found) if report.follow_up_due(rec, found.get(j.key)) or not due_only]
    finally:
        store.close()


@server.tool(annotations=READ)
def get_comps(
    stages: Annotated[list[Literal["applied", "screening", "interviewing", "offer"]] | None, Field(description=(
        "Which stages to compare; default screening, interviewing and offer. Add applied for the ones still waiting."
    ))] = None,
    keys: Annotated[list[str] | None, Field(description=(
        "Compare just these jobs (each as in get_job's key), whatever their stage. Overrides stages."))] = None,
    companies: Annotated[list[str] | None, Field(description=(
        "Add these companies' health as columns of their own, even ones with no job tracked (Levels.fyi-style "
        "company comparison). Overrides stages."))] = None,
) -> dict:
    """Open applications side by side, to compare offers and processes, from the person's records only. Each
    opportunity: status, applied_at, next_step, follow_up, next_date (with whether it is their scheduled round or
    the person's own follow-up reminder, never a company deadline), rounds (rounds done, the next one, whether it is
    flagged final and how many are left, or that this is not recorded), posted_pay, pay_year (by the YEAR, never
    a 4-year total: base (with where it came from: told, offered or posted), bonus, equity a year, the one-time
    sign-on apart, total_a_year and first_year; at a company kept as private, cash_a_year (base + bonus) instead of
    total_a_year, and with_paper_equity beside it: its equity is paper, not cash, so compare on cash_a_year; a part
    nobody typed is "not recorded (unknown, not zero)" and one that can't be priced "not valued"), comp (exactly
    what was typed with set_comp), negotiation (what was asked
    and offered; nothing else of a negotiation is kept), fit, likelihood (the person's own estimate, set with
    set_comp only when they say it), health (only what was kept with set_company_health, its not_recorded naming
    the rest; stale means research it again), known_there (people the person knows at the company: their job
    title, not their part in this hiring), pay_estimate (only a guess: say so and give its basis) and
    not_recorded: what the records don't hold for it. not_kept says what jobwatch never keeps. Say each
    not-recorded thing is not recorded; never fill one in from the stage, a note or what is usual.
    versus_offer: each one's total a year against each offer's, the difference worked out, with what the sum can't
    count (a posted base, an unrecorded bonus or equity, each side's sign-on): quote it rather than redo the sums.
    health_versus_offer: each company's kept health set against each offer's company, where they differ, where they
    are the same, and which facts only one has: compare companies on these alone. best: the highest in posted pay, base,
    offered, total a year and fit. suggestion ranks them by rules (career value, pay against the base target, fit,
    company health; never the stage) with each part and a reason; a part in assumed was scored by the default 50
    ("not found, default 50 assumed") and fill says what would replace it.
    timing: a notice when two live processes decide more than 14 days apart; pass it on in its words. Use it when
    the person asks how their opportunities compare; for one application's status use list_applications."""
    cfg, store = _open()
    try:
        try:
            view = comps.view(cfg, store, tuple(stages or comps.LIVE), keys, companies)
        except (KeyError, ValueError) as e:
            raise ToolError(str(e.args[0] if isinstance(e, KeyError) else e)) from None
        jobs = [o for o in view["opportunities"] if o["kind"] == "job"]
        return comps.for_tool(view, timeline.summaries(store, [store.find(o["key"]) for o in jobs]))
    finally:
        store.close()


@server.tool(annotations=_hints(destructive=True, idempotent=True))
def set_comp(
    key: Key,
    base: Annotated[str | None, Field(description=(
        "The base salary (range) the recruiter gave, as said: \"165-195K\". An empty string clears it."))] = None,
    bonus: Annotated[str | None, Field(description="Bonus, as said (\"10% target\"). Empty clears it.")] = None,
    equity: Annotated[str | None, Field(description=(
        "Equity, as said (\"40K RSUs over 4 years\", \"2000 ISO at 10 strike + 1000 RSU; secondary 20/share\"): "
        "keep it as said; get_comps works out the value a year (vesting 4 years when none is said). Empty clears it."
    ))] = None,
    signon: Annotated[str | None, Field(description="Sign-on bonus, as said. Empty clears it.")] = None,
    asked: Annotated[str | None, Field(description="What the person asked for (\"210-230K\"). Empty clears it."
                                       )] = None,
    offered: Annotated[str | None, Field(description="What they offered. Empty clears it.")] = None,
    note: Annotated[str | None, Field(description=(
        "A few words (\"195K most likely their max\"). Replaces the old note. Empty clears it."))] = None,
    glassdoor: Annotated[str | None, Field(description=(
        "The pay Glassdoor shows for this job, as the person read it there (\"170-210K\"). Only a figure they "
        "typed in: jobwatch never fetches Glassdoor. Empty clears it."))] = None,
    role: Annotated[Literal["product", "customer", "internal", ""] | None, Field(description=(
        "What the job is, for its career value: product (builds the company's own product), customer "
        "(forward-deployed, solutions, customer-facing engineering) or internal (builds internal tools or "
        "platforms for the business). Empty clears it."))] = None,
    career_note: Annotated[str | None, Field(description=(
        "A few words on its career value (\"observability product, staff IC\"). Empty clears it."))] = None,
    likelihood: Annotated[Literal["low", "medium", "high", ""] | None, Field(description=(
        "The person's own read of how likely an offer is. Set it only when the person tells you; never guess it "
        "from the stage. It is an input for odds and timing, never part of the comparison's order. Empty clears "
        "it."))] = None,
) -> dict:
    """Keep what a recruiter told the person about pay for a job, so get_comps can put it next to the others, and
    what the job is for their career (role, career_note), and how likely the person thinks an offer is
    (likelihood). Only the
    fields given change; an empty string clears one. Write amounts the way they were said ("165-195K",
    "$215,000"): the first amount found is read to mark the highest. Returns what is kept for the job."""
    _, store = _open()
    try:
        try:
            job, _ = store.find(key)
            store.set_comp(job.key, base=base, bonus=bonus, equity=equity, signon=signon, asked=asked,
                           offered=offered, note=note, role=role, career_note=career_note, glassdoor=glassdoor,
                           likelihood=likelihood)
        except (KeyError, ValueError) as e:
            raise ToolError(str(e.args[0] if isinstance(e, KeyError) else e)) from None
        return {"key": job.key, "company": job.display_company, "title": job.title, "comp": store.comp(job.key)}
    finally:
        store.close()


@server.tool(annotations=_hints(destructive=True, idempotent=True))
def set_company_limit(
    company: Annotated[str, Field(description="The company's name, or the key of one of its jobs.")],
    max_applications: Annotated[int, Field(description=(
        "Applications the company accepts in the window, across all its roles; 0 clears the limit."), ge=0)],
    days: Annotated[int, Field(description="The window, in days (\"per 60 days\": 60).", ge=0)] = 0,
) -> dict:
    """Keep a company's limit on applications, as its form or careers page states it ("we limit applicants to 2
    applications across all roles per 60 days"); only what the person or the page said, never a guess. Every
    application there counts from the day it was sent, rejected and withdrawn ones too. With all used, the company's
    jobs show when the next one opens, their advice says hold off, and list_queued_jobs leaves them out under Not now.
    Returns the limit with how it stands (used, opens, chip), or cleared."""
    _, store = _open()
    try:
        name = comps.company_of(store, company)
        if not max_applications:
            return {"company": name, "cleared": applylimit.clear(store.db, name)}
        try:
            applylimit.set_limit(store.db, name, max_applications, days)
        except ValueError as e:
            raise ToolError(str(e)) from None
        return applylimit.Book.read(store).company(applylimit.company_key(name)).to_dict()
    finally:
        store.close()


@server.tool(annotations=_hints(idempotent=True))
def set_company_staffing(
    company: Annotated[str, Field(description=(
        "The company's name as a job's card shows it (\"Acme Tech Group\"); case, punctuation and suffixes such as "
        "Inc don't matter."))],
    staffing: Annotated[bool, Field(description=(
        "true marks the company a staffing firm; false says it isn't one (the mark comes off, and so does the "
        "guess)."))] = True,
) -> dict:
    """Mark a company as a staffing firm (an agency, or a job board that reposts other companies' jobs), or say it
    isn't one: the watchlist's staffing_firms and not_staffing_firms lists. Only the person says so: jobwatch otherwise
    guesses from a posting's wording. Every job of a marked company carries the staffing warning (ask the client's
    name, and full-time vs contract) and a Staffing firm tag, ranks after other companies' in list_queued_jobs' order
    (never left out), and its board is never watched on its own. Returns company, staffing (as asked), was (what had
    been said before: true, false or null), changed (false when it was said already), marked (every company marked)
    and line (what to tell the person). The watchlist is rewritten (a copy of the old one is kept as .bak; comments
    and layout in a hand-written file are kept)."""
    try:
        return mark_company_staffing(_config(), company, staffing)
    except ValueError as e:
        raise ToolError(str(e)) from None


@server.tool(annotations=_hints(destructive=True, idempotent=True))
def set_company_health(
    company: Annotated[str, Field(description="The company's name, or the key of one of its jobs.")],
    listing: Annotated[Literal["public", "private", ""] | None, Field(description=(
        "public or private. An empty string clears it."))] = None,
    kind: Annotated[Literal["tech", "consulting", "enterprise", ""] | None, Field(description=(
        "What kind of company: tech (software, security or AI product company), consulting, or enterprise (a "
        "non-tech business whose IT builds for itself: bank, insurer, real-estate finance). The career part of "
        "get_comps reads it. Empty clears it."))] = None,
    stage: Annotated[str | None, Field(description=(
        "Stage and last round, as found (\"Series B, $50M, 2025\")."))] = None,
    raised: Annotated[str | None, Field(description="Total raised (\"$80M\"). Under $20M for a private company counts "
                                        "as thin funding.")] = None,
    revenue: Annotated[str | None, Field(description="Revenue or growth, if known.")] = None,
    headcount: Annotated[str | None, Field(description="Headcount trend (\"growing\", \"shrinking\").")] = None,
    layoffs: Annotated[str | None, Field(description=(
        "Recent layoffs, with when (\"10% in March 2026\"), or \"none\" when you found none."))] = None,
    rating: Annotated[str | None, Field(description="Employee rating (\"4.1 Glassdoor\").")] = None,
    risk: Annotated[str | None, Field(description="A short risk note; any text counts against the company.")] = None,
    sources: Annotated[str | None, Field(description="The links these came from, separated by spaces.")] = None,
    as_of: Annotated[str | None, Field(description=(
        "The day the facts were read, YYYY-MM-DD; today when left out. Older than 90 days shows as stale."))] = None,
) -> dict:
    """Keep what is known of a company's health, per company, for get_comps to show and weigh. Search the web
    yourself (jobwatch fetches none of these sites) and record what you found with its source links and the day;
    say so when you could not find something, and leave that field out rather than guessing. Only the fields
    given change; an empty string clears one. Returns what is kept, with how old it is."""
    _, store = _open()
    try:
        try:
            name = comps.company_of(store, company)
            store.set_health(name, listing=listing, stage=stage, raised=raised, revenue=revenue, headcount=headcount,
                             layoffs=layoffs, rating=rating, risk=risk, sources=sources, as_of=as_of, kind=kind)
        except ValueError as e:
            raise ToolError(str(e)) from None
        return {"company": name, "health": comps.aged(store.health(name))}
    finally:
        store.close()


@server.tool(annotations=READ)
def list_queued_jobs() -> list[dict]:
    """Jobs queued to apply to, in the order to apply to them (first one first), with fit scores, notes, people the
    user knows there (ask them for a referral before applying) and warnings to check first (pay, place, flagged
    text). apply_next says why each job is where it is: its rank, one plain line, and the reasons and flags behind it
    (referral first, then a place that works, then other companies' jobs before a staffing firm's, then newer
    postings, then pay against the floor, fit and gaps; a weak role at a company with an application in flight, or
    a posting to check is still open, ranks lower). staffing is marked (the person marked the company a staffing
    firm: set_company_staffing), guessed (the posting looks like an agency's) or null; a staffing firm's job is
    flagged and never left out. A job with rank null is not now, with
    the reason (closed, already applied, a duplicate, on hold, a must-have the user would answer No to) and comes
    last; knockout lists those must-haves with the posting's words ({hits, kept, out}; kept: the user chose to apply
    anyway, so it stays in the order). It is an order, not a go. The first
    warning, and duplicate_of, say when it's (maybe) the same opening as one already applied to, queued or skipped:
    read them before asking anyone for a referral. Use it to pick the next application; jobs get here through
    mark_job with status queued. url is the company's own posting when jobwatch knows it (apply there); alert_url is
    the LinkedIn or Indeed page the job came in by, when url is the company's. sources and ingested: as get_job
    gives them. For applications already sent use list_applications."""
    cfg, store = _open()
    try:
        entries = queue(cfg, store, pay_budget=levels.QUEUE)
        picks = applynext.order(cfg, store, entries).picks
        return [{"key": e.job.key, "company": e.job.display_company, "title": e.job.title, "url": e.job.url,
                 "alert_url": alert_link(e.record) or None,  # url is the company's posting when known; this is LinkedIn
                 "apply_next": p.to_dict(), **origin.fields(e.job, e.record),
                 "pay": e.job.pay(), "fit": e.fit, "contacts": e.contacts, "note": e.record.get("note"),
                 "queued_at": e.record.get("status_at"), "closed": e.record.get("closed"),
                 "closed_state": closed_state(e.record), "warnings": e.warnings, "staffing": e.staffing,
                 "duplicate_of": e.duplicate.to_dict() if e.duplicate else None, **_pay(e.pay, e.job),
                 **_lca(e.lca), "knockout": knockout.as_dict(e),
                 "travel": travel.as_dict(e.job, cfg.filters_for(e.job), e.fit)}
                for p in picks for e in [p.entry]]
    finally:
        store.close()


@server.tool(annotations=_hints(idempotent=True, web=True))
def check_postings() -> list[dict]:
    """Check that the postings of queued jobs and open applications still take applications, and record the
    ones that closed or came back. result is open, closed, reopened, or unknown (check it yourself); an open
    job's detail may say its board's hosted pages are offline and where to apply instead. Run it before working
    through list_queued_jobs, so time isn't spent on closed postings."""
    cfg, store = _open()
    try:
        return [{"key": c.job.key, "company": c.job.display_company, "title": c.job.title, "url": c.job.url,
                 "result": c.result, "detail": c.detail} for c in watch.check_postings(store, watched=cfg.boards)]
    finally:
        store.close()


@server.tool(annotations=READ)
def list_jobs(
    status: Annotated[Status | None, Field(description="Only jobs with this status; omit for all.")] = None,
) -> list[dict]:
    """Tracked jobs with their tracking fields, newest first, including closed postings. sources is every way each
    job was seen (as get_job gives it) and ingested when jobwatch first recorded it. A plain list by status
    (e.g. every skipped job); for ranked new jobs use get_digest, for the next to apply to list_queued_jobs, and
    for follow-ups list_applications."""
    _, store = _open()
    try:
        return [{"key": j.key, "company": j.display_company, "title": j.title, "url": j.url, **_tracked(j, rec)}
                for j, rec in store.jobs((status,) if status else None, include_closed=True)]
    finally:
        store.close()


@server.tool(annotations=READ)
def find_duplicates(
    strong_only: Annotated[bool, Field(description=(
        "Only pairs that share a req or posting id (the same opening), not the same title alone."))] = False,
) -> list[dict]:
    """Jobs tracked twice: pairs of tracked jobs, open or closed, where the person queued, applied to or skipped
    one and the other is the same opening (strong: a shared req or posting id, from a title, note, posting text or
    link; why says which, "reposted as req ..." for a repost) or maybe the same (why "same title": check it's a
    different opening). The same opening first, applications first. Each: why, strong, and both jobs (key,
    company, title, status, date, closed), the one acted on first. Read-only: the person decides what to skip
    (mark_job). For one job, get_job's duplicate_of says the same."""
    _, store = _open()
    try:
        return [dupes.pair_dict(p) for p in dupes.pairs(store, strong_only=strong_only)]
    finally:
        store.close()


@server.tool(annotations=READ)
def read_profile(
    text: Annotated[str, Field(description=(
        "The page text of someone's LinkedIn experience page (linkedin.com/in/<name>/details/experience/), as "
        "the person's own browser shows it: copied, or from a browser tool's page text. Not a link."))],
) -> list[dict]:
    """Who an interviewer or contact is: their roles, from the text of their LinkedIn experience page, for
    interview prep. Each: title, company, start, end ("Present" if current), duration, location, workplace
    (Hybrid, Remote or On-site) and bullets (the description). The page's sidebars and footer are dropped.
    This only parses text it is given: jobwatch never reads linkedin.com (its robots.txt disallows it), so get
    the page text through the person's own browser. Returns an error when no roles are found."""
    if not (found := profile.roles(text)):
        raise ToolError("no roles found: pass the text of the /details/experience/ page, not a link")
    return [asdict(r) for r in found]


@server.tool(annotations=READ)
def get_company(
    name: Annotated[str, Field(description=(
        "A company's name (\"Acme Robotics\"), part of it (\"acme\"), or its domain (\"acme.com\"); case, "
        "punctuation and suffixes such as Inc don't matter."))],
    every_role: Annotated[bool, Field(description=(
        "Also list the open roles the filters leave out (other cities, low pay...). Default: the watchlist's "
        "display.company setting (matches: only the roles Today's filters pass)."))] = False,
    status: Annotated[list[Status] | None, Field(description=(
        "Only jobs in these statuses: every one of them, closed postings and the roles the filters leave out too, "
        "none cut. Omit for the usual view."))] = None,
) -> dict:
    """Everything tracked at one company, whatever the status of its jobs (new, queued, applied, screening,
    interviewing, offer, rejected, withdrawn, skipped) and open or closed. company, counts (jobs by status), and
    jobs: each with key, title, status, posted, applied_at, closed, next_step, follow_up, due, note, package
    (what was saved: files, answers, note) and duplicate_of (see get_job); contacts: people the user knows there,
    with find_referral, a LinkedIn search for someone who could introduce them; watch: whether the company's
    board is on the watchlist and, when it isn't, add_board (the entry and name to pass add_board) and command;
    health: what was kept about the company with set_company_health (not_recorded names the rest), or a sentence
    saying nothing is recorded about it: say so rather than describe the company from elsewhere. Closed postings
    never acted on are only counted (closed_unacted), so are open ones not acted on that the filters leave out
    (left_out, with left_out_by: filter -> count) unless every_role, and the other open ones not acted on are
    listed up to 25 (more_open). also names other companies the name matched. Returns an error
    when none matches. Use it when the person names a company and you don't know which stage it's at; for one
    job's full text, fit and prep use get_job, for every application list_applications, and for all jobs of one
    status list_jobs. status limits it to jobs in those statuses, none cut (to act on them all at once, see
    mark_company_jobs)."""
    cfg, store = _open()
    try:
        if not (v := company.view(cfg, store, name, every=True if every_role else None,
                                  statuses=tuple(status or ()))):
            # a ToolError, so the model reads the message: any other exception's text stays on the server
            raise ToolError(f"no tracked job is at a company matching {name!r}")
        return {**v, "health": comps.health_said(comps.aged(store.health(v["company"])))}
    finally:
        store.close()


@server.tool(annotations=_hints(destructive=True, idempotent=True))
def rate_contact(
    who: Annotated[str, Field(description=(
        "The connection's full name (\"Ana Li\") or LinkedIn profile link (linkedin.com/in/...)."))],
    verdict: Annotated[Literal["use", "skip", "clear"], Field(description=(
        "use: ask them first; skip: never suggest them; clear: back to the usual order."))],
    note: Annotated[str | None, Field(description=(
        "A few words to show beside their name, e.g. \"doesn't check LinkedIn; reach on WhatsApp\"."))] = None,
) -> dict:
    """Record what the person says about someone they know at a company: use (a good person to ask for a
    referral: listed first wherever contacts are), skip (never suggest them, e.g. never answers messages) or
    clear (forget it), with an optional short note that is shown with their name. Call it when the person
    tells you whom to ask or not to ask; it only changes how contacts are ordered and listed. Returns the
    connection (name, company, position, verdict, note). Errors when no connection (or more than one) has
    that name: then use their profile link."""
    cfg, store = _open()
    try:
        try:
            p = referrals.rate(cfg, store, who, verdict, note or "")
        except ValueError as e:
            raise ToolError(str(e)) from None
        return {k: p[k] for k in ("name", "company", "position", "url", "verdict", "note")}
    finally:
        store.close()


@server.tool(annotations=_hints(destructive=False))
def add_contact(
    name: Annotated[str, Field(description="Their full name (\"Jane Doe\").")],
    company: Annotated[str, Field(description=(
        "Where they work, as the person says it (\"Globex\", \"Globex Corporation\": any spelling of a "
        "tracked company's name matches)."))],
    title: Annotated[str | None, Field(description="Their job title, if the person knows it.")] = None,
    note: Annotated[str | None, Field(description=(
        "How the person knows them or any words to show beside their name, e.g. \"met at a meetup\"."))] = None,
    reach: Annotated[Literal["whatsapp", "text", "email", "phone", "in person"] | None, Field(description=(
        "How the person reaches them, if said."))] = None,
    url: Annotated[str | None, Field(description="Their linkedin.com/in/ link, if they have one.")] = None,
    email: Annotated[str | None, Field(description="Their email, if the person gave it.")] = None,
    phone: Annotated[str | None, Field(description="Their phone number, if the person gave it.")] = None,
) -> dict:
    """Add someone the person knows who is not one of their LinkedIn connections (a friend, an ex-colleague,
    someone met in person) so jobwatch lists them wherever it lists the people they know at a company: "You
    know" lines, the Referrals tab, find_contact, get_company. Call it when the person asks to add someone. Give
    only what they said: never guess a title, email or phone. Returns the person (name, company, position, note,
    reach, url, email, phone, added_at) and tracked: whether a job they track is at that company (when not, the
    person is listed once one is). Errors when someone with that name is already listed at that company; the
    person can then be rated with rate_contact. Added people are kept in jobwatch's own state, so a new LinkedIn
    export does not drop them; remove_contact forgets one."""
    cfg, store = _open()
    try:
        try:
            p = referrals.add(cfg, store, name, company, title or "", note or "", reach or "", url or "", email or "",
                              phone or "")
        except ValueError as e:
            raise ToolError(str(e)) from None
        return {k: p[k] for k in ("name", "company", "position", "note", "reach", "url", "email", "phone",
                                  "added_at", "tracked")}
    finally:
        store.close()


@server.tool(annotations=_hints(destructive=True))
def remove_contact(
    who: Annotated[str, Field(description=(
        "The full name (\"Jane Doe\") or linkedin.com/in/ link of someone added by hand."))],
) -> dict:
    """Forget someone added with add_contact, with what was said about them (rate_contact's choice and note). Only
    for people added by hand: a LinkedIn connection can't be removed here, only skipped with rate_contact. Returns
    who was removed (name, company). Errors when no one added by hand has that name."""
    cfg, store = _open()
    try:
        try:
            p = referrals.remove(cfg, store, who)
        except ValueError as e:
            raise ToolError(str(e)) from None
        return {k: p[k] for k in ("name", "company")}
    finally:
        store.close()


@server.tool(annotations=_hints(destructive=True))
def save_application_package(
    key: Key,
    files: Annotated[list[str] | None, Field(description=(
        "Local paths to the files exactly as uploaded (resume PDF, cover letter...). Copies are kept."))] = None,
    answers: Annotated[list[dict] | None, Field(description=(
        "The form's questions and the answers given, as [{\"question\": ..., \"answer\": ...}]. Replaces any "
        "saved before."))] = None,
    note: Annotated[str | None, Field(description="A cover letter or message pasted into the form.")] = None,
) -> dict:
    """Keep what was sent with an application, as copies: files (local paths to the resume PDF, cover letter...
    exactly as uploaded), answers (the form's questions and the answers given, [{question, answer}]; replaces
    any saved before) and note (a cover letter or message pasted into the form). Call it once the person has
    submitted, with what they actually sent; get_application_package reads it back. Never send a password,
    passcode, social security or card number: such a field is not kept (not_kept names the ones left out)."""
    _, store = _open()
    try:
        pkg = store.package(key)
        for f in files or []:
            try:
                pkg.attach(Path(f).name, package.read_sent(Path(f)))
            except ValueError as e:
                raise ToolError(str(e)) from None
        dropped = pkg.write(answers=answers, note=note)
        askedpay.keep(store, pkg.key)
        return {**pkg.data(), **({"not_kept": dropped} if dropped else {})}
    finally:
        store.close()


@server.tool(annotations=READ)
def get_application_package(key: Key) -> dict:
    """What was sent with an application: files kept (with their folder), form answers, note, the day the
    posting was saved as it read then (posting.md in the folder), and resume_score: what a screener said of the
    resume against the posting (score, must-haves met, summary, gaps: the must-haves it doesn't show, unmet: the
    requirements not fully met, scored_by, scored_at, version), null until one was made (`jobwatch resume-score KEY
    --background` makes one and keeps it). Use it to check exactly what was sent; for a
    full prep sheet use get_interview_prep, and for the posting and fit use get_job."""
    _, store = _open()
    try:
        return store.package(key).data()
    finally:
        store.close()


@server.tool(annotations=READ)
def get_rounds(key: Key) -> dict:
    """An application's interview rounds as a timeline: items in order, each with id, number, state (done; held:
    its time passed and no outcome is recorded yet; next; scheduled: a later one), kind and label, day, time,
    length (minutes), who (the people met), mode (Teams, Zoom, Phone, Onsite), outcome, note and source (next_step:
    from its next step; you: added by hand; inferred: read from the notes when the person asked). Also
    done and held counts, number (which round the next one is), next (its number), typical (how many rounds the
    posting says there are, a hint, not confirmed), chip (the one-line summary) and said (the same counted out:
    rounds done, the next and whether it is final, how many are left or that this is not recorded; quote it rather
    than count from the chip). interviewers: people (each person the rounds name, with title, team, kind: recruiter,
    hiring_manager, peer, executive or unknown, and source: invite, profile or search; guessed: read by job words
    only) and suggestions (a round whose people make it another kind: offer the change, never make it unasked; the
    person decides, then set_round edit). Later rounds that aren't scheduled
    are never listed, and past rounds that were never recorded are not suggested: don't offer to add them
    unasked. A round is written automatically when mark_job sets a next step with a round; use set_round
    to add one that happened, correct one, record how one went, or delete one."""
    _, store = _open()
    try:
        job, rec = store.find(key)
        tl = timeline.payload(store, job, rec)
        nxt = next((r for r in tl["items"] if r["state"] == "next"), None)
        return {"said": timeline.in_words({**tl, "next": nxt}) if tl["items"] else timeline.in_words(None), **tl}
    except KeyError as e:
        raise ToolError(str(e.args[0])) from None
    finally:
        store.close()


@server.tool(annotations=_hints(destructive=True))
def set_round(
    key: Key,
    action: Annotated[Literal["add", "edit", "done", "delete"], Field(description=(
        "add: record a round (give kind and day; a day that has passed makes it done, a later one scheduled); "
        "edit: change fields of round_id; done: mark round_id done with its outcome and note; delete: remove "
        "round_id."))],
    round_id: Annotated[int | None, Field(description=(
        "The round's id, from get_rounds. Needed for edit, done and delete."))] = None,
    kind: Annotated[Round | None, Field(description=(
        "Which interview: recruiter_screen, coding_assessment (a take-home or timed online coding test, not a live "
        "interview), hiring_manager, technical, system_design, panel, executive, hr, "
        "informal or offer_call; an empty string for an interview or call that says no more."))] = None,
    day: Annotated[str | None, Field(description=(
        "The day it is or was held: YYYY-MM-DD, today, yesterday, tomorrow, or +N and -N days."))] = None,
    time: Annotated[str | None, Field(description="When it starts: 14:30 or 2:30 PM.")] = None,
    length: Annotated[str | None, Field(description="How long it lasts: 45m, 1h, 1h30m.")] = None,
    who: Annotated[str | None, Field(description=(
        "The people met or to meet, by first name or full name (\"Dana Lee, Sam Ortiz\"), only what the person "
        "told you."))] = None,
    mode: Annotated[str | None, Field(description="Where: Teams, Zoom, Phone, Onsite...")] = None,
    outcome: Annotated[str | None, Field(description="How it went, in a few words (\"Went well\").")] = None,
    note: Annotated[str | None, Field(description="What to remember about it, one line.")] = None,
    final: Annotated[bool | None, Field(description=(
        "true when the person says this is the last round of the process (the application then reads \"Round 3 of 3 · "
        "final\" and not \"of ?\"); false to clear it. Leave it out otherwise: never guess it."))] = None,
) -> dict:
    """Add, edit, finish or delete one interview round of an application (see get_rounds for the rounds and
    their ids). Use it to record a round that happened or is booked when the person says so, or how one went.
    A round from the next step can't be moved here: change it with mark_job's next_step; its kind and length
    can be edited. Only write what the person told you; never invent a round, a person or an outcome. A dated round
    that is the next one replaces a next step that only says the person is waiting: the answer then has next_step
    (the new line); next_step_offer instead means the step might be the person's own words, so ask before changing it
    with mark_job. Returns the rounds as get_rounds does, and `clashes`: when a round was added or moved to a time
    another application's round or the person's own calendar holds, each with `said` (tell the person; nothing was
    changed)."""
    cfg, store = _open()
    try:
        fields = {"kind": kind, "day": day, "time": time, "length": length, "who": who, "mode": mode,
                  "outcome": outcome, "note": note, "final": final}
        done = timeline.change(store, key, action, round_id, cfg=cfg,
                               **{k: v for k, v in fields.items() if v is not None})
        job, rec = store.find(key)
        timed = action in ("add", "edit") and (day is not None or time is not None)
        return {**timeline.payload(store, job, rec), **{k: v for k, v in done.items() if k.startswith("next_step")},
                "clashes": slots.clashes(cfg, store, job.key) if timed else []}
    except (ValueError, KeyError) as e:
        raise ToolError(str(e.args[0] if isinstance(e, KeyError) else e)) from None
    finally:
        store.close()


@server.tool(annotations=READ)
def suggest_times(
    key: Key,
    zone: Annotated[str, Field(description=(
        "The recruiter's time zone, when their email or the round's note says it: an IANA name (America/Chicago) or "
        "ET, CT, MT, PT; empty for the person's own."))] = "",
    length: Annotated[int | None, Field(description=(
        "Minutes the meeting lasts; leave it out to use the next round's length."))] = None,
) -> dict:
    """Free interview times for an application's next round, for the person's reply to a recruiter: weekdays from
    tomorrow inside their working hours (calendar.hours) and the recruiter's, clear of their other rounds and, when
    they set one up, their own calendar's busy times. Returns times [{start, end, said}], text (ready lines for a
    reply, in the recruiter's zone), zone, length, calendar (read, none, or why it wasn't read), busy (how many busy
    spans were avoided) and clashes (the application's rounds that overlap something). Put `text` in a draft for the
    person to send; nothing is sent or booked. Never ask for or repeat the calendar's address: it is a secret."""
    cfg, store = _open()
    try:
        got = slots.suggest(cfg, store, key, zone, length)
        return {**got, "clashes": slots.clashes(cfg, store, key)}
    except (ValueError, KeyError) as e:
        raise ToolError(str(e.args[0] if isinstance(e, KeyError) else e)) from None
    finally:
        store.close()


@server.tool(annotations=_hints(idempotent=True, web=True))
def tailor_resume(key: Key, anyway: Annotated[bool, Field(description=(
        "Build without the still-open check. Set only after the person says they looked and it is open, or that they "
        "want it built whatever the check says."))] = False) -> dict:
    """First checks that the job is still open; when it is closed, or that can't be told, nothing is built and the
    answer is {built: false, state: "closed" or "unknown", say, url}: tell the person what `say` says, give them the
    url, and call again with anyway=true only if they ask. Otherwise: tailor a resume to one job with resume-kit and
    keep the PDF as that job's resume, which the browser extension attaches. The first call drafts a version from the
    posting; later calls rebuild it without overwriting edits. Takes seconds. Returns version, pdf, pages, ok,
    problems and new, and `keywords`: the keyword pass of the built PDF, on this computer. keywords.found_n of
    keywords.total real keywords are in its text
    (before/first: earlier figures); keywords.hard lists what an application form screens on (degree level, years,
    clearance, work authorization, location), each meets, short or check; each keywords.missing has a sort:
    supported or judged (a fact shows it, or a model read a fact as showing or implying it, with `said`, the line the
    add confirms it with: show the person the evidence and plan.after, and add it with set_keyword only if they
    agree), ask (nothing in their facts clearly shows it; `near` is the closest fact when a model named one: ask
    whether it is true of them), absent (a product or credential none of their facts names, or a guardrail: a gap
    unless they say otherwise), gap or ignored. Never call
    the figure a pass: no ATS has a keyword cutoff. `wording` is the headline and summary and whose they are: with
    auto_draft true they weren't written for this job (wording.why says whose), so show them to the person, who
    approves or edits them in jobwatch's Prepare dialog before the resume is sent. Needs resume-kit; the person
    reviews the PDF before applying."""
    cfg, store = _open()
    try:
        if got := stillopen.stop(cfg, store, key, anyway):
            return {"built": False, **{k: got[k] for k in ("key", "state", "say", "url")}}
        return ats.tailor_and_check(cfg, store, key)
    except tailor.TailorError as e:
        raise ToolError(str(e)) from None
    finally:
        store.close()


@server.tool(annotations=_hints())
def set_keyword(key: Key,
                term: Annotated[str, Field(description=(
                    "The missing keyword as tailor_resume's keywords.missing names it (term), or the name it adds "
                    "(add)."))],
                action: Annotated[Literal["add", "confirm", "remove", "ignore", "gap", "undo"], Field(description=(
                    "add: a supported keyword, after the person agreed the evidence shows it; it goes on a skills "
                    "line of the job's resume version and the resume is rebuilt within its page target. confirm: "
                    "nothing in their facts shows it, and the person says it is true (needs said). remove: take an "
                    "added one off again. ignore: no real requirement of this posting. gap: not true of them. undo: "
                    "forget an ignore or gap."))],
                said: Annotated[str, Field(description=(
                    "With confirm only: where and how the keyword is true of the person, in their own words as they "
                    "gave them. Never write or reword this yourself."))] = "") -> dict:
    """Act on one missing keyword of a job's resume, as the person chose, then check again. Returns the keyword
    pass tailor_resume returns, with `did`. Only the person decides: never add or confirm a keyword they didn't
    agree to, and never invent `said`. Needs resume-kit for add, confirm and remove."""
    cfg, store = _open()
    try:
        return ats.act(cfg, store, key, action, term, said=said)
    except (ValueError, KeyError) as e:
        raise ToolError(str(e.args[0] if isinstance(e, KeyError) else e)) from None
    finally:
        store.close()


@server.tool(annotations=_hints(idempotent=True))
def draft_followup(
    key: Key,
    thanks: Annotated[bool, Field(description=(
        "True for a thank-you after an interview or call; false (the default) for a follow-up on the application, "
        "about a week after it was sent."))] = False,
    interviewers: Annotated[list[str] | None, Field(description=(
        "Who to address, as the person named them. Left out, jobwatch takes a name from the next step or the note "
        "(after 'call with', 'interviewer:', 'met'...)."))] = None,
) -> dict:
    """Draft the follow-up or thank-you email for an application. Written by Claude from an allowlist of what
    jobwatch keeps: the company, job title, stage and round, the day applied, the first name of the person to
    greet and the note's dated lines that have nothing about pay, the employer, immigration, health or contact
    details (those, the resume, form answers and cover letter are never sent); with no key or no answer, agy
    writes it from the same text if the watchlist has reply.followup_agy, else jobwatch's local model writes it
    from the same lines. Returns to (names), subject, body, written_by
    and warnings: what to check before sending (a figure the tracker doesn't hold, a stock opener, a word about
    pay, no interviewer's name); drafted is false, with the why in warnings, when no model could run. It only drafts:
    nothing is sent or saved, and the person reads the email and sends it themselves. Offer it at the
    application's follow-up day or after an interview. With no named recruiter or contact on file (no_contact true),
    nothing is drafted: the warning says so, and the next step is find_contact (a LinkedIn note to a named
    recruiter is the way in), never a letter to nobody. Never offer a follow-up (not a thank-you) for an
    application still at applied with no recruiter call or round on record (list_applications no_contact):
    the person doesn't follow up on cold applications. Draft one only when they ask for it."""
    cfg, store = _open()
    try:
        return followup.draft(cfg, store, key, thanks=thanks, interviewers=interviewers)
    except (KeyError, ValueError) as e:
        raise ToolError(str(e.args[0] if isinstance(e, KeyError) else e)) from None
    finally:
        store.close()


@server.tool(annotations=_hints(idempotent=True))
def find_contact(
    key: Key,
    draft: Annotated[bool, Field(description=(
        "True (the default) also drafts the note to one person; false only lists whom to contact and the searches."
    ))] = True,
    to: Annotated[str, Field(description=(
        "A person's name to write to: someone from people, or one the user found themselves with a search link. "
        "Left out, the first person listed (the posting's hiring manager, else its recruiter, then someone the user "
        "knows there) is written to."))] = "",
    role: Annotated[Literal["manager", "recruiter", "interviewer", "lead", "contact", "connection", ""], Field(
        description="What the person is to the job, for the ask the note ends with; set for a name not in people."
    )] = "",
) -> dict:
    """Whom to contact about one job, and a short personal note to them. people: who the posting names (hiring
    manager, recruiter, interviewers, team lead), who the user's notes name at that company, and the people the user
    knows there, each with name, role, title, source, why, evidence, email and url; search: LinkedIn people searches
    (the company's heads of this work, its recruiters, the team, who could introduce the user) for the USER to open:
    jobwatch never reads linkedin.com, and never invents a person; existing: what the user already did about this
    job or its opening (check it first: don't ask for a referral to a job they applied to). With draft, also
    linkedin (a connection note of 300 characters or less), subject and body, written for that person and job, with a
    short ask (a referral to this role when it's someone the user knows there), by Claude from an allowlist (company,
    job title, stage, day applied, the person's first name and what they are to the job) or the local model with the
    resume's confirmed lines, else a fixed template; warnings say what to check (a figure the resume and posting
    don't hold, a stock opener, pay, a note too long). It only drafts: nothing is sent or saved, and the user sends
    it themselves. Offer it for a queued job before applying, or after applying."""
    cfg, store = _open()
    try:
        if not draft:
            return outreach.who(cfg, store, key)
        return outreach.draft(cfg, store, key, to=to, role=role)
    except (KeyError, ValueError) as e:
        raise ToolError(str(e.args[0] if isinstance(e, KeyError) else e)) from None
    finally:
        store.close()


@server.tool(annotations=READ)
def find_past_answers(
    query: Annotated[str, Field(description=(
        "Words of the question to look for (\"notice period\", \"reason leaving\"): every word must be in the "
        "question, any case. Empty lists each distinct question once, with the start of its latest answer."))] = "",
    limit: Annotated[int, Field(ge=1, description=(
        "At most this many, newest first; hundreds of distinct questions pile up across applications, so search "
        "with a query rather than raising it."))] = 50,
) -> list[dict]:
    """Form answers the person gave on earlier applications (kept by save_application_package), newest
    application first: key, company, title, applied, question and answer; without a query each question once,
    with asked (how many applications had it) and only the first line or so of its answer: search for the
    question's words to read it whole. Use it before filling a form, to reuse what was answered to
    \"reason for leaving\", \"notice period\" or \"salary\" instead of writing it again; for everything sent with
    one application use get_application_package."""
    _, store = _open()
    try:
        return answers.find(store, query)[:limit]
    finally:
        store.close()


@server.tool(annotations=READ)
def get_interview_prep(
    key: Key,
    draft_answers: Annotated[bool, Field(description=(
        "Also have jobwatch's own model (the chat's backend) draft 6-10 questions likely for this role, each with "
        "the ask it probes and an answer outline built only from the person's story file and resume, citing the "
        "story ids used; one with no story says so (no_story) with an honest angle. Invented story ids and "
        "numbers are taken out before they're returned. Slow the first time, then kept. With the claude backend "
        "the posting, resume and stories go to Anthropic. False is rule-based and instant."))] = False,
    role_questions: Annotated[bool, Field(description=(
        "Also have jobwatch's own model (the chat's backend) write questions for this role from the posting's asks "
        "(role_questions), without answers. Only the posting goes to the model, and to Anthropic with the claude "
        "backend. Slow the first time, then kept; questions saved earlier are always returned."))] = False,
    ranked: Annotated[bool, Field(description=(
        "Also have the local model on this computer (never Claude, whatever the chat's backend) write likely "
        "questions ranked most likely first, each technical, behavioral or why_us (ranked_questions). Only the "
        "posting's asks go to it, and nothing leaves the machine. Slow the first time, then kept; ranked questions "
        "saved earlier are always returned."))] = False,
) -> dict:
    """A prep sheet for a recruiter call or interview: stage and next step, each requirement and responsibility
    in the posting next to the closest resume line (quoted, never written), gaps to be honest about, what was
    sent, questions to expect and to ask, and the posting. For an application added by hand, the posting is found
    on a watched board by its requisition id. markdown is the sheet ready to read. Also: brief, the company as
    the posting and the person's own notes tell it (about: the posting's lines; facts; notes; contacts: people
    they know there; source), nothing looked up elsewhere, so say it's from the posting; pay, the posted range
    (posted, posted_min, posted_max), the person's target (target, and target_max when it's a range) and how it
    sits against the range (target_note); and
    role_questions, questions for this role written from the posting's asks (questions_note says where they came
    from; empty: expect's generic questions stand), and ranked_questions, likely questions best first
    ([{rank, question, kind (technical, behavioral or why_us), ask (the posting line it probes, or empty),
    likelihood 1-5}], ranked_note says where they came from): use them to seed practice, and say they come from the
    posting alone. The person's private pay floor is never returned here
    (pay.floor_withheld says one is set): don't ask for it or guess it. With draft_answers, drafted holds the
    drafted questions and draft_note how they were made, or why there are none. practised holds the answers the
    person kept from mock interviews (jobwatch ask --job KEY --mock): question, answer as they said it, and
    improved, the tightened version built from their own words and stories. Present a drafted answer as the
    person's only where it cites their stories. story_gaps lists what a story would help with (ask, why): asks
    with nothing close on the resume, drafted questions with no story yet, missing must-haves; to fill one,
    interview the person and keep what they confirm with save_story. Use it before a call; get_job and
    get_application_package give the raw pieces."""
    cfg, store = _open()
    try:
        sheet = prep.without_floor(prep.build(cfg, store, key, draft=draft_answers, questions=role_questions,
                                            ranked=ranked))
        return {**prep.to_dict(sheet), "story_gaps": storyfind.gaps(sheet), "markdown": prep.markdown(sheet)}
    finally:
        store.close()


Line = Field(description="Two or three sentences, in the person's first person, using only what they told you.")


@server.tool(annotations=_hints())
def save_story(
    id: Annotated[str, Field(description=(
        "A short name drafted answers cite it by: lowercase letters, digits and dashes (alert-dedupe). A taken "
        "one gets -2, -3..."))],
    title: Annotated[str, Field(description="A few words: what it was.")],
    did: Annotated[str, Line],
    hard: Annotated[str, Line],
    result: Annotated[str, Line],
    skills: Annotated[list[str] | None, Field(description=(
        "Tools and skills it shows, as the person named them."))] = None,
    avoid: Annotated[list[str] | None, Field(description=(
        "Details that came up but the person didn't confirm, or asked to keep out (a tool they weren't sure of, "
        "a place). Drafted answers and mock answers that say one are taken out."))] = None,
) -> dict:
    """Add a story to the person's story file (the watchlist's stories:, or stories.yaml beside it, which the
    watchlist then names), for drafted interview answers and mock interviews. Use it after interviewing the
    person about one of get_interview_prep's story_gaps: ask one question at a time; if you offer typical details
    to jog their memory, say they're common patterns, not their case; keep their real role (took part is not
    led); keep internal system names, people's names and countries out. Only what they confirmed goes in did,
    hard and result; the rest goes in avoid. Show them the story and save it only after they say yes. Returns
    the story as saved, the file and how many stories it has."""
    cfg = _config()
    try:
        saved, path = storyfind.save(cfg, {"id": id, "title": title, "did": did, "hard": hard, "result": result,
                                           "skills": skills or [], "avoid": avoid or []})
    except config.ConfigError as e:  # a ToolError, so the model reads what to fix
        raise ToolError(str(e)) from None
    return {"story": saved.to_dict(), "file": str(path), "stories": len(stories.load(path))}


@server.tool(annotations=READ)
def list_skill_gaps(
    timeline: Annotated[Timeline | None, Field(description=(
        "How soon the person wants to close a gap: week, month, quarter or any. Omit for the watchlist's "
        "learning.timeline."))] = None,
) -> dict:
    """Skills today's matching jobs and the person's applications ask for, most in demand first, each with
    on_resume, how many jobs mention it, how many scored jobs list it as a missing must-have, and ways to learn
    it: curated courses and certifications (official pages, each with a rough time and whether it fits the
    timeline) and searches on Coursera, LinkedIn Learning, edX and nearby colleges. Also fit-score gaps no
    course closes (clearance, citizenship, degree, travel). Recommend only from these links; never suggest
    claiming a skill the resume doesn't show. For one job's gaps use get_job; to prepare for a call use
    get_interview_prep."""
    cfg, store = _open()
    try:
        return learn.to_dict(learn.gather(cfg, store, timeline))
    finally:
        store.close()


_pages = pagelaunch.Launcher()


@server.tool(annotations=_hints(idempotent=True))
def open_page() -> dict:
    """Open jobwatch's page in the person's default browser, when they ask to open jobwatch, its page, app or
    dashboard. Starts the page if it isn't running (it then runs while this app is open), and opens the one
    already running otherwise; never one over another watchlist. It shows the same watchlist and records as these
    tools: Today's jobs, the queue, applications, Settings. With no watchlist yet it opens on its first-run setup
    (resume, job titles, places, pay, companies), which needs no terminal. It is on this computer only
    (http://jobwatch.localhost:<port>/). Returns url, started, and opened: when opened is false, or the person
    doesn't see it, give them the url to open themselves."""
    result = _pages.open(config.locate(os.environ.get("JOBWATCH_CONFIG")))
    if "error" in result:
        raise ToolError(f"couldn't open the page: {result['error']}"
                        + (f" (log: {result['log']})" if result.get("log") else ""))
    return result


def main() -> None:
    # An agent that doesn't fill in a Claude plugin's options passes "${user_config.watchlist}" through as written
    if os.environ.get("JOBWATCH_CONFIG", "").startswith("${"):
        del os.environ["JOBWATCH_CONFIG"]
    use_system_trust()
    server.run()


if __name__ == "__main__":
    main()
