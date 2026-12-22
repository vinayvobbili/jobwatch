---
name: jobwatch
description: Run a job search from your agent with the jobwatch MCP server. It watches company job boards (Greenhouse, Lever, Ashby, Workday and more), ranks the new roles into a daily digest, queues the ones to apply to, tracks every application through to an offer, and builds interview prep from what you sent. Use when the user wants to find jobs at companies they name, see what's new, decide what to apply to, record an application or its status, read recruiter or status emails, or get ready for an interview.
---

# jobwatch

jobwatch is an open-source job-board watcher and application tracker (MIT, on PyPI). Its MCP server keeps a
watchlist of companies, checks their boards, and remembers every job, application and status in a local file
on the user's computer. Nothing is sent anywhere except the job boards it reads.

## Setup (once)

The jobwatch plugin from the `vinayvobbili/jobwatch` marketplace starts the server for you in Claude Code (the
Claude app's Code tab too), Cowork, Codex and GitHub Copilot CLI, and so does the Gemini CLI extension from the same
repository. With only the skill, the server is added once (below). A
chat whose plugins run in the cloud has this skill but not the tools, because jobwatch's data is on the
person's computer: say so, and suggest the Code tab, or the jobwatch desktop extension (a `.mcpb` file on
github.com/vinayvobbili/jobwatch/releases) in a Claude Desktop with Settings → Extensions.

In Claude Code or Cowork with no `jobwatch` tools, check which plugin they have. The marketplace plugin has the
server built in, and the usual reason is that uv, which it needs, isn't installed: check with `uv --version`.
With the skill alone, jobwatch is installed first and its server added once. Either way, say what is missing,
and install it only once the person says yes.

uv is a small tool from astral.sh: send the person to https://docs.astral.sh/uv/getting-started/installation/
(or `brew install uv` on a Mac). For the marketplace plugin that is all: they restart Claude and it starts the
server. For the skill alone, install jobwatch, which puts the `jobwatch` and `jobwatch-mcp` commands on their
computer, then add the server and have them restart Claude:

```
uv tool install jobwatch          # or: pipx install jobwatch
claude mcp add jobwatch -s user -e JOBWATCH_CONFIG=~/.config/jobwatch/config.yaml -- jobwatch-mcp
```

If `jobwatch-mcp` isn't found, `uv tool update-shell` (or `pipx ensurepath`) adds its folder to the PATH; then
they open a new terminal. Other agents take the same command (`jobwatch-mcp`) with `JOBWATCH_CONFIG` pointing at
the watchlist.

## A new watchlist

A new user has no watchlist yet. jobwatch works for any line of work (nursing, teaching, trades, software): ask
what job titles and places they're after, the least pay they'd take, and which employers they'd like to watch.
Save the first three with `set_search` (plain words; their resume's text too if they share it), then `find_board`
and `add_board` for each employer. Either call creates the file. Never say a filter is set unless `set_search` (or
the person, in the file or in Settings in `jobwatch ui`) set it.

## The daily loop

1. **Build the watchlist.** For each company the user names, call `find_board` (a name, a job link or a
   careers page), then `add_board` with the entry it found. `list_suggested_boards` names companies whose jobs
   keep arriving while their board isn't watched.
2. **Check for new jobs.** `fetch_jobs` reads every board. If the user gets job-alert emails (LinkedIn,
   Indeed, Built In, Jobright), fetch them with a mail connector and pass them to `import_job_alerts`. A LinkedIn or
   Indeed or Ladders job list the user has open in Chrome ("Jobs based on your preferences", "Jobs for you",
   "Recommended Jobs", a search) goes to `import_job_list`: run the extractor (`jobwatch import-list --script`) on
   the tab with the browser's JavaScript tool, then pass its records; it reports how many jobwatch already had and
   tracks the rest. A Ladders job is the company's own: apply on the company's own site, never through Ladders.
   A MyGreenhouse (my.greenhouse.io) list works the same, its jobs being the boards' own postings (the result's
   `unwatched` lists boards not on the watchlist: `add_board` them); its Applications page is a reconciliation (the
   result's `applications` says which are missing or under another status; `add_applications=true` adds the missing
   as applied, with an approximate day, only when the user asks).
   `list_unplaced_jobs` lists the ones it couldn't find on the company's board, with why.
3. **Show what's new.** `get_digest` ranks the new matches. Show the top few, not the whole list, each with
   why it fits and anything to check first (pay, location).
