# Reading postings by itself

Jobs that come from a LinkedIn or Indeed alert or list arrive with a title, a company and a place, but no posting text.
Without the text jobwatch can't score the job, show its requirements or tailor a resume. LinkedIn and Indeed show a
posting only to a signed-in browser, so jobwatch can't fetch it. The **Read posting** button on a job's card gets
around that by opening the job in your own browser, where you are signed in, and having the
[browser extension](../../chrome-extension/README.md) copy the text. **Read postings automatically** does the same
thing without you pressing the button, one job at a time, slowly, and only for the jobs worth reading.

It is off until you turn it on. Read the risk first.

## The company's own board comes first

jobwatch first looks for the job on the company's own board; only the rest is read from LinkedIn/Indeed. The company's
posting is the better copy: its text is the original, its link is where you apply (not Easy Apply), jobwatch's board
check notices when it closes, and reading it costs your LinkedIn account nothing. At every check, for each LinkedIn or
Indeed job with no text:

- at a company whose board you watch, its listing is searched for the title;
- at a company you don't watch, the board found for it before is searched, or one is looked up under its name. A few
  companies are looked up a check (each look-up asks a board system or two dozen times), and what's found, or that
  nothing was, is kept: a company with no board found isn't looked up again for a week;
- a recruiter's or staffing agency's listing that doesn't name its client is never looked up: no board is the client's.

A match needs the same company and one posting there whose title agrees, in a place that doesn't contradict the
alert's. Two postings that could both be it is no match. A board only guessed from the company's name (no job of
theirs is known to be on it yet) counts only for a title of three words or more, word for word: a guessed name can be
another company's. A job found gets the company's posting (its text and link; the LinkedIn or Indeed link stays in its
note and as a small second link on its card), and leaves the extension's reading and re-checking: jobwatch's own
check covers it now. Activity says "Matched 3 LinkedIn/Indeed jobs to the company's own board (1 found
a new board)": a board you don't watch becomes a suggestion in Companies to watch, joining the watchlist only by the
`suggestions.auto_watch` rules. A job not looked for yet waits for that look (two days at most) before the extension
may read it.

