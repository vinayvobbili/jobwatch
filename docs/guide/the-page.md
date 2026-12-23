# The page and the command line

[← jobwatch guide](README.md)

**Tutorial: getting started** (1¾ minutes): install, `jobwatch`, the four onboarding steps, Today.

https://github.com/user-attachments/assets/92513f34-0db1-4125-97fb-84101ce0191e

**Tutorial: your daily routine** (2 minutes): 30 minutes a day, 15 on Today (read the best fits, queue or skip, Quick
triage) and 15 on Queue (referral, Prepare, Apply).

https://github.com/user-attachments/assets/f9b70bff-781f-4f54-9fe6-d7085fbf4cf9

## In your browser

No terminal? Install the [Claude Desktop extension](claude-desktop.md) and say "open jobwatch": the same page opens,
and runs while Claude Desktop is open. Otherwise:

```
curl -LsSf https://astral.sh/uv/install.sh | sh      # installs uv (other systems: brew install uv, or the docs below)
uv tool install jobwatch
```

Then run `jobwatch`. uv brings Python with it; install options for every system:
https://docs.astral.sh/uv/getting-started/installation/

Already have Python? `pipx install jobwatch` (or `pip install jobwatch`) works too.

A page opens on your computer. The first time, it starts with **Tell me about yourself** and walks you through
four short steps, each saved as you go and each skippable:

1. **About you:** a box for who you are and what you want next, your resume (upload or paste), and plain
   questions about the kind of company, the kind of work, the track and how far ahead you're thinking. These
   become `goals:` in the watchlist.
2. **Jobs you want:** titles, places, remote, and a pay target. If a model is set up and you added a resume,
   **Suggest titles from my resume** offers titles and keywords, marked as suggestions; nothing is sent
   anywhere unless you press it, and nothing is added until you click it.
