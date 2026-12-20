# Tracking applications

[← jobwatch guide](README.md)

**Tutorial: tracking applications** (1¼ minutes): stages and follow-ups, applications that go quiet, the
calendar feed, Interviews, looking up a company, what you sent.

https://github.com/user-attachments/assets/5ec7a084-26d2-4405-a985-f285348e1ffd

An application moves through stages: `applied`, `screening`, `interviewing`, `offer`, and then `rejected`,
`withdrawn` or `closed` ("Closed by company": they took the posting down; `jobwatch mark closed c1`). Each can have a next step and a day to follow up. Jobs you found somewhere jobwatch doesn't
watch (a referral, a recruiter, LinkedIn) go in with `add`, so every application is in one list:

```
jobwatch add "Umbrella" "Principal Engineer" --url https://... --on 2026-09-14 --note "via a recruiter"
jobwatch add https://job-boards.greenhouse.io/acme/jobs/101 --on 2026-09-20   # read from the link
jobwatch mark screening c1 --next "technical round" --follow-up +7   # or a date: 2026-10-05
jobwatch mark rejected principal-engineer
jobwatch mark umbrella interviewing   # the company is enough when you applied there once
jobwatch mark withdrawn c1 --add-note "recruiter says onsite only"   # adds a dated line; --note replaces
jobwatch mark c1 --add-note "interview Friday 10:30" --follow-up 2026-10-08   # no stage: it stays as it is
jobwatch mark principal-engineer --text posting.txt   # its posting, found later, for scoring and prep
jobwatch applications            # every application, follow-ups due first (alias: apps)
jobwatch applications --due      # only the ones to act on today
jobwatch applications --status rejected --status withdrawn --reached interview   # who interviewed, then ended
```

`--add-note` is how to record news. `--note` replaces the whole note, history included, so it says how much it
replaced; the replaced note is kept, and `jobwatch notes KEY --undo` brings it back (`jobwatch notes KEY` lists the
notes replaced). To change one passage and leave the rest as it is, give it and what it should say:
`jobwatch notes KEY --reword "Call went wel." --to "Call went well."` (the passage has to be in the note exactly once;
`--dry-run` shows it, `--undo` reverses it). A note lost before that, or longer ago, can be read from a backup without
touching the database, and written back in front of the note there now so nothing newer is lost:

```
jobwatch notes c1 c2 --from-backup 2026-11-24                    # the archived notes next to the ones now
jobwatch notes c1 c2 --from-backup 2026-11-24 --restore --dry-run   # what would be written
jobwatch notes c1 c2 --from-backup 2026-11-24 --restore
```

### Notes are entries

An application's notes are a list of entries, each with a date, a source (you, an email, a round, jobwatch) and its
text. On the page, the card's **Notes** button opens them in a large window: the entries newest first on the left,
the one you pick in full on the right (long emails keep their paragraphs), and the arrows step through them ("3 of
12"; Esc closes). The Edit form shows the same entries as a timeline: each has a date chip ("5d ago"), a source tag,
its text cut to three lines with "Show more", and Edit and Delete (a delete offers Undo for 8 seconds). Type into
"Add a note" and press Enter to add one; a search box appears once there are five or more. "Edit all as text" is
still there for rewriting the whole note.

Every writer adds entries: `--add-note`, a round, a status email you accept, the assistant's `mark_job`
(`note_from` says whether it was you or an email) and the page. The note as plain text is kept in step, so
`jobwatch show`, exports and the chat read it as before.

The first time this version opens your state file it splits each existing note into entries, once, by its dated
lines, and keeps every character: the entries joined back give exactly the old note. Before that it copies the whole
state file next to it as `state.db.before-note-entries-<time>` and keeps the old notes in a `notes_backup` table.
To go back, stop jobwatch and copy that file over the state file; an older jobwatch also works as it is, since it
only reads the plain-text note. Once you are happy with the result, the backup table can be dropped
(`Store.forget_note_backup()`).

The day you applied is kept as an application moves through the stages. `--next ""` or `--follow-up ""`
clears a field.

A follow-up day is the day to check in if you haven't heard back. If it falls before the application's next
scheduled round, `jobwatch mark` (and the assistant's `mark_job`) say so in one line, naming the round's day, and save
it anyway: until the round it is hidden everywhere (the cards, Your move, the counts, `jobwatch apps`, the digest, the
chat), since you are about to meet them anyway. A follow-up after the round is shown as "Follow up Dec 14 · after
the round" (in lists, "follow up 2026-12-14 (after the round)").

To give every job at one company a status in one go (you've decided against the company, or want all its new roles
queued), use `--company`:

```
jobwatch mark skipped --company Initech --dry-run          # what would change, and nothing does
jobwatch mark skipped --company Initech                    # every job at Initech: the keys changed are printed
jobwatch mark skipped --company Initech --only-status new  # only the roles you haven't acted on
jobwatch mark queued --company Globex --only-status new --add-note "worth a look"
```

The company is its exact name, or a name that matches no other company (a short one that matches several is an
error). A job you applied to (`applied` or any later stage) is left alone and listed, unless you give
`--include-active`: a status like `skipped` would drop its applied day. A job already in the status isn't touched.
`--note`, `--add-note`, `--next`, `--follow-up` and `--on` apply to each job changed. The MCP tool is
`mark_company_jobs` (it sets `new`, `shown`, `queued` or `skipped`; an application's stage is marked one job at a
time with `mark_job`).

Say which interview the next step is with `--round`: `recruiter_screen`, `coding_assessment` (a take-home
or timed online coding test), `hiring_manager`, `technical`, `system_design`, `panel` (onsite or loop), `executive` (VP, director, CXO), `hr`, `informal` (coffee,
in-person talk, referral chat) or `offer_call` (`--round ""` clears it; the `mark_job` tool and the edit
form on the Applications tab set it too). With a round the next step is a meeting whatever its words, and the
Interviews tab and the calendar feed label it with the round ("Tech interview", "VP / exec round", ...); the
time still comes from the next step's text (`--next "Fri 10/30 3:30 PM ET" --round informal`). Without a
round, jobwatch reads the words as before. An application added by hand with only a company and a title can get its posting's text
later with `--text` (a copy from a job board, or `-` to paste it), so it can be scored and `jobwatch prep`
has something to work from; the posting kept with the application is replaced with it.

### A better link for a job you already track

A job tracked from a LinkedIn alert keeps the LinkedIn link, and its title opens it, even after a recruiter sends
the real posting. `jobwatch relink` gives the job that link without touching anything else:

```
jobwatch relink KEY "https://initech.example/careers/principal-engineer" --reason "from the recruiter"
jobwatch relink KEY URL --text posting.txt     # the posting's text from a file (- reads stdin), not from the link
jobwatch relink KEY URL --keep-text            # move the link only: keep the text there, never read the new link
jobwatch relink KEY URL --drop-old             # don't keep the old link as the second one
jobwatch relink KEY URL --dry-run              # read the link, say what would change, record nothing
```

The new link becomes the job's own, and the old one stays as its second link (the card's "Also on LinkedIn" link; the
default, `--keep-old`). A dated line in the note says what changed and holds the old link. When the job has no posting
text, or only what LinkedIn or Indeed showed, jobwatch reads it from the new link: a board it reads, the page's
job-posting markup, or the page's plain text (a hiring tool's page such as Breezy's), where the site's robots.txt allows.
When the page can't be read, the link is still set, the text there stays, and the command says so; it never invents
text. When text is saved and the job has no posted pay, the pay is read from it (a range, or one figure stated as the
base: "$180,000 annual base salary target") and the command says what it found, or that the text states none; a pay the
job already has is never changed (but pay a job site showed beside the posting gives way to the new link's own).
`jobwatch repay KEY` does the same from the text already saved. A job with a
company-page text already keeps it unless you pass `--text`. The key, status, applied day,
the notes already there, rounds, package and follow-ups never change. A link that is another tracked job's own is
refused with that job's key (it is probably the same opening: `jobwatch dupes`), and so is a link that isn't http or
https or has a user name or password in it. It is for jobs added by hand or from an alert; a job from a watched board
keeps its board's link. (`jobwatch mark KEY --url` sets a link too, but doesn't keep the old one.)

For a site that doesn't allow reading it, use `--keep-text` (or `--text`). The browser extension does this move by
itself: when you send the text of a page on the employer's own site (or a hiring tool jobwatch knows) for a job whose
title still opens a job site's alert, and it is the text jobwatch already has, that page becomes the title's link and
the job site's stays as the second.

### Pay and posted age shown by a job site

A LinkedIn job page shows the pay and how long ago the job was posted above its description. The extension's Read
posting sends both, and a job-list import or an alert email keeps them when its card shows them. They fill gaps only,
for jobs added by hand or from an alert: the date is counted back from the day the site said it and shown as
"posted about 14d ago", and the company's own board, read later, replaces both.

```sh
jobwatch card-facts KEY --pay '$150K/yr' --posted '2 weeks ago'   # by hand, as the site writes them
jobwatch card-facts KEY --posted '3 days ago' --as-of 2026-05-20  # counted back from the day you saw it
jobwatch card-facts --gaps                                        # how many open LinkedIn jobs miss pay or a date
```

### Correcting where a job is

An alert or a list can say a job is remote when it isn't. A LinkedIn alert's own search for remote jobs counts only for
a card that names no city and no "(On-site)" or "(Hybrid)", and never adds the tag to a job jobwatch already has in a
city. `jobwatch place` corrects a record (a job added by hand or from an alert; a board's job takes its place from the
board):

```
jobwatch place KEY "Boulder, CO" "Tempe, AZ" --onsite --reason "from the posting"
jobwatch place KEY --onsite                    # keep the places, take the remote tag off
```

What you set holds: no later alert, page or merge puts the old place back, nor does a part of jobwatch still running
an older version (an MCP server left open). A dated note says what the place was.
`jobwatch text-gaps` lists the jobs tagged remote on a LinkedIn alert's word alone while naming a city.
`jobwatch place --alert-tags` says what it would do with each, and `--apply` does it: hybrid or on-site is set where the
job's own places, title or posting text say so; where nothing does, the Remote tag is dropped and nothing else is
claimed; a job with no posting text and no such word is left as it is.

### Changing a job's title

A candidacy can move to another role part way through, and the card would keep the old posting's title. Give the job
your own:

```
jobwatch mark KEY --title "Lead Software Engineer" --add-note "moved to the lead role"
jobwatch mark KEY --title ""            # back to the posting's title
```

The card's **Edit** has the same box. Yours is what shows on cards, lists, Interviews, Comps and in the commands'
output, with **posted as ...** beside it (after the company, never before the title); a search finds the job by either.
It survives later board reads, and a posting the board renames changes only what "posted as" says. Matching still knows
the posting's: filters judge it, and a board, a job alert, an email or a repost under either title is still this job
(`jobwatch dupes` compares both). `--title` is for one job, so it is refused with several keys or with `--company`.

### Naming the client of a staffing firm's job

A recruiter's job is tracked under the firm's name, and the real employer often comes out only in a later call.
`jobwatch client` names it without losing anything kept on the job:

```
jobwatch client KEY "Globex Health"     # the client becomes the company; the firm stays as "via"
jobwatch client KEY --clear             # undo it (an empty name does the same)
```

The client is now the job's company everywhere: its card, `comps`, `calendar`, `jobwatch company`, and the name its
health (`jobwatch health "Globex Health" ...`) and people you know are looked up under. The firm stays on the job as
"via": at the end of the title ("Principal Engineer (via Initech Staffing)"; a title that already says "via" the firm
is left as it is) and as the card's "via Initech Staffing" tag and warning ("ask full-time vs contract"), which the
client's name doesn't get as a Staffing firm. The firm's own
health is no longer the job's. The key (it keeps the firm's name), status, notes, rounds, reminders, calendar
events, pay kept with `comp`, package and follow-ups are never touched; a dated line in the note says what changed
and `--clear` puts the firm back. Naming a different client later keeps the first firm; the same client again changes
nothing. It is for jobs added by hand or from an alert; a job from a watched board gets its company from the board.

