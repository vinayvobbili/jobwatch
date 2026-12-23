# jobwatch for Chrome: application filler

Fill the basics with Simplify or Chrome autofill, then jobwatch fills the rest. **You review and you submit!**

The extension does what those tools don't, because it works with your jobwatch:

- **It reuses your earlier answers.** Every form question you answered on a past application is kept by jobwatch.
  On a new form, the extension finds the question that reads most like each one, shows you which earlier question it
  matched (and the company and date), and puts the answer in a box you can edit. Notice period, why this kind of
  role, a time you handled an incident: write it once.
- **It learns from what you type.** An answer you type or choose yourself in a field the extension left to you (a
  **Need you** or **Not found** row), or change after it filled one, is kept in your jobwatch with that application a
  moment later, without waiting for Submit, and offered on the next form like any past answer: **Sure** only when the
  old question reads almost the same, an essay shown to start from and never filled, and your name, email, phone and
  address only to the very same question. Clearing a box takes its answer out again. Never kept: passwords, passcodes
  and one-time codes, security answers, social security, national ID, passport and driver's license numbers, bank
  account and card numbers, dates of birth, the voluntary self-identification questions, a cover letter, a file or
  a lone tick box. It goes only to your own jobwatch, to no model, and Settings > **Remember what I type by hand**
  (on by default) turns it off. A job jobwatch doesn't track yet keeps nothing until Submit.
- **You can review what it learned.** The panel's **Learned from you** section lists each question, the answer kept and
  what it replaced. **Edit** changes what later forms are offered and **Don't reuse** (with Undo) offers it no more.
  Neither changes the record of what you sent with that application.
- **It drafts the new ones.** A question nothing matches gets a **Draft with jobwatch** button. The draft comes from
  your resume, your stories, the posting and a few of your earlier answers to related questions (never pay, work
  authorization, self-identification, consent or background ones; another company's name never carries over). It goes
  into the form, marked there "✓ From you" (green) when a line of yours backs it and "! Check" (orange) when none does (the fact behind
  it, Looks right, Undo, and Draft again for an essay on hover) until you change it, and never over what you typed or picked. To have the empty questions
  suggested as the form is read, say **Yes, always** when the panel first asks, or turn on **Draft written answers
  automatically** in the extension's Settings (off by default, since it sends each question to jobwatch's model
  without a click; with a model on this computer it suggests without asking).
- **It keeps the panel short.** One line says what was filled, what is suggested to check and what needs you, with a
  link to each on the form; every row is one press away under **Details**.
- **It attaches the job's resume.** The one tailored for that job, built for you (labeled **Auto draft**) when there
  is none, with its ATS keyword score and resume score shown before you apply.
- **It records the application when you submit.** After you press Submit and the page shows it went through,
  jobwatch marks the job applied and keeps what you sent: every answered question (not the voluntary
  self-identification ones), ready for the next form, the resume and cover letter that were on the form, a dated note
  and, when a resume-kit version built the resume, the day applied on it. It sets no follow-up day: nobody has answered
  yet. The panel says what was recorded.

It fills only what is still empty. A field Simplify, Chrome or a password manager already filled is left alone, in the
collapsed "Left as they are" group. The basics (name, email, phone, links, work authorization, the voluntary
self-identification questions) come from the applicant details in jobwatch's Settings, as a fallback for what is left.