3. **Where to look:** jobwatch finds companies hiring for your titles and places by itself, showing them as they
   come in, with the seconds; you can go on while it looks (see
   [Finding companies for you](watchlist.md#finding-companies-for-you)). A company you'd love to join is an
   optional extra: type a name or paste a link to one of their jobs.
4. **The rest:** fit scoring and job-alert emails, both optional ("Later" leaves them for Settings).

It ends on Today; press **Check for new jobs** (the refresh icon, first in the row of buttons on Today) to look. Everything it asks is also in Settings. To keep it in
its own window with its own icon in the dock or taskbar, install it as an app: in Chrome or Edge, the install
icon at the end of the address bar (or ⋮ → Cast, save and share → Install page as app). From there:

- **Today:** new matching jobs, with pay, how long ago they were posted, keywords, and who you know there.
  At the top right, point at **Pip**, the page's mascot, for one line on where things stand: still reading postings,
  new jobs or picks waiting, nothing new, all caught up, or what failed. **Play brief**, beside **Quick triage**
  over the cards, reads you the **morning brief** (below).
  It leads with **today's picks**: the top 10 in the order you sort by (best fit, newest or top pay), since
  a few good applications a day beat a long list. **Show all** opens every match, and the search and
  company filter always look through all of them. Today opens on **Posted within 7d**, so a posting older than
  a week stays out of the picks until you widen it (14d or Any; the header says how many it hides, and an empty
  Today offers the widening); a choice you make there is kept in this browser, **Clear filters** goes back to 7d,
  and `display.today_defaults.posted` in the watchlist changes the default. A posting with no date says **date
  unknown** on its card; it can't be newer than the day jobwatch first saw it, so that day is what Posted within
  goes by: a recent one shows, one first seen before the window doesn't. **Best fit** also marks a posting
  down for its age: its fit score and badge don't change, but its place in the order does. Nothing is marked
  down for the first 7 days, then 0.5 points a day come off, so a 30-day-old posting needs about 11 points
  more fit than a fresh one to rank above it, and a posting over 120 days old lists below every younger one;
  a posting with no date counts as 14 days old. `display.age_decay: {grace_days: 7, per_day: 0.5, cutoff_days:
  120}` sets these (`per_day: 0` turns it off; they're in Settings under Today & display too), and
  `jobwatch digest` and the MCP `get_digest` use the same order. A line says how many you've applied to today against your
  pace ("Applied today: 1 of 3"). With a **Top pay** chip on ($175K+ and up), a job no source has any pay figure for
  is hidden: **No pay clue** is on Hide until you choose Show (kept in this browser; Show lists those jobs after the
  ones with a figure). A job with only an estimated range is compared with the chip as before. **Queue** the ones worth applying to, **Skip** the rest. While the page is
  running it checks the boards by itself every 6 hours (`fetch_every` in the watchlist), and Today says when
  they were last checked. A job that disappears from its board drops off Today at the next check. **Companies
  to watch**, at the side, lists
  companies whose jobs keep coming in from alerts or Hacker News posts while you don't watch them (see
  [Companies to watch](applying.md#companies-to-watch)).
  Under the company, every job card (here and on the Queue, Interviews, Applications, a company's page and Comps)
  says **where the job came from**, each with its icon: the company's own board by system ("Greenhouse board",
  "Workday board"), "LinkedIn alert" (from a job-alert email), "Indeed list" (read from a list page open in your
  browser), "Hacker News", "VC portfolio board", "Added by link", "Pasted"; each one's tooltip says what it means.
  A job seen more than one way names two and counts the rest. Beside them, **Ingested** says when jobwatch first
  recorded the job, which is not when it was posted; hover either for the exact day and time on your computer.
  **Details** lists every way it was seen, with when ("time not kept" where an older record didn't keep it), and
  once Today's jobs come from more than one kind of source, a **Source** chip beside the others narrows to one.
  `jobwatch show`, `list` and `company` say the same.
  An entry from an alert and the same posting found later on the company's board
  [become one](applying.md#an-alerts-job-once-the-companys-board-has-it).
  Today's top is one slim line: the **Filters** button, with how many of your filters are in force, and what they
  leave out ("38 roles hidden by your filters: 20 title · 9 place · 5 pay"; each kind opens a peek at those jobs,
  with a way to change that filter). **Filters** opens a large dialog that says each filter in plain words
  (a title pattern like `^(?!.*(product|program)).*engineer` reads "engineer, without product, program"; a pattern
  that is more than words stays whole in a code box) and edits a part in place: the same settings as
  Settings → Your search. Its **Show the filter summary on Today** (kept in this browser) brings back the
  long strip of every filter, each part opening the dialog on it. The side panels' **Narrow down** chips are
  something else: they narrow what Today shows, without changing your filters. Under **Where**, the chip named
  after the first place in `filters.locations` (say **Boulder**) shows the jobs that name one of your places,
  however they're worked (on-site, hybrid or "Remote - Boulder"), and hides nationwide "Remote" and jobs elsewhere,
  nearby-office companies' included. It matches only the places you list (add a metro name to the list to match
  it), and your choice is kept in this browser.
  The **Companies** list beside Today has a checkbox on each company: untick one to hide its postings from Today
  (it waits unticked at the bottom of the list, and each change has Undo). Its box filters the list as you type,
  and **All** and **None** tick or untick every company shown, or just the ones that match what you typed. It is a
  choice of view only, kept in your browser, as the Roles ticks are: a hidden company's jobs are
  still checked, scored, notified and put in digests, and `jobwatch show` and MCP list them as before. While any
  company is hidden, a line above the list says which and how many jobs that keeps off, with **Show all**. For a
  company you never want, use **Leave out companies** (`filters.exclude_companies`) in Settings → Your search or in
  the Filters dialog instead: its jobs aren't shown, scored, notified or put in digests. Before taking names off
  that list, `jobwatch hidden --without Initech` says how many jobs would come back and how many fit scores they
  would be waiting for, changing nothing.
  A job you score (the **Score** button, **Read posting**, or the background scorer) whose new fit falls under your
  fit filter, the saved minimum or the **Fit** chip, **stays on Today until the next refresh** instead of vanishing
  before you have read it: it keeps its place, its ring and its gaps, and a chip where the fit pill goes says
  "Below your fit filter (75): leaves Today on refresh". Opening Today again (another tab and back, **Check for new
  jobs**, a reload) or changing a filter, search, sort or page is the refresh. **Skip** is not a score: that card
  still goes at once, with its Undo.
  **Details** on a job opens its full posting, whose **Stage** picker moves it to any stage (queued, applied,
  screening, interviewing, offer, rejected, withdrawn, closed by company, skipped or snoozed) with an Undo, so a rejection or a
  withdrawal is one pick away.
- **Queue:** your short list. Apply on the company's site: the browser extension records it when you press
  Submit and moves the job to Applications. If you applied without it, open the job and press **Mark it as
  applied**, under the Stage picker. The pace line counts each one: once you reach your 3 for the day it says so, and at 5 that the rest can wait until tomorrow. It's
  advice; nothing is ever blocked. An empty Queue meets you with **Pip** peeking over an empty tray, and one
  button, **Find jobs on Today**, where jobs are queued from. Pip cheers when you clear the last one.
- **Pip**, the page's mascot, sits at the top right of every tab's header, in the same spot and size, with a
  mood and a small prop for each: excited or focused when interviews are coming and relaxed over a mug when none are,
  eager on the Queue, hopeful on Applications (cheering for an offer), a detective on a company's page, counting coins
  on Comps, waving on Referrals, reading, watering a sprout or studying on Coaching, busy or dozing on Activity and tinkering on Settings. It looks
  worried when something couldn't load. It also has one line to say, in a speech bubble that stays rolled up until
  you point at Pip (or Tab to it): the bubble rolls out to the left, stays while you move onto it, and rolls back a
  moment after you leave, or at once on Esc. It comes out by itself, briefly, only for news: a list just cleared,
  new jobs a check found, or a save done or failed. The line comes from what that tab already shows, so it asks for
  nothing more, changes when the page does, and moves nothing as it comes and goes. With reduced motion, Pip stands
  still and the bubble simply shows and hides. For a quieter page, **Settings → UI → Mascot → Hide** (or
  `display: {mascot: false}` in the watchlist) takes it away everywhere, the browser extension's panel and options page
  included (its toolbar icon stays).
- **Click Pip** (or focus it and press Enter) for a trick with a cheerful line, and a soft chirp, coo or trill that
  goes with it. Quick clicks go from a giggle to dizzy to "back to work", and one new sound cuts the last, so they
  never pile up. The sounds are made in your browser as they play (no files, nothing fetched), and only ever on a
  click or key press on Pip. The small speaker in Pip's bubble, or **Settings → UI → Mascot sounds**,
  mutes them (remembered in that browser); a hidden mascot makes no sound.
- **The morning brief:** **Play brief** on Today reads about 45 seconds of what matters: today's interviews and
  calls (or the next one in the week ahead), the follow-ups due, the best new matches of the last day and how many
  jobs wait in your queue. It is written from jobwatch's own data by template, with no model, and pay is never said;
  your notes and next-step words aren't read either. The words are on screen with the sentence being read lit and Pip
  talking beside them; **Pause**, **Stop** and **Close** (or Esc) are there, and leaving Today stops it. Nothing plays
  by itself. **The voice stays on your computer:** on an Apple Silicon Mac with `pip install 'jobwatch[video]'`
  installed, Kokoro (the drill videos' voice) makes it, with the seconds counting while it does (the first time it
  downloads the voice model and its English dictionary, a few hundred MB); elsewhere your browser reads it, with only
  a voice that runs on the computer, never an online one. With no such voice, the brief says so and is only shown.
- Long lists come in pages (12, 24, 48 or 96 at a time, kept per browser).
- A tab never makes you stare at a blank page. It draws its heading, its filters and grey placeholders the size of
  the cards at once (a soft shimmer, still if your system asks for reduced motion), and fills each part in as its
  data arrives: on Today and the Queue the jobs come first, and the pay, advice, "worth it" and why-no-score parts
  fill into the cards after them. Open a tab you've seen and its last data is on screen at once, with a small
  "Updating…" pill while the fresh copy loads. A part that can't load says so where it belongs, with Retry, and
  the rest of the page stays. The page itself is there the moment you open it, saying "Starting…" with the
  seconds until the program answers, which on a big history can take a few seconds after a restart.
- **Applications:** every job you applied to and where it stands (applied, screening, interviewing, offer,
  rejected, withdrawn, closed by company), with the next step and a follow-up day. Every application is in exactly
  one place. The top row is **All**, **Open** and **Closed**, and Open + Closed = All. **Open** holds **In
  progress** (a company is talking to you: screening or interviewing; under it **Your move** and **Awaiting their
  verdict**) and **Awaiting reply** (you applied and nobody has answered; under it **Recent** and **Gone quiet**,
  which includes the ones you snoozed, with how many and when the next wakes; see
  [Applications that go quiet](tracking.md#applications-that-go-quiet)). **Closed** holds **Offer** (shown only
  while you have one), **Rejected**, **Withdrawn by you** and **Position closed** (the company took the posting down:
  jobwatch can't tell whether it was filled or pulled). Every application is a card of labelled fields, not a
  sentence and a note: the header (logo, title, company, pay, fit, stage); a **Next event** block with what (the
  round's kind), when (the day and time, with a live "tomorrow" chip that turns amber within two days), and how
  (Zoom, Teams, phone, onsite), built from the round's timeline, never from dates read out of free text (an
  application with only a free-text next step shows it as **Next step**); then **With** (who is on the call, one name a line: the role in parentheses in muted text after the name, a
  trailing word such as "coordinating" as a small tag, and each name linked to their LinkedIn, to their profile when
  jobwatch knows it, else to a LinkedIn people search for the name and company; the tooltip says which. To make a
  name a profile link, save it once with `jobwatch rounds KEY --profile "Dana Lee=linkedin.com/in/dana-lee"`; that
  keeps the link only, see [An interviewer's profile link](tracking.md#an-interviewers-profile-link). Someone you
  could ask for a referral is [added as a contact](contacts.md) instead), **Prep**
  (the sheet written for the next round, a menu of those that could be its, or that it has none yet; see
  [Which sheet a round opens](tracking.md#which-sheet-a-round-opens)), **Previous round** (and how it went), **Follow up**, **Pay** (the full width of the card, one fact a line with only the
  lines that have a figure: Published, Told, Asked, Offered, then by the year Base, Bonus, Equity, One-time sign-on and
  a bold Total a year, left out when only the base is known; never a 4-year total, see
  [Pay by the year](comps.md#pay-by-the-year); what you typed stays in Comps) and **Progress** (the round dots, their
  words on hover or keyboard focus; a click opens the details), each
  left out when there is nothing to say. The fit is the same ring as on a job card (click it to score again; an empty
  ring when the application has no score), and a round you flagged as the last one has in Progress "2 done · next:
  round 3, final" with a flag for its dot (in that round's colour, see [the dots](tracking.md#the-round-dots)) and a
  **Final round** badge in Next event. The notes are not on the card. **Notes** at the foot, with the number of
  dated entries, opens them in a large dialog as a dated timeline, newest first: the arrows step to the next
  application with notes ("3 of 12"), Esc closes it and focus goes back to the button. A **follow-up day** always
  has its words ("Follow up Dec 3 · tomorrow"). One that falls after the next scheduled round says "Follow up Dec 14
  · after the round". One that falls before it is hidden: you are about to meet them, so it is on no card, in no
  Your move or due count and in no list, and it stays saved and shows again in Edit. Every row of chips adds up to the chip above it, and a chip
  with nothing in it is hidden where that is the clearer thing. **Your move** sits beside the top row as a highlight,
  not a fourth bucket: it counts, once, what is on you in Open (a round to prep, a follow-up due, or a reply to send,
  each shown on its card with the reason), so it overlaps In progress and Awaiting reply and is not part of the sums.
  By default the list shows Your move, then what awaits their verdict, then recent applications, with Gone quiet and
  Closed folded away below. Pick a chip to narrow the list and pick it again to go back; the choice is kept in the
  address (`#applied/open/awaiting/quiet`) and in this browser, and the older `#applied/needs`, `waiting` and `quiet`
  links land on Your move, Recent and Gone quiet. Click the pipeline bar to cut across the chips by status. Picking
  **Rejected** adds a row of smaller chips, one for each furthest stage reached (no interview, recruiter screen, hiring
  manager, tech interview, and so on, with counts; a stage nobody reached has no chip), each listing its applications
  with [the evidence](tracking.md#who-interviewed-then-said-no). Switch between **Cards** and a sortable
  **Table**. In a terminal, `jobwatch applications` prints the same counts in its header line.
  **Add an application** covers jobs you found elsewhere, such as a referral or a recruiter. A posting that
  closed shows "posting closed Nov 17", an amber badge until you clear it, and a line in the **Closed postings**
  strip on top; [`jobwatch notify-closed`](tracking.md#closed-postings) pops that up on your Mac once a day.
- **Company:** everything tracked at one company, whatever its status, as the same cards with the buttons each
  status calls for. Find one with the box at the top (`/` from any tab), or click a company's name on a card.
  **Snooze** on a card sets a job aside while you have an application in progress at that company: it isn't a no,
  and it comes back to your Queue when
  those are settled, or after 3 weeks if there's no news. A card's bottom line says to hold off only when its role
  is scattered from every application in progress there (a different kind of work, or two or more levels apart, read
  from the two titles by your model when one is set up); a related role within a level goes ahead, and roles you only
  queued never hold one back. The Queue lists what's snoozed at the side, with
  **Queue now**.
- **Quick triage** on Today goes through the jobs one at a time, large, from the keyboard: Q queues, S skips, U
  undoes, the arrows step, D opens the details, O the posting, R reads a posting that has no text yet and F scores.
- **Quick apply** on the Queue works down your queue the same way, in the order the Queue shows (closed postings left
  out). Each job is large, with its pay, fit, why and gaps, the people you know and your note, and a strip saying what
  is ready: tailored resume, ATS keywords, cover letter (when one was drafted) and resume score. **P** opens Prepare, and **A** is the card's
  Apply: the form opens in a new tab and you submit it there, then it asks **Did you submit it?** Only **Yes** (or
  **Y**) marks the job applied; **Not yet** moves on. A job on **HOLD** shows why, and Apply asks first. **S** skips
  the job off the queue, **N** or → steps on without changing anything, ← goes back, **U** undoes and Esc closes.
  Nothing is built, scored or sent unless you press its key or button.
- **Cards or a table:** the **Cards / Table** switch on Today and the Queue (or **Settings → UI → Lists**, saved as
  `display: {list: table}`) shows the same jobs as a plain spreadsheet, under the same filters, search and sort
  chips. Today's table lists **every match**, not only the picks, 200 rows at a time. Each column head sorts (press
  again to reverse, a third time for the page's own order; picking a sort chip drops the column's). **Columns** picks
  what shows (title, company, fit, pay, location, age and status to begin with; where, worth it, source, people,
  department, skills and note too), kept in this browser with the sort. A title opens the job's details, and each row
  has the card's actions as icons, with the same Undo. From the keyboard: ↑ and ↓ (or K and J) move between rows,
  Enter opens one, Q queues, S skips, Z snoozes and, on the Queue, R removes. **CSV** downloads the rows listed, in
  their order, with the columns shown and each posting's link; a cell that a spreadsheet would run as a formula gets
  a `'` in front. Applications' own Cards / Table switch follows this setting until you press it there, and its
  table has **Columns** and **CSV** too.
- **Your data** is one folder on this computer (`~/.local/share/jobwatch`). `jobwatch backup` writes the database,
  what you sent with each application and the watchlist to a dated archive in a synced drive's folder (Google
  Drive, Dropbox or OneDrive, or `--dest`), keeping the newest 30; `jobwatch backup --install` runs it daily on a
  Mac, and Today says so in red if the newest archive is more than 2 days old. `--also PATH` keeps another file or
  folder in the archive, such as one your private repo ignores. `jobwatch backup --verify` unpacks the newest archive
  somewhere temporary and opens what's in it. To restore, stop the page and unpack the newest archive into that folder.
  `jobwatch prune` shrinks a big database: it lists old closed jobs nobody acted on (those it would delete) and
  old open ones (whose posting text it would drop), and `--apply` does it after copying the database first (`--days`
  sets how old, 30 by default). A job you queued, applied to, scored, noted or kept anything for is never touched.
- **Settings:** under the title, beside the path of your watchlist file, **Open in editor** opens the file in your
  computer's default text editor (only when the page runs on this computer; if no editor is found or the file is
  missing, the reason shows beside the button). What you save there is used the next time jobwatch checks for jobs;
  reload Settings to see it on this page, and save here only after reloading, or the old form overwrites your edit.
  **View** shows the file's own text read-only in a large window (Esc closes it, **Copy** copies it). A value under a key named like a password, token or secret is
  shown as `••••`. The whole watchlist, one card per part, with a bar that jumps to each card and keeps Save in
  reach: the companies you watch (with each one's name and careers link) and how often to check them; filters
  (titles, places, departments, pay, age, minimum fit score, and warnings to flag in a posting); keywords;
  how many picks Today shows and your daily pace; **Which model writes what** (read only: for each kind of writing,
  fit and resume scores, drafts, chat, prep and the rest, the models in the order they are tried, what leaves your
  computer for the drafts, and what the ledger says an ending API credit has spent against its caps); your resume,
  where fit scores run, their model and the [prompt that scores fit](fit-scores.md#the-fit-score-prompt); your LinkedIn connections; the [chat](chat.md)'s model,
  reply length and instructions; [expected pay](watchlist.md); [job-alert emails](applying.md#job-alert-emails) from
  a mailbox; [Companies to watch](applying.md#companies-to-watch) and [Skills to build](skills.md); and, on the
  **UI** tab, how the page looks: **Style** (Vivid, the full colour you get by default; Calm, soft and muted with
  fewer gradients and glows; or Mono, a plain black-and-white page without Pip, pictures or confetti, where shapes and
  marks say what colour said: a strong fit score is a filled disc and a weak one is dashed, errors carry a warning
  sign), theme (system, light or dark),
  width (standard, wide or full, for a big monitor), **Lists** (Cards or Table, see above), **Mascot** (Show or Hide Pip), **Mascot sounds** (On or Off),
  **Gloss** (the shine on buttons and cards), **Animations** (Off for a still page; your computer's reduce-motion
  setting stills it either way) and **Loading tips** (the rotating tips on loading panels). Style goes with light and
  dark and leaves the switches as you set them (Mono shows no Pip whatever Mascot says; Vivid or Calm brings Pip back
  as you set it). These change the page at once and are saved right away
  (`display: {style: calm, gloss: false, animations: false, tips: false}` in the watchlist). Each setting
  says in a line what it does, a blank one shows its default, and a bad value is refused with why, leaving
  the file as it was.
- **About this tab:** every tab has a small **i** just right of its title. It opens a large dialog that says,
  in plain words, what the tab is for, what you can do on it, a few tips, a link to the matching guide page, and the
  tutorial video for it where there is one (Company, Coaching and Activity have none yet). A video is never loaded just
  because the dialog is open: **Watch the video** loads it (from YouTube, in a `youtube-nocookie.com` frame, or from
  the project's site where a video has no YouTube id), and **Open on YouTube** (or **Open on GitHub**) is always
  beside it. Esc or a click outside closes the dialog and puts you back on the **i**. The words are
  the `TAB_INFO` list in `jobwatch/static/page/tab-info.js` and the videos are `jobwatch/data/videos.json` (each with its
  GitHub address, which the README links, and its YouTube id once it has one), so both are easy to edit.
- **Ask Pip:** a chat with Pip, jobwatch's helper, from a button on every tab (about today's jobs, your queue and
  your applications, with suggested questions that fit the tab) and beside each job's details (about that posting).
  The panel and what you've typed stay as you change tabs. With the mascot hidden it reads **Ask jobwatch**. See
  [Chat](chat.md).
- **Waits show their seconds.** Whenever the page is working (Check for new jobs, scoring, reading a posting,
  preparing an application, a tab or dialog loading, a save), the spinner counts how long it has run: `12s`, then
  `1m 05s`, inside the score ring or beside the words ("Scoring… 12s"). So you can tell it is working, not stuck.
  Where jobwatch has a real estimate, from how long the same job took the last few times in this browser, it adds
  "of about 40s", and past it says "taking longer than usual" (never an error). Screen readers hear when the work
  starts and ends, not every second; the count keeps running with reduced motion on, only the spinning stops.
- **A slow tab or dialog shows a loading panel.** Open any tab for the first time and, if its data takes more than a
  second, a calm panel appears under the tab's heading, over the placeholders, with Pip holding on to its top edge and
  reading along (the header's Pip waits faintly meanwhile): a progress bar with "4 / 8 seconds"
  (the time the last load took in this browser; past it the bar slides and says "Still working, 24 s"), and a
  job-hunt tip that changes every 10 seconds, and after every two or three of those a short usage tip about the page
  ("Hover a score ring and press **Score again** to redo it with a model you pick."); each one is about the page only
  (never a terminal command) and quotes a control by its own label. A small grey label above each tip says which kind
  it is, **Job hunt tip** or **Jobwatch usage tip**. It is the same panel on Today, Queue, Applications, Interviews, Referrals,
  Company, Comps, Coaching, Insights, Activity and Settings, and inside a dialog that loads (a job's details, a prep sheet, a mock
  interview). A fast load never shows it, it stays at least a moment once it has appeared so it doesn't flicker, an
  error replaces it with the tab's own message and Retry, and a tab you have already seen opens on its last data with
  no panel. Where a tab asks for its data in parts (Today, the Queue, Activity) the bar moves as each part lands, and
  the panel goes as soon as the cards are drawn: each card holds a quiet placeholder where its pay, advice and bottom
  line will go, and they fade in when the second call lands. Only an order that needs the second call (Top pay or Worth
  it) keeps the panel up for it.

The page only talks to jobwatch on your own machine. The one exception is a model you choose: with
`scoring.backend: claude`, fit scores and chat send the posting and your resume to Anthropic (and
[drafted prep](interview-prep.md#drafted-answers-from-your-stories), your stories too); with `agy`, fit scores send them to
Google through the Antigravity CLI. It's the same
watchlist file and history as the command line, so you can switch between the two.

To have the page always there, even after a restart, on a Mac, Linux or Windows:

```
jobwatch service install      # starts jobwatch ui when you log in, and again if it stops
jobwatch service status       # running? where's the log?
jobwatch service uninstall
```

What it sets up depends on the system, and none of it needs administrator rights:

| System | What it makes | Log |
| --- | --- | --- |
| macOS | a launchd agent, `~/Library/LaunchAgents/io.github.jobwatch.ui.plist` | `~/Library/Logs/jobwatch-ui.log` |
| Linux | a systemd user unit, `~/.config/systemd/user/jobwatch-ui.service` | `~/.local/state/jobwatch/ui.log` |
| Windows | a Task Scheduler task named `jobwatch-ui` that runs when you log on, with no console window | `%LOCALAPPDATA%\jobwatch\ui.log` |

On Linux, run `loginctl enable-linger $USER` once if it should keep running while you're logged out. It needs
systemd: on a system without it (a container, or WSL without systemd), `jobwatch service install` says so, and
you start `jobwatch ui --no-browser` yourself from whatever starts things there. On Windows, `status` reads
Task Scheduler's English labels.

Running like that, the page keeps Today fresh on its own: it checks every board when it starts (if the last
check, from the page or `jobwatch fetch`, is older than `fetch_every`) and again every 6 hours. For checks at
the same times every day, give times instead: `fetch_every: 8am, 2pm, 8pm` (this computer's clock). A time
missed while the computer slept or the page was down is caught up once, as soon as it's back. Each check asks
each board the same as pressing **Check for new jobs**, and pressing the button while a check runs waits for
that one rather than starting another.

The **Activity** tab shows what it has been doing, newest first: each check of the boards (what's new, what
failed), each read of your job-alert emails, each job scored (its score and which model made it, or why it
failed) and each lookup of expected pay, with what started it (the schedule, the button, the background
scorer), plus what's running right now. It shows one list at a time, **Job Boards**, **Gmail** or **Scored** (the
jobs scored, with the pay and logo lookups), so the many jobs scored don't bury the rest. It updates by itself while
it's open, and keeps the last 1,000 entries of each kind.

The same list is on the command line, oldest first so the newest ends it: `jobwatch activity --since today --kind
mail --details`. **`--match REGEX`** keeps only the entries whose text matches (case-insensitive; with `--details`,
their detail lines too; repeat it for any of several): `jobwatch activity --since today --match 'automatic|auto-read'`.
`--limit` counts after the match, so `--match failed --limit 5` is the newest five that failed. **`--width N`** cuts
each line to N characters, ending in `…` (0, the default, cuts nothing), and **`--count`** prints only how many
entries match, however many `--limit` would show.

A row about a job links to it: the company and title in the line open that job's card (on Today, Queue or
Applications, scrolled to and highlighted for a moment) or, when it has no card there, its details; a row about several
jobs ("Found 3 postings taken down") folds out a list of them, and a button beside the row (it shows when you hover it
or tab to it) opens the card too. A prep sheet's row links to the application the sheet belongs to. Rows from before
jobwatch kept this are matched by the "Company: Title" they name, only when exactly one job has it.

Each card shows the company's logo once it's known, else its initials. The logo is the icon on the company's own
site (no logo service is asked), found in the background the first time a company shows up: the site is the
domain its postings link to whose name is the company's, else its name plus .com when that home page names it.
It's kept in the state file, and a company with none found is looked at again after two weeks. Sites that refuse
jobwatch's requests keep their initials. `jobwatch logos` looks them all up at once (`--again` to refresh).

A login item doesn't see variables set in your shell profile, so with `scoring.backend: claude` the page's
chat and scores need the API key another way: keep it in the macOS keychain and name the item in
`scoring.keychain` (`security add-generic-password -s anthropic -a "$USER" -w`, then `keychain: anthropic`),
give `ANTHROPIC_API_KEY` to launchd (`launchctl setenv ANTHROPIC_API_KEY ...`; on Linux an `Environment=` line
from `systemctl --user edit jobwatch-ui`; on Windows a user environment variable), or run `jobwatch ui` from a
terminal instead. The local backend needs nothing.

## On the command line

```
jobwatch init                         # writes an example watchlist to ~/.config/jobwatch/config.yaml, the page's
jobwatch find --add "Globex"          # find a company's board and watch it
jobwatch find "Globex" "Scale AI"   # find each company's board (without --add: only print it)
jobwatch find https://jobs.lever.co/spotify/4f1c2a9e-...   # or paste any job link
jobwatch find "Globex" --roles agent   # also list the board's open roles with "agent" in the title
```

`--roles` lists each matching role with its place, pay (read from the posting's text when the board has no pay
field) and posted day, without adding the board to your watchlist.

A company's name as people write it ("Initech Holdings, Inc.") isn't always the one its board goes by.
`jobwatch find --try-variants "Initech Holdings, Inc."` tries the name as given, then without Inc, LLC, Corp, Ltd or
Holding (each in turn), a name written as one word split into words ("InitechSystems"), the first two words and the
first word, and stops at the first that finds a board with open roles, saying which one did (the joined and hyphenated
board names of each, `initechholdings` and `initech-holdings`, are tried for every variant). `--add` watches that
board, named as you gave it. The MCP `find_board` has `try_variants`.

`find` prints a line like `Globex: greenhouse:globex (627 open roles)`. For a Workday company it tries
the usual site names; if that finds nothing, paste a job link from their careers site (it has
`myworkdayjobs.com` in it) and `find` reads the board from it: `workday:initech.wd5/InitechCareers`.
An Oracle Recruiting Cloud site is found the same way, from a job link with `oraclecloud.com/hcmUI/CandidateExperience`
in it: `oracle:initech.fa.us2/CX_1001`.
A company's own careers page works too (`jobwatch find https://careers.acme.com/jobs`): `find` reads it for
links to a board, which is how a board under a name nobody would guess turns up. Add those
entries under `companies:`, adjust the filters, then:

```
jobwatch run                          # fetch every board, then show the digest
```

Run it daily, for example from cron: `0 8 * * * jobwatch run -o ~/jobs-today.md`.