4. **Queue and apply.** `mark_job` with `queued` for the ones the user picks (`mark_company_jobs` gives every job at
   one company a status at once, e.g. skipping them all; applications are left alone); `list_queued_jobs` lists them
   in the order to apply (`apply_next`: the rank and the reasons; a null rank is "not now", with why) with people the
   user knows there (a referral is worth asking for before applying). A job's `staffing` says the company is a
   staffing firm (`marked` by the user, or `guessed` from the posting): its job ranks after other companies' and is
   never left out, so ask the client's name before applying. `set_company_staffing` marks a company a staffing
   firm, or takes the mark off, only when the user says so. `set_company_limit` records a company's limit on
   applications (how many it allows in a period), or clears it, only when the user says so. `get_job` gives a
   posting's full text for tailoring a resume. With resume-kit installed, `tailor_resume` first checks the job is
   still open (when it is closed or can't be confirmed it builds nothing: give the user the link, and pass `anyway`
   only when they ask), then builds a resume for one job and keeps it with the application (the browser extension attaches it), and ends with a keyword pass:
   for each missing keyword ask the user, then `set_keyword` (add only one their facts show or they confirm in
   their own words; never invent one, and never call the figure a pass); the user reviews the PDF
   before applying.
5. **Record what happened.** After the user submits, `mark_job` with `applied`, and
   `save_application_package` with the resume and answers they sent. Later stages are `screening`,
   `interviewing`, `offer`, `rejected` (they said no) and `withdrawn` (the user ended it, or it went quiet) and `closed` (the company took the posting down:
   "Closed by company").

## Status emails

Search the user's mail for their applications' companies and phrases like "thank you for applying" or
"interview", and pass the messages to `read_status_emails` (an email the user pastes too). It only proposes
changes: show the proposals and end your turn asking, and call `mark_job` only for the ones the user then confirms.
"Here's an email, update my tracker" asks for the proposal, not for the change: don't call `mark_job` in that turn.
The same holds when you read an email differently from what it proposes (a note only, or nothing): say what you
would change and wait for their yes.

## Before an interview

`get_interview_prep` puts the posting, the resume and what was sent on one sheet, with `story_gaps`: questions
a story from the user's own past would answer. Ask the user about one, and keep what they confirm with
`save_story`. `ranked=true` adds ranked questions: likely questions, most likely first, each technical,
behavioral or why-us, from the posting alone; use them to seed practice. `get_application_package` reads back
exactly what was sent.

## Other tools

- `list_applications`: where every application stands, with follow-ups due and ones gone quiet. `group` says where
  each sits (needs, waiting, quiet, closed); an application with no reply for 14 days is cold: quiet, never due.
- Weekly silent-rejection check (command line, no MCP tool): `jobwatch portals --format json` lists the open
  applications by the applicant portal that holds each (Workday, MyGreenhouse, iCIMS...), with its link, the
  requisition id as the portal shows it, the day applied and what to look for. It reads only the tracker: the user
  opens each portal and signs in; never ask for a password. For one the portal shows closed, run the `hint` line
  (`jobwatch mark rejected KEY --add-note ... --next none --follow-up none`) after the user confirms.
- `draft_followup`: a follow-up email for an application (about a week after it was sent), or with `thanks` a
  thank-you after an interview, written from the tracker by the local model. It only drafts: read the warnings,
  show the email, and leave sending it to the user.
- `find_contact`: whom to contact about one job (people its posting names, people in the user's notes, people they
  know there, and LinkedIn searches for them to open) with a drafted LinkedIn note and email to one of them. It
  only drafts: check `existing` first (never ask for a referral to a job already applied to), ask for a referral
  to the role, and leave sending to the user. It never invents a person.