**A job's title opens the company's own posting** (and so do Apply and Details' Open the posting) whenever jobwatch
knows it, on Today, Queue, Applications, Interviews and the company page; its tooltip says so ("Opens the posting on
the company's board"). Only a job whose posting jobwatch hasn't found on the company's board keeps the LinkedIn or
Indeed (or Jobright, Built In...) link, and the tooltips of its title and of Apply say where it really opens ("Opens on
Jobright, from an alert email; the company's own page isn't linked yet"). For a job from an alert email, Details has a
box to paste the company's own page: it becomes the job's link, the old one stays as the second link, and the posting's
text is read from it (the same as `jobwatch relink KEY URL`). A job that has both shows the other one as a
small, plain **LinkedIn ↗** (or Indeed) link at the end of the meta line under the title (company · place · age; in
Details, under its title), tooltip "Also posted on LinkedIn": the recruiter or poster, people you know, whether it is
still open. A job read straight from a company's board has no LinkedIn page of its own, so the same spot holds a
**LinkedIn ↗** that searches LinkedIn for it (tooltip "Search LinkedIn for this job: hiring team, people you know").
Only its title and company go into that search, never your notes, pay or contacts. Jobs read from LinkedIn by the extension get the company's
posting as their link too, as soon as a watched board's kept postings have one with the title, in a place that agrees:
that is looked up in what jobwatch already holds, at every check, with no request to any site.

**A job the extension already read gets the same look.** At every check, after the one for jobs with no text, the jobs
that matter and still open LinkedIn or Indeed are looked for on the company's own board, by the same rules: a watched
board's kept postings first, else the board found for the company before, else one looked up under its name (the same
few look-ups a check, and a company with no board found is not looked up again for a week); a job looked for in the
past day isn't looked for again; a recruiter's or staffing agency's listing that doesn't name its client is skipped;
and only exactly one posting with the title, in a place that agrees, counts. The jobs that matter are the queued ones,
applications under way (applied, screening, interviewing, offer) and Today's new or shown jobs that pass your filters
at or above a good fit (`filters.min_fit`, else the fit chip's cut). A match makes the company's posting the job's
link and keeps LinkedIn or Indeed as the small second link, with a note saying so. Its text, pay and place are taken
from the company's page only when that text is at least as complete as the one the extension read (a thinner page
never replaces a good text, and a page that can't be read changes nothing): then the job's fit score, if it has one,
is marked stale, to be scored again when you decide (the Score button, or scoring in the background), never by this
step. An application under way keeps its text, notes and status: only its link moves. Activity says "Matched 2
LinkedIn/Indeed jobs that already had text to the company's own board (1 took its text)".

`jobwatch board-first` shows how the jobs the extension would read fall today: at a watched company (and whether its
board has the title), at a company with a board found before, looked up with none found, not looked up yet, or an
agency's listing; and what the check would do for the jobs that already have text, from what is kept (no request).
`--probe 20` also looks at 20 companies live, the way the check would, and writes nothing. `--scope queued` lists the
queued jobs (with or without text) whose title still opens LinkedIn or Indeed, and why; `--scope all` does the same for
Today's too. `jobwatch board-first --text` looks for the jobs with text on their companies' boards right now (a dry
run: it reads the companies' own boards, never LinkedIn or Indeed, and writes nothing) and says which would be
relinked and which would take the page's text; `--apply` records it, `--text-scope queued` or `all` widens or narrows
the jobs (`mine` is the default), and `--again` looks again at jobs tried in the past day.

## The risk

**LinkedIn may restrict accounts that look automated. These limits keep reading slow and small; you can turn it off
anytime.** Both sites' terms discourage automated access. jobwatch's reading is built to look like a person opening a
few job pages in a quiet tab, and it stops for the day at the first sign of trouble, but it can't promise that a site
will never object. If your LinkedIn account matters more to you than a few postings read for you, leave this off and
press **Read posting** on the jobs you care about.

## What it does

When it is on, the extension asks jobwatch every few minutes which job to read next. jobwatch picks it, not the
extension:

- a job that passes your title, place, pay and fit filters (what Today shows), best first;
- with no posting text yet, and not closed, a duplicate, snoozed, skipped or read recently;
- at a company whose own job board jobwatch doesn't already watch (a job on a board gets its text from there), and not
  found on the company's board by the look above (one not looked for yet waits for it).

The extension then opens that job's page in a tab behind the one you are using, copies the posting to jobwatch and
closes the tab. The text is saved exactly as **Read posting** saves it. Scoring follows your usual scoring settings
(automatic scoring and its caps); reading never forces a score.

## Re-checking for a closed posting

jobwatch's own daily check that postings are still up can't read LinkedIn or Indeed pages either, so a closed job
there used to be found only when you pressed **Read posting**. With automatic reading on, the extension also
**re-checks** the LinkedIn and Indeed jobs you already have, in the same slow way, and a posting taken down is marked
closed (a queued job or an application also becomes a closed-posting notice, as for any other board).

- It opens the job's page in a background tab and looks only at the page's top card and the words that say a posting
  is closed ("No longer accepting applications", Indeed's "expired"). It tells jobwatch one thing, closed or still
  open. The posting's text is not sent, saved again or scored: the text you have stays as it is.
- Which jobs, and in what order: your open applications first, then your queued jobs, then jobs to read (queued
  first, then Today's best), then the jobs on Today you are most likely to act on (fit 70 and up first, then the rest,
  newest first). A job is re-checked at most once in 24 hours (a read of its posting counts as a look), and never when
  it is already confirmed closed.
- A page that doesn't load, or shows a sign-in, a security check or an error, is never taken for a closed posting: it
  counts toward the same stop for the day as a read does, and the job is tried again tomorrow.
- It is one budget with reading: the daily pages (below) count reads and re-checks together, and when the day's limit is
  reached the order above decides what got done first: re-checks of applications and queued jobs, then unread
  jobs, then Today's re-checks.
- Activity gets one entry a day, "Re-checked 12 LinkedIn/Indeed postings: 2 closed", with the closed ones listed.
  Settings > Applying shows today's count, "Reading postings: 7 of 50 today (5 reads, 2 re-checks)": 50 is both
  sites' limits together (25 each by default).

It needs the extension at 0.13.4 or newer; an older extension only reads.

## The limits

These are the defaults. Each can be tightened in Settings > Applying > Read postings automatically, and loosened only
up to a hard ceiling that no setting can pass.

- One job at a time, never two tabs, one page load per job. It doesn't scroll, click or follow a link.
- A random pause of 2 to 3 minutes between two reads (never under 1 minute, whatever the setting).
- At most 25 pages a day for each site, reads and re-checks together, and never more than 50 a day for LinkedIn and
  Indeed together. The day is your local day; a restart of Chrome or the computer doesn't reset the count.
- Only while Chrome is open, and not while you are using a LinkedIn or Indeed tab. Come back from a break or switch to
  another tab and it reads again.

## When it stops

At the first sign of trouble it stops for the rest of the day: a sign-in page or a "sign in to see this" wall, a
CAPTCHA or security check, "unusual activity", an HTTP error 429, 999 or 403, an account restriction notice, or two
pages in a row with no posting on them. The extension's badge shows "!", and the side panel and Today say why:

Auto-read paused: LinkedIn asked for a sign-in. Resumes tomorrow, or press Resume after you check LinkedIn.

The tab that showed the trouble is left open behind your others so you can look at it: **Open the tab** on Today's
notice (or in the side panel) brings it to the front. Under the notice, Today lists the pages that led to the stop, each
a link to the job's page with why it had no posting ("the page didn't show a posting in time", "the page went
somewhere else"). Sign in or solve the check yourself, then press **Resume** if you want it to go on today. It never
signs in or solves a check for you.

A page that says the posting is gone is not trouble: LinkedIn's "Job id provided may not be valid or the job posting
has been removed." and Indeed's "We can't find this page" (or a 404) are the site's answer about that job. jobwatch
marks the job as may have closed, which takes it off Today and the reading list, and reading goes on. A day later the
page is re-checked: still gone, and the job counts as closed; the posting back, and the mark is cleared.

## Watching it and turning it off

- Today shows a line such as "Reading postings: 3 of 12 today · next in 2m" with **Pause**, **Resume** and **Off**.
  The extension's side panel shows the same line and buttons.
- Activity lists every read ("Read Platform Engineer at Initech from linkedin.com"), the day's re-checks, every job it
  couldn't read or re-check and why, and every pause, resume and stop.
- **Off** in the panel or on Today turns it off in that browser. Unticking Read postings automatically in Settings
  turns it off everywhere; the extension then reads nothing, whatever it was told before.
- The extension's options page has a checkbox that stops it in that browser even if jobwatch's setting is on.

## What leaves your computer

Nothing new. The text of a posting and the job's number go from the extension to jobwatch on your own computer, the same
as **Read posting**. There is no analytics, no server of ours, and the extension asks for no new site: it only needs
Chrome's `alarms` (so the pause between two reads survives Chrome putting the extension to sleep) and `idle` (to know
when you are away) permissions.

## Settings

In jobwatch's Settings, Applying tab:

```yaml
autoread:
  enabled: false     # off until you turn it on
  per_day: 25        # pages a day for each site, reads and re-checks together; 1 to 50, and both sites never pass 50
  pause_min: 120     # seconds; 60 or more
  pause_max: 180     # seconds; at least 30 more than pause_min
```

A value over a ceiling is refused with a message when you save, not quietly lowered.