## Applications that go quiet

Many applications never get a reply, and their follow-up days pile up in the past. An application with no news
(a stage change or a note) for a few weeks has **gone quiet**: 21 days at `applied`, 14 at `screening`, 10 at
`interviewing`; one still at `applied` counts from the day you applied.

**No reply for 14 days is cold.** An application at `applied` with no news for `cold` days (14) is quiet whatever
its stage days say, and it is never a follow-up to chase: it leaves "Follow up now", the follow-up counts, the
digest, `jobwatch apps --due`, the MCP `due_only` and its Apple Reminder, and sits under **Quiet** on the Applications
page. It is worked out each time, never stored, so there is a way back: a note, a stage change (to screening, say) or
a follow-up day ahead of today puts it back among the live ones at once. A cold application is left alone when:

- you set a follow-up day yourself that is still ahead (that is a decision, not a leftover)
- it is at `screening`, `interviewing` or `offer` (someone replied: those follow the days above)
- it is snoozed (it waits for its day)
- someone you know at that company has been messaged, or added by hand, within the last `cold` days: a person is
  involved, so a referral or a recruiter conversation is not treated as silence

A note of any kind counts as news, an assistant's too, so a note like "no word yet" starts the 14 days again. Set
your own in the watchlist (0 never counts that stage, and `cold: 0` turns the rule off):

```yaml
quiet:
  applied: 21
  screening: 14
  interviewing: 10
  long: 45        # quiet this long, a follow-up due sorts below the fresh ones and is never counted
  cold: 14        # applied, no news for this long, nobody involved: quiet, never a follow-up
```

```
jobwatch quiet                  # each one: days quiet, whether its posting is still up, and what to do next
jobwatch snooze c1 --days 7     # push the follow-up out, keeping the stage; noted in its history
jobwatch apps --due             # the fresh follow-ups, then "2 more past their follow-up day, cold or quiet for 45+ days"
```

On an application's card, a follow-up that is due has a **Done** button beside it: it adds a dated line to the note
("Followed up") and asks, in the same spot, when to check in next: **In a week**, **Pick a date…** or **None**.
**Undo** (there, and in the message at the bottom) takes it all back. Following up counts as news, so the days it has
been quiet start again.

An application that is over (rejected or withdrawn) has nothing to follow up, so marking it so, by any route
(`jobwatch mark`, the Applications page, the MCP tools, a status email), clears its next step, follow-up day, the round
and length that went with the step, its reminder and the rounds still ahead (a round dated in the past stays, shown as
not marked done). Its note, done rounds and status history stay, and moving it back brings nothing back. For the ones that
ended before this:

```
jobwatch tidy --dry-run    # what would be cleared, application by application; changes nothing
jobwatch tidy              # clear it; safe to repeat
```