- `get_company`: everything tracked at one company, closed postings too.
- `get_rounds`: an application's interview rounds as a timeline (done, next, and that later rounds aren't scheduled
  yet). Don't offer to add past rounds from the notes unasked. `set_round` adds, edits, marks done or deletes one,
  only from what the user told you: never invent a round, a person or an outcome. Its `interviewers` says what each
  person on the rounds does (recruiter, hiring manager, peer, executive) and where that was read; a `suggestions`
  entry is a round whose people make it another kind: tell the user and change it with `set_round` only if they agree.
  Tell the user any `clashes` it returns. `suggest_times` gives free times for the next round (other rounds and the
  user's own calendar avoided) as `text` for a reply in the recruiter's zone: put it in a draft for them to send.
- `get_comps`: the live opportunities (or any jobs and companies you name) side by side, with a rule-based
  suggestion (value only: the interview stage never changes it); explain its reasons and say what is missing. Its
  `timing` says when two live processes decide more than 14 days apart: pass it on. An opportunity's `rounds` says
  which round is next and how many are left, or that this is not recorded: then don't guess how close an offer is.
  A follow-up day is the user's reminder, not a company's deadline. Each opportunity's `not_recorded` (and the
  result's `not_kept`) names what the records don't hold, such as an offer deadline, negotiation steps or company
  facts: say those are not recorded rather than fill them in, and mark any judgement of your own as yours. Quote
  `versus_offer` for pay gaps and `health_versus_offer` for company facts rather than working them out. `set_comp` takes the user's own
  `likelihood` (low, medium, high) of an offer only when they say it: never guess one. It keeps what a recruiter said about pay
  (base, bonus, equity, asked, offered) as the user tells you, and the job's `role` (`product` builds the company's
  own product, `customer` is forward-deployed or customer-facing, `internal` builds internal tools) with a
  career note (with the company's kind, they set the suggestion's career part, scored against the user's
  `goals:` preferences when the watchlist has them, else the fixed rules). `set_company_health` keeps a
  company's funding, layoffs and rating that you looked up on the web (jobwatch fetches none of it): record the
  source links and the day, and leave out what you couldn't find. It also takes the company's `kind` (`tech`,
  `consulting`, or `enterprise`: a non-tech business whose IT builds for itself). Health older than 90 days is stale: look it up again.
- `find_past_answers`: what the user answered before to a form question ("notice period", "reason for
  leaving"), newest first: reuse it before writing a new answer.
- `rate_contact`: record whom the user wants asked for a referral first (`use`) or never (`skip`, e.g. someone
  who doesn't check messages), with a short note; `clear` undoes it. Call it when the user says so about a
  person in a "you know" list.
- `add_contact`: someone the user knows who isn't a LinkedIn connection (a friend, an ex-colleague), at a company,
  so they are listed wherever the people the user knows are. Pass only what the user said: never guess a title,
  email or phone. `remove_contact` forgets one added that way (a LinkedIn connection can only be skipped, with
  `rate_contact`).
- `read_profile`: the roles on a LinkedIn experience page, from page text the user copied or you got from their
  browser (never a link: jobwatch doesn't fetch linkedin.com). Use it for who an interviewer is.
- `check_postings`: whether queued jobs and open applications are still posted.
- `list_jobs`: jobs by status. `find_duplicates`: the same opening tracked twice.
- `add_application`: an application found elsewhere, from its link or pasted text. For a job already tracked from a
  LinkedIn alert that a recruiter then gave the real posting link for, never add it again (that makes a duplicate
  application): tell the user to run `jobwatch relink KEY URL`, which makes the link the job's own, keeps the LinkedIn
  link as its second and reads the posting's text, leaving its status, notes and dates alone.
  Likewise when a staffing firm's job turns out to have a named client: never add it again; tell the user to run
  `jobwatch client KEY "Client name"` (`--clear` undoes it), which makes the client the company, keeps the firm as
  "via" in the title and the Staffing firm tag, and keeps the key and everything on the job.
- `list_skill_gaps`: what the matching jobs ask for that the resume doesn't show, with courses to close it.
- `open_page`: when the user says "open jobwatch" (its page, app or dashboard), it opens the page in their browser,
  starting it if needed. Give them the url it returns when it says it couldn't open a browser.
- `list_boards`, `remove_board`, `dismiss_suggested_board`: manage the watchlist. `set_search` changes the titles,
  places, pay, keywords or resume when the user says the digest shows the wrong jobs; `list_boards` says what they are.

## Rules

- **Never apply for the user.** Fill in what you can, then stop for them to review and submit. Use `applied`
  only after they say they submitted. `mark_job` then asks them whether they saw a confirmation page or email;
  if they say "not yet" (or decline), the job stays queued. Pass proof_seen=true only when they told you so.
- **News goes in mark_job's add_note argument, never its note.** A job's note is its dated history; note replaces all
  of it, so mark_job refuses it on a job that has a note. Set replace_note only when the user asked you to rewrite it.
- **Check for duplicates first.** Before a referral request or an application, check `get_job`'s
  `duplicate_of` and the warnings in `list_queued_jobs`: a strong match means it was already applied to.
- **Only confirmed facts.** Don't put anything on a resume, form or saved story that the user hasn't confirmed.
- **Keep it private.** The tracker holds pay, notes and recruiter names: don't paste them anywhere public.