The only button it presses is Add Another, to add list entries; Save, Continue, Next and Submit are yours. You press
**Fill this application**, which reads the form and fills it in one go, review what the side panel points you to, and
submit. With a work history in your profile, Fill then presses the page's own **Add Another** under Work Experience
once for each role the form lacks (at most 10 entries, one press per missing entry, each new entry filled from its role,
an entry already there never touched) and the panel says "Added N entries" with each entry's row. Delete is never
pressed: use the page's own trash icon to take one out. Turn it off in the options page ("After Fill, press the page's
Add Another"). On Workday's My Experience step Fill also types each job's From and To month, the Role Description (the first
bullets of that role in your profile; left empty when the role has none), and the Education entry from your profile's
`education:` (School or University and Field of Study are search boxes: it types the first three letters, presses Enter and
picks the one entry that is the name, else leaves it to you; Degree is the one list entry at your degree's level). A second
Education entry is added with the page's Add Another only when your profile has more than one degree. What the page
refused is listed in the panel with the reason, and "The form changed? Rescan" sits under the top card beside **Copy what
jobwatch sees**, which copies the form's structure with every value and name removed, to send when a field isn't filled right.

## Set it up

1. Open the jobwatch page: run `jobwatch`, or, with jobwatch's Claude Desktop extension, say "open jobwatch" in
   Claude. Open Settings, Browser extension, and copy the token.
2. In Chrome, open the extension's options (right-click its icon, Options) and paste the token. The server address is
   `http://127.0.0.1:8765` unless the page is on another port (its Browser extension card shows the address to use).
   Press **Test**.
3. Open a job application and click the extension's icon. Chrome's side panel opens beside the page (in an installed web app's window, which has no side panel, the same panel opens as a small window beside it); press **Fill this application**.

Without jobwatch running, the side panel says so (with a link to the settings) and does nothing else. The extension
has no standalone mode.

## What you see

The review lives in Chrome's side panel, docked beside the page like Claude's, so it never covers the form. At the top
it says whether it is paired with jobwatch. Each tab has its own panel, opened by clicking the icon on that tab: switch
to another tab and its panel (or none) shows, not this one. Let the tab load another page and the rows are dropped
with a note to scan again, so a row never fills a form that is gone. List imports run one per tab, any number of tabs at once
(say LinkedIn in one window and Indeed in another); each panel shows its own tab's progress, and a second import on
the same tab is refused. Chrome stops rendering a tab that isn't visible, so the reading stalls there and the panel
says so: keep each list in its own window to read two at once. A
multi-step form that swaps its next step in place (the address stays the same) is noticed too: the panel reads the
new step by itself. If a page
was not opened with the icon (Chrome only lets the extension touch a tab after you click its icon there), click the
icon on that tab once. When the application is recorded in jobwatch after you submit, the side panel says so too (the
icon also shows a check mark). Each field of the form is a row:

| Badge | Meaning |
|---|---|
| Your details | From the applicant details in jobwatch. Sure when the match is certain, except salary, which you check. |
| Past answer | From an earlier application. Sure only when the old question reads almost the same. An essay is shown to start from, never filled. |
| Pay suggestion | A desired-pay figure from plain rules: the posting's range against your target, never converted, never your current pay. You check it. |
| Draft | Written by jobwatch on your request. Always waits for you to check it. |
| Resume | The file jobwatch has for this job. |
| Not found | Nothing to fill. Type an answer, or press Draft. |

The rows come in groups, so the usual path needs no ticking:

- **Ready to fill**: the sure answers, and the job's resume. **Fill this application** fills them as soon as it has
  read the form (a resume still being built goes in once it is ready), and the top card's **Next:** line then says
  what is left: the tagged answers to check, any answer waiting for your click, what needs you, then the page's own
  button. A **Fill N answers** button shows only for what that press didn't cover: an answer you typed or chose with
  **Use** since, or a step of the form the panel read again by itself (it never fills one without your press).
- **Check these**: a shaky match (a past answer that reads only somewhat alike, a guess from the field's name, pay)
  says why, and is filled only after you press **Use** (Undo takes it back).
- **Need you** (collapsed): nothing to fill. Type an answer and it is included.
- **Left as they are** (collapsed): already filled on the page; **Use ours** replaces one.

Any row has **Skip**, with Undo. For a dropdown or a group of radio buttons the row shows the option it will pick.

**Wait for my click** (Settings): pay (on by default) and self-identification (off by default) never reach the page
until you press **Put in form** on their own card above Details, since some sites save a box the moment it changes.
The card shows the value to edit and why; Fill and suggestions leave those fields alone.

**Work authorization and sponsorship** are answered only when the question is plainly worded ("Are you authorized to
work in...", "Will you require sponsorship...", "Will you require work authorization..."). One asked another way round
("Can you work without sponsorship?"), two questions in one, or an earlier answer to one that only reads alike is never
filled. **Left blank: yours to answer**, at the top of the panel, lists those and any required question still empty;
press one to jump to its row.

The **Resume/CV** card attaches the resume jobwatch tailored for this job, always preferring one you prepared. With
none, it builds one with resume-kit (a spinner shows the seconds) and attaches it when ready, with no second press. For
a job jobwatch doesn't track yet, Fill this application first saves the posting to jobwatch (as a job to apply to);
a page with no job description to tailor from gets nothing attached, with **Attach general resume** and **Add the
posting**. One whose headline and summary weren't written for
this job (jobwatch's model couldn't write ones your facts back) is labeled **Auto draft**: the card says whose they are
and isn't attached until you approve or edit them in jobwatch's Prepare dialog, or press **Attach it anyway**. The card
shows the file (**Open** to read it before you submit, **Swap**,
**Remove**), its ATS keyword score, and its resume score, which runs in the background (it can take 10 minutes or more)
and fills in when ready. If the build fails, nothing is attached: the card says why, with **Try again** and **Attach
general resume**. Only without resume-kit set up does your general resume go in by itself, labeled **General**, with
a line on setting resume-kit up for tailored ones.

Works on Greenhouse (job-boards.greenhouse.io, boards.greenhouse.io and the form embedded in a company's own page),
Lever, Ashby and Workday (step by step: scan each step, fill it, then press Save and Continue yourself), and tries its
best on other single-page forms.

## Job lists

On a list of jobs, press **Read the jobs on this list**: LinkedIn (Jobs, a search), Indeed (Jobs for you, a search) or
Ladders ("Recommended Jobs", a search). The extension scrolls each page, reads its cards, goes on to the next page (up to the
pages you set, 4 by default) and sends them to your jobwatch, which counts the jobs it had and tracks the rest. On LinkedIn
and Indeed a script runs in your browsing for **Note jobs while I browse** (off by default); Ladders has no script of its
own, so the list is reached only on the tab where you clicked the icon (that tab's own grant), and passive mode is not offered
there. Ladders' jobs are the companies' own: the job's page on Ladders is kept in jobwatch only as a reference note, its pay
is Ladders' own estimate (kept in the note, not as the job's pay), and you apply on the company's own site. It needs a jobwatch
that lists `list-ladders` in `/ext/ping`; an older one gets a note to update, not the button.

**MyGreenhouse** (my.greenhouse.io) works the same way (no script of its own, no site access of its own, passive mode not
offered), on its "Recommended jobs", a job search and its **Applications page**. Its jobs are the companies' own Greenhouse
postings, read from their boards (and the boards that aren't on your watchlist are offered as suggested boards). On the
Applications page the extension scrolls the list to load every card and your jobwatch compares the applications with its
own: which it is missing, which it has under another status. **Add N as applied** records the missing ones; the page says only
"Last week" or "1 month ago", so the day is approximate and its note says so. It needs a jobwatch that lists
`list-mygreenhouse` in `/ext/ping`.

## Jobs from LinkedIn alerts

A job that came from a LinkedIn alert has no posting text. On Today, **Open on LinkedIn** opens its LinkedIn page. There,
click the extension's icon and press **Open the company's posting**: it presses LinkedIn's Apply button (never Easy
Apply) so the company's page opens, and jobwatch reads the posting from that page when it is on a job site it supports.
On any other company page, press **Save this posting to jobwatch**. Apart from job lists, that is all the extension reads from LinkedIn, except a job page jobwatch's **Read posting** button opened (below) and a conversation you ask a reply for (after that).

### Read posting

LinkedIn and Indeed show a job's description only to a signed-in browser, so jobwatch can't read it for a job that came from
an alert email. Such a job's card on Queue and Today says why ("No posting text: LinkedIn blocks automatic reading; open it and
press Read posting") and has a **Read posting** button. It opens the job in a new tab of your own browser with `#rp-read`
added to the address; the extension reads that page's description (only then: on any other page of those sites its script does
nothing), gives it to jobwatch, shows a banner and closes the tab. Back in jobwatch the card fills in and the job is scored.
On LinkedIn it also takes the pay shown above the description and the posted age ("2 weeks ago"): jobwatch keeps them
only where the job has none, marks the date as approximate, and lets the company's own board replace both. You
must be signed in to the site in that browser; if the page shows a sign-in or a captcha, the banner says so and nothing is sent.
With the newest extension that tab opens behind the one you are on and only that card changes; with an older one (jobwatch's
page checks) it opens in front as described, and jobwatch says once to update or reload the extension.
`jobwatch fill-text --open` lists every such job's link.

### Reading postings by itself (auto-read)

Off until you turn on **Read postings automatically** in jobwatch's Settings (Applying), after its risk note: **LinkedIn may
restrict accounts that look automated. These limits keep reading slow and small; you can turn it off anytime.** With it on,
the extension asks jobwatch every few minutes for the next job worth reading (jobwatch chooses: a job that passes your filters,
with no text, best first) and reads it the way Read posting does: one tab behind your others, one page load, closed right after
the copy, no scrolling or clicking. Limits (defaults; Settings can only tighten them, up to hard ceilings in `auto-read.js`
and jobwatch's `config.py`): one job at a time, a random 2 to 3 minute pause (never under 60 s), 25 a day for each site and
never more than 50 a day together, only while Chrome is open and you are not on a LinkedIn or Indeed tab. At the first sign of
trouble (a sign-in or security page, HTTP 429, 999 or 403, an account notice, two pages in a row with no posting; a page that
says its posting was removed is not one: jobwatch marks that job as may have closed) it stops for the day, the badge shows "!",
the panel, jobwatch's Today and its Activity say why, and Today lists the pages behind the stop with an "Open the tab" for the
one it kept open; **Resume** continues after you have
checked the site. The side panel and Today show "Reading postings: 3 of 12 today · next in 2m" with Pause, Resume and Off, and
the options page has a checkbox that turns it off in this browser whatever jobwatch says. It needs the `alarms` permission (the
pause between reads survives the service worker sleeping) and `idle` (not reading while you are active). Guide:
[Reading postings by itself](../docs/guide/reading-postings.md).

## Drafting a reply to a recruiter

On a LinkedIn conversation you have open (Messaging, or a message bubble), click the extension's icon and press **Draft reply
to this conversation**. The extension reads that one conversation as it is on the screen (no scrolling, no other
conversation) and gives it to your jobwatch, which writes a draft from your resume, your stories and what you track at
that company, with the local model on your computer. The panel shows the draft (edit it), jobwatch's warnings, what to
check before you send, and whether the draft was written on your computer: if you set `reply: {backend: chat}` in the
watchlist the thread goes to that chat model instead, and the panel says so in amber. **Put in the message box** types
the draft into LinkedIn's box (it asks before replacing text already there, and refuses if another conversation is open
now). You read it and send it yourself. Needs a jobwatch with the `reply` call (the button is
absent on an older one).

## ATS check and cover letter for a job

On a job's page (a company's careers page, an application form, a posting) the Apply group has two more tiles. jobwatch has
to know the job: it is matched to the page by the board's posting id, the link it stored, a LinkedIn or Indeed job number,
or, for a job found by an alert and opened on the company's own site, by the page's company and title when exactly one open
job fits (the panel says so and asks you to check it is the right one). If it doesn't track the job the panel says to
press **Save this posting to jobwatch** first.

- **ATS check** shows the keyword score of the resume jobwatch keeps for that job (the tailored one, else your general one)
  against the posting: what a screener would miss (`*` is a term the posting asks for), what it found, and what would
  trip a parser. It is jobwatch's own keyword check on your computer, with no model, and it changes nothing. When it read
  the general resume, **Tailor a resume for this job, then check it** makes one with resume-kit and checks that.
- **Cover letter** has your jobwatch draft a letter with the model on your computer (the same draft the Prepare button on
  a queued job's card makes) and keeps it with the job as its next version. The panel shows it (edit it), where it was
  written (on this Mac, or, if you set `reply: {backend: chat}`, by the chat model, in amber), and Copy. **Fill the cover
  letter box** types it into the form's cover letter box when the page has one, only if that box is empty; **Replace what
  is in the box** is a separate press. A form that takes the letter as a file gets no fill button: copy the letter and
  attach it yourself. Submit stays yours.
- **A cover letter field on the form you fill** gets its own **Cover letter** card, with no tile to press. jobwatch's
  Prepare no longer drafts a letter ahead of time (few forms ask for one), so the letter is made on the go: the job's own
  letter goes in when it isn't older than its resume, else the Fill press drafts one (its seconds show on the card; the
  rest of the form is filled meanwhile). It is typed into an empty box or attached as a PDF to an empty upload, and the
  card shows it to read before you submit. A failed draft says why, with **Draft it again**. A form with no cover letter
  field gets no card and no call to a model. Needs a jobwatch with `cover-live` in `/ext/ping`.

Both need a jobwatch with the `ats` and `cover` calls (the tiles are absent on an older one). The extension sends your
jobwatch the page's address and the company and job title the page shows (not on LinkedIn or Indeed pages), nothing else.

## Privacy

Nothing leaves your computer except to jobwatch, which runs on it. See [PRIVACY.md](PRIVACY.md).

## For developers

```
manifest.json       Manifest V3: activeTab, alarms, idle, scripting, storage, sidePanel, tabs, http://127.0.0.1 / localhost, and
                    a content script on linkedin.com / indeed.com job lists (passive mode); optional https sites, asked
                    for one at a time on the panel's "Allow <site>" press
background.js       service worker; the only code that talks to jobwatch (API.md); opens the side panel when the
                    icon is clicked; keeps pending submissions per tab
logic.js            classification and values; no DOM, tested with node. Its parts, loaded right after it everywhere:
                    logic-entries.js (dates, work and education entries, past answers by words), logic-match.js
                    (a model's kept question matches), logic-rows.js (row tiers and notes), logic-plan.js
                    (the review plan), logic-pages.js (confirmations, postings, lists, the panel's helpers)
page.js             content script per frame: scan, fill, frames, read the posting. Its parts, injected before it:
                    page-see.js (visibility, shadow roots), page-sites.js (adapters), page-labels.js, page-combo.js,
                    page-write.js, page-marks.js (on-page tags), page-submit.js (watching the person's submit)
past-match.js       service worker: asks jobwatch which earlier question a form's question asks again (POST /ext/match)
panel-frames.*      the panel's "Allow <site>" card for a form framed from another site (an optional host permission)
panel-*.js          the side panel's parts by feature (base, home, rows, resume, summary, drafts, import, fill), sidepanel.js last
job-lists.js        reads LinkedIn / Indeed / Ladders / MyGreenhouse job lists, paced like a person (PACING); a copy ships in jobwatch/static
passive.js          content script on LinkedIn and Indeed: notes the job cards seen while browsing (passive mode)
read-posting.js     content script on LinkedIn and Indeed: reads a job's description, only on a page opened with #rp-read (Read posting)
auto-read.js        the auto-read scheduler as pure functions: limits and ceilings, the pause, which job, when to stop, the status line
auto-reader.js      the service worker's auto-read loop (alarms, idle, one inactive tab at a time); reads through read-posting.js
reply.js            injected by Draft reply only: reads the one open LinkedIn conversation, types the draft into its box (never presses Send)
                    (ATS check and Cover letter inject no new script: the cover letter box is found with logic.js + page.js, and filled only on its own press)
sidepanel.*         the review panel in Chrome's side panel: pairing status, the lead card and action tiles for the page, scan, rows, fill, drafts, results
look.js             the System / Light / Dark theme (set on the options page) for the panel and the options page, and
                    whether Pip is shown (jobwatch's display.mascot)
pip.js, pip.css     Pip, jobwatch's mascot: the page's own drawing, written by tools/make_pip.py (don't edit)
options.*           the options page (server, token, theme and width)
add-entry.js        injected for one press only: the page's Add Another under Work Experience (the only button the extension presses)
grow-entries.js     after Fill: how many entries to add (one press per missing role, at most 10) and filling each new entry
more-entries.js     the Websites and Languages entries: website links from your details (never LinkedIn), `languages:` from profile.yaml
panel-entries.js    the panel's "Added N entries" card
list-pages.js       the "Pages to read" box for list imports, shared by the side panel's list card and the options page
workday.js          Workday's search boxes (School, Field of Study): three letters, Enter, the one matching entry
structure.js        "Copy what jobwatch sees": the form's structure with every value and name removed
demo/               fixture forms imitating Greenhouse, Lever and Ashby, and a generic one
tools/              make_icons.py (Pip as the toolbar icon), icon_sheet.py (the icons on a light and a dark toolbar),
                    make_pip.py, package.py (store zip), store_assets.py (store images), panel_states.py (the panel's
                    screens, light and dark), fake_server.py (API.md stand-in), harness.py (Playwright),
                    live_check.py (what the extension makes of a real form; reads only, never fills or submits)
API.md              the contract with jobwatch's local server
```

There is no build step and no dependency. Load it with chrome://extensions, Developer mode, Load unpacked.

Tests, from the repo root:

```
pip install -e ".[dev,browser]" && playwright install chromium
python -m pytest tests/test_extension_*.py -q
```

The end-to-end test loads the extension into Chromium, serves the demo forms under the addresses of the boards they
imitate, and runs a fake jobwatch. Automation can't click the toolbar button that docks the side panel, so it opens
`sidepanel.html?tab=<id>` in an ordinary tab, which is the same page pinned to the form's tab. It skips when
Playwright or Chromium is missing.

To see how a real board's form reads, `python chrome-extension/tools/live_check.py <application link>` prints one
line per field: what it is, where its value would come from, and whether it starts ticked. It fills nothing.

To measure it over many boards, `python chrome-extension/tools/form_audit.py --file links.txt` counts what each page
asks on its own (tools/census.js: a group of choices is one question), matches it with the panel's rows, and lists the
questions missed, the rows that match no question (a group's options read one by one), the required marks lost, and,
after a Fill with the made-up applicant, what didn't land. It never attaches a file, ticks a consent box or presses a
button. Keep the list of real links outside the repo.

When one dropdown reads no choices, `python chrome-extension/tools/combo_probe.py <form link> '<css of its box>'`
prints the markup a click on it adds and what the page script reads for each dropdown.

Add a system by adding an entry to `ADAPTERS` in `page.js` (how to match its host, where its field labels sit, how to
read the job title and company) and a fixture in `demo/`. Anything custom about filling goes in `fillOne`. Workday
would be the next one.

Store zip: `python chrome-extension/tools/package.py` writes `dist/jobwatch-extension-<version>.zip`. It refuses to
build when the manifest version differs from the jobwatch package's.

Dashboard fields: `python chrome-extension/tools/paste_block.py --list` names the paste blocks of `CHROMEWEBSTORE.md`, and
`paste_block.py <name or prefix>` (for example `single`, `activeTab`, `test-instructions`) puts one on the clipboard.

Parts of the React handling in `page.js` follow two open-source autofill extensions; see
[THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES).
