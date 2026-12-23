# The apply queue

[← jobwatch guide](README.md)

**Tutorial: applying** (2½ minutes): the queue, jobs found elsewhere, job-alert emails, status emails, companies
to watch.

https://github.com/user-attachments/assets/43f647a5-7d5c-4b36-8412-30fc31721460

Pick the roles worth a tailored application from the digest and queue them. Work through the queue when
you have time:

```
jobwatch queue c1 aaaa-1111 --note "ask for a referral first"   # add (the posting id is enough)
jobwatch queue                             # what to apply to next, in order, with the reasons
jobwatch show aaaa-1111                    # full posting text: for tailoring a resume
jobwatch mark applied aaaa-1111 --note "referred by a friend"   # after you submit
jobwatch mark skipped greenhouse:acme:102
jobwatch list --status applied
```

Each card on the page suggests queuing or skipping a job, and why, from a few fixed rules (no model call).
The bottom line carries the call; the **Why** row lists what is behind it as one bullet per point, leading with what
the fit rests on (each requirement your resume shows, else the score's summary), with extras such as pay after it.
A reason against, or to ask first, has its own mark. Nothing the bottom line already says is repeated.
Skip wins: the same opening already applied to, two or more applications at that company in the past
week, pay under `pay.floor`, fewer than half the must-haves met, or a job that's on-site only outside your
`filters.locations` ("on-site in Austin, Chicago, not Denver or remote": a board's remote flag over one place is remote
from there, and over several it is when one of them is the whole US, as in "United States; Canada"; over several other
places it reads "marked remote by its board, but listed in Austin, Chicago, not Denver", and a posting that asks for
office time is on-site either way; a posting that says it has no office requirement asks for none). With a fit score
on the card, the bottom line for a place problem says "the place is the stretch, not the fit": the fit is about your
skills, the place is a separate check. A posting that lists no must-haves reads "no must-haves found" (not 0/0), and
its high score is said to rest on nice-to-haves. A job like that at a company in
`filters.nearby_offices` still shows, as "ask first": "Initech has an office near Denver; role is on-site Austin, TX:
ask if the Denver office is an option". On the card, the city (Denver) is a link, opening in a new tab, to that
company's jobs there: the search page of its own job board when the board's type takes a place in its address
(Avature, Amazon, Google, Jibe and Eightfold boards), else a LinkedIn jobs search for the company and the city. Only
the company's name and your city are in the link. `jobwatch advice KEY` prints the link on its own line under the
verdict. Otherwise queue: posted pay (or Levels.fyi's
ask) reaching `pay.target` (only when the fit score is 60 or more: pay alone doesn't make a poor match worth applying
to), a fit score of 75 or more, or someone you know there. A job that was never scored has only its pay to go on, and
that never says "Queue it": the card's bottom line is an amber "Score it first (press Score on the card): the posted
pay goes up to $195K, within your target" (or "Read posting scores it" when the posting text isn't there yet), and
the Queue button stays. When the score comes in, the line is replaced by the real advice. A score made under an
older resume still counts as a score. A rejection for one role
there doesn't count against another. It's only a suggestion: nothing is hidden or marked for it.
`jobwatch advice` counts how often each rule fires across Today's jobs; `jobwatch advice KEY` shows one job's
suggestion and bottom line as its card has them now.

**Apply next.** The queue is in the order to apply, and every place says why: "You know 3 people there; posted
4 days ago; pay above your floor; fit 94". The Queue tab's cards are in that order, each with its number (1, 2, 3 ...)
and its line (a card's meta line already shows the posting's age, so its line leaves it out), and a muted note under
the tab's title ("Ordered by Apply next. Open (i) for the rules.") opens the rules
(**Oldest first** and **Worth it** are still there to switch to); `jobwatch queue` and the MCP tool `list_queued_jobs`
give the same order and the same lines. The Queue tab's "i" (About this tab), the same button as the note's, says the
rules below in the same words. Jobs that are held back or left out say why on their card, and the ones that are not
now come last under their own **Not now** heading.
The days and thresholds come from the code's own constants and your watchlist, and a test keeps this section the same
as what the code says (`python -m jobwatch.applynext` prints it). How recent a contact must be is yours to set:

```yaml
apply_next:
  referral_days: 365   # a contact counts as a referral if you messaged them this recently; 0 counts everyone
```

<!-- apply-next-rules -->
Apply next puts the queue in the order to apply, first one first. Jobs are compared on these rules, in this order: a later rule only matters when the ones before it are equal.

1. Referral. A job where you know someone goes first, so you can ask for a referral before you apply. A person counts only if you messaged them in the past 365 days (someone you added by hand counts from the day you added them). More people first, then the closest tie, then the most recent message. People you have not messaged lately still show on the card, and the line says so, but they do not move the job up.
2. Place. A job in a place that works for you (remote, or one of your places) goes before one that would need an exception. A job that needs an exception is not left out, because you can ask for one: it only goes after the jobs that work, whatever their freshness, pay or fit.
3. Staffing firm. A job from a staffing firm goes after the jobs from other companies that are equal so far, however fresh it is, because the client behind it is not named and you have to ask for it. A staffing firm is a company you marked on its card, with `jobwatch company NAME --staffing` or in the staffing_firms list of your watchlist, or one jobwatch guesses from the posting's wording. The job is flagged "staffing firm: ask the client's name" and is never left out: a staffing firm's job can be a good one. A job whose client you named (`jobwatch client`) ranks the same way and is flagged "via" the firm instead.
4. Freshness. Newer postings first, in bands: up to 3, up to 7, up to 14, up to 30 and up to 60 days old, then older ones. Inside a band the day does not matter, so what comes next decides. A posting with no date counts as 8 to 14 days old, never fresh, and as 31 to 60 days old once jobwatch has known about it for more than 30 days.
5. Pay. The posted pay against your pay floor: pay that starts above it first, then a range that reaches it, then no pay posted, then pay under it. With no floor set, pay does not count.
6. Fit score. The higher fit score first. A job that has not been scored yet comes after the scored ones.
7. Hard gaps. Fewer hard gaps first: a hard gap is a specific tool, skill or credential your resume lacks, which years of experience cannot stand in for.
8. Must-have gaps. Fewer must-haves not fully met first.
9. Posting date, then the job's key. The newer posting first; and when even that is equal, the key, so the order is the same every time.

**Held back, and postings to check**

A weak role at a busy company goes below the other jobs, flagged on its line. A role is weak when it has no fit score yet, a score under 75, or fewer than half its must-haves met. A company is busy when this role is scattered from every application you have in progress there (a different kind of work, or 2 or more levels apart: a related role within a level of one is no concern, and roles you only queued never count), when you applied to 2 roles there in the past 7 days and this one is scattered from them, or when you have been turned down 2 times after a screen or interview in the past 6 months (unless you are in talks there now). A strong fit at a busy company is only flagged, not moved down. Rejections with no call on record never move a job down: 2 or more only add "find a referral first", and older ones don't count.

A posting that may have closed, or one more than 60 days old that is not known to be open, goes last of all and says "check it is still open". An old posting is known to be open when its company's board is watched, was read in the past 3 days and still listed it: it is ranked by the rules above, its age one of its reasons, with no flag. One you added by hand, found in an alert, or from a board you do not watch, or last seen on an older read, is not known to be open.

**Not now**

These jobs are left out of the order and listed last, each with its reason: a posting that is closed; a job you already applied to; the same opening as one you already applied to, skipped or queued earlier (the one queued first stays in the order); a job whose note says it is out of the queue or on hold; a job at a company that limits applications (`jobwatch limit set`) when every one its window allows is used, rejected and withdrawn ones included, until the day the next one opens; a job at a company where an application you sent in the past 30 days is still open with no answer (it waits for that answer; an older one that never answered, or a rejection there, leaves the job in the order with its flag); and a job whose posting states a must-have your own files say you'd answer No to (years managing people, a tool you have 0 years of, a clearance), quoted on its card. A later note line that says back in the queue, in the queue again, off hold or resume applying lifts the hold, and Apply anyway on the card puts a must-have job back in the order for good. A job that only might be a duplicate stays in the order, flagged.

**An order, not a go**

Apply next only sorts. It does not change who is queued or any status, and it never stops you applying: nothing leaves the queue because of it. There is no score. Every job's reason line shows the parts it was placed by (who you know there, the place, how new the posting is, the pay and the fit), so you can see why it is where it is.
<!-- /apply-next-rules -->

Queued jobs leave the digest. The queue flags any posting that has since closed, and what to check before
applying: pay below `min_salary`, a place your filters don't want (a job queued by hand never passed them),
and anything your `filters.flags` patterns find in the posting. Every fetch notices a watched board's
postings closing; `jobwatch check` also checks queued jobs and open applications from boards you don't
watch (a LinkedIn job can't be checked: LinkedIn's robots.txt doesn't allow reading its postings). A req
that's taken down often comes back under a new one: when a closed job's board lists the same title under
another id, `check` says "reposted as <id>: <link>", keeps the new posting (read in full) for you to queue,
and notes it on the old job, so the new one shows as a repost of what you applied to (see below). A board
can post one title many times, one per opening: postings tracked since before yours closed don't count (they
were open alongside it), and when several are left, `check` lists them for you to tell which, if any, it is,
and notes nothing:

```
jobwatch check                             # closed (or back) since the last check; --all lists the open ones too
```

## Must-haves you'd answer No to

An application form screens on questions ("Do you have 5+ years managing engineers?", "Do you hold an active
clearance?"), and an honest No is very likely rejected unseen. jobwatch flags a job whose posting states such a
must-have, quotes the posting's line, and leaves it out of what it recommends: the digest, Today's picks, Apply next
and the card's advice, each saying how many it left out. The job stays on the page, flagged, after the others.
Apply anyway on its card keeps it in the picks for good (Flag again takes that back).

Only your own files answer, and a file that says nothing is never a No:

- `leadership.direct_reports: false` (or `experience_years.people_management: 2`) in resume-kit's answers file,
  against a requirement asking for people management ("5+ years managing engineers"; leading and mentoring don't
  count).
- `experience_years` in the same file (`{terraform: 0, llm: 2}`), against a requirement asking more years of a
  topic, or hands-on experience of one you have 0 years of. Alternatives ("AWS, GCP or Azure"), examples ("tools
  such as Terraform") and familiarity are never flagged.
- A guardrail (claims you never make) that a requirement trips, only when the fit score also lists it as a must-have
  not met.
- More years of experience than your profile's roles add up to, a degree above your highest with no "or equivalent",
  an active clearance (`screening.security_clearance: false`), and no visa sponsorship when you need it.
- The place, only with this in the watchlist and `applicant.relocate: no`: a relocation requirement, or an office
  requirement for a job on-site outside your places. A new watchlist turns it on; an older one has it off.

```yaml
knockouts:
  location: on
```

Only requirement lines are read, never the preferred ones, and nothing is sent anywhere:

```
jobwatch knockouts                         # the queued and Today's flagged jobs, each with its quote
jobwatch knockouts --applied --counts      # how many of your applications had one
jobwatch knockouts --keep KEY              # apply anyway: keep it in the picks (--flag KEY takes it back)
```

**Travel.** `filters.max_travel: 25` (Settings, "Most travel you'll accept"; off by default) is the most travel you'll
accept, in percent. Cards show the posting's figure. A stated requirement above your limit is treated like any
must-have above. An "up to" figure or a range above it is only flagged, to ask how much it really is. A posting with no
figure is unknown, and is never left out.

## The same opening twice

One opening can reach you more than once: from its board and a job-alert email, under a new title, or
reposted under a new req after you applied. Every job a fetch, an alert import or `jobwatch add` brings in
is compared with the ones you've queued, applied to (or got further with) and skipped, at the same company:

- **The same opening:** the two share a req or posting id: in the title or posting text ("Req ID: R-0123456",
  "(482913)"), in the posting's link, or in your note on the other job (its link, "req 482913", or a note
  that it was reposted as another posting). The job is shown with "Already applied 2026-03-02", or
  "Reposted: you applied 2026-03-02 (old req …)" when your note says it was reposted.
- **Possibly the same:** only the title matches, setting aside dashes, a req in the title, "(Remote)" and a
  seniority word only one of them has. It's shown with "Possible duplicate of your 2026-03-02 application:
  check it's a different opening". Two postings on one board, two different reqs, or "Senior" against
  "Staff" are never matched by title.

Nothing is hidden: the job stays in the digest and the queue, with the badge in the browser and the warning, in
plain words, as the first line of its card's Note row (in the warning color; hover for the full line with the matching
id), first among the checks in `jobwatch show`, and when you queue it (it's queued all the same). To
list every pair you track, without changing anything:

```
jobwatch dupes                             # --strong: only the ones sharing an id
```

Skip the one you don't need with `jobwatch mark skipped <key>`.

### An alert's job, once the company's board has it

A job a job alert or list brought before jobwatch could find its posting is an entry of its own. When a later check
reads that company's board (one you added since, say) and the posting is there, the two become **one entry**, on the
board's key so the next reads keep it up to date. Your status, notes, interview rounds, pay notes, fit scores and
saved package come with it, both sources stay on the card, and the old key still finds the job.

It only happens on strong evidence:

- the same posting link or LinkedIn job id under the same title, or the posting's requisition id; or
- the only open posting on that board with the same title word for word (setting aside "(Remote)" or "Hybrid" and
  "Sr." for "Senior"), in the same city (or neither naming one), under no other requisition id, and not posted more
  than a week after the alert named the job.

They stay two when you've acted on both, when two alert entries match one posting, when a shared link is under
another title ("Senior Database Engineer" against "Senior Engineer"), and for a job you added by hand.
To see what would merge and what is left apart, with the reason, or to merge without waiting for a check:

```
jobwatch dupes --merge                     # a dry run: nothing is changed
jobwatch dupes --merge --apply
```

### A company name with a star rating on it

A job site's card puts the company's rating after its name ("Initech 3.9"). Alerts and job lists drop it as they
are read. A name kept with one from before, or a board watched under a name copied off such a card (so every job on
it goes by it), is cleaned with:

```
jobwatch ratings                           # a dry run: each name, what it would become, and what goes by it
jobwatch ratings --apply                   # rename them, in the watchlist and the stored jobs
jobwatch ratings --apply --keep "Initech 3.9"   # leave this one as it is
jobwatch ratings --also "Globex 4.0" --apply    # take the number off one it left alone
```

A number is taken for a rating when it has one decimal from 1.0 to 5.9. A name ending in ".0" ("Web 3.0"), or whose
board's id spells the number too, is left alone and listed as such. Only names change: job keys, statuses, notes and
everything else kept on a job stay, and a copy of the database is made first.

### When the client isn't named

A staffing or list source such as Ladders posts a client's job under its own name ("For our client, we are seeking
..., a leader in the enterprise space"). Those rows, from an alert, a list or a link under the agency's name (Ladders,
or a name ending in Staffing or Recruiting), are hidden from Today with the reason "client not named"; the company
page and search still list them, and the card keeps its staffing-firm warning. Many are copies of a job you already
have at the real company, so applying through the agency would hand it your first resume there.

### Marking a staffing firm yourself

jobwatch guesses a staffing firm from a posting's wording. When you know a company is one, say so: `jobwatch company
"Acme Tech Group" --staffing`, or the "Mark as a staffing firm" button in the job's details. Every job from it, on
every tab, then carries the staffing warning and a neutral "Staffing firm" tag (hover it: it says whether you marked it
or jobwatch guessed), and in Apply next it goes after the other companies' jobs that are equal so far, flagged
"staffing firm: ask the client's name". It is never left out: a staffing firm's job can be a good one. The Undo in the
toast puts back what you had said before; `--no-staffing` says the company isn't one, which also stops the guess. See
the watchlist guide for `staffing_firms` and `not_staffing_firms`.

The guess comes from what only an agency's posting says: it speaks for "our client", offers C2C or a W-2 contract,
says contract-to-hire, or calls the company a staffing firm. Not from the same words said otherwise: an employer
turning agencies or C2C away, asking for time at a staffing agency, or naming a team "Talent Solutions". To see the
wording each guess rests on, by company:

```
jobwatch staffing-why                      # the companies with the most tracked jobs first: a big employer there
jobwatch staffing-why "Globex"             # one company
```

A posting read from a LinkedIn page that was still loading can bring the site's sidebar and footer with it. New text
is stored without them; `jobwatch trim-pages` lists what was kept before, and `--apply` cuts it, after a copy of the
database.

`dupes` only compares jobs inside one company. To match across companies:

```
jobwatch resolve                           # a dry run: each unnamed row beside its named twin
jobwatch resolve --apply                   # skip each unnamed copy, with a note naming its twin
jobwatch resolve --apply --only KEY ...   # skip just the pairs whose keys you name (either end's key, as printed)
jobwatch resolve --name KEY "Initech"      # you learned the client: name it, and Today lists the row again
jobwatch resolve --explain                 # for each row with no twin, how the nearest same-title jobs differ
```

A twin has the same title (seniority included), the same pay range (each end within 1%, since one posting rounds to
the thousand and another doesn't; a posting's own text counts when its board gives no pay) and the same remote
setting, at a company that is open and named. Only rows Today could list are looked at; the twin and anything queued, applied or already
skipped are never touched, and nothing is deleted. A posting with a "Client: Initech" line counts as named.

## Who is interviewing you

Open someone's LinkedIn experience page (`linkedin.com/in/<name>/details/experience/`) in your own browser, copy
the page text into a file, and list their roles. jobwatch only parses the text you give it; it never fetches
linkedin.com, whose robots.txt disallows it.

```
jobwatch profile page.txt                  # --format json, or html for a <ul> to paste into a prep sheet
pbpaste | jobwatch profile -
```

## Jobs you found somewhere else

A job from LinkedIn, a job-alert email or a friend goes in the queue with its link. When the link is to a
posting on Greenhouse, Lever, Ashby, Workable, Workday, Rippling, Google Careers, amazon.jobs, Oracle Recruiting
Cloud, SmartRecruiters, iCIMS, Jobvite, Taleo, a Zoho Recruit careers page, an Avature portal or a careers site's job page
with JobPosting markup (robots.txt permitting), jobwatch reads the posting from there, so it
can be fit-scored and prepped for like any other, even if you don't watch that company. jobwatch never reads
LinkedIn (its robots.txt disallows every page), so a LinkedIn job link needs the company and title too; the
same job is looked for on the company's own board: found, that's what is tracked, since it's where the
application goes; not found, the job is kept with the LinkedIn link and the text you paste. For anything else
(a company's own site), give the company and title and paste the posting's text:

```
jobwatch add https://apply.workable.com/acme/j/A1B2C3D4E5/ --status queued
jobwatch add "Umbrella" "Staff Engineer" --url https://www.linkedin.com/jobs/view/... --text posting.txt --status queued
pbpaste | jobwatch add "Umbrella" "Staff Engineer" --text - --status queued     # the posting from the clipboard
```

To only track a job, so it shows up in the digest and Today to judge later, add it with `--status new`: it
goes in as a fresh find, the way a board fetch would, with no applied date. A job already tracked keeps its status.

In the browser, press **Add a job** on the Today page, then **Score it**: the job is saved and scored, and you
queue or skip it from its card. Many job sites (LinkedIn's "Apply on company
website", job-alert emails) link through to the company's own board: that link is the one to use.

A job you already have from LinkedIn or Indeed, with the text their page showed, can be given the company's own
posting later: `jobwatch mark KEY --url https://initech.zohorecruit.com/jobs/Careers/123/Solutions-Engineer?source=Careers`
(or the link box on its card). When jobwatch can read that page, its text, pay and place replace what LinkedIn showed,
the job's title opens the company's page, and the LinkedIn link stays beside it as the second link. A Zoho Recruit
page needs its `?source=...` query to open (Zoho says "no longer available" without one); jobwatch adds
`?source=Careers` when the link has none.

A posting's own pay field is read too: a line "Salary" (or "Salary range", "Compensation", "Base pay") with a bare
number under it, like `175000` or `150000 - 180000`, is a yearly pay in dollars for a US posting. Figures under
20,000 (an hourly wage, a month) or over 10,000,000, and zip codes, dates, ids and phone numbers, are never read as pay.
A recruiting firm's figure is the posting's own, not a promise for every role it places: read it that way.

## Preparing a job: resume, ATS check, cover letter

A queued job's card (and its card on the company page) has one button for this: **Prepare**, or **Review** once the
job has a tailored resume. Pressing it starts nothing: it opens a dialog headed by the job (title, company, location,
pay, fit and a link to the posting) with a row for each thing that can be made, saying what it does, where it stands,
how long it takes and what it would replace, and holding its result:

- **Tailored resume**: build it, open the PDF, or rebuild it (the earlier PDF is moved aside; the resume-kit version
  isn't redrafted).
- **ATS check**: how many of the posting's real keywords the resume's text shows ("5 of 7"), and
  [the keyword pass](#the-keyword-pass-what-to-do-about-each-missing-keyword) for the missing ones.
- **Resume score**: a screener's read of the built resume; it runs in the background for ten minutes or more.
- **Cover letter** (optional): few forms ask for one, so a packet has none until you want it. **Draft a cover letter**
  drafts one in a tone you pick, then edit and copy it in the same row. A new draft is added as a new version, never
  over an earlier one, and a letter you edited on the page is kept as a version of its own first. When a form you fill
  with the extension has a cover letter field, the extension drafts the letter there (see
  [A cover letter, drafted while you fill](#a-cover-letter-drafted-while-you-fill)).
- **Do what's missing** runs, in that order, whatever has no result or an outdated one, starting the score last. It
  never drafts a cover letter.

At the dialog's foot is the next step, the card's own **Apply**: it opens the application form in a new tab and leaves
the dialog open (nothing is submitted or marked). While a step is running, with no tailored resume built yet, or while
the resume's headline and summary wait for you, it reads **Apply anyway**, unfilled, beside why. It isn't offered once
the job is applied, or for a closed posting or a job with no link.

Work shows its seconds, and carries on if you close the dialog (Esc, the backdrop or Close). A step that can't run
(resume-kit isn't set up, no local model) says why in its row, and the steps after it still run. On the card, a dot on
the button says how things stand without opening it: a tick (ready), a number (results that need a decision) or an
exclamation mark (something failed); its tooltip says what. A reload keeps the results: they come back from what's
saved (the kept resume, the last ATS check, the resume score, the newest letter). Why a step failed is remembered until
the page is reloaded. The ATS check's figure also shows as a badge beside the resume score (see
[the ATS badge](#checking-a-resume-for-ats-keywords)). Each step is also a command, described below, and the resume,
ATS check and cover letter are in the Chrome extension's side panel too, on the job's own application page (see
[Filling application forms](#filling-application-forms)).

The card's foot keeps **Prepare** (or **Review**) and then **Apply** first, and **Snooze**, **Remove from queue** and
**Details** as icons at the right (hover one for its name). With resume-kit set up, **Prepare** is the filled button
until the job's resume is ready, then **Apply** is; Apply works either way. The browser extension records the
application when you press Submit. If you applied without it, open the job and press **Mark it as applied**, with a
note if you like; it has an Undo.

### Several at once, and overnight

**Batch Prepare**, beside **Quick apply** on the Queue tab, opens a window with what is being prepared, the overnight
run and last night's summary. While a batch runs, the button itself shows how far it is ("3 of 9") and for how long.
**Pick jobs to prepare** lists your queued jobs by fit, with **Best 5 by fit**
and **Best 10** to tick them quickly. Pick **Overnight · half price** (the Message Batches API: a packet takes about a
dozen questions in turn, each sent for all the jobs together, so it is usually done within the hour) or **Now · normal
price**; the estimated cost (from the packets already batched) and what your credit caps leave show before you start. Each job then shows waiting, running (with its seconds), ready, or failed
with the reason and **Retry at normal price**. A batch item that expires is never resent on its own. The list survives
a reload and a restart. **N packets ready to review** steps through them in the Prepare dialog, one at a time; nothing
is marked applied.

The overnight run, off by default (Settings > AI), keeps a ready shelf: at a clock time it prepares the best queued
jobs at or above a fit floor that have no packet yet, until the shelf holds the number you set (packets you haven't used
count). It leaves out closed jobs, jobs on hold or applied to, possible duplicates and companies to hold off on (two
rejections after a call there in the past 6 months), and says why for each. A night missed while the computer was off
or asleep runs once at the next start. In the watchlist:

```yaml
prepare:
  overnight: {on: true, at: "22:00", ready: 5, min_fit: 80}
```

A packet counts as ready once its tailored resume shows enough of the posting's real keywords: the **ready bar**,
70% by default (Settings > AI > Prepare, or `prepare: {ats_floor: 70}`; 0 turns it off). Under the bar, Prepare adds
the missing keywords you already confirmed, then rebuilds the resume once around the facts that show the rest, while
your Claude caps leave room. Still under, the packet says **Needs work** with the keywords it misses, and the
overnight run doesn't count it toward the shelf. It never adds a keyword you haven't confirmed. You review and submit
every application.

**What should change?** sits under the resume and the cover letter in the Prepare dialog. Type a line ("lead with the
detection work"), pick **This job** or **Every job in tonight's batch**, and **Now** or **Tonight's batch**; tick
**keep for later nights too** to keep a batch note. A note can only reorder, pick or reword facts already in your
profile, and the dialog says what it couldn't support. A rebuilt resume keeps the earlier PDF aside and lists the lines
that changed; each packet says which notes shaped it, and kept notes can be removed in Settings and on the Queue.

## Tailoring a resume to a job

With [resume-kit](https://github.com/vinayvobbili/resume-kit) set up (an optional add-on, the way shortlist-ai is
for fit scores), **Build resume** under **Prepare** sends the posting to `resume draft`,
which picks and orders your confirmed facts by what the posting asks for, then runs `resume build` and keeps the
PDF with the job's application. **Apply** and the extension attach it in place of your general resume (the card
shows `Resume: <file>.pdf`). The command line has
`jobwatch tailor <job>` and an assistant has the `tailor_resume` tool.

- Each job gets a resume-kit version named from the company and title (`initech-staff-data-engineer`). The
  first press drafts it; later presses rebuild it without redrafting, so edits you made to the version in
  resume-kit are kept.
- A draft's headline and summary start as your general resume's. A model then writes them for the posting from your
  facts, short enough to read at a glance (one line of headline, about four lines of summary), and resume-kit checks
  them. Where none passes, the Prepare dialog asks you to approve or edit them.
- **The keywords you confirmed go on by themselves** when the posting asks for them, in each resume tailored or rebuilt
  before you apply, and the result names them (with a resume-kit that has `auto-terms`). One you take off a version, or
  ignore or mark a gap for the job, stays off; one that would push the resume past its page target comes off again.
  Nothing you haven't confirmed is added without your click. resume-kit judges each one first: it goes on only when
  the posting really asks for it (not a word of its equal-opportunity notice, like "gender identity"), and only on a
  skills line it reads true on.
- **jobwatch never confirms a keyword by itself.** One you confirmed before goes on by itself (on by default; nothing
  leaves this computer), and the keyword pass lists it under "Added, confirmed before" with what backs it and an Undo.
  A new keyword waits for one click, even when a fact says it in the same words: the pass shows the fact, so you can
  check the word means the same there (a product's name can hold it). The Key skills line holds 8 keywords, except that
  every must-have goes on it. A keyword no fact says stays open as a real gap: add a fact for it only if it's true. To
  go back to a click for each, put `ats: {auto_add: off}` in the watchlist.
- Review the PDF (the link on the card) before you apply. If resume-kit says the page target or a fact check
  failed, the card shows what it said.
- Tailoring ends with [the keyword pass](#the-keyword-pass-what-to-do-about-each-missing-keyword): the posting's
  keywords the resume still doesn't show, and for each whether your facts support it (one click adds it), only you can
  say, it's a real gap, or it's no real requirement.
- Rendering takes a few seconds and needs node and LibreOffice, as resume-kit does. Set it up from its README.
  jobwatch finds its `resume` command on your PATH; if it lives elsewhere, set `resume_kit` in the watchlist
  (**Settings > Applying > Tailor resumes**) to the command's full path:

```yaml
resume_kit: ~/tools/resume-kit/.venv/bin/resume
```

## The resume score

The fit score says how well you match a posting. The **resume score** says how the resume built for that posting
reads against it, the way a screener would read it: a score out of 100, how many of the posting's must-haves the
resume shows, and which ones it doesn't. It comes from resume-kit's `resume score` (shortlist-ai under it), which takes
ten minutes or more, so it is never something to wait for: start it and carry on.

```
jobwatch resume-score c1 --background   # starts it detached and returns at once; it keeps the result itself
jobwatch resume-score c1                # the same in the foreground, printing the result when it ends
jobwatch resume-score c1 --version initech-staff-data-engineer --backend local
jobwatch resume-score c1 --record score.json   # keep one that was made already (see below)
```

- It scores the version that built the job's resume (the one **Prepare** or `jobwatch tailor` made, or one you wrote by hand, titled "Company: Title"), against the
  posting that version was drafted from. `--version` picks another; a job with no version yet is pointed to
  `jobwatch tailor`.
- The screener blinds the resume's own location, so beside the resume it is told only where you are based and may
  work, as [the fit scorer is](fit-scores.md#what-the-fit-score-sees): your town and state, that remote work within the
  US is fine, and your US work authorization, from your profile and answers file. Never your address, status or
  citizenship. (It needs a resume-kit with `resume score --context`.)
- The result is kept in the job's package folder (`packages/<job>/resume-score.json`) and logged in the Activity tab
  (under **Scored**), a failure too, in plain words. A second score of the same job is refused while one is running.
  The run is niced, so the rest of the Mac stays quick.
- `--record FILE` keeps a score that was made already: the JSON of `resume score VERSION --json`, or the text of
  `resume score VERSION --brief` (it is dated by the file's time; `--scored-at` says another).
- On the card a small badge, **Resume 87** with the day, sits beside the fit's must-haves (a job with no score has no
  badge, never a zero). Press it for the job's **Details**, where the **Resume score** section lists what the screener
  says is missing, which of those are real gaps (one your guardrails in resume-kit say is true: don't add it) and the
  requirements it only partly meets. `jobwatch show <job>` prints the same, the **Applied** tab shows a compact badge
  beside what you sent, `jobwatch applications` adds "resume score 87" to each, and an assistant reads it as
  `resume_score` in `get_application_package`.
- A score is of the resume as it was built that day: rebuild the resume and score again to see what changed.
- Rebuilt it yourself with `resume build`? The job takes that newer build in place of its older copy when you next
  look at it (not once you've applied, and not when two versions write the same file name).
- Who scores it is resume-kit's list (`$RESUME_KIT_BACKEND`, else the `scoring:` block of its content folder's
  `jobwatch.yaml`). With a [Claude API credit](fit-scores.md) in your watchlist and Claude anywhere on that list,
  jobwatch puts the credit first while its caps allow and counts what the score cost in the same ledger as fit
  scores. When a preferred scorer is left out or fails (a cap, a quota, a key), the details say which and why.
  `jobwatch scored --resume --since -30` lists the resume scores with who made each.
- With a monthly credit, resume-kit's own `resume score` (and its `score_version` tool) uses it too, under the same
  caps and ledger: it asks `jobwatch resume-credit` which scorers to try, then reports the tokens Claude used. Claude
  is left out, with the reason shown, while a cap or a pause holds, and tried again on a later run.

## Checking a resume for ATS keywords

Before you apply, `jobwatch ats <job>` (or **ATS check** under **Prepare**, or in the extension) shows which of the
posting's keywords the job's resume doesn't show, read the way an applicant tracking system's parser reads it: from
the text of the built PDF, not from its source. It runs on your computer and uses no model.

```
jobwatch ats c1                      # the resume kept with the job, else your general resume
jobwatch ats c1 --resume other.pdf   # check another file
jobwatch ats c1 --format json
```

- The keywords are the skills the posting names (the catalog behind `jobwatch skills`, so "K8s" and "Kubernetes"
  are one) and the tools and acronyms its requirement lines name. Ones under the requirements are must-haves (they
  count double in the `score` the JSON gives and the badge's color).
- Title Case headings, a bullet's lead-in ("Drive Business Impact: ..."), job titles and team names ("the Billing &
  Ledger team") aren't read as tools. Capitalized words side by side are one name. A cloud product ("Amazon Bedrock",
  "Vertex AI") is one keyword, found in the resume with or without the vendor's name.
- Tools a posting offers as examples ("such as A, B, or C") or as alternatives ("JAX or PyTorch") are one keyword,
  **A / B / C**, found when the resume names any of them. One the posting also asks for by itself stays its own keyword.
- A lab's, team's or department's name ("the Reasoning Lab", "partner with Product and Design") and a degree's list of
  fields ("Computer Science, Statistics, or a related field") are not keywords.
- A PDF is read with `pdftotext` (poppler: `brew install poppler`), else with shortlist-ai.
- It also says what would make a parser drop something: a scanned PDF with no text, no email or phone in the text,
  no Experience, Education or Skills heading, symbols that came out as boxes, none of the title's words.
- A check run on the page or by `jobwatch ats` is kept, and shows as a badge, **Keywords 7/12**, beside the resume score:
  on job cards, the company page, applications and in **Details**. Press it for the keyword pass below and **Check
  again** (Esc closes). It says *older* once the posting or the resume has changed since. No check, no badge.

### The keyword pass: what to do about each missing keyword

`jobwatch tailor`, **Prepare** and the `tailor_resume` tool end with this pass, and the badge opens it. It shows
**x of y real keywords** in the resume's text (with the figure before your last change), the must-haves among them, and
sorts each missing keyword into one of four, from your own files, with no model. A posting's notices to every applicant
(privacy, equal opportunity, accommodation, pay ranges, how interviews go, scam warnings) give no keywords.

- **Your facts show it.** A fact in your resume-kit profile says it, in the same words (one the version left out) or in
  other words ("built semantic search over FAISS" shows RAG; the pairs are in `jobwatch/data/related.yaml`). The pass
  shows the fact and the skills line as it would print. **Add** confirms the keyword from that fact (resume-kit's
  `terms.yaml`), puts it on the version's skills line and rebuilds the PDF. If the resume would then miss its page
  target or a fact check, the keyword comes off again and the pass says so. Undo takes it off.
- **Nothing in your facts shows it.** Only you can say whether it's true of you. If it is, write where and how in your
  own words ("Ran Kafka consumers for the billing pipeline at Globex"): your words become the fact that backs it, then
  it is added the same way. jobwatch never adds a keyword nobody confirmed, and resume-kit's fact check refuses one.
- **Not true of me**: a real gap, remembered for every job and listed apart.
- **Not a requirement**: the counter got it wrong (a team's name, a heading). It stops counting at this job, and a word
  the skills catalog doesn't know stops counting everywhere once you've ignored it at two jobs.
  `jobwatch ats --ignored` lists them, to improve the counter.

```
jobwatch ats c1 --add "RAG and vector search"                          # one your facts show
jobwatch ats c1 --confirm Kafka --said "Ran Kafka consumers for billing at Globex"
jobwatch ats c1 --gap "C++"          # not true of you
jobwatch ats c1 --ignore "Quarry"    # no real requirement
jobwatch ats c1 --undo "Quarry"      # count it again (or forget a gap)
jobwatch ats c1 --remove Kafka       # take an added keyword off the version (it stays confirmed)
```

Above the keywords, the pass lists the posting's **hard requirements**: years of experience and degree level from its
requirement lines, a clearance, citizenship, sponsorship and being on site. Each is checked against your profile's
work history and education and your answers file (ok, short, or check when your files don't say). These aren't words
to add: they are what an application form asks.

Why "x of y" and not a pass mark: no applicant tracking system publishes a keyword score that rejects a resume.
Greenhouse's and Ashby's auto-reject rules act on the answers to an application's questions, Workday and iCIMS screen
on the questions an employer sets, and Lever describes keyword matching as one input to a recruiter's search, not a
cutoff. Keywords decide whether a recruiter's search finds you and how a reader skims you; the hard requirements decide
whether a form screens you out. So the pass never calls a resume passing.

## Drafting a cover letter

`jobwatch cover <job>` (or **Cover letter** under **Prepare**, or in the extension) drafts a letter from the posting, your
resume and your [stories](interview-prep.md), with the local model, so none of it leaves this computer. Pick a tone
and say what to lean on:

```
jobwatch cover c1                                         # a direct letter
jobwatch cover c1 --tone warm --emphasis "my incident-response work" --story alert-dedupe
jobwatch cover c1 --versions                              # the drafts so far
jobwatch cover c1 --compare                               # the last two, side by side (or --compare 1 3)
jobwatch cover c1 --check                                 # trace the newest version's claims to your resume
jobwatch cover c1 --check letter.md                       # ... or a letter you edited
```

- Tones are `direct` (the default), `warm`, `formal` and `concise`. `--emphasis` is your own note on the angle: it
  picks what the letter leans on and adds no facts. `--story` (repeatable) puts a story first.
- Each draft is kept as a version (`v1`, `v2`...) under `covers/` beside jobwatch's history, and printed with the
  sentences that changed since the last one. On the page the last two versions show side by side, changed
  sentences marked.
- The model is told to use only your resume and stories, and its draft is cleaned before it's kept. The code cuts a
  sentence that gives you the job you're applying for or says you work at the company, one with a number that isn't in
  your resume, stories or the posting, a detail a story says not to say, a stock opener ("I am writing to apply"),
  your salary, a blank left to fill, or a list of skills the posting doesn't ask for. It collapses doubled words and
  signs the letter with the name at the top of your resume (else the watchlist's `applicant` section).
- Every claim sentence is then traced to the resume and story lines behind it. One fails when it doesn't trace, says
  more than its line ("deployed" or "in production" where the line says "designed"), names a team the line doesn't,
  puts a number on the wrong work, or joins two separate lines into one piece of work, or when the local model calls
  it overstated, merged, unsupported or garbled. The local model writes a failing sentence again from its line; if that
  fails too, it's cut. A draft that lost too much is drafted again. What was cut or reworded, and why, is listed
  beside the letter and kept with the version. A short letter can be the result: add to it yourself.
- `--check` traces a saved or hand-edited letter the same way and changes nothing; its flags quote the closest line of
  your resume. `--no-verify` skips the model's pass and its rewrites. The letter and your resume go only to the local
  model. Claims left to check count on the card's **Prepare** (or **Review**) button.
- Nothing is sent or submitted. When you've edited the one you'll use, keep it with the application:
  `jobwatch attach c1 --message letter.md`.

### A cover letter, drafted while you fill

Few forms ask for a cover letter, so Prepare, **Do what's missing**, Batch Prepare and the overnight run don't draft
one, and a packet is ready without it. When a form you fill with the extension has a cover letter field (a box or an
upload whose label says cover letter, required or not), the side panel shows a **Cover letter** card:

- The job's own letter goes in when it has one that isn't older than its resume.
- With none, or only an older one, the **Fill** press drafts one (the same draft, rules and checks as above), showing
  its seconds as it works; the rest of the form is filled meanwhile and never waits on it.
- The letter is typed into an empty box, or made into a PDF with your resume letterhead and attached to an empty
  upload. A box or upload that already holds something is left alone.
- The card shows the letter so you can read it before you submit, with what the final check says to look at. It is
  kept with the job as its next version, so later forms and the saved application find it.
- A draft that fails says why on the card, with **Draft it again**; the rest of the fill is not affected. A form whose
  words rule out an AI-written letter gets none. A form with no cover letter field shows no card and calls no model.

## Filling application forms

The jobwatch extension for Chrome fills an application form for you to review. It works alongside the autofill
you already use: let Simplify, Chrome's autofill or your password manager fill your name and contact details,
then the extension fills the rest from what `jobwatch ui` knows:

- **Answers you gave before.** A question asked on an earlier form ("Notice period?", "Why are you leaving?")
  gets the answer you sent then, with the question it came from beside it. They come from what you submit, and also
  from what you type or choose yourself in a field the extension left to you: a moment after you leave the box,
  jobwatch keeps it with that application (Settings > **Remember what I type by hand**, on by default, turns it
  off). The old question must read almost the same for a past answer to be filled; an essay is only shown, and your
  name, email, phone and address come back only to the very same question. Never kept: passwords, passcodes and
  one-time codes, security answers, social security, national ID, passport, driver's license, bank account and
  card numbers, dates of birth, and the voluntary self-identification questions. It stays on your computer and goes
  to no model.
- **Drafted answers.** A new question can be drafted by your chat model from your resume, your stories, the
  posting and up to three of your earlier answers to related questions (never pay, work authorization,
  self-identification, consent or background ones). Earlier answers count for less than your resume and stories,
  another company's name in one never carries into the draft, and a choice or short fact that rests on one quotes it.
  A draft goes into its empty field, marked on the form with a tag until you change it: a green **✓ From you** when a
  line of your resume, stories or earlier answers backs it, an orange **! Check** when nothing quoted does (an essay,
  the pay figure). A green one's popover also opens what it quotes (your resume, story, earlier answer or details)
  on your jobwatch page. Hover
  the tag for the fact behind it, Looks right, Undo and, for an essay, Draft again. It never goes over what you typed
  or picked.
- **The resume.** The one kept with that job's application, else the one in Settings.
- **The application recorded.** When you submit, the job is marked applied and the answers you sent are kept
  with it, ready for interview prep.

It fills only fields that are still empty and talks only to jobwatch on your computer. You review and submit.

Install it from the [Chrome Web Store](https://chromewebstore.google.com/detail/jobwatch-application-fill/abackmpdpfflgiaccgfkababjplgolfi).
Clicking its icon opens a review panel in Chrome's side panel. In an installed web app's window (a PWA, such as
LinkedIn installed as an app), which has no side panel, the same panel opens as a small popup window beside the app.
One press of **Fill this application** there reads the form and fills every sure answer and the job's own resume (the
tailored one kept with the job, else one built now, saving the posting to jobwatch first when it doesn't track the job;
your general resume goes in by itself only without resume-kit set up); suggested answers follow, tagged on the form for you to check, and the panel says what is left before you press the page's own
button. The extension's [README](https://github.com/vinayvobbili/jobwatch/blob/main/chrome-extension/README.md) covers
the rest of what it does: reading the job lists you have open, and **Draft reply** for a recruiter's LinkedIn message.

On the page, **Apply** on a queued job's card (Today has only Queue, Snooze and Skip: queue the job, press
**Prepare**, then **Apply** from the Queue tab) opens its application form in a new tab (with the extension, click its icon
there; it marks the job applied when you submit), and **Prepare** offers the resume to attach, its check and score and
a cover letter, as above. In the extension's side panel, **ATS check** and **Cover letter** do the same for the job
on the page you have open: the cover letter can be copied or put in the form's cover letter box (the extension never
presses Submit). jobwatch finds the job from the page's address; for a company's own careers page it also uses the
company and title the page shows, when exactly one open job in jobwatch fits.

To set it up, copy the token from **Settings > Applying > Browser extension** into the extension's options.
**Your details** on the same tab (name, contact, links, work authorization; the voluntary self-identification
questions are "decline" unless you say otherwise) fill any of those fields your other autofill left empty. The
same details live in the watchlist:

```yaml
applicant:
  first_name: Jordan
  last_name: Rivera
  email: jordan@example.com
  address_line_1: 100 Main St   # optional; only ever typed into a form's street-address box, never sent to a model
  work_authorized: yes
  needs_sponsorship: no
  # salary: left out, your pay target is used
```

A desired-pay question gets a figure from plain rules, with no model: the posting's range against your pay target
(a salary set here wins). With the extension's **Settings > Wait for my click > Pay** (on by default) it waits on the
panel's own card and reaches the form only when you press **Put in form**; tick **Self-identification** there to hold
those answers the same way. A question about the pay you have or had is never filled. The figure you send shows on the
application's details as **You asked**.

A question aimed at an AI ("Note to AI agents: ..."), one that asks for your own words, or a form that says not to use
AI gets no draft: the panel says why, and the answer is yours. Work authorization and sponsorship questions are answered only when their wording is plain; any other is left blank
and listed in the panel. `jobwatch applicant` shows which of these details are set, never their values.
`jobwatch legal-answers` checks the work authorization, sponsorship and visa answers kept with applications you have
sent against these settings (an extension before 0.14.2 could answer some of them backwards): the wrong ones, the ones
it can't judge, and the applications with none kept. It shows no other answer and changes nothing.

When your submit goes through, jobwatch records the application with every answered question (not the voluntary
ones), the resume and cover letter that were on the form, a dated note, and the day applied on the resume-kit version
that built the resume. It sets no follow-up day: nobody has answered yet.

## Companies with an office near you

A company's job in another city is out of reach, unless it also has an office near you and the recruiter lets you work
from it. `jobwatch offices` finds those companies: any one that has posted a tech job (IT, security, automation, AI,
software; not field sales or a customer-facing role) in one of your `filters.locations` places that isn't
"remote", open or closed, has an office there. It lists the ones found and not counted yet, with where and how many
jobs:

```
jobwatch offices                         # the companies found, and the counted ones with no tech job seen there
jobwatch offices --add Initech           # count one (repeatable); --add-all counts every company listed
jobwatch offices --known Globex          # count one you know has a tech office near you, and never doubt it
jobwatch offices --drop Initech          # stop counting one
jobwatch offices --jobs Initech          # what that company has posted in your places, open or closed
jobwatch offices --remote-offers         # open jobs outside your places that show only because the posting
                                         # offers remote by arrangement ("unless designated remote")
```

A counted company is kept in `filters.nearby_offices` (**Companies with an office near you**, under the
filters' **Places** in Settings). Its jobs anywhere in your country pass the place filter, and the queue warns you to ask the recruiter in
the phone screen about working from the office near you. `--known` also fills `filters.known_offices`, for the
company you know has a tech office there even though jobwatch has seen only some of its postings. Each change
rewrites the watchlist and keeps the old file as `.bak`. The "ask first" line adds "(unconfirmed: no tech job seen
there)" or "(unconfirmed: one tech job seen there)" until jobwatch has seen two tech jobs at the company in your places
or you list it in `known_offices`: one alert is thin evidence of an office. With `suggestions.auto_watch` on, a counted company's board is
watched without your adding it (see [Companies to watch](#companies-to-watch)).

## Job-alert emails

The job alerts LinkedIn, Built In, Indeed, Jobright and other job sites email you can go straight in. Save them from
your mail app (a `.eml` file each, a folder of them, or an `.mbox` export) and give them to `jobwatch alerts`:

```
jobwatch alerts ~/Downloads/alerts/ --dry-run      # what's in them, nothing recorded
jobwatch alerts ~/Downloads/alerts/                # track the new ones
pbpaste | jobwatch alerts -                        # one message's source, from the clipboard
```

Each job's title, company, place, pay and link are read from the email, with the tracking taken off the link.
LinkedIn, Built In, Indeed and Jobright alerts each have their own reader (a Jobright email, an Instant Alert or a
digest, holds a card for each of up to ten jobs: its match percentage and referral count aren't kept); any other
sender's is read by its job links.
A job that fails your filters on what the email says is kept as it is, so it's known next time, and nothing
more is read for it. For the rest, jobwatch looks for the job where the application goes:

- **A link to a company's board** (Greenhouse, Lever, Workday and the rest) is read from there.
- **A job site's link** is read only if the site's robots.txt allows it. Built In's job pages are allowed, and
  their full posting is used. LinkedIn's and Indeed's postings aren't (robots.txt disallows them), so they
  aren't read: the email's details are used.
- **Then the company's own board** is looked for: one you watch, or one found by name, as `find_board` would.
  If the same job is posted there, that's what is tracked: its title and Apply open that posting, and the alert's
  link is kept in its notes and as a small second link in its card's meta line.

Jobs already tracked are left as they are: the same link, or the same company and title, from a board you
watch or an earlier alert. Each new one remembers where it came from (`via linkedin-alert`), passes through
your filters, and is in the next digest. Sponsored listings in Indeed alerts have no job id and are skipped.
`--no-follow` reads no links at all; `--all` lists every new job, filtered out or not; `--format json` is for
scripts. In Claude, `import_job_alerts` takes the messages (their source, or just the HTML) the same way.

jobwatch never asks for your email password. To read alerts straight from your mailbox instead, give it an
IMAP account in the watchlist, with the password in an environment variable or the macOS keychain. It's off
unless you set it. Nothing is moved or deleted, and unless you set `mark_read` the mailbox is opened read-only
and the alerts stay unread:

```yaml
alerts:
  imap:
    host: imap.gmail.com           # Gmail needs an app password (full mail access: see below)
    user: you@gmail.com
    keychain: jobwatch-imap        # security add-generic-password -s jobwatch-imap -a you@gmail.com -w
    # password_env: JOBWATCH_IMAP_PASSWORD   # or this, instead of keychain
    # folder: INBOX
    # days: 3                      # alerts from the last 3 days
    # every: 2h                    # the page reads it this often too, between checks for new jobs
    # senders: [jobalerts-noreply@linkedin.com, builtin.com, jobalert.indeed.com, noreply@jobright.ai]
    # mark_read: true              # mark the alerts it read as read, so they don't sit unread
```

```
jobwatch alerts --imap
```

With a mailbox set, every check for new jobs reads it too (the page's schedule and its "Check for new jobs"
button, `jobwatch fetch` and `run`, and the MCP's `fetch_jobs`), so jobs from your alerts come in with the
boards'. A mailbox it can't read (no password yet, or a login it refuses) shows as a failed check, and the boards
are still checked. `jobwatch hidden --since 6h --source manual` lists the alert jobs that came in but that your
filters keep off Today, and why.

Mail that skips the Inbox (a Gmail filter to a label) is only found if `folder` is `[Gmail]/All Mail`. To catch up
after a gap, or read one sender, widen a single read; a `--dry-run` records nothing and flags nothing read:

```
jobwatch alerts --imap --sender builtin.com --days 60 --dry-run
jobwatch alerts --imap --install      # daily at 9:15 through launchd (macOS): the last 7 days from builtin.com
jobwatch alerts --uninstall           # stop it (the log is ~/Library/Logs/jobwatch-alerts.log)
```

Reading the same mail twice is harmless: jobs already tracked are left alone.

A Gmail app password isn't limited to reading: it can read, send and delete all of the account's mail. jobwatch
only reads the folder (and with `mark_read`, flags what it read), but that's jobwatch's doing, not the password's. Keep it in the keychain (run
the `security` command in a terminal: it asks for the password, so it never lands in your shell history), and
delete it in your Google account if you stop using jobwatch or think it got out.

## Job lists you're shown

Alert emails carry a site's top few matches; its lists ("Jobs based on your preferences", "Jobs that match your
profile" and searches on LinkedIn, "Jobs for you" and searches on Indeed, "Recommended Jobs" and searches on
Ladders, "Recommended jobs" and searches on MyGreenhouse) show many more. `jobwatch import-list` takes such a list, read in your own browser (jobwatch never fetches
linkedin.com, indeed.com or theladders.com), and tells you how many of its jobs jobwatch already had: its coverage.
The rest are tracked.

The list is read by the extractor, a script that runs on the page you have open:

- **The browser extension:** on the list's tab (LinkedIn, Indeed, Ladders or MyGreenhouse), click the extension's icon to open the side
  panel and press **Read the jobs on this list**. It scrolls each page to its end, reads the cards, goes on to the next page
  (4 by default; the panel's **Pages to read** box sets it, 1 to 30, and the progress line says "page N of M"; a
  long read takes about a minute a page. 30 is the most it reads at once, because lists are sorted by relevance and a
  long read can trigger the site's bot check; a larger number is brought back to 30 with a note under the box. For
  more, run it again from the last page), and shows what jobwatch made of them. On Ladders, the extension reads only the tab you clicked its icon on
  (it has no script of its own there), and "Note jobs while I browse" isn't offered.
- **Several lists at once:** put each list in its own half window, side by side, each with its own jobwatch panel open.
  Chrome pauses the work of a window it sees is not in view (covered, minimised or in the background), so an import
  running in a hidden window stalls; two half windows keep both in view, and both imports keep running. Each panel
  shows its own progress. If another list is going first, the second panel says "jobwatch has the list. Waiting to
  start: another list may be going in first." and carries on by itself.

  ![Two browser half windows side by side, each with a made-up list of jobs and its own jobwatch panel: the left one reads "Checking the jobs: 82 of 250" with a progress bar and a timer, the right one says jobwatch has the list and is waiting to start](images/two-lists.png)
  *Two lists in two half windows. The left one is being checked; the right one is waiting its turn.*
- **An assistant driving Chrome:** `jobwatch import-list --script` prints the extractor. Run its text followed by
  `await JWList.readAll()` on the list's tab (every page of a LinkedIn list in one call; on Indeed and Ladders, where each
  page loads anew, `await JWList.readPage()` a page at a time, going to the link `JWList.next()` gives), then pass the
  records to the MCP tool `import_job_list`, or save them and run:

```
jobwatch import-list list.json --dry-run   # what would happen, nothing recorded
jobwatch import-list list.json             # or - for stdin
jobwatch import-list --history             # each run, and coverage per site over the last week and overall
jobwatch import-list --unplaced            # the jobs tracked from a list's text alone, and why (--format json)
jobwatch import-list --unplaced --source indeed --since -7   # one site's, first seen in the last 7 days
```

Each record is `{source, id, title, company, location, pay, posted}`. A job already tracked (its link on the site, or
the same company and title, "Sr." and "Senior" alike) is counted. Each new one is looked for on the company's own
board, as an alert's job is, and tracked from there as new, whatever your filters say: they decide what Today shows,
not what's tracked. One that isn't found there (no board under the company's name, or not that title on it) is
tracked from the list's text and listed as couldn't place; watch its company's board and `jobwatch alerts --backfill
--again` fills it in. Every company seen counts toward [Companies to watch](#companies-to-watch).

`--unplaced` lists those jobs later, newest first: company, title, place, site, key and why they weren't placed (`no
board found under its name`: watch the board once `jobwatch find` finds it, or give `find` a link to the careers
page; or `not on its board`: the company's board is known but the job isn't on it, so it may be closed or posted
under another title). Each import records the reason; for a job imported before that, it is taken from the run kept in
`import-list.jsonl` or, failing that, guessed from what's known of the company now (shown as guessed). A job that has
since been found on its board drops out. The MCP tool is `list_unplaced_jobs`.

**MyGreenhouse** (my.greenhouse.io) is read the same way: its "Recommended jobs" and job searches are the companies'
own Greenhouse postings (`/jobs/<board>/<id>`), so each is read from its company's board, watched or not, and tracked as a
new job. A company whose board isn't on your watchlist is listed under "Boards not on your watchlist" (and in the
suggested boards, where one step adds it). Its **Applications page** (my.greenhouse.io/applications, which loads its cards
as it scrolls) is a reconciliation: open it and press **Read the jobs on this list**, and jobwatch says which of your
applications it has the same, has under another status, or is missing (`jobwatch import-list apps.json` prints the same
lists). `--add-applications` (or the panel's **Add N as applied**) records the missing ones as applied. The page says only
"Applied · Last week", so the day applied is worked out from it, a week back for "Last week", 30 days for a month, and the
job's note says it is approximate; an application whose age can't be read is not added, so it isn't dated today. No
reminders are made. A record of that page has `kind: "application"`, `status` and `applied` besides the usual fields; a job's
has `board`.

**Ladders** is a list of the companies' own jobs, and you apply on the company's own site, never through Ladders (not
its Apply4Me, a paid service that applies for you). A Ladders record also has `url`, the job's page there. That link is
only a reference: it goes in the job's note, never in its link. The job's link is the company's board posting when it's
found there; a job not found is tracked with no link, and its note says to apply on the company's own site. Ladders'
pay is its own estimate (starred on its cards), so it goes in the note too, not in the job's pay. Ladders' Apply
Manually is a button with no link in the page, so the company's posting is looked for by the company's name.

Coverage is per site: the share of the list's jobs jobwatch had found on its own (tracked, over everything seen). A
job an earlier import added counts as one jobwatch missed, so a list imported twice shows the same coverage, and
says "Same list as before: nothing new" when most of it was imported already. Titles lose LinkedIn's screen-reader
text ("with verification", "Selected, ...", the title said twice) before they're matched. Each run is kept in `import-list.jsonl` next to the database.

## Status updates from application emails

The emails that tell you how an application is going (a "thank you for applying" confirmation, a rejection, an
interview invitation or scheduling link, a take-home assignment, an offer, a recruiter's reply) can be read for
you. Save them the way you would alerts and give them to `jobwatch inbox`. It proposes; you decide:

```
jobwatch inbox ~/Downloads/replies/                # what each email says, nothing recorded
jobwatch inbox ~/Downloads/replies/ --apply        # ask y/n about each proposal
jobwatch inbox ~/Downloads/replies/ --yes          # record them all
pbpaste | jobwatch inbox -                         # one message's source, from the clipboard
```

Each email is sorted into a confirmation, rejection, interview or scheduling email, assessment (take-home, coding
test), offer, or other (a recruiter's reply), by the phrasings and senders of the common applicant-tracking
systems in `jobwatch/data/inbox.yaml`. It's matched to the application by the sender's domain or name, how the
body names the company, the requisition or posting id and the job's title. A proposal gives the application,
its status now and the one suggested, a dated note quoting the decisive phrase, the email's date, sender and
subject, and how sure the match is and why. Recording one sets the status and adds the note, as `jobwatch mark`
does; a rejection also clears the next step and follow-up day, and an interview, assessment or offer sets a next
step when there's none.

A status only moves forward. A confirmation that arrives after you're interviewing isn't a proposal, and an email
about an application that has ended is a note at most. Emails that match no application (or several, with
nothing to tell them apart) are listed with the company they seem to be from, so you can `jobwatch add` it.
`--format json` is for scripts. In Claude, `read_status_emails` takes the messages the same way and returns the
proposals, each with the `mark_job` arguments that record it; the assistant shows them to you, and calls
`mark_job` only for the ones you confirm. jobwatch never asks for your mail password and reads no network.

## Companies to watch

jobwatch only checks the boards on your watchlist, so a company you never added is never checked, however good
its jobs. Alerts show which ones you're missing. Each job that comes in from an alert or `jobwatch add`, from a
company whose board you don't watch, is noted with its company; so is each new Hacker News post that passes your
filters, when you watch the Who is hiring thread. `jobwatch suggest` lists those companies, the
ones with the most jobs that pass your filters first (a job from last week counts more than one from last
season: one `suggestions.half_life` days old, 30 unless set, counts half), `suggestions.limit` of them (10
unless set; `--limit 0` lists all), with a few of their titles and their board. A company where you have an
application in flight (applied, and no no yet) comes first whatever your filters say of its jobs, with "you
applied to: ...": watching its board is what catches the job reposted under a new req.

```
jobwatch suggest                       # companies to watch, and the board to add for each
jobwatch suggest --add Umbrella        # put its board on the watchlist
jobwatch suggest --dismiss Hooli       # don't suggest it again
```

After changing your filters, or for HN posts fetched before they were noted, `jobwatch suggest --rescan` notes
the companies of the open posts already in the state file first (nothing is read from the web; running it again
counts nothing twice).

The board is the one a job was found on when the alert import matched it there (or the one an HN post links
to), else one found under the
company's name the way `jobwatch find` looks (check its titles: a guessed name can belong to another company).
Each company is looked for once, and what's found, or that nothing was, is kept in the state file. `--no-lookup`
lists what's known without looking. When no board turns up, give `jobwatch find` a link to its careers page.
`--add` rewrites the watchlist the way Settings does, keeping the old one as `.bak` (comments and layout in a
hand-written file are kept). On the page, the same list is on Today with **Add** and **Dismiss**; in Claude,
`list_suggested_boards` gives each company's `add_board` arguments, and `dismiss_suggested_board` drops one.

### When a board can only be found from a link

For some systems jobwatch can find a company's board from its name: Greenhouse, Lever, Ashby and a few more put the
company's name in the address. Others don't. A Workday board's address has a tenant code and a site name, an Oracle
Recruiting Cloud or Jibe site is on a host of its own, an Avature portal or an iCIMS site may be on the company's own
domain, and a careers site that lists its jobs in a sitemap is just its host. None of those can be guessed from
"Initech", but a link to any page on them (the company's careers page, or one of its jobs) names the board.

So when you press **Watch its board** on a company's page (or **Find it from a link** on a company in Companies to
watch) and the name finds nothing, the page says so in place and asks for a link: paste the company's careers page or
any one of its jobs and press **Find board**. It shows what it found in plain words ("Workday board, 100+ open
roles") with a few of the board's job titles, so you can tell it's the right company, and two buttons: **Watch this
board** adds it to your watchlist (comments and layout in the file are kept; the old file is saved next to it with
`.bak` added), **Not this one** drops it and asks for another link. Right after adding, an **Undo** button stays
for eight seconds. Nothing is added until you press **Watch this board**.

When you add a job from a link (Add a job, Add an application, or a link given to a job added by hand), and its
company's board isn't on your watchlist, the same offer appears right there as **Watch <company>'s board**. If the
link is a job on a board jobwatch reads (a Greenhouse, Lever or Workday job link, say), one click adds that board; for
a company's own careers site the link is looked at first and shown for you to confirm. With `suggestions.auto_watch`
on, a job you added from a link also counts as the proof the rule asks for ("one of their jobs is on the board"): each
check looks at the link, and watches the board when the company meets the rest of the rule (you applied, an office
near you, or `suggestions.min_jobs` matching jobs).

To stop adding boards by hand, turn on `suggestions.auto_watch`. Each check then adds a company's board when you've
applied there (and haven't heard no), it has an office near you (`filters.nearby_offices`), or it has
`suggestions.min_jobs` matching jobs (two unless set; one watches every company with a job you'd take). The board has to be proven first: one of the company's jobs links to it, or, for a board found under
the company's name, one of its job titles (three words or more, level aside) is open there. A guess that isn't proven
stays a suggestion, for you to judge. A link can show a careers site on the company's own domain, which no name would
find. Up to 10 boards are added and 10 companies looked into per check, each at most once a week, so a long list joins
over a few days. What was added shows on the Activity tab, and a dismissed company stays out.

Staffing and recruiting agencies and colleges are never watched this way (unless you applied there): an agency's
jobs are its clients', and a college's board is mostly campus jobs. They're told by the name ("Staffing",
"Recruiting", "Talent", "(agency)", "University", "College"...), by an industry the jobs name, or by an agency's
posting text; `suggestions.never_watch: [Globex Staffing]` adds names. To watch a company whose jobs don't pass your
filters today (so a good role there later is seen), name it in `suggestions.watch_always: [Initech]`: each check adds
its board with no matching job needed, found the way `jobwatch suggest --add` finds it (a board one of its alert jobs
is on, else one found under its name); `never_watch` still wins. Before lowering `min_jobs`, see what it would
do, with nothing added or looked up (`watch_always` shows as its own group):

```
jobwatch suggest --preview-auto --min-jobs 1
```

It lists the companies it would watch by where their board stands (proven: added over the next checks; guessed or
not looked for yet: looked into, a few each check; none found), and the ones it leaves out, with why.

Alerts only bring a sample of each site's jobs, so a list of companies hiring (a post, an investor's portfolio, a
ranking) can name ones jobwatch has never seen. `jobwatch scan` checks them all at once: it finds each one's board,
reads it the way a check does, and lists the jobs that pass your filters, companies with one first. `--add` watches
each board with one of them (`--min N` for more): a list you picked is worth more than an alert's sample, where a
single job is often a staffing firm's, so `suggestions.min_jobs` isn't used. A board whose roles name another
company (one guessed from a shared name) is reported and never added. A long list takes minutes: each company is
said on stderr as it finishes (`[12/75] Hooli: lever:hooli, 3 matching`), and the report follows at the end.

```bash
jobwatch scan Hooli Umbrella "Initech Labs"   # names, careers-page links or source:board entries
jobwatch scan --file hiring.txt --add         # one a line, # for comments; - reads stdin
```

A board that has failed or come back empty for three checks over at least three days is said once on the Activity
tab, in case the company moved to another job system; if every board fails at once, that's your network, and it counts
against none of them. A board that takes `slow_boards.seconds` (120 unless set) or more to read is read every
`slow_boards.every_days` days (2 unless set; 0 reads every board on every check), so one huge board doesn't hold up
the rest; `jobwatch fetch --all` reads them all now.