The suggestion is a short check-in to the recruiter or a contact (people you know there are listed, see
[Who you know there](contacts.md#who-you-know-there)), or, when the posting has closed (`jobwatch check` records that) or
it has been quiet for `long` days, "likely closed: mark it rejected or withdrawn". jobwatch only suggests: it
never changes a status. A snooze isn't news, so a snoozed application stays quiet until you hear something. On
the Applications page they sit in the **Quiet** group (folded away, with the cold rule and how many are snoozed in its
heading) with a "Quiet N days" line and no follow-up prompt, and one-click Snooze 7 days, Mark withdrawn, Mark
rejected and Add note; the MCP `list_applications` gives each a `quiet` field and a `group` (needs, waiting, quiet or
closed: the page's groups, which `jobwatch apps` counts too).

## Weekly portal check

Not every company writes when it says no. A Workday candidate home can show an application as "Process Completed"
under Inactive, and MyGreenhouse as "Not selected", while the inbox stays empty. A silent rejection like that keeps
a follow-up day, a next step and a reminder alive here for weeks. Once a week (Monday, say), look in each portal:

```
jobwatch portals                    # the open applications, by the portal that holds each
jobwatch portals --company Initech  # one company's
jobwatch portals --all              # snoozed ones too
jobwatch portals --format json      # the same for a script or an assistant
```

It lists the applications at applied, screening and interviewing, grouped by portal: a Workday tenant (the link is its
candidate home, worked out from the job's own link), MyGreenhouse (one for every company), an iCIMS careers site, and
Lever and Ashby (no applicant account: the posting's link, gone when the opening is closed). Any other job is grouped by
the site its link is on. Under each portal is a line on what to look for, then each application with its company,
title, the requisition id as the portal shows it (a Workday `P748680` or `R0123456`, a Greenhouse job id), the day
applied and how many days ago, its status here and its next step. The oldest come first, since the longest unanswered
is the likeliest to have closed. Cold and quiet ones are in, marked `quiet`; snoozed ones are left out until `--all`.

It reads only what jobwatch keeps: no network, no sign-in, and no password or session is stored or asked for. You open
each link, sign in yourself and compare. For one a portal shows closed, record it with the line printed at the end,
which also clears its next step and follow-up day:

```
jobwatch mark rejected KEY --add-note "Portal shows it closed" --next none --follow-up none
```

## What the rejections have in common

Were the applications turned down without a word from a person screened out by the software? Compare them with the
ones that reached a person:

```
jobwatch rejections                          # groups, numbers and kinds, as text
jobwatch rejections --csv apps.csv           # one row per application, for a spreadsheet
jobwatch rejections --html apps.html         # the same as a page with charts
jobwatch rejections --facts mail-times.yaml  # applied and rejected times read from your mail
jobwatch rejections --scorer agy:MODEL       # compare only resume scores one model gave
jobwatch rejections --unscored               # applications with a built resume and no resume score
```

Each application lands in one group: rejected unseen (no screen or interview recorded), rejected after reaching a
person, talking, waiting, or other. For the rejected unseen, the ones that reached a person and the open ones, it gives
the median and spread of the keyword coverage of the resume that was sent, the fit score, the resume score and the
posting's age when you applied, with a permutation test of rejected unseen against reached, and how many lack each
number and why. Then, for each kind (applicant tracking system, referral or cold, board, staffing firm, level, domain,
pay posted against your target, remote or office, cover letter, whose headline the resume carried, posting taken down,
a requirement question answered No), how many of those decided reached a person, with Fisher's exact test against the
rest and a count of how many such tests would pass by chance. Small groups are flagged, not tested.

It reads only what jobwatch keeps and changes nothing. `--skip KEY` leaves an application's package folder unopened.
Score the missing resumes first with `jobwatch resume-score --missing --backend agy:MODEL $(jobwatch rejections
--unscored)`; `--missing` never replaces a score already there. Activity marks those rows **Backfill** (past
applications scored for analysis; nothing is reopened), and a resume you sent that today's fact checks no longer pass is
skipped, in one row for the whole batch, rather than shown as a failure.

## Insights

The Insights tab turns the same rows into a page: applications sent, heard back, reached a person, rejected unseen, still
open and the median days to a rejection; where they went, a flow from applied to offer with a branch for each way out
(rejected unseen, still open, rejected after a screen or interviews, withdrew, still in progress), its dots moving
along the branches (hover a step or branch to see which applications are in it, newest first, and click for them all);
**where jobs went**, a second flow under it for every job on file: ingested, filtered out or passed your filters, a fit
band (or not scored yet), and what became of it (applied, queued, skipped, closed before action, still open), with the
same hover and a click that lists the newest jobs behind a stage; applications per week, the share that reached
a person and the days to a rejection by month applied; the ones that reached a person and the ones rejected unseen side
by side (keyword coverage, fit, resume score, posting age); and one card per kind. Click any number, bar or dot for the
applications behind it. The date bar under the header counts the applications sent this week, in the last 30 or 90
days, this year, at any time, or between two days of your own, and its **CSV** button downloads those.

Reading **Who leads, week by week** (the race, under Trends): every bar is a *running total*, everything so far from
the first week through the week shown, never that week's own count (a bar's tooltip gives both: "Google: 6 so far", "1
this week"). Count picks applications sent or the ones that reached a person; By picks board or source, kind of work or
company; Top picks how many bars to show (5, 8, 12 or 20). Everything outside those bars is combined in one striped
**Others** bar, always the last row, so the bars and Others add up to the whole; hover it for the groups in it, newest
first. The bars and Others share one strictly proportional scale; if Others outweighs every named bar, the caption
suggests a larger Top.

Reading **Where jobs went**: widths are strictly to scale, and a stage with anyone in it is never thinner than 3 px so
a small one stays visible. Everything ingested dwarfs what you applied to, so **Zoom into scored and later** draws the
same flow starting from the scored jobs. It uses today's filters: a job is *filtered out* if it fails them now and was
never scored or acted on, while a job you queued, skipped, snoozed or applied to, or that has a score, counts as having
passed. It counts the jobs still on file (`jobwatch prune` and `discard` remove old ones), and it ignores the date bar,
which is about applications. *Closed before action* is a job whose posting was taken down while you had done nothing
with it.

```
jobwatch insights                          # the tab as text
jobwatch insights --from 2026-09-01        # applied from that day (--to for an end)
jobwatch insights --check                  # work out the missing keyword checks first (on this computer, free)
jobwatch insights --csv apps.csv           # one row per application
jobwatch insights --format json            # everything the tab draws
```

"What this suggests" comes from fixed rules, not a model. A group needs 8 decided (reached a person or rejected unseen),
and so do the rest, before it is compared; smaller ones say "too few to say". A difference is called out only when it
holds after allowing for every comparison made (Holm's method); one that doesn't is at most "worth watching". Resume
scores from different scorers are never mixed: the tab compares one scorer's, and lets you pick which. Rejections marked
on a day with 5 or more marked at once (a catch-up) are left out of every timing figure, since that day says nothing of
when the answer came. The keyword checks the button works out are kept in `keyword-coverage.json` beside the store; fit
and resume scores come only from a model you run yourself.

## Follow-up and thank-you drafts

When the follow-up day comes, or after an interview, jobwatch drafts the email from a few things it already keeps for
the job: the company, the job title, its stage and round, the day you applied, the note's dated lines, and the first
name of the person to greet. That name comes from the next step or the note, after "call with", "interviewer:",
"met", "recruiter", "hiring manager", "HM", or a verb like "nudge", "ask", "ping", "email", "message", "contact" or
"reach out to" ("optionally nudge Dana Whitfield once" greets Dana), or from `--interviewer`, which wins:

```
jobwatch followup c1                                  # a follow-up on the application
jobwatch followup c1 --thanks --interviewer "Dana Lee"   # a thank-you after the call; --interviewer can repeat
```

It prints the draft and sends and saves nothing: you read it and send it yourself. Claude (`claude-haiku-5-5`) writes
it from that allowlist only, with the API key from your environment or macOS keychain as the chat uses it. A note
line about pay or compensation, your employer or leaving it, immigration, health, or one holding an email address,
phone number, link or ID number is left out whole, and so are the next step, the resume, the form answers, the cover
letter and your stories: none of it is sent. With no key, or when the call fails, the local model writes the draft
from the very same lines, and the card and the command say which one wrote it ("Written by Claude", "Written by agy"
or "Written by local model"). A line naming your current employer (`employer:` in the watchlist) or a word of
`reply: {deny: [...]}` stays home too. To keep drafts on this computer always, set `reply: {followup: local}`.

With [`llm.order`](chat.md#one-order-of-ais-llmorder) set, it decides instead: the draft is written from every note
line, with only what the order never sends taken out, and the draft says who wrote it. Contact notes follow it too,
and then read your resume and the posting's start.

While fit scores run on [an API credit that ends](fit-scores.md), Claude
writes these drafts only while that credit is open and under its caps, and their cost goes in its ledger.

**agy as a second writer (off unless you ask).** With `reply: {followup_agy: true}`, when Claude can't write a draft
(no key, the credit over or at a cap, a call that fails) Google's Antigravity CLI (`agy`) writes it before the local
model does. It is given exactly the text Claude is given, the same allowlist and nothing more, and contact notes work
the same way. Each call runs in an empty folder, with its sandbox on and every tool denied for that call (commands,
reading and writing files, the web, MCP), without changing your agy settings; `python scripts/agy_isolation.py` checks
this on your machine with a made-up code word. A failure or a 90-second timeout leaves the draft to the local model.
`reply: {followup_agy_model: ...}` names its model; left out, it is agy's scoring model, else
`claude-sonnet-5-5-medium`. What agy keeps or trains on is up to your Antigravity account's own settings, so read
those before turning it on. **Settings > AI & fit scores > Which model writes what** shows the order in force.
Under the draft, warnings list what to check: a figure the tracker doesn't hold, a stock opener ("hope this finds you
well"), an exclamation mark, a word about pay, a greeting without the named person, or a thank-you for an
application with no interview on record. A job that isn't applied to yet, or has ended, has no one to write to.

On the Applications page each open application has a **Draft follow-up** button (a thank-you for one in a
screening or interviewing stage) with the subject, an editable body, a Copy button and the same warnings. The MCP
`draft_followup` tool gives the same draft to your agent.

## The morning digest

After the first scheduled check of the day (`fetch_every`, say 8am), a macOS notification names the best new
matches: "jobwatch: 4 new matches" with up to three roles, each with its fit score (or pay when it isn't scored yet).
Clicking it opens a digest page with the same list, a few more roles and a link to Today. The roles are the ones
Today shows for your filters (title, place, pay floor, age, minimum fit), still new or shown, not a copy of a job
you applied to, and first seen since the last digest. With nothing new there is no notification: a quiet morning
stays quiet. The scheduled digest waits (up to ten minutes) for the background scorer, so fits are in.

```
jobwatch digest --notify              # tell you the new matches now, and save the digest page
jobwatch digest --notify --dry-run    # print what it would say; show nothing, save nothing
```

```yaml
morning:
  notify: on     # off: no scheduled digest (the command still works)
  top: 3         # matches the notification names (1 to 10)
```

It needs no account or password. A click opens the page when `terminal-notifier` is installed (`brew install
terminal-notifier`); without it the notification shows the same text through macOS's own, which can't open anything.
The page is at `http://jobwatch.localhost:8765/digest/<secret>` (the secret is kept in the state file, as the
calendar feed's is) and shows the latest digest; the Activity tab records each one.

## Closed postings

A posting you cared about that gets taken down used to show only a gray "posting closed" chip. Now jobwatch keeps a
**notice** for each application (in any open stage) or queued job whose posting closed in the last two weeks, and
tells you in three places. Jobs on Today that you never acted on get none.

- **The card** says when: "posting closed Nov 17", and an amber **closed Nov 17** badge until you clear it (click it).
- **The Closed postings strip** at the top of Applications lists the notices you haven't cleared, applications
  first, each linking to its card, with a status chip, a small **live** marker on a screening or interviewing
  application (a closed posting there isn't a loss) and **Got it** / **Got it, all**. Clearing a notice only hides it:
  nothing is removed or changed in your applications. Beside **Got it**, an application that is only applied has
  **Closed by company** (and, in the header, **Closed by company, all applied**): it sets the status to *Closed by
  company*, an ended status like rejected and withdrawn that leaves the live lists and shows in the status chips, with
  the dated note "Posting closed Nov 17: closed by company". A queued job has **Skip** (status skipped, note "Posting
  closed Nov 17: skipped"). Each asks "Mark this application Closed by company? You can change the status back."
  inline first, then offers **Undo** for 8 seconds (status, note and notice all come back). Screening, interviewing
  and offer rows get no such button: a closed posting there usually only means they stopped advertising it.
- **A popup** on your Mac, once a day, through `jobwatch notify-closed`: "jobwatch: 2 postings closed" and up to three
  `Company: Title` lines, applications first, then "+N more". It first runs the daily posting check (a posting checked
  in the last 12 hours isn't checked again), looks at each posting once more, then tells each notice once.

A posting counts as closed only on positive evidence: a 404 or 410 at its link, a short page that says so ("this
position has been filled", "job not found", "no longer available"), an end date in its markup that has passed, or its
absence from a board's own listing that loaded and had jobs. A maintenance or "try again later" page, a challenge
page, a 403, 429 or 5xx, a redirect to the site's home page, or a board that lists no jobs at all says nothing: the
check calls the posting *unknown* and marks and notices nothing. Even a closed posting becomes a notice only after a
second look at least six hours after the first, and the popup looks a third time just before it speaks, so a one-off
blip never notifies. Until that second look a posting found closed once shows an amber **checking** badge (not the
red **closed 21 Nov**), keeps its Apply and Queue buttons, and has no "The posting is closed." verdict; once confirmed
a closed queued job also offers **Skip** (an inline question, then Undo for 8 seconds) beside Remove (its tooltip says "Remove from queue"). A
company's page folds its skipped jobs and closed postings into one dimmed **Closed (N)** group under the live cards:
click it to open, and the page remembers it. The
Queue, Today, company pages, Details, `jobwatch list` and the MCP tools all read the same state. A board that lists
only the roles matching your watchlist (Workday, a careers site's sitemap) never closes a job you follow by leaving
it out of a listing: only that job's own page can. `jobwatch notify-closed --recheck` looks again at every job marked closed now and reopens the
ones that are open or can't be told.

A posting you never acted on that is still **checking** (it may have closed) is counted neither as open nor as a good
fit: the Referrals card says "2 may have closed, checking" in a small muted line that opens them on the dialog's
**May have closed** tab, a company's page lists them in a folded **May have closed, checking (N)** group, and
`jobwatch company` counts them apart. A job you queued, applied to or are interviewing for is listed and counted as
before. The "checking" never lasts for good:

- A board read in full settles it: a later read (six hours or more on) that still leaves it out confirms it closed
  (*gone from its board's listing*); one that lists it again opens it again. A careers site with more roles in its
  sitemap than jobwatch reads (1,000) still counts the rest as listed, so they are never marked.
- The daily posting check also looks at a job on Today that is stuck on checking. A page that refuses jobwatch (a 403,
  as some big careers sites send to robots) can't prove anything, so once its mark is three days old the posting is
  closed (*listing gone, page unreachable*). The board listing it again, or `notify-closed --recheck` finding its
  page up, reopens it.

`jobwatch show` and the job's Details say how a closing was confirmed: *its page says so*, *gone from its board's
listing* or *listing gone, page unreachable*.

```
jobwatch notify-closed --dry-run      # print what the popup would say; check nothing, tell no one
jobwatch notify-closed --test         # pop up a sample
jobwatch notify-closed --install      # run it daily at 9:00 through launchd (io.github.jobwatch.notify-closed)
jobwatch notify-closed --uninstall    # stop the daily job
jobwatch notify-closed --recheck      # look again at every job marked closed; reopen the unproven
jobwatch notify-closed --clear        # clear every notice, as "Got it, all" does (--dismiss works too)
```

The popup uses `osascript` (nothing to install); the first time, macOS may ask to allow notifications from Script
Editor. The daily job's log is `~/Library/Logs/jobwatch-notify-closed.log`.

Every company on Workday has its own careers site with its own sign-in, so after a few applications it's hard
to remember where each one lives. For a Workday application, `jobwatch show`, `jobwatch applications` and
the job's **Details** link that company's candidate page (`.../userHome`), where you sign in to see its
status. jobwatch keeps only the link, never a login or password: your password manager saves each company's
login under that company's own address. For one you added by hand whose posting has since come down, give
it the company's careers site (`jobwatch mark <key> --url https://acme.wd1.myworkdayjobs.com/Careers`)
and the page link follows.

## On your calendar

Follow-up days and interviews can show up in Apple Calendar, Google Calendar, Outlook or any other calendar
app, without giving jobwatch access to it: jobwatch writes an iCalendar (`.ics`) feed, and your calendar app
reads it.

```
jobwatch calendar -o jobwatch.ics   # import this file (or print it to stdout without -o)
```

Every open application's follow-up day is an all-day event, "Follow up: Acme Robotics — Staff Engineer", with
the next step, a link to the posting and the application's jobwatch key in its description. When the next step
names an interview or call with a date and a time, that is a timed event too: `Panel interview Tue 3/10 10:00
AM ET`, `call Wed 3/11 2:15-3:00 PM ET`, `intro call 2026-03-12T09:30:00-07:00`. Times can be in ET, PT, CT, MT
(daylight saving applied), EST, EDT, CST, CDT, MST, MDT, PST, PDT, UTC or GMT, and without a zone they stay the
same clock time wherever you are. An event with no end time lasts the length you gave (`--length`), else the one the
text states (`30min Video Interview`, `1 hour`, `45 minutes`), else 30 minutes for a recruiter screen or an informal
chat and an hour for any other kind. When the text isn't clear (no time, a bare
`10:00` with no am/pm, two days to choose from like `10/15 or 10/16 at 10 AM`, a weekday that isn't that date's)
there is no timed event, only the follow-up. The first date is the meeting's day: a date after its time ("moved
from 12/7", "prep starts 12/1") is a note, never the day.
Rejected, withdrawn and closed-by-company applications are left out. Each event keeps the same id, so importing the file again, or
a subscription refreshing, updates events instead of adding copies.

To subscribe instead of importing, press **Add to calendar** in the Applications tab of `jobwatch ui`. It opens
`http://127.0.0.1:<port>/calendar/<secret>.ics` in your calendar app (as a `webcal://` link), which refreshes it
by itself. The secret is made once, kept in the state file, and is what lets your calendar app in (it can't send
the page's token); the address works only on this computer, and nobody else can read the feed. The calendar app
needs jobwatch to be running (`jobwatch service install` keeps it so) to refresh.

For a reminder before interviews and calls (not follow-up days), set the minutes in the watchlist:

```yaml
calendar:
  remind: 30    # 0 (the default): no reminder
```

## Suggesting interview times

**Suggest times** by an application's Interview rounds offers six free times over the next week (weekdays, a
morning and an afternoon a day, clear of your other rounds by 15 minutes) in the recruiter's time zone, with yours
beside each when they differ. Pick their zone (Eastern, Central, Mountain, Pacific) and the length, edit the text,
and press **Copy for my reply** to paste it into your answer. You send the reply yourself. The MCP tool
`suggest_times` does the same for the assistant, which can then draft the reply for you to send.

When you set a round's day and time (on the page or with `set_round`), jobwatch checks it against your other rounds
and your calendar, and shows any clash under the rounds.

Your own hours (the times you can meet, in your time zone) go in the watchlist:

```yaml
calendar:
  hours: "09:00-17:00"
```

To also avoid what's on your own calendar, give jobwatch its private iCal address (Google Calendar: Settings >
your calendar > Secret address in iCal format; Apple and Outlook have one too), and install the calendar extra
(`pip install 'jobwatch[calendar]'`). The address is a secret: on a Mac it goes in the Keychain,

```
security add-generic-password -s jobwatch-calendar -a "$USER" -w
```

and elsewhere in the `JOBWATCH_CALENDAR_ICS` environment variable. jobwatch reads only when you're busy (never
titles), handles repeating events and time zones, and never logs, shows or sends the address to a model.

## Follow-ups in Apple Reminders

On a Mac, jobwatch can keep each follow-up day in the Reminders app. It is off until you ask, in the watchlist:

```yaml
follow_ups: reminders    # off (the default), reminders or reminders-all; macOS only
```

An application then gets one reminder, "Follow up: Initech — Platform Engineer", due its follow-up day at 9:00 with an
alert, but only when there is something to do: its stage is live (screening, interviewing, offer; snoozed or not), or
it is applied and its next step (`jobwatch mark --next`, the Applications page, the MCP `mark_job`) is an action, not a
wait. A next step counts as waiting when it starts with wait, waiting, await, awaiting, passive, "no action" or
none, or says "hear back", "no action" or "passive" anywhere; "Wait for the recruiter" gets no reminder, "Follow up if no
reply" does. A snoozed applied one, or one with no next step, gets none. `follow_ups: reminders-all` makes one for every open application with a day, snoozed
ones too. The notes hold the next step, the posting's link and a line `jobwatch:<key>`, which is how jobwatch finds it
again. When the day changes (the `--follow-up` of `jobwatch mark`, `jobwatch snooze`, the Applications page, the MCP
`mark_job`) the reminder moves; when the day is cleared, the application is closed, snoozed or loses its next step, the
reminder is deleted. A reminder you complete yourself stays completed for that day. jobwatch never touches a reminder
without its `jobwatch:<key>` line.

```
jobwatch reminders sync    # make Reminders match every follow-up now (also done when `jobwatch ui` starts); safe to repeat
jobwatch reminders sync --dry-run    # only read: list what a sync would create, update and delete
```

With full access to Reminders (System Settings > Privacy & Security > Reminders) for whatever runs jobwatch, it reads
and writes them through EventKit, in about a second. Without it jobwatch goes through the Reminders app's scripting,
which can take minutes with a few hundred reminders, long enough that a change from `jobwatch mark` gives up; a sync
says so when that is the way it went. Only one jobwatch writes Reminders at a time (the page, the command line and the
MCP server take turns), and one that is surplus, a second copy of an application's open reminder, is deleted.

With this on, each application on the Applications page has a bell: it asks for a title (starting with the company),
a day and time and an optional note, and adds a one-off reminder with the posting's link. A sync leaves those alone.

Without that access, the first time macOS asks whether to let your terminal (or the app running jobwatch) control
Reminders. If you said no, turn it on under System Settings > Privacy & Security > Automation. A failure never stops
what you were doing: jobwatch prints one line saying so, once.

## Interviews

The **Interviews** tab in `jobwatch ui` lists the interviews and calls coming up: today's first (the tab shows
how many), then the next two weeks, soonest first. It reads them from next steps the same way the calendar feed
does, so `Interview with Sam Tue 3/10 2:00 PM ET` is on it. A next step that names a meeting with no time it can
read ("onsite loop, recruiter to schedule") is listed as not scheduled yet while its follow-up day is ahead, once
the application is past applied. Under these, **Waiting to hear back** lists every other application in screening or
interviewing, with its pay, next step and follow-up date (the follow-up chip warms as the day nears and turns red once
it has passed). Clicking a card opens everything about that application: the interview's time,
the whole note, what you sent, the people you know there, the posting, and your prep sheets.

A card's badge says the kind of round: the next step's, else that of the round booked for the day. Its pay is the
posting's; without one, what a recruiter told you; without that, an estimate marked **est.** (hover it to see what it
was estimated from; it is never saved); and with nothing to go on, **pay not posted**. The Applications cards and
table and the Details dialog show pay the same way.

Prep sheets you write yourself can be linked too. Put them in one folder and name each one for its company
(`acme-onsite.html`, `acme-recruiter-screen.html`), then point the watchlist at the folder:

```yaml
prep:
  sheets: prep    # next to the watchlist, or a full path
```

Each interview shows one sheet as a "Start here" chip titled with the sheet's own `<title>`: the sheet written for
**that round** (see [Which sheet a round opens](#which-sheet-a-round-opens)), so name it for the round and the
interviewer: "Acme: hiring manager call with Sam, 3/10". Companion pages are never the
chip: a page says what it is in `<meta name="jobwatch-prep-role" content="...">`, with `module` (one drill clip's
page), `playlist` and `rehearse` (the practice page `jobwatch rehearse` writes) kept off it, and a plain sheet
carrying no marker. Link the playlist and the practice page from the sheet itself. A sheet opens in a new tab from that folder, so the stylesheet, images and
[drill video](interview-prep.md#drill-video) beside it show as they do from disk (a video can be skipped through). The page
serves the folder at an address with a secret in it, like the calendar feed, only to this computer, and
sandboxed: a sheet can't run scripts.

### Which sheet a round opens

jobwatch never writes your own sheets, so moving a round up (a new interview, a later stage) only changes which of the
sheets in the folder is picked. The Interviews card's chip, the **Details** dialog, the **Prep** field on the
Applications card and each round's **Prep sheet** button all pick the same way. A round's sheet is:

1. the one whose file name or `<title>` has the round's date (`12/7`, `Dec 7`, `December 7th`, `7 Dec` or
   `2026-12-07`; a year, when the title gives one, has to be the round's), or among several of that date, the one that
   names who the round is with;
2. with none dated for it, the one that names who the round is with (the names in the round's "with"; the roles in
   parentheses and someone only coordinating don't count);
3. else, for the round ahead: the one your next step names by file name, the one whose title or file name says the
   round's kind ("system design", "hiring manager", "VP", "CoderPad"), the one your note names, or the only sheet left
   that isn't another round's.

A sheet is another round's, and never the chip, when it is dated for another day, when it says another kind of round,
when it names the people of an earlier round and none of this one's, or when it hasn't been changed since an earlier
round ended and nothing in it points at this one. (Naming it in the next step, `Prep sheet: prep/acme-hm.html`,
overrides all of these but the date.) The other rounds' sheets sit in an **Earlier sheets** menu beside the chip.

With no sheet for the round ahead, the card says **No prep sheet for this round yet**, with the file name and title
that would link one and a **Build one from the posting** button (the built-in [prep sheet](interview-prep.md)). When
several sheets could be the round's and nothing tells them apart, it offers a **Choose a sheet** menu instead, so
nothing is guessed. Hover the chip to see why that sheet was picked. A done round shows its own sheet when its date or
interviewer matches, and a later one when it is also the only sheet of its kind. `jobwatch rounds KEY` says which
sheet each round ahead gets. With no round ahead, **Details** and the card show the application's main sheet: the one
its note or next step names (`Prep sheet: prep/acme-hm-sam.html`; the last labelled one wins, else the first named),
else the company's newest that doesn't name another posting's number.

## Interview rounds

Every application can show the rounds of its interview process as a timeline: open **Details** and look for
**Interview rounds**, or open an application on the **Company** tab and press **Timeline**. A new application has none,
and the section says so: add the first round when you have an interview, or set a next step.

The timeline reads from the top, oldest first:

- **Done** rounds have a filled check, the day, the kind of round (a colour and an icon for each), who you met, how it
  went, and a note.
- The **next** round is the highlighted one: the day, the time and how long, how far off it is ("in 3 days"), who, where
  (Teams, Zoom, phone), the words of your next step, and a link to your prep sheet.
- A round whose time has passed but has no outcome yet says so and asks "How did it go?".
- The last, dashed node is always "Later rounds: not scheduled yet". jobwatch never makes up rounds you haven't
  been given. When a posting says how many rounds it has ("a four-round interview process"), that shows as a quiet hint,
  "typical, not confirmed".

#### The round dots

On the Applications and Company tabs each application gets a pill of dots, one for each round. Rest the pointer on
it, or reach it with Tab, and a bubble says the rounds in words, such as `2 done · next: round 3` (the table, the
Company tab and the Details dialog add the next round's kind and day); on a dot, the bubble also gives that round's
kind, date and state. A screen reader hears the same. Click the pill to open the application's details (on the Company
tab, its timeline). Each dot differs in colour and in shape:

- **done**: a solid green disc with a check
- **next, booked**: a bold ring that pulses (it stays still under "reduce motion")
- **time passed, no outcome recorded**: an amber diamond with a "?"
- **booked for later**: a thin ring
- **not scheduled** (no day yet, and the "later rounds" dot): a grey dashed circle

`jobwatch rounds` in a terminal prints the one-line form, `Round 3 of ? · next: Panel Mon Nov 30`.

When you are told a round is the last one, flag it: `jobwatch rounds KEY --edit 3 --final` (or `--add panel --final`,
`mark KEY --next ... --round panel --final` for the round the next step makes, or `final` on the `set_round` tool).
The number of rounds is then known, so the pill's bubble reads `2 done · next: round 3, final`, the last dot holds a flag (in
its round's colour: it turns green only once held) and no dashed "later" dot follows, the card's Next event shows a **Final round** badge and the timeline drops its "Later rounds"
node. `--no-final` takes the flag off. A flag never comes from the words of a note or a next step. If a round comes
after the one flagged final, jobwatch can't tell how many there are and says `of ?` again.

**Add round** opens a short form: the kind (hover a kind to read what it is), the date and time, how long, who, where,
how it went, and a note. Enter saves and Esc cancels. **Open** on a round shows all of it in a large dialog, where you can
edit it, mark it done with how it went, or delete it. Esc closes that dialog first and then the Details dialog under it.
Kinds are the same ones `--round` takes: recruiter screen, coding assignment (a take-home project or a timed online test such as CodeSignal or HackerRank:
not a live interview), hiring manager, tech interview, system design, panel or
onsite loop, VP or exec round, HR round, informal chat and offer call; "other" is an interview that says no more.

You rarely have to type a round. When you set a next step with a date and a time (`jobwatch mark KEY --next "Panel with
Dana Lee Mon 11/30 12:00 PM ET" --round panel`), it is kept as a scheduled round, and once its time has passed and the
next step is replaced, the round becomes done. A round that comes from the next step is moved by changing the step;
its kind and length can be edited in the dialog. Its length is the one you gave (`--length 30m`), else one the step
states (`30min Video Interview`, `1 hour`), else the kind's default: 30 minutes for a recruiter screen or an informal
chat, an hour for the others. Fix one that is off with `jobwatch rounds KEY --edit 2 --length 30`.

```
jobwatch rounds KEY                                          # list the rounds
jobwatch rounds KEY --add panel --date +4 --time 2pm --length 1h --with "Dana Lee" --mode Zoom
jobwatch rounds KEY --add recruiter_screen --date 2026-11-10 --done --outcome "Went well"
jobwatch rounds KEY --done 2 --outcome "Went well"           # round 2 happened
jobwatch rounds KEY --edit 2 --kind technical --note "Live coding"
jobwatch rounds KEY --delete 2
```

A round with a day, added (or moved) while it is the application's next one, also fixes a next step that only says
you are waiting ("Wait for a time", "Waiting to hear back"): the step becomes a line built from the round, such as
"Coding interview Tue 12/22 3:30-5:00 PM". The model you set under AI reads the step to tell a waiting line from
words you wrote, which are never replaced; when no model answers and the step isn't plainly a waiting line, the
command prints the new line and the page asks "Update the next step too?". The same goes for the `set_round` tool and
the round form on the page.

### An interviewer's profile link

Each name under **With** on an application's card opens that person on LinkedIn. When jobwatch doesn't know their
profile, the link is a people search for the name and company. Save the profile once and the name opens it:

```
jobwatch rounds KEY --profile "Dana Lee=linkedin.com/in/dana-lee"   # repeat --profile for several people
jobwatch rounds KEY --profile "Dana Lee="                           # forget it
```

Only the link is kept, for that name at the application's company (so every application there uses it). It does not
make them a contact: they never show on Referrals, in "You know" lines or as someone to ask for a referral. Use the
name as the round's `--with` spells it; jobwatch says so when no round of the application names them. It also works
beside `--add` or `--edit` in one command. Someone you could ask for a referral is [added as a
contact](contacts.md#people-who-arent-on-linkedin) instead, and their `--url` links the card too.

### Who's interviewing you

A round booked as a hiring-manager interview can turn out to be with someone from Talent Acquisition: a recruiter
screen, with very different prep. So for each person a round names (`--with`, the round form, or the next step it came
from), jobwatch works out what they do: their title and team, and whether that makes them a **recruiter**, a **hiring
manager**, a **peer** or an **executive**. The Details dialog shows it in a small card under the rounds, `jobwatch
rounds KEY` prints a "Who's interviewing you" line for each, the prep sheet has the same section, and `get_rounds`
returns it as `interviewers`.

Where it looks, in this order:

1. **The invite and your notes**: who each round is with ("Dana Lee (VP Engineering)"), the rounds' notes, the next
   step and the application's notes near the name (a signature under it, "Dana Lee, Engineering Manager", "our
   recruiter Dana"). The model you set under AI reads them, once for the whole text (cached by a hash of the text, so it
   is asked again only when the text changes), and must quote the words that say each role; until it has, or when no
   model answers, a short list of job words reads them, and the card says "guessed from its words". A round's own name
   ("hiring manager interview with...") never counts as what the person does. Paste an invite that isn't in your notes
   with **Paste the invite** on the card, or `jobwatch rounds KEY --invite -` (reads standard input); the text isn't kept.
2. **Their LinkedIn profile**, read in your own browser: open it and press **Read this profile** in the extension's side
   panel (Interviews). jobwatch never opens LinkedIn itself. Their current title is kept for every open application
   whose rounds name them (or whose saved profile link is theirs), and a profile read on purpose outranks the invite.
3. **A web search**, only when you turn on Settings → People → **Who's interviewing you** (`prep:
   interviewer_search: true`). Off by default: the person's name and the company go to Anthropic, whose Claude searches
   the web for them. It needs a Claude API key, runs once a person, and counts against the credit caps.

Only the title, team, kind, where it came from and when are kept, never the text it was read from.

jobwatch never changes a round's kind on its own. When the people on a round still to come make it another kind, the
card asks ("Dana Lee looks like a recruiter, not a hiring manager: change the round to Recruiter screen?"):
**Change** makes it so, with an Undo, and **Keep it** keeps the round as it is and doesn't ask again. Only rounds named
by who is in them are offered a change (recruiter screen, hiring manager, executive, HR, informal or other), never a
technical, system design, panel, coding or offer round. In a terminal, the line ends with the command that changes it
(`jobwatch rounds KEY --edit 3 --kind recruiter_screen`).

### Rounds from your notes

A round you schedule is kept as your next step changes. For rounds that were never recorded, jobwatch can read your
notes **when you ask**: it never offers them on its own. It reads the dated History lines for a round
that was held ("2026-11-12: Recruiter screen with Dana Lee done, went well") and skips lines about setting one up. A line
that records a message (a thank-you, a follow-up, an email or text, "sent to the panel") is not a round, and neither is
one that points back at a round you already have ("spoke with Dana after the panel"), or passes on how it went ("Dana
wrote that the design interview went well" adds no second one). A line that says you did or handed in a CodeSignal,
HackerRank, coding assessment or assignment, take-home or online assessment is proposed as a **coding assignment**; one
that only names it, or says it was sent, is due, is awaited or is being put off, is not. A sentence that only lists
rounds with their days ("Intro call with Dana 11/02, HM round 11/09") gives each. It only proposes: **From notes** in
an application's Details dialog lists what its notes add, and nothing is written until you press **Add**. Each added
round is tagged "inferred from your notes" until you edit it. A round you delete is never proposed again.

One meeting is not counted twice. A round already recorded on another application at the same company (same day, the
same person, a first name counting for the full one) is not proposed. One that only may be counted already starts
unticked and says why: another application at the company has a round that day or gives the same call in its notes,
this application already has a done recruiter screen, hiring manager or offer call, or the day is before you applied
and you have another application there. From a terminal:

```
jobwatch rounds --backfill                          # what it would add, for every application; writes nothing
jobwatch rounds --backfill --apply --only KEY...    # write them for these applications only
jobwatch rounds --backfill --apply --unsure --only KEY...  # ... also the ones that may be counted already
jobwatch rounds --recheck                           # rounds from notes no longer said, or counted twice
jobwatch rounds --recheck --all                     # every round written from notes, to look through; both only read
```

The `get_rounds` and `set_round` [MCP tools](mcp.md) read and change the same rounds, and `list_applications` carries
each application's chip.

### Who interviewed, then said no

```
jobwatch applications --status rejected --status withdrawn --reached interview   # who got to an interview, then ended
jobwatch applications --status rejected --stage technical                        # whose furthest round was technical
jobwatch applications --stage none --count                                       # how many ended with nothing recorded
```

Each line is one application, the latest ending first: when it ended, how, the furthest stage, how many rounds were
held, the company and role, and in brackets what says so:

```
11/24    rejected  Tech interview          3 rounds   Initech: Staff Engineer  [screening 11/12; rounds done: recruiter screen 11/12, hiring manager 11/18, tech interview 11/20]
11/19    withdrawn Unknown stage           no rounds  Umbrella: Platform Engineer  [screening 11/12]
```

`--status` (repeatable) picks the statuses; `--reached interview` keeps those with evidence of an interview;
`--stage` keeps one furthest stage: a round kind (`recruiter_screen`, `coding_assessment`, `hiring_manager`, `technical`, `system_design`,
`panel`, `hr`, `executive`, `offer_call`, `informal`), `other` (a round of no kind), `unknown` or `none`. Alone,
`--reached` and `--stage` look at the ended applications (rejected, withdrawn, closed). `--count` prints only how many,
`--by-stage` how many are at each furthest stage (the page's second row of pills) and `--width 160` cuts each line. Without them, `--status rejected` lists every rejected application, with "no interview
recorded" where there is no evidence.

Nothing is guessed. An application got to an interview stage when one of these is on record, and each is shown as
evidence:

- a status of **screening**, **interviewing** or **offer** (jobwatch keeps every status change from the day this was
  added; an application from before has only the status it was at then);
- an interview **round marked done**;
- a round with a day that was **never marked done** ("scheduled 11/18, not marked done"), which may not have been held;
- a dated History line that says a round was held ("notes say held: Recruiter screen 11/9"; the same lines
  `jobwatch rounds --backfill` proposes, never written by this).

The **furthest stage** is the latest kind of round among the rounds done and the ones the notes say were held, in the
order of a process: informal chat, recruiter screen, coding assignment, hiring manager, tech interview, system design, panel or onsite
loop, HR round, VP or exec round, offer call. A status or a round never marked done says an interview stage was
reached but not how far, so it is **unknown**; no evidence at all is **none** ("No interview yet"), which only says
nothing is recorded. An interview you never recorded can't be found: add its round (`jobwatch rounds KEY --add
recruiter_screen --date 2026-11-10 --done`, or **Timeline** on the card) and it moves to its stage.

On the Applications tab, picking **Rejected** or **Withdrawn** shows a second row of smaller pills under the first:
**Interviewed (any)**, then one for each furthest stage that has applications (with its count, **Coding assignment**
among them), **Unknown stage** and
**No interview yet**. Pick one to list those applications as cards with the evidence ("rounds done: recruiter screen
11/12, tech interview 11/20") and a **Timeline** button; pick it again to clear it.

## Looking up a company

Today only shows new roles on the boards you watch, so a company you added by hand, or one you're already
talking to, isn't there. In the browser, press `/` (or click the search box at the top) on any tab and type a
name: the matching companies come up, and one opens its page. A tab whose own search finds nothing says when
a tracked job at a matching company is elsewhere, with a link to it. On the command line:

```
jobwatch company acme                # a name, part of one, or a domain: acme.com; --format json
jobwatch company acme --all          # also the open roles your filters leave out
jobwatch company acme --status new --status queued   # only jobs in these statuses: every one, none cut
jobwatch company acme --status new --keys            # just their keys, one a line, for scripts
jobwatch company acme --where Denver --where "Fort Collins"   # only jobs placed in either: every one, none cut
jobwatch company acme --title engineer --title analyst   # only jobs whose title holds either word (any case)
jobwatch company acme --where remote --count         # just how many; `jobwatch list --where CO` works across companies
jobwatch company "Acme Tech Group" --staffing        # mark it a staffing firm (--no-staffing: it isn't one)
```

A company you marked (or one jobwatch guesses is a staffing firm) shows a "Staffing firm" line under its name. The
mark is the watchlist's `staffing_firms` list, and `--no-staffing` writes `not_staffing_firms` (see the watchlist
guide): the command prints what it changed and keeps your comments and layout. The name is the company as a card shows it, so what you read is what you type.

It finds the company under any status (new, queued, applied, interviewing, rejected, skipped...), open or
closed postings, and shows each job with its dates, next step, follow-up and note, whether a package was
saved, a duplicate warning, people you know there, and, when its board isn't on your watchlist, what to run
to add it. Open roles you haven't acted on are listed only when your filters pass them (title, text, place,
pay and fit, but not age: an older role still open is worth seeing), and the rest are counted by filter;
"Show them" on the page, or `--all`, lists them too, and Settings → Display → Company page (`display.company:
all`) lists every role each time. Jobs you queued, applied to or skipped are always listed. A long note shows as its latest dated entry, cut to about 200 characters (the page folds it until
clicked); `--format json` and `jobwatch show KEY` have all of it. `--status` (repeat it for more) lists only the jobs
in those statuses, every one of them, closed postings and the roles your filters leave out too; with `--keys` it
prints just their keys, one a line (a company that matches nothing is an error, a status with no jobs prints nothing),
the way to feed `jobwatch mark` or a script. Each job's status line ends with where it is (" · Denver, CO"; two
places, then "+N"). `--where TEXT` (repeat it for any of several) lists only the jobs whose location holds the text as
a whole word in any case (`CO` finds "Boulder, CO", not "Concord"; `remote` finds the remote ones), every one
like `--status`, and combines with it; `--count` prints just how many jobs the view lists. The MCP tool is `get_company` (its `status` is the same).

To find a job by something you wrote or were told rather than by company, search the notes:

```
jobwatch search casey                # which application did recruiter Casey call about?
jobwatch search "$101/hr"            # --format json
```

It looks in every job's note, next step, where it was found (the recruiter or alert), title and company, at any
status, closed postings too, and shows each the way `jobwatch company` does.

## What you sent

Each application keeps what you submitted, as copies:
- the resume and cover letter exactly as uploaded;
- the answers you gave on the form (salary expectation, why this company, notice period...);
- the posting as it read the day you applied.

Tailored resumes get rebuilt and postings change or come down. When a recruiter calls three weeks later,
this is what they're looking at. The chat reads it too, so "prep me for the recruiter call" works from
what you actually told them.

In the browser, open an application's **Details** and drop files into **What you sent**. From the command
line:

```
jobwatch mark applied c1 --attach ~/Downloads/Resume_Initech.pdf
jobwatch attach c1 cover-letter.pdf --answers answers.yaml    # answers.yaml: "Why Initech?: ..." pairs
jobwatch package c1                                         # show it
```

Packages live in `packages/<job>/` next to the state file. Removing a file moves it to `.removed/` there
rather than deleting it.

To reuse what you answered before, search the answers across every package:

```
jobwatch answers "notice period"     # questions with all these words, newest application first; --format json
jobwatch answers                     # each distinct question once, with its latest answer
```

The MCP tool is `find_past_answers`.

A password, passcode, one-time code, security answer, social security, passport or driver's license number, bank
account or routing number, or card number is never saved, and one an
earlier version saved is shown as hidden. To find and delete those (backups made earlier still hold them):

```
jobwatch secret-answers              # jobs and field labels, never a value
jobwatch secret-answers --remove     # delete those fields; add a job's key for that job only
```
