# Changelog

## Unreleased

- Fixed: **a form opened with a card's Apply is that job's, on any host.** An applicant-profile page behind a
  company's own login named no job jobwatch keeps, so the panel offered no resume ("jobwatch can't read that link").
  The jobwatch page now tells the extension which job an Apply press opened, the extension remembers it for that tab
  (six hours, until the tab closes), and the form's address is kept on the job ("Its application form: …", with and
  without its query), so every later step and Submit find it too. A tab opened any other way is matched as before.
- Fixed: **a date picker is no dropdown, and a start date is never guessed.** A text box with a calendar button, a
  date-format placeholder or a calendar popup was read as a list and written "2 weeks" or "No matching option". It is
  a date box now: filled only from a date your settings really hold, in the box's own format, else left to you.
- Changed: **"Need you" lists what the plan left to you, with why.** A date a form wants in full (MM/DD/YYYY) when
  your profile has only the month, a certificate number it lacks, a start date, a home address not in Settings, or no
  choice reading like your state: each row says so instead of staying empty and quiet, and the month-only date offers
  `07/DD/2022` to finish.
- Added: **"Have you ever been employed by <this company>?" is answered No** unless your profile's roles name that
  employer (then it is yours to answer). The company comes from the job or the page, never from a list.
- Changed: **Education entries are listed newest first** (by the year each ended, then the higher degree), whatever
  order profile.yaml lists them.

- Changed: **Rescan fills what it finds still empty once Fill was pressed on the page.** It only listed the leftovers
  ("1 to fill") and wanted a second press, for example after a resume that could not be matched the first time. Without
  a Fill on that page it still only reads; pay held for the person's click still waits for it.
- Changed: **cover letters are drafted on the go, only for forms that ask.** Prepare, Do what's missing, Batch Prepare
  and the overnight run no longer draft a letter, and a packet is Ready without one (a letter you have is still checked
  and shown; **Draft a cover letter** in Prepare makes one on request). When a form filled with the extension has a
  cover letter field, its side panel shows a Cover letter card: the job's letter goes in if it isn't older than the
  resume, else the Fill press drafts one (the same draft, rules and final check), puts it in the box or attaches it as
  a PDF, and shows it to read before Submit. A failed draft says why with Draft it again; a form with no such field
  calls no model.
- Fixed: **a form whose company posts its title more than once finds its job.** A form on another board for a job
  queued with its tailored resume said "doesn't track this job" when the company also had a skipped job of that
  title: the name fit two, so nothing was matched (while Save this posting found the job). The one queued or applied
  to is taken now; with several, the resume card asks which one and remembers it. A form told by its name is kept in
  the job's note ("Its application form: …"), so its later steps, and its answers at Submit, find the job by its
  address alone.
- Fixed: **an Education entry's From and To (Actual or Expected) year boxes are filled.** They were treated as "yours
  to give" and left empty. An `education:` entry in profile.yaml may carry `start_year` and `end_year` (the end falls
  back to the last year in `dates`); the resume still prints `dates` as written.
- Fixed: **Fill's Add Another no longer stops with "jobwatch took too long to answer".** Every read of the form asked
  jobwatch for your past answers, and finding them read every job in the store (seconds on a big store, past the
  extension's 20 on a busy Mac). Only the jobs whose package keeps answers are read now.
- Fixed: **an application form finds the job it is for.** Its address with /apply, a tracking query or the posting's
  copy suffix (R0123456-1) finds a job kept at the posting's link; a job kept from another board (a careers site whose
  Apply opens another system's form) is told by its company and title, as Save this posting finds it. A resume build for a job jobwatch
  doesn't track offers "Save the posting and tailor one" instead of Try again.
- Fixed: **the review dialog follows the application.** It kept saying "Next: apply" after you applied: it now reads
  the job again when you come back to its tab or window, and every 20 seconds while the form is open, says Applied
  when the extension recorded it, takes the job out of Ready to Apply and offers the next packet in the morning review.
  An "I applied" button sits beside Apply all along (Mark applied's own path, with an 8-second Undo), and after Apply it
  asks "Did you submit it?" when you come back: only a click marks it, never a guess.
- Fixed: **the extension no longer records an application at the first Submit when the site then asks for an emailed
  security code.** A page asking for that code is not the confirmation; the page after the code is.
- Changed: **the fit scorer's own pay read is kept as the job's pay.** The scoring call already returns the posting's
  range as fields (low, high, currency, period), checked against the posting's words. It now also says when the
  range spans geographic markets. Scoring keeps that range on the job, marked as the model's, so the card, Apply
  next's floor check and the queue all use it. A pattern's read never replaces it, and a board's next fetch keeps it
  while the text is the same. There is no extra model call: an unscored job keeps the pattern's answer, and
  `jobwatch text-gaps --apply` backfills from scores already made. Stored scores stay valid; nothing is re-scored.
- Added: **Ready to Apply, first in the Queue.** Jobs whose packet is finished (their own tailored resume, a cover
  letter, an ATS check of that resume that passes the ready bar), from Batch Prepare, the overnight run or a Prepare,
  come first under a "Ready to Apply" heading with their count, best fit first, then the newest packet. Each card shows
  Resume, Letter and ATS chips and when the packet was made ("Prepared last night 11:12 PM"); Review opens the morning
  review. A job under Not now (a company limit, an application in flight, on hold, closed) is never in it.
- Changed: **Apply next waits for an answer.** A queued job at a company where you applied in the past 30 days, and
  that application is still open with no answer, is no longer ranked: it is under Not now as "Application in flight
  (applied Dec 1)", and the overnight packets leave it out. An older open application that never answered, and
  rejections there, leave the job in the order with its flag, as before.
- Fixed: **a pay range with words between its figures is read** ("ranges from $140,000/year in our lowest geographic
  market up to $185,000/year in our highest", "between $150K for a new hire and $190K"), within one sentence and with
  no other figure between, so such a job no longer shows "pay not posted" with an estimate, and Apply next checks its
  posted top against your floor. A range said to run across geographic markets reads "$140K–$185K (lowest to highest
  market)", so its top isn't taken for your offer. A board's jobs get it at their next fetch; a job added by hand or
  from an alert with `jobwatch text-gaps --apply`.
- Added: **a company's limit on applications** ("2 applications per 60 days"). `jobwatch limit set NAME MAX DAYS`
  (`clear`, `list`; the `set_company_limit` tool over MCP) keeps it, and every application there counts from the day
  it was sent, rejected and withdrawn ones too. Its jobs show a chip after the company line ("2 of 2 used, opens
  Jan 3") on Today, the Queue, triage, quick apply, the sheet and the job dialog, whose Why says to hold off with the
  days sent. With every slot used, Apply next, `jobwatch queue` and `list_queued_jobs` put the job under Not now with
  the day it opens, the overnight packets leave it out (and say why), Batch Prepare's quick picks pass it over, and a
  packet already made waits on its row behind a "Limit reached, opens ..." button instead of Review.
- Fixed: **the extension fills Workday's My Experience list sections.** Work Experience and Education shown only as an
  Add button were never added to (only sections that already had an entry were); now each gets one entry per role or
  degree on file. Each certificate goes in the Attachments box of its own certification entry (it said "no box for
  supporting documents" before the entry existed, then put every file in the first entry's box). A blank "Websites 1"
  the page draws after the first read makes the panel read the step again and is filled with the late fill, instead of
  being counted as an entry to add and left empty. When adding entries stops short, the panel reads the form again and
  says why: it used to keep its first read, so the check of what the page kept looked up fields under old numbers and
  called Skills "emptied again".
- Fixed: **the extension fills Greenhouse's Education School dropdowns.** Greenhouse draws each Education entry under
  a plain "Education" line, so its School and Degree weren't read as an entry's, and the School list shows only its
  first 100 schools until you type, so your school was never in it and School stayed in Need you. Entries are now
  numbered by their place, each School gets the school of that entry's degree (the Degree already chosen there decides,
  else your profile's order), and Fill types the name, waits for the search's own results and picks the entry that is
  plainly your school (exact, else the only one starting with or holding the name); with none it says so for you to pick.
- Fixed: **attaching a file under a name already in the package replaces the old copy** instead of keeping both
  ("Resume-2.pdf"). The old one is moved to the package's `.removed` folder; a copy marked as sent is never replaced.
- Fixed: **`jobwatch contact` no longer lists a site as a person.** A note like "applied from Indeed" took the site
  as a first name after the cue "from". Job boards, mail and chat tools, and the companies of your tracked jobs are
  never taken as names in your notes.

- Fixed: **Today opens with less work.** Each read of a fit score matched every gap line against every guardrail with
  the line's accents dropped again for each rule; a line is now matched once per set of rules. Keyword relevance and
  the "tech office near you" title check are kept by posting text and title, and a job's score is read once per list,
  not twice. A warm Today list takes about 0.7 s of CPU instead of 1.5 s, its second call 0.25 s instead of 0.35 s, and
  the first of each after a restart several seconds fewer. `jobwatch timing` now times Today's second call with the list's token, as the page makes it (before,
  it timed a call that worked the whole day out again), and `--top N` lists more of a profile.
- Fixed: **a board behind a bot check is no longer "Busy (429)".** An HTTP 429 that carries the
  `cf-mitigated: challenge` bot-check header is not "slow down": it is not asked five times, Activity says "Blocked by the site's
  bot check", and the board is paused to one attempt a week. A plain 429 behaves as before.
- Added: **previous and next arrows in the job dialog** ("3 of 12", also the Left and Right keys) step through the jobs
  of the list it was opened from; Esc closes it and the focus goes back to where it was opened. The place note in Why
  now links its city, as the card does.

- Fixed: **a job added from a page is no longer called "Jobs".** The extension takes the posting's own title (its
  JobPosting markup, then og:title, then the most specific h1) before the page's title, and skips a section name
  ("Jobs", "Careers", "Open positions"). A link to a page that lists several postings now says so ("paste the posting's
  own link") instead of adding the first of them.
- Fixed: **the Insights pop-up tables' heads line up with their values** (numbers right, text left), with the job
  tables' head icons and colours, pinned while the rows scroll.
- Fixed: **a redo with a note from the page runs the ready bar, as Prepare does.** The rebuild is followed by the
  keyword check and the bar (`prepare.ats_floor`), which puts your confirmed keywords back on and rebuilds once if it
  can; before, only Prepare and the overnight run reached it, so a redo could leave a resume under the bar. The answer
  carries the bar's words (`gate`).
- Faster: **resume-kit's version list is asked for once and kept** until a file in its `variants/` folder changes
  (a draft, a rewrite, a file added or removed), instead of a fresh `resume list` program for every Prepare step,
  redo, score and final check. A version resume-kit can't read comes with an `error` and no longer stops the rest.
- Fixed: **the job tables' action buttons line up.** Every action has its own column on Today, Queue and Applications,
  Prepare and Review share one width, and Snooze, which only some rows have, stands left of the rest. The head row has
  an icon and colour per column and stays in sight while you scroll, also in a table that scrolls sideways.
- Fixed: **a people-management must-have no longer slips past knockouts when the scorer read a requirements section
  as optional.** A line under a requirements heading that asks for people management, on a posting whose fit score
  called that ask not required, is flagged again; a model reads each such line once (kept in
  `manage-judgments.json`, during scoring, the overnight Prepare run or `jobwatch knockouts --judge`) and its answer
  decides. New scores are told that a requirements heading's lines are must-haves; stored scores are not made stale.
  `jobwatch musthaves` counts the scores with no must-have at all and the asks read as optional.
- Changed: **the Queue's "Prepare several" panel is now a Batch Prepare button** beside Quick apply. It opens a large
  window with the batch, the overnight run, last night's summary and the job picker; while a batch runs, the button
  shows its progress and seconds.- Fixed: **the final check no longer leaves a packet with fewer keywords than it reports.** When Prepare's final check
  puts the resume right (a summary claim, a swapped bullet), the keywords you confirmed that the fix took out go back
  on, and the keyword count and the ready bar are measured again on the new build, so "18 of 29" is never kept over a
  resume that shows 14.
- Fixed: **a resume taken off a form can be attached again.** After Remove from the form, or the page's own remove
  button, the extension's side panel reads the box as empty (even when the page keeps the old name or file behind it),
  offers Attach it again, and no longer records a removed file as sent.
- New: **a ready bar for packets.** A packet counts as ready once its tailored resume shows 70% of the posting's real
  keywords (`prepare.ats_floor`, Settings > AI > Prepare). Under it, Prepare adds keywords you already confirmed and
  rebuilds the resume once within your Claude caps; still under, the packet says "Needs work" with what it misses,
  and the overnight shelf doesn't count it. It never adds a keyword you haven't confirmed.
- New: **a notice when a strong fit lands.** A job newly scored at 85 or more (`notify.fit_at`) brings one
  notification, grouped when several land, held during quiet hours (`notify.quiet`, 22:00-07:00). Never for jobs you
  applied to, skipped, held or found closed, and no flood of old jobs on a first run or a rescore.
- New: **Suggest times** by an application's rounds offers free times in the recruiter's time zone, as text for your
  reply (you send it), and a round set on top of another shows the clash. The MCP tool `suggest_times` does the same.
  With `jobwatch[calendar]` and your calendar's private iCal address in the Keychain, it also avoids your busy times,
  repeating events and time zones included. Your hours: `calendar.hours`.
- Fixed: **overnight packets cost less and are quoted honestly.** A batch request no longer pays to write a prompt cache
  nothing reads, and the final check is no longer asked (and paid for) again when its step is replayed. The estimate is
  what your batched packets really cost, with how long they took, in place of a figure several times too low.
  `python scripts/prep_costs.py -c WATCHLIST` lists each packet's requests, round by round, with tokens and dollars.
  With resume-kit updated too, its bullet picks are no longer cut off or asked again when several jobs are prepared.
- Changed: a tailored resume's summary is asked for as a high-level account of recent work in plain sentences, led by
  what you built rather than job titles; tool and case counts and percentages stay in the job bullets.
- New: **Prepare several at once** on the Queue tab. Tick jobs and each gets the full packet (tailored resume, keyword
  check, score, cover letter, final check, How this was made) in the background, now at the normal price or
  overnight at half price through the Message Batches API. Each job shows waiting, running, ready or failed with a
  plain reason and a retry; the state survives a reload and a restart; a step-through review opens each ready packet.
  The estimated cost shows first, and the credit caps hold. Nothing is ever marked applied.
- New: **an overnight run** (off by default; Settings > AI) keeps a ready shelf of the best queued jobs at a fit floor,
  prepared through the batch API at a clock time, with a summary of what it left out and why. Watchlist:
  `prepare: {overnight: {on: true, at: "22:00", ready: 5, min_fit: 80}}`.
- New: **"What should change?"** in the Prepare dialog, by Rebuild resume and the cover letter: a note for now or for
  tonight's batch, for this job or every job tonight, kept for later nights if ticked. A note can only reorder, pick
  or reword confirmed facts, and says what it can't support. The old resume is kept aside and the dialog shows what
  changed.
- Changed: **past rejections at a company are weighed by how far they got.** Two after a screen or interview in the
  past 6 months say "Hold off", never "Skip it". Rejections with no call on record never hold a job back: two or more
  only add "find a referral first". Older ones don't count, and a live conversation there still outweighs them.
- Fixed: **a company-wide office policy** ("hybrid for our office-based roles") no longer makes a remote job read
  as on-site or hybrid.
- Fixed: **"C2C" meaning a finance process** ("Billing Specialist (C2C)") no longer marks a company as a staffing firm.
- Fixed: **a job found closed leaves Today at once**, with a toast that says why and an Undo. It stays on the
  company's page, marked closed; a queued job stays in the queue, marked.
- Fixed: **a posting put up by a hiring intermediary** ("Globex is collaborating with Initech to connect them
  with...") now shows the employer as the company, "via" the intermediary, tagged like a staffing firm's, and the
  company's notes and duplicate checks go by the employer. The fit scorer's reading of the posting judges it, with the
  opening sentence's wording until a job is scored. Jobs already kept are renamed once; `jobwatch client KEY --clear`
  puts one back.
- Fixed: an intermediary's postings no longer count as its having an office near you.
- Fixed: a card's title now takes two lines before it is cut, so openings that differ only at the end of the title
  no longer look like one job listed twice.
- Changed: **Settings is laid out anew.** A menu down the left lists its sections, each with a line on what is set
  (and Save under it); each section opens with a banner and a small picture, and its cards sit side by side in their
  own colours, their questions under small headings. Pay and skills join your goals in a new Goals & pay section,
  Companies to watch moves to Your search, and long explanations open from a "How it works" button. Old links to a
  section or card still work.
- Changed: **a queued job's card spells out Remove and Details**, as full buttons beside Hold. Remove stays quiet and
  turns red only under the pointer. Hold is now a calm blue with a pause icon everywhere, not red, and Snooze has a
  clock.
- Changed: **both pay fields in Settings > Your goals say who sees them.** The target is offered for a form's salary
  box, so an employer can see it; the lowest you'd accept is never typed into forms.
- Fixed: a resume score made before the resume now kept with the job was shown as if it still applied. Cards, the
  applications list, the details and `jobwatch show` now mark it "older".
- New: **see what each pay floor keeps, where you set it** (Settings > Your search, and the Pay part of Today's
  Filters). A bar for no floor and a few floors around yours shows how many open jobs each keeps and the difference
  from your saved one, counted by the same filters that hide jobs. Click a bar to put it in the field; nothing changes
  until you save.
- Fixed: Save failed on the demo page (the sample watchlist named `pay` twice).
- Changed: **jobwatch no longer confirms a keyword by itself.** With `ats: {auto_add: facts}`, only a keyword you
  already confirmed goes on a resume without a click. A new one that a fact says in the same words now waits for your
  click, with the fact shown. Keywords an earlier version confirmed this way are still in resume-kit's `terms.yaml`
  and are listed in `ats-auto.json` beside the state file: remove any that aren't true. A keyword you take off a
  job's resume is also no longer put back there by itself.
- New: **Prepare ends with a final check of what it made.** After a new resume or cover letter, it reads both the way
  a careful reader would (with resume-kit's `resume verify`, one model call): a summary claim your facts don't back,
  one fact told twice, a role that doesn't open with what the posting asks for, a phrase printed in three lines, a
  Key skills keyword its fact only says inside another word, a certification left off, and how full the last page is;
  in the letter, a claim it couldn't trace, a claim the resume check found overstated, and a letter older than the
  resume. It fixes what it safely can in the resume (never adding a fact) and builds it again; what still needs your
  eye is listed beside each document in the dialog. A resume already sent is only checked.
- New: **"How this was made" in the Prepare dialog**: each model step (bullet picks, headline and summary, keywords,
  the check, the cover letter, the score) with the model that answered, the route (Claude API, agy, this computer),
  the effort sent, the tokens and their cost at the spend ledger's prices, the total and the Claude credit left. A
  cached answer says it cost nothing new; a model that didn't answer says why the next one took over.
- New: **Settings > AI & fit scores > Prepare** chooses the model (a step of `llm.order`) and the Claude effort for
  Prepare's writing steps and for its final check (`prepare:` in the watchlist). Unset keeps the order as it is.
- Fixed: a keyword found only inside a hyphenated word ("Kafka" in "Kafka-compatible") is no longer added to the
  resume's Key skills line by itself.
- Changed: **drafted recruiter replies take no side on contract or permanent work**, and no longer name a level for
  you: a clearly junior role is turned down by asking for roles closer to yours. To keep your own stance, edit the
  Recruiter reply prompt (Settings > Prompts, or `jobwatch prompts edit reply`).
- New: **a Hold button on queued jobs.** A held job leaves the order for its own "On hold" list on the Queue tab, with
  your reason (optional), the day, a "Back to queue" button and Undo. It is still a line in the job's note, so holds
  you typed by hand show there too.
- New: **the update window says when the extension needs a reload**, and marks the updates that change it. After the
  deploy a **Reload the extension** button stays in the top bar until you say you did. An update that only changes the
  extension now raises the update button instead of waiting for the daily deploy.
- Fixed: opening a new or older state file from the page and a command at the same moment could fail with "database
  schema has changed". Its tables and columns are now added one opener at a time, and an up-to-date file is only read.
- Fixed: **Extension not updated** no longer shows for changes Chrome never runs (tools, documents, comment lines), and
  its window now says what to do, since reloading alone can't help while the folder is behind.
- Fixed: **an update now reaches the folder the browser extension is loaded from.** A deploy moved only prod, so
  reloading the unpacked extension after pressing the update button could load old code. A deploy now also
  fast-forwards your main checkout (when it is on main and clean), and when it can't, its output, Activity and the top
  bar say the extension was not updated and why.
- Fixed: **Companies to watch no longer asks for a link your saved jobs already hold.** A job that came in from a job
  site can have the company's own job link as its second link or in its posting text. Those links are now tried first,
  and a board is taken only when it lists the job or names the company as the employer.
- New: **you can review what the extension learned from you.** The side panel's "Learned from you" section lists each
  question you answered by hand, the answer kept, and what it replaced. Edit changes what later forms are offered and
  "Don't reuse" (with Undo) offers it no more; neither changes the record of what you sent with the application.
- Fixed: clearing or retyping a box on a later page of an application already sent no longer changes the record of
  what was sent.
- Fixed: **the top of a tailored resume is no longer busy.** The model was asked for a headline with three to five focus
  areas and a summary of 4 to 7 sentences. It is now asked for one line (the title and two focus areas) and about four
  lines. resume-kit (the newer one) holds it to that, and also picks only the skill lines the posting calls for, with the
  bullet saying what you lead first in each role. Your own headline and summary are never refused for length.
- Changed: **the keyword pass no longer asks you to type what your facts already show.** A model judged each missing
  keyword only as "shown" or not, strictly, so work a fact plainly implies (a billing service with failover for "service
  reliability") landed in the same blank "your own words" box as a product you never used. Each keyword now
  gets a verdict: shown or implied (one click adds it, with the fact and a line drawn only from it), unsure (the box
  starts from the closest fact), or not in your facts (a product or credential none of them names, or a guardrail:
  collapsed out of the way, still overridable). One call per job, kept; the page shows the word match at once and the
  verdicts when they land. Guardrails always win; nothing is added without your click.
- Changed (with the next shortlist-ai): a years requirement partly met counts for the share of the years you have
  (5 of 10 is half, 9 of 10 nearly all) and never caps a fit score. `jobwatch scores --recompute --years-short` works
  those scores out again with no model call; `--save FILE` and `--since FILE` show what moved.
- Fixed: the advice no longer says most must-haves are "missing" when many are partly met: it says how many are
  fully met.
- Fixed: **the extension now says what Fill passed over, and keeps saying it.** A certification the form's list
  lacks was named once, then dropped at the next read of the form, so its section reached the review page empty with
  no word. A new "Not filled" card names each one with the searches tried, why, and what you can do, plus any empty
  section jobwatch adds nothing to (Languages). Each line stays, step after step, until you dismiss it. The list is
  also searched by a certification's abbreviation, and an entry that is that abbreviation is picked.
- Fixed: **a degree you hold now counts in the fit number, not only in the gaps.** A requirement your degrees meet was
  read as met while the number stayed as scored, so the job could stay under your cut. The number is now worked out
  again from the verdicts, with no model call. Lines that offer a substitute ("relevant experience may be considered
  in lieu", "or 8+ years ...") and "CS" as a subject are now recognised. `jobwatch scores --degrees` shows what
  changes.
- New: **`jobwatch vc-gap`** finds what VC portfolio boards don't show. A fund's board is read only for its newest
  roles, so a company whose recent ones all miss your filters is never suggested. This takes the companies seen only
  there, keeps the AI and security ones (a model judges, from company names and public job text), reads each one's own
  board (only when it is verifiably theirs) and reports those with an open job that passes your filters, however old.
  The command adds nothing. `--explain COMPANY` lists every role the fund's board itself shows for it.
- New: **that now happens by itself.** With `suggestions.auto_watch` on and a `vc:` board watched, a scheduled check
  (the page's, or `jobwatch run`) does it once a week, after the check, and watches the boards verified as theirs that
  have `min_jobs` matching jobs, never a staffing firm's or one on `never_watch`. Activity says which and why;
  `suggestions.vc_gap: false` turns it off.
- Fixed: a board entry that differs only in letter case from a watched one is now recognised as watched where the job
  system ignores case (Greenhouse, Ashby and others), and `find --add` no longer renames a watched board to the name it
  was looked up by. `jobwatch discard source:board` also takes the exact entry of a board you no longer watch, and
  drops the jobs saved under it except the ones you acted on or noted.
- Fixed: looking for the board of a company with brackets in its name ("[24]7") no longer fails.
- Fixed: self-identification answers on a multi-step form: sex asked inside a long legal paragraph (told by its Female /
  Male choices), race choices that all end in the same "(United States of America)", and a veteran status of "None" on
  a list that says "I am not a veteran". The live check gains `row` (a question's plan row, never its value) and
  `details` (which applicant details are set).
- Fixed: **more of a multi-step form fill, checked on a live form again.** Education entries the site re-sorted after a
  save are matched to your degrees by the school each one shows, so a GPA or field never lands beside another school.
  Yes/no dropdowns whose own name is only "Select One" are read by the question in their legend (every one was "Select
  One" and left empty). A sponsorship question followed by a paragraph saying what it means is read by the question
  itself and answered from your settings; one with a second question or a turned-around instruction is still yours.
  After Fill finds none of your certifications in the form's list, the panel stops offering to add entries for them.
  The live check gains `questions`, `trash` (only an empty entry you agreed to take out), `fill --suggest` and
  `refresh --server --fresh-data`; `scrub_structure.py` turns a saved step into a test fixture, and
  `tests/test_live_shapes_browser.py` runs the real fill code on two such steps.
- Fixed: **the extension's multi-step form fill, checked on a live form.** A Degree list read only the School's chosen entry
  as its choices; School and Field of Study were emptied again when the page picked the one matching entry itself; a
  certification the form's list lacks went in as the list's highlighted entry; "Filled 0" after Add Another. Lists
  that name your degree, school or field their own way ("MS" for a Master of Science) are now picked by a model
  (`POST /ext/pick`, your model order; a local model by default, a pattern only when no model answers) and marked
  "check it". GPA fills from `education[].gpa`; contact details (address, phone) are never offered from past answers.
  `chrome-extension/tools/live_form.py` runs the extension on a live application form in a test window (your sign-in, a
  copy of your data, never Submit) and reports each field as filled, wrong, empty or needs you.
- New: an imported job list's jobs posted under a job site's name (Ladders, Jobgether) are **reposts**: no board is
  looked for under that name, they are counted and listed apart from "couldn't place", and each gets a note. A short
  known list tells them; with `llm.order` set, your models also judge the other new names (names only, once each).
- **Extension:** once a job list's pages are read, the panel says so and why (the list ended, or your page limit),
  and the tab no longer stays on an empty page past the last one.
- Fixed: **`jobwatch find source:board`** (and `find_board`) takes the entry as exactly that board. It was looked up as a
  company's name, so `find ashby:initech --add` could add Ashby's own board; no board is guessed from an ATS's name now.
- Fixed: "Your first one is in the queue!" shows only for the first job you ever queue. Settings and the filter dialog
  say that your first place also gets its own button on Today. Closing the server stops its scheduled checks.
- New: **Today's Where chip for your own area.** Beside Any, Remote and On-site or hybrid, a chip named after the first
  place in `filters.locations` (say **Boulder**) shows the jobs that name one of your places, on-site, hybrid or remote.
  Nationwide "Remote" and jobs elsewhere (a nearby-office company's too) are hidden in that view only; your filters and
  Queue are unchanged. The Where choice is now kept in this browser.
- New: **Fit scores rank better at the top.** The AI's scores run generous (three jobs can tie at 100), so jobs with the
  same fit now go in this order: more must-haves met, then posted pay against your floor and target, then people you
  know, then the newer posting (Today, the digest, `jobwatch digest`, `get_digest`). A **Top 4%** chip under the ring
  shows where a score stands among your own scored, open jobs (top quarter only, once about 20 are scored; the tooltip
  has the raw score). Scores, the scorer and its prompt are unchanged: no rescore.
- New: **Who's interviewing you.** For each person an interview round names, jobwatch works out their title, team and
  kind (recruiter, hiring manager, peer, executive) and shows it in a card under the rounds, in `jobwatch rounds`, on
  the prep sheet and in `get_rounds` (`interviewers`). It reads the invite and your notes (a model, once per text,
  cached by its hash and quoting its words; job words until then), the LinkedIn profile you open and send with the
  extension's new **Read this profile** (`POST /ext/interviewer-profile`, feature `profile-read`; jobwatch never opens
  LinkedIn), and, only with the new `prep.interviewer_search` setting on (off by default: the name goes to Anthropic),
  Claude's web search. When a round's people make it another kind ("looks like a recruiter, not a hiring manager") it
  suggests the change, with Undo, and never makes it unasked. `jobwatch rounds KEY --invite -` reads a pasted invite.
  Only title, team, kind, source and time are kept (`interviewer_roles`), never the text.
- New: **Settings' long cards start folded.** On Your search, Companies you watch and Keywords (more than 12 items) open
  closed, the title is a button with the count ("Companies you watch, 487"), and this browser remembers each choice.
  Alerts & skills: the Senders box now says in plain words that only those senders are read.
- New: **a company's hidden roles say why, per role.** Each hidden card names the filter ("title filter", "excluded",
  "place", "fit") and under it the detail: the word a title rule never shows (or what the closest rule still needs),
  the company or word you leave out, or the fit against your cut-off. The verdict is still `filters.rejection`'s;
  `hiddenwhy.py` only words it, with `ruletry` for titles.

- Fix: **a remote job listed for some states that says other US locations are considered is no longer left out for
  your state.** "Remote - California; Remote - Virginia" with "candidates in other (US) locations will be considered"
  was hidden as "remote only in CA, VA". The scorer's reading gains `jw_eligibility_open` for it (the model's field of
  the call the score already makes), and a pattern reads the same sentence until a score exists.
- New: **Jobright job-alert emails are read** (noreply@jobright.ai: the Instant Alert, "<Company> just posted a 88%
  match <Title> role 53 minutes ago", and the daily digests). Each card's company, title, place and pay become a job
  like any alert's (the usual filters, the company's own board looked for, jobs already tracked left alone), with `via
  jobright-alert`; the link is the job's page on jobright.ai without its tracking, and Jobright's other links
  (recommendations, autofill, preferences) are not jobs. A pay in another currency (CA$) is not read as dollars.
  `noreply@jobright.ai` joins the default `alerts.imap.senders`; a watchlist that lists its own senders adds it.
- New: **Settings' Job titles card reads long rules at a glance.** The "but none of" words every title rule repeats
  show once, as **Never show titles with** (× or Add changes every rule, with Undo); each rule is one line, named from
  its words, opening to its chips; a sentence on top counts rules and words; a box finds a word among the rules; and
  **Try a job title** takes several titles at once and says which rule lets each through, which word hides it, or which
  rule came closest and what it lacks (`POST /api/rules/try` takes `titles`; `jobwatch rules --try` says the same).
  The patterns are unchanged: a save with no edits writes them back as they were.
- New: **Workday's My Experience step, further.** The extension fills a role's Role Description from that role's own
  profile bullets (`work_history[].description`, empty when there are none), the Education entry from the profile's
  `education:` (`GET /ext/context` gains `education`; School and Field of Study are search boxes it types three letters
  into, presses Enter and picks the one matching entry, else leaves to you; Degree is the one list entry at your degree's
  level), dates in see-through and single MM/YYYY boxes, and dropdowns drawn as buttons. A ticked "I currently work here"
  no longer counts as still to fill, what the page refused is listed with why, and the side panel has a **Copy what
  jobwatch sees** button (the form's structure with every value and name removed, to the clipboard only).
- New: **notes are entries, not one text.** Each note on an application is now stored with its date, source (you,
  email, round, jobwatch) and text, in a `job_notes` table; the plain-text note stays in step for the CLI, exports and
  the chat. The first start splits your existing notes once, losslessly, after copying the state file to
  `<state>.before-note-entries-<time>` (and keeping the old text in a `notes_backup` table). The page's Notes button
  opens a large two-column window (list, entry in full, arrows "3 of 12"), and the Edit form shows a timeline with
  date chips, source tags, "Show more", Edit, Delete with Undo, search and "Add a note" (`POST /api/note`).
  `mark_job` takes `note_from` ("you" or "email").
- New: **the extension learns from what you type by hand.** An answer you type or choose yourself in a field the
  extension left to you (or changed after it filled it) is kept with that application a moment later, without waiting
  for Submit, and found by the next form's same question like any past answer (`POST /ext/learn`; Settings >
  "Remember what I type by hand", on by default). A date of birth joins the fields that are never read, kept or
  offered (passwords, codes, security answers, social security, national ID, passport, driver's license, bank and
  card numbers); one an earlier version saved is masked until `jobwatch secret-answers --remove`.
- Fixed: the extension no longer types "+1 (555) ..." into a Phone Number box that sits beside the page's own
  Country Phone Code (Workday said "Enter a valid format"): there it types the national number only.
- New: `applicant.address_line_1` and `address_line_2` fill a form's street-address boxes (Workday Address Line 1 and 2,
  an "Address" box, `address-line1` and `street-address`). Left empty they are never filled; they are never sent to a model.

- New: **a friendlier first look**. An empty Queue now shows job cards sliding into a tray, the "Nothing to watch yet"
  card shows job boards under a magnifying glass, and the first job you queue gets a short cheer from Pip. They hold
  still with reduced motion and go away with the mascot setting.
- Changed: **tailoring now aims at the ATS check for everyone.** `ats: {auto_add: facts}` is the default: a keyword
  one of your own confirmed facts says in the same words goes on the resume by itself (it uses only your facts, and
  nothing leaves this computer); `ats: {auto_add: off}` brings back a click for each. A new draft is also given this
  check's own reading of the posting (`resume draft --terms`, with each keyword's catalog aliases and plurals, which
  `jobwatch ats --format json` now prints as `pattern`), so resume-kit picks facts that print what the check counts.
  The Key skills line holds 8 keywords, except that every must-have goes on it. A keyword no fact says stays a real
  gap, listed as one; nothing is invented.
- Changed: in a card's "Hold off" note, "1 application in progress" is now a link: one application opens its
  details, several open that company's page. (The "queued role" note stays plain text.)

- Changed: **a scored job's pay, remote states, "no sponsorship", "must relocate" and "on-site" now come from the
  scorer's own reading of the posting** (the model that already reads it for the score; its quote must be in the
  posting), and the patterns answer only for jobs without a score, with an older score, or where the model said
  nothing. It fixes "we sponsor visas for employees" read as no sponsorship and "relocation assistance is offered"
  read as must relocate. No extra model call; installs with no AI work as before. The same reading now also decides
  which remote jobs your filters hide for their states, the location warning on queued jobs and Apply next, and the
  ATS check's requirements.
- New: **demo mode with a guided tour**. Press **Try it with sample data** on the first screen, or run `jobwatch ui
  --demo`: made-up jobs, applications, rounds, pay, stories and prep on a temporary folder, with Pip's "what to try
  here" list on every tab and an **Exit demo** button in the DEMO strip. It never touches your data, calls no model
  (fixed sample scores and answers) and sends nothing. The seed moved into the package
  (`jobwatch/demo/seed.py`; `scripts/demo/seed.py` still runs it). See [Try it with sample data](docs/guide/demo.md).

- Changed: **Today and Queue no longer show the "about 15 min" chip**; the 15 + 15 minute routine stays in the routine
  video only.
- Fixed: **in the Stats funnel, "Rejected after the final" now sits in its own column right of Offer**, so it no longer
  reads as if the rejected jobs were under Offer.
- New: **a "New version" chip** in the page's header when a newer jobwatch is on PyPI. It opens a large window with the
  release notes since the version you have and the upgrade command (`uv tool upgrade jobwatch`, or the pip form), each
  with a Copy button. jobwatch looks once a day, anonymously (nothing about you is sent, a failure is silent), and
  `updates: {check: false}` in the watchlist turns it off; `jobwatch doctor` gains a line with the installed and latest
  versions. The author's prod and dev pages keep their own update chip. See Privacy in
  [how the agents work](docs/guide/how-the-agents-work.md#privacy).

- Fixed: **a model's reply with a field of the wrong type is refused** wherever jobwatch reads a model's JSON (keywords,
  gap checks, resume coaching, story fit, closed-posting checks, form answers and the rest). Before, a reply like
  `"closed": "true"` or a list where text was asked for could slip through half-read; now it counts as no answer, and
  the pattern or the next model takes over. jobwatch now declares `pydantic` as a dependency.
- New: **the ATS keyword check stops asking about keywords your facts already say.** With `ats: {auto_add: facts}`
  in the watchlist, a keyword the posting asks for that one of your confirmed facts says in the same words (or that
  you confirmed before) goes on the tailored resume by itself when it is built, through the same step as the Add
  button, within the Key skills line's cap of 8. The keyword pass lists them in one collapsed block, "Added from your
  facts (N)", with the fact behind each and an Undo (which keeps it off that job). Never added by themselves: a
  keyword a fact shows only in other words or a model read into a fact, one with a limit (a personal project,
  coursework), one past the cap. Those wait in one collapsed "Needs a glance (N)" block with Add all, and only a
  keyword no fact backs stays a question. Off by default, because a public install should choose: with it off, the
  keywords your facts say in the same words show with Add all instead of a click each. The "to decide" count and the
  card's warning no longer count fact-backed keywords as open.

- Fixed: **one application in progress at a company holds its other cards**, like one queued role does: they say
  "Hold off: you have 1 application in progress at …" with Snooze, instead of "Queue it". Before, it took two.

- Fixed: **a form that scrolls inside its own box** (the page itself doesn't scroll) no longer hides every question
  below the first screen from the extension, which read only the first few fields and called the rest out of sight.
- New: **custom dropdowns (Material UI autocompletes) get suggestions too**, and a question of **years** ("Years of
  professional experience with …?") with choices of years is answered with the choice that holds the years counted
  from your resume's dated roles that show the thing: marked Check on the page, only when the model names the dated
  line it counted from (never a guess), with no model counted from the resume's own dates, and with the reason in the
  panel when nothing shows it. A yes/no question gets Yes or No only when a quoted line supports it.
- New: **Score it** on Today's Add a job: the job is saved without being queued, scored at once, and kept at the top of
  Today (whatever the filters would hide) with its score, must-haves and gaps until you press Queue or Skip. "Add to the
  queue" is still there, second.
- New: Today and Queue say **about 15 min** each, for a daily routine of half an hour. Tutorial 2 walks it.
- New: **the plugin installs into OpenAI Codex, GitHub Copilot CLI, Gemini CLI and Antigravity CLI** from the GitHub
  repository, one command each (see the [MCP server](docs/guide/mcp.md#other-coding-agents) guide). An agent that
  leaves Claude's `${user_config.watchlist}` unfilled no longer makes jobwatch use it as a file name.
- New: **the keywords you confirmed are added by themselves** to each resume tailored or rebuilt before you apply, when
  the posting asks for them; the result names them. One you took off, ignored or marked a gap stays off, and nothing
  unconfirmed is added. resume-kit judges each first (a model, else its patterns): only what the posting really asks
  for, never a word of its equal-opportunity or legal notices. They go on one "Key skills" line, the posting's
  must-haves first and 8 at most, every other line printing as written; one true only in a limited way (a personal
  project, coursework, familiarity) is never added by itself, and the keyword check names its limit. Needs a
  resume-kit with `resume auto-terms` and that judgement.
- Fix: `jobwatch ats KEY --add A --add B` with A already on the resume says so and adds the rest; before, it stopped
  at A with "A isn't one your facts show".
- Fix: a gap line that trips a guardrail is no longer hard just for naming the word. A model reads it, so "Alpha, Beta
  or Gamma" isn't a hard gap over the one you never claim; with no AI the pattern still decides. New scores are checked
  as they are made, and `jobwatch scores --judge-gaps` checks the ones you have.
- Fix: `jobwatch scores --story-check --apply` judges with a model whenever one answers (also with `--all`, which used
  words alone and picked wrong stories), shows a model of your `llm.order` up to 30 stories, and leaves earlier
  model-judged evidence alone when none answers.
- Fix: the keywords you confirmed in `terms.yaml` now reach the fit scorer with your profile facts
  (`scoring.context: resume_facts` or `resume_facts_stories`), so a confirmed one stops coming back as a gap. Scores
  you have stay as they are; new ones use it.
- Fix: a resume you rebuild with `resume build` now takes the older copy's place with its job (card, extension and
  `jobwatch ats`), until the job is applied to.
- Fix: an open Prepare/Review dialog reads its job again when something changes it elsewhere, or shows "Changed,
  refresh" while you're typing in it.
- Changed: on the Queue, "Worth it" and "Oldest first" (and Today's "Worth it") put jobs on hold at the end.
- Fix: the Score again dialog picks your main scorer to start with (also when it made the score), and agy's effort
  levels are named apart ("(High)", "(Low)") instead of several rows reading alike.
- Changed: a card's scoring spinner reads as a radar: cross-hairs, a longer trail and a blip the beam lights.
- Changed: **one queued role holds the rest of that company.** Its other cards say "Hold off" with Snooze instead of
  "Queue it", as soon as you queue it. The queued role itself still says to go ahead.
- Fix: an Avature board whose sitemap lists no postings was read from its feed, which stops at 20 roles, and every
  other role was marked closed. The search page is now read too, and a read that isn't the whole board closes
  nothing. `jobwatch check --closed-on BOARD` checks the roles marked that way and reopens the ones still up.
- Fix: a posting text of only pay, benefits and legal notices is no longer scored (a model made requirements up from
  the title); the posting is read again first.
- Fix: a resume version you wrote by hand under a company's short name ("Initech — Data Engineer" for Initech Financial
  Group) is now the job's own, so no second draft is made beside it. `jobwatch resume-score` never scores another
  resume than the one kept with the job, and says which file it read.
- New: **companies with an office near you get their boards watched.** Count one (Settings, the Filters dialog or
  `jobwatch offices --add`) and jobwatch looks for its board, checks that it is theirs (a model, or a text match with
  none), watches it, and says what it found or why not. `jobwatch offices --find-boards` does it for every counted
  company with none; `--boards` lists the ones still without, grouped by careers system; `--fetch` reads the new
  boards and says how many roles need a fit score. `--find-boards NAME --link URL` tries a careers page you know.
- New: **TalentBrew (Radancy) careers sites** can be watched (`sitemap:careers.example.com`), with their remote flag
  and employer name. A sitemap board too big for one read now reads the roles your title filters want first.
- Fixed: `jobwatch deploy` no longer holds a commit back because publishing the docs site failed; only test workflows
  decide.
- Fixed: **one paraphrased quote no longer turns a met requirement into a gap.** When the scorer couldn't find one of
  several evidence quotes in your resume, it downgraded the whole requirement (met to partly met), though its other
  quotes were real. Such a quote is now dropped and the requirement read as the model judged it, on the quotes that
  were found, with the gaps, must-haves count and score to match; a requirement whose quotes were all not found still
  counts as downgraded. Applies to scores already stored too. Nothing is scored again.
- New: **Apply looks that the posting is still open** before you spend time on the form. An open one (or one that can't
  be checked, such as a LinkedIn or Indeed link) opens as before, with no extra click; one found closed is marked
  closed and says so, with "Open anyway".
- Fixed: **a degree you hold is no longer listed as a gap.** "Master's or Ph.D. in ..." and "Bachelor's degree in ..."
  lines (nice to have or must-have, also on scores already stored) are met by a master's in the field; a PhD that is
  required stays a gap. "Computer Science or a related field" now takes math and electrical or computer engineering
  degrees, not every kind of engineering. Nothing is scored again.
- New: **Quick apply on the Queue**, the Queue's counterpart of Quick triage: one queued job at a time, large, with
  what is ready for it (tailored resume, ATS keywords, cover letter, resume score). **P** opens Prepare, **A** opens
  the application form and then asks **Did you submit it?** (only Yes marks it applied), **S** skips, **N** steps on,
  **U** undoes. A job on HOLD asks first, closed postings are left out, and you submit every form yourself.
- New: **a radar for every wait.** The logo's sweep turns while the boards are being checked for new jobs, and the
  page's spinners are drawn as the same radar. With reduced motion they pulse gently instead. The loading panel has a
  large one as its centrepiece, with pinging rings and blips that light up as the sweep passes (still with reduced
  motion).
- New: **a contact's name opens your LinkedIn conversation with them** (else their profile), wherever people you know
  are listed: cards, Details, Referrals, Company, triage, Comps and the prep sheet. Import your LinkedIn archive
  again to get the conversation links.
- Fixed: **Prepare checks that the job is still open before it builds anything.** Starting a step in the Prepare
  dialog, `jobwatch tailor`, `jobwatch cover` and the MCP tool `tailor_resume` first look at the company's board or
  posting (never LinkedIn or Indeed; an alert job is first looked for on the company's own board). A closed job is
  marked closed and nothing is built (**Prepare anyway**, or `--anyway`, if the check is wrong). When it can't be
  confirmed, you get the link and choose: **I checked, prepare it**, **Skip** or **Mark closed**. A look that found
  the job open in the last 4 hours is enough.
- New: **the Prepare dialog says when each thing was made.** The resume, keyword check, resume score and cover letter
  show their date and time (and their age once a day old), and one that is older than what it was made from says so.
- Changed: **Settings explains and checks "Hide postings older than (days)"** (`filters.max_age_days`). Its help says
  what it hides (job-alert and hand-added jobs older than that many days; nothing is deleted, and raising it brings
  them back; company-board jobs are never affected; a job with no posting date counts from the day jobwatch first saw
  it). It takes whole days from 1 to 365, blank for no limit; anything else shows an error under the box, and a
  watchlist written by hand with another value is refused when loaded (a `0` used to hide nearly everything).
- Changed: **The extension can read up to 30 pages of a job list** (was 10). The box is **Pages to read** in the side
  panel's list options (default 4), and Settings > Browser extension now says so. The progress line reads "Read page 7
  of 25"; the pacing and the stop at a security check are unchanged.
- New: **Settings shows your watchlist file's text.** Beside the file's path under the title, **Open in reader** opens
  it read-only in the large reading window (line numbers, tinted keys, Copy, Esc closes). A pencil beside it opens the
  file in your default text editor (`open -t`, `xdg-open`, or Windows' own association, then Notepad); it appears only
  when the page runs on this computer, and a failure shows next to it. Both serve only the watchlist itself, never a
  path from the request, and the value of a key named like a password, token or secret is shown as `••••`.
- Fixed: **jobs on Today with "no posting text" now get their text and a fit score by themselves.** Every check reads
  the posting of a candidate (open, passing every filter, queued first, then newest first) that has none, from its
  own board or careers link (never LinkedIn or Indeed); `jobwatch text-fetch` does it once for the backlog (a dry run
  unless `--apply`), and `jobwatch text-cover` counts candidates by source, how many lack text, a score or a recent
  look. `jobwatch prune` leaves the jobs Today lists alone (it had dropped the text of ones still on Today). The
  scorer takes the newest posting first. For an alert job the title rules can't place on a watched board, a model
  picks the company's posting from the postings kept there (the rules still decide first; with no model nothing
  changes). The daily posting check now also covers Today's jobs on watched boards searched by words, whose listing
  can't close them, and Eightfold postings.
- Changed: **Today's cards and table rows no longer have an Apply button.** Today is for deciding (Queue, Snooze,
  Skip, Details, Score); to apply, Queue the job, press Prepare, then Apply from the Queue tab. Apply stays on the
  Queue tab, the Prepare dialog and company pages.
- New: **Insights has a second flow, "Where jobs went"**, under the first: every job on file, through your filters and
  the fit scorer, to what became of it: filtered out or passed, a fit band (80+, 65 to 79, 50 to 64, under 50, or not
  scored yet), then applied, queued, skipped, closed before action or still open. Widths are strictly to scale (a stage
  with anyone in it is never thinner than 3 px); **Zoom into scored and later** starts the scale at the scored jobs so
  the small stages are readable. Hover a stage or branch for the newest jobs in it, click for the list. It judges by
  today's filters; the card says so. See [Tracking](docs/guide/tracking.md#insights).
- Changed: **the flow and race tooltips name the applications behind a step, branch or bar** (company, with the role
  lighter, newest first, up to 8, then "and N more") instead of repeating the count. The race's bars also stop short of
  the big week, so a tie never covers it.
- Changed: **the race says what its bars are.** Under the title: "Running totals: each bar is everything so far, from
  Aug 17 through the week shown" (the chart's own first week); the big week reads "Week of" with "running total through
  this week" under it; a bar's tooltip reads "Google: 6 so far" with "N this week" under it, and the Count buttons say
  "running total" on hover. Nothing in the data changed.
- New: **the race has an Others bar and a Top choice** (5, 8, 12 or 20 bars, 8 to begin with). Everything outside the
  bars shown is combined into one striped Others bar, always the last row and never ranked, so the chart accounts for the
  whole total; hover it for how many companies (boards, kinds of work) it combines, their counts, newest first, and "and
  N more". The caption says "Showing the top 8 of 15 companies; Others combines the other 7", and points to a larger
  Top when Others outweighs every named bar. Bars and Others share one strictly proportional scale (a bar with anyone in
  it is never thinner than 3 px).

- New: **the Skills tab is now Coaching**, with three sections. **Resume** checks your own resume: two pages at most,
  how many bullets show impact rather than a duty (with a rewrite tip for each), whether your newest work comes first,
  how much of what your matching jobs ask for it shows, whether an ATS can read it, and what your resume scores keep
  finding missing. Each check passes or gives one concrete step; **Why it matters** opens the longer advice. A model
  (your `llm.order`, else the chat's) reads the bullets, kept until the resume changes; with none, patterns do, and
  the card says which read it. **Profile** is a checklist for GitHub and LinkedIn (a public project, a headline that
  names the job you want, featured work, open to work...), with the skills your jobs ask for most beside it; jobwatch
  never opens either site and keeps the ticks on this computer. **Skills** is the old Skills tab, unchanged; `#skills`
  and the links to it open it. The advice is in editable files (`jobwatch/data/coaching/`). See
  [Coaching](docs/guide/coaching.md).
- Changed: **"Check for new jobs" is a refresh icon in Today's row of buttons** (first, before Add a job, Play brief
  and Quick triage), with the seconds beside it while it runs; its line ("Checking every company…") floats under the
  bar. On other tabs a running check still shows in the top bar. The top menu now spreads its tabs evenly across the
  whole bar, from the logo to the update badge.
- New: **Insights has a race**: under Trends, a bar chart race of your applications sent (or the ones that reached a
  person) by board or source, kind of work or company, week by week. Bars grow and overtake each other, the top 8
  shown, with the week large behind them and Pip cheering the leader. Replay, pause, restart, a scrubber and a speed;
  it follows the tab's dates. With reduced motion it holds still and the scrubber steps week by week.
- New: **a prompt's versions can be removed for good.** In the prompt editor each old version has a delete button
  and the history has "Clear old versions", both asking first; `jobwatch prompts forget NAME VERSION` and
  `forget NAME --old` do the same. The text leaves the history file (rewritten whole), so a private detail pasted
  into a prompt can be taken back out. The version in use can't be removed (restore another or reset first); the
  others keep their numbers.
- Changed: **`jobwatch ats` has a model read the posting's keywords** (through `llm.order`, else the chat's model),
  so plain phrases a recruiter searches for ("model serving", "fine-tuning") count, not only tools and acronyms.
  Read once per posting text and kept; a term counts only when the posting has it. With no model to answer, the
  patterns read it as before. The output says which read it.
- Fixed: **`jobwatch ats --resume FILE` no longer calls the file "your general resume"**: it says it checked the
  file you named.
- Fixed: **a card's Why bullets no longer read "Resume shows Has designed"**: a requirement cut to a verb or a lone
  word gives no bullet, and "Has designed, built ..." is cut to what was built.
- Changed: **Insights' Funnel is now "Where they went", a flow (Sankey) diagram**: Applied splits into reached a
  person, rejected unseen and still open, and the ones that reached a person run on to an interview, a final round
  and an offer, with the ones that stopped at each step branching off (rejected there, withdrew, still in progress).
  Widths are to scale (a hairline minimum only; an empty branch is a dashed hairline), each step and branch has its
  icon, name, count and percent beside it, and small glowing dots run along the branches, more and faster on the
  bigger ones; they stand still with reduced motion. Hover a step or branch to light its path and see its count and
  share; click it for the applications behind it. Pip cheers an offer from the corner. A date range with nothing
  applied gets a friendly empty state with a way back to all time.
- New: **every prompt jobwatch sends a model can be edited, with its history.** Settings > AI & fit scores > Prompts
  lists all 33 (fit scores, chat, prep, stories, mock interviews, drills, cover letters, follow-ups, outreach,
  replies, ATS keywords, forms, onboarding); each opens in a large editor. `jobwatch prompts` does the same from the terminal
  (`list`, `show`, `edit`, `set`, `history`, `diff`, `restore`, `reset`). Edits live in a `prompts` folder beside
  the watchlist; every save, restore and reset is kept as a version you can compare with any other or with the
  built-in one. An edit that drops a placeholder the prompt fills in is refused. What stays fixed: the lines that
  tell a model outside text is untrusted, and the reply format jobwatch parses; both are added back if left out.
  An edited fit-score prompt still counts as a new scoring setup, as before. `scoring.prompts`, `chat.prompt` and
  `prep.prompt` keep working, and the first change in the folder keeps them as version 1.
- New: **with fit scoring on, the scorer reads a posting's travel and knockout must-haves** (managing people, years
  of experience, degree, clearance) in the call it already makes, quoting the posting. A claim counts only when its
  quote is in the posting; anything missing or unquoted falls back to the patterns, which still read every job
  scored before and every job when scoring is off. No score is redone for it. A travel or knockout read this way
  says so in its tooltip and output (`"by": "ai"`).
- Changed: **the Claude directory's copy of the plugin has no commands or web addresses in its skill**, which the
  directory refuses; the full plugin keeps them. `scripts/check` builds that copy and fails on either.
- New: **a travel limit.** Cards show the travel a posting asks for. Set the most you'll accept in Settings or as
  `filters.max_travel` (off by default): a stated requirement above it leaves the job out of your picks, with Apply
  anyway on its card; an "up to" figure above it is only flagged, to ask how much it really is.
- Fixed: **a sign-on, bonus or make-whole figure is never read as a base**, in a recruiter's note or beside a base.
  An estimate that came from one goes away by itself.
- Fixed: **a posted range's upper figure is no longer read as thousands twice**, from "$150K - $196000" or a line
  starting with K after the figure. Ranges already kept that way read right. A range the posting gives as one
  state's now says so for a job elsewhere ("California range").
- Fixed: **`jobwatch ats --add` adds a keyword by the name you confirmed it under** when the posting abbreviates it.
- Added: **`jobwatch attach KEY --remove NAME`** takes a file out of a package (moved to `.removed`, not deleted),
  and attaching a new resume build says which older ones are still kept.
- New: **a careers site whose sitemap lists no jobs is read from its job search page**, when the page lists roles at
  `/job-search/` and links each to `/jobdetail/?jobId=…`. Watch it as a `sitemap:` board. Every place a role is
  listed in is kept, and a link to a closed job that now shows another one reads as closed.
- Fixed: **a posting whose text has line breaks inside its page markup is read**, and a title ending in a word like
  "R&D" is no longer lost.
- Added: **the Interviews tab shows who you are still waiting on.** Under the meetings, **Waiting to hear back** lists
  every application in screening or interviewing with no meeting there, with its pay, next step and follow-up date,
  coloured by stage; the follow-up chip warms as the day nears and turns red once it has passed.
- Changed: **cash first for a private company's pay.** Its equity can't be sold yet, so an application card shows
  **Cash a year** (base + bonus) in bold, the equity under it as paper, and a quieter **With paper equity**. Comps,
  `jobwatch comps`, get_comps and the best-of-row mark compare on the cash, with the paper figure beside it. A public
  company's equity stays in the **Total a year**. Where nobody said whether the company is public or private, the
  equity counts as before and the card asks once: **Public or private?** (with Undo).
- Changed: **a follow-up that is due reads "Mark done"**, with an empty circle and a plain outline, so it reads as
  something to do rather than something done. The green tick shows once it is done.
- Fixed (browser extension): **the side panel stops saying "press Submit" once the application has been sent**.
- Changed: **Prepare and Apply look like a pair**: the same colour, shape, height and weight, wherever they appear. The
  next step is the filled one and the other is tinted. Prepare no longer carries the small (i); its tooltip is unchanged.
- Changed (browser extension): **a suggested answer's tag on the form says "From you" or "Check"**: a green "✓ From
  you" when a line of your resume, stories, earlier answers or details backs it, an orange "! Check" (with a dashed
  outline) when nothing quoted does, such as an essay or the pay figure. Hover it for why, Looks right and Undo. The
  side panel uses the same words and colours.
- New (browser extension): **a green tag links back to what it quotes**. Its popover has "Your resume", "Your story",
  "Your earlier answer" or "Your details", which opens that item on your jobwatch page with the quoted words marked.
  The employer's page gets no new words, ids or addresses. Update both jobwatch and the extension.
- Changed: **"I applied" is off the job cards.** The browser extension records an application when you press Submit.
  If you applied without it, open the job and press "Mark it as applied" (with an optional note, and Undo).
- Changed: **a queued job reads Prepare, then Apply**, and the filled button is the next step: Prepare until the
  job's resume is ready, then Apply. Apply works without preparing.
- New (Claude Desktop extension): **say "open jobwatch" and the page opens in your browser**, with no terminal at
  any step. The new `open_page` tool starts the page if it isn't running (it stops when Claude Desktop quits or the
  extension is updated), opens a page already running over the same watchlist, and leaves one over another watchlist
  alone. The extension now brings the add-on that reads a PDF or Word resume, so the page's first-run setup takes
  one.
- Fixed (browser extension): **reading a long job list no longer ends in "jobwatch took too long to answer"** while
  jobwatch was still taking it in. jobwatch now answers at once and the panel follows it, with the seconds and how
  far it is; opened again, it follows the same run, and pressing again starts no second one. Update both jobwatch
  and the extension (0.15.3).
- Changed: **"Add a job" lives on Today only.** The Queue's copy on the Cards / Table row is gone: a job found
  elsewhere is added on Today first.

- Fixed (browser extension): **a question you answer on the page leaves "Need you"** (Yes/No buttons too), and "Show
  the first question" goes when nothing needs you. A legal question left to you now says why there, such as that
  jobwatch doesn't know which country the job is in.
- Fixed: **"to work in this location?" is answered for a job posted in several countries, yours among them**
  ("Remote - US; Remote - Canada"). Update both jobwatch and the extension.
- Fixed: **boards and postings are checked against your computer's own certificate store again**. They were read with
  Python's certificate file, so a site your browser opens could fail with `CERTIFICATE_VERIFY_FAILED`.
- Fixed (browser extension): **the job list import's "Coverage 54%" now reads "jobwatch found 54% itself"**: it
  leaves out jobs an earlier import added, which the line under it counts as already tracked.
- Fixed: **`jobwatch find careers.initech.com` no longer offers other companies' boards named "careers"** (or
  "jobs").
- Fixed: **`jobwatch ats KEY --add A --add B` adds every term** (only the last was saved, without a word). The same
  for `--remove`, `--ignore`, `--gap` and `--undo`; a second `--confirm` is refused, as each needs its own `--said`.
- Fixed (prod page): **commits that change nothing you run (tests, scripts, docs, CI) are no longer offered as
  updates**, and the daily deploy doesn't restart the page for them.
- Changed: **a job whose location is only "Remote" and whose pay is only in another currency counts as abroad** and
  is hidden by your place filter ("pay is in INR, so it looks outside the US"). It stays when it names your country,
  states pay in your currency too, or states no pay.
- Fixed: **pay posted in another currency is converted before it meets your target and floor.** A rupee posting
  (₹64.1L–₹96.2L) said "the posted pay goes up to $9615K, above your target"; it now says about $115K, and Top pay
  and Today's pay chips sort and filter by the converted figure. A currency with no rate gives no pay reason.
- Fixed: **one opening listed on two investors' portfolio boards is one card on Today**, and Where to look counts
  that company and its job once ("8 companies hiring" with one of them twice before).
- Fixed: **with no model running, title ideas in the first-run setup and cover letters say so in plain words**
  ("No model server is running on this computer ..."), not "no local model server at http://127.0.0.1:8010/v1 (or
  set LOCAL_LLM_URL)"; the address it looked at follows only after the plain words.
- Fixed: **Quick triage's Read posting and Score again bar no longer covers the verdict line** on a short window:
  the card and its controls scroll together.
- Docs: the MCP guide's `claude mcp add` uses the same watchlist as the page (it pointed at `~/jobwatch.yaml`, an
  empty one for anyone set up on the page). The README says exactly what is read from LinkedIn and Indeed, and
  what extension 0.15.1 adds to forms.
- Fixed: **`jobwatch doctor` no longer blames a local model server nothing uses**: a fresh install on Claude, with
  no errors, was told the server was down and to run `launchctl kickstart`.
- Fixed (browser extension): **Paylocity's address State dropdown is filled** ("No matching option" before), and
  **Workday's Country Phone Code gets a row** showing the code already chosen.
- Fixed: **with no model running, the panel says so once, in plain words**, and each row only points to that note.
- Fixed: **ordinary questions about AI are no longer taken for AI rules.** "As an AI lab, ...", "If you're a Claude
  Code power user, ...", "Many engineers never use AI tools", "How do you avoid generic responses?" or "a blog post
  written by you" are drafted and filled as usual, and a help line like "Note: AI tools may be used to review
  applications" no longer stops a question or its cover letter. An employer's own "We will never use AI to decide on
  your application" no longer shuts the whole form's drafting, and a posting's "Strong AI candidates will have ..."
  stays in what a draft is written from.
- Fixed: **"Salary history", "Latest salary" or "base salary today" are read as the pay you have**, so your desired
  figure is never offered for them, and a sent answer to one is never taken for "You asked".
- Fixed (browser extension): **an og:title like "Software Engineer - Payments" no longer names the company
  "Payments"**: the company comes from the page's own title ("... at Initech") instead.
- Fixed (browser extension): **an employer's or school's own boxes no longer get your details** (their website,
  phone, city, zip, start date), and a phone extension box no longer gets your whole number.
- Fixed (browser extension): **Paylocity forms read right**: the job and company, required marks, dropdown names and
  the work history entries. A job search page (such as a closed iCIMS posting) is no longer read as a form, and
  iCIMS's sign-in step names the job.
- Fixed (browser extension): **the "jobwatch suggested: check" tag no longer covers the answer.** It sits beside the
  field or on its border, clear of the text and of other questions, and shrinks to "check" where space is tight.
- Changed (browser extension): **the resume Fill this application attaches is the job's own.** A tailored one kept
  with the job goes in; with none, one is built and goes in when ready. For a job jobwatch doesn't track yet, the
  press first saves its posting to jobwatch (as a job to apply to, never applied; new `kit_ready` in `/ext/context`
  and `only_with_text` in `POST /ext/posting`), and a page with no job description attaches nothing, offering
  **Attach general resume** and **Add the posting**. A failed build attaches nothing either, with **Try again** and
  **Attach general resume**. The general resume goes in by itself only when resume-kit isn't set up.
- Fixed: **saving a new job from a company's own page that jobwatch can't read** ("Save this posting to jobwatch")
  failed with "already tracked": the job was added without the page's text, then again with it.
- Changed (browser extension): **one press of Fill this application fills.** It reads the form and puts in every sure
  answer and the job's resume at once (a resume still being built goes in when ready), while suggestions keep arriving
  tagged "check"; it no longer asks for a second press of "Fill N answers" a second later. The top card's "Next:" line
  says what is left (the tagged answers to check, answers waiting for your click, what needs you), then names the
  page's own button (Save and Continue, Next, Submit). A Fill button shows only for what the press didn't cover: an
  answer typed or chosen since, or a form step the panel read again by itself, which it never fills unasked.
- Fixed (browser extension): **on Workday, a team after a dash in the job title is no longer taken for the company**.
- Fixed: **"What is your desired pay?" and the like are read as pay questions** (expected or target pay, pay or rate
  expectations, "what are you looking to make"), so they get the suggestion, the "Wait for my click" hold and the
  "You asked" record. A rate is still never converted.
- Fixed: saving answers under **"What you sent"** updates "You asked" in place, without jumping to the top of the
  job's details.
- New: **"You asked" on an application's card and details**, filled from the pay-expectation answer you sent (also
  for applications recorded before). Only a clear yearly dollar figure or range counts, and what you typed in Pay
  details is never replaced.
- Security: **what a form says about AI is obeyed.** A question with words aimed at an AI ("If you're an AI, ...")
  is yours to answer: nothing is suggested, picked, drafted or filled. "Don't use AI" gets no help at all, and "use
  your own words" gets only cues from your stories and resume, in the panel. A page that forbids AI gets no drafted
  essay or cover letter. Such a line in a job posting is left out of what a draft is written from, and you are told.
- Fixed (browser extension): **a resume box whose button sits elsewhere on the form (Breezy) gets the resume again**,
  job and company are read right from more form pages' titles (Teamtailor, Recruitee, JazzHR, Jobvite, Pinpoint,
  Personio), and a question marked required only by a star or word in its label counts as required.
- Fixed (browser extension, first run): with no resume, stories or earlier answers, **no model is asked to write about
  you**, and before setup the panel sends you to the jobwatch page rather than "Settings".
- Security (browser extension, from a review against a hostile application page): **nothing goes into a field you
  can't see.** A field off the page, see-through, clipped or shut away, a dot, an upload box with nothing of it
  showing, or in a frame its page hides is never read, filled, suggested into or kept as your answer. A question that
  gives an AI orders is never drafted by itself, a draft never says a detail a story keeps out (`avoid`), a Submit or
  thank-you the page fakes keeps and records nothing, and a tag's popover can't be selected for the page to read.
- Fixed (browser extension): **an Ashby "select all that apply" question is one question**, not one per choice, and
  radio and checkbox questions show their choices in the panel. A stored "Man/Male" or "Female" picks "Man" or
  "Woman".
- New (browser extension): **Draft written answers automatically**, a setting that is off until you turn it on. It
  also proposes choices and one-line facts, only where words quoted from your resume or stories support them, under
  "Drafted: check these". Self-identification, work authorization, sponsorship, pay and consents are never drafted.

- Fixed: **a chip's "SoC" is no longer a security SOC.** A job titled for system-on-chip work (spelled "SoC", or with
  words like silicon, RTL, verification or modeling) isn't matched by the "soc" in a wanted title or pattern, while
  "SOC Analyst" and "AI SOC Engineer" still match. Spell "SoC" or name the chip work in a title to search for chips.

- Fixed: **a rehearse page opened from jobwatch's page has its microphone and keeps your ratings.** It was served
  sandboxed like any sheet, so Chrome gave it no microphone and no storage. It now moves to an address of its own,
  `jobwatch-rehearse.localhost` on the same port (old links forward there), which serves only the rehearse pages
  jobwatch built, filled into its own page from the values read back and checked, and their Say it calls; jobwatch's
  page, API and sheet saving answer nothing there. A copy that is still sandboxed says so, and what to do, instead of
  asking for jobwatch.localhost.

- New: **a rehearse page asks in a natural voice that matches the interviewer.** `jobwatch rehearse` renders each
  question with the local Kokoro voice the drill videos use (a man's for a male interviewer, a woman's for a female
  one; needs `slidecast[mlx]` and ffmpeg), embeds small Opus clips in the page and caches them under
  `~/.cache/jobwatch/rehearse-clips`, so a rebuild renders only new questions. A question without a clip is said by
  the browser's own local voice of the right gender, with one line saying so when none is installed. A sheet's
  interviewer file takes `"gender": "male"` or `"female"`. `--browser-voice` skips the rendering.

- New: **a rehearse page can have its own interviewer.** A `<sheet>.interviewer.json` beside the sheet names them (name,
  role, a line per state, a portrait file); the page shows that one person in every state, with no Mood chips.
  `jobwatch rehearse` also refreshes the sheet's round links with `round_links.py` from the folder `prep.scripts`
  names. Helper scripts run only from that folder, never from beside a sheet, so a downloaded prep folder can't run
  its own code.

- Fixed: **Ashby's Yes/No questions are read and filled by the extension.** Their buttons carry no type, which the
  browser reads as "submit", so the extension skipped them and would have taken a press on one for Submit. They are
  filled from your settings (visa sponsorship, work authorization) or a close earlier answer, and otherwise listed under
  "Left blank: yours to answer" with their Yes / No choices.

- New: **the extension attaches the cover letter as a PDF** on a form whose cover letter box is a file upload. Press
  Cover letter, edit the draft, then Attach as a PDF (made by resume-kit with your resume's letterhead). Fixed: a
  location box that spells the state out ("Springfield, Colorado, United States") now matches "Springfield, CO" and the
  row reads Filled; the extension's wordmark is "job" in the text colour and "watch" in the gradient.
- New: **employers near you.** The first run's Where to look step, `jobwatch discover` and the new `jobwatch nearby`
  look up employers near your places from public lists, starting with Medicare's list of hospitals. Each is a chip
  with the board it resolved to, or the reason jobwatch can't read it yet. A new list is a small plug-in
  (`jobwatch/nearby.py`).
- New: **Add one yourself.** The Where to look step and Settings take a careers link or a name. A company whose board
  can't be read can be kept, link only, and jobwatch keeps looking for its board.
- New: **Watch {company} for new roles?** after you add a job by hand, found from its link or the company's name.
  No thanks is remembered.
- Fixed: a pasted link that doesn't open now says so in words when looking for a board, instead of showing the link.
- New: **the rehearse page has an interviewer.** An original character sits beside the questions: asking while the
  question is up, listening while you answer, nodding when you're done. Pick a **Mood** in the options: Stern
  (Director Imara Vale, the default), Jovial, Warm, Skeptical or Calm, each with its own face and lines. **Show the
  interviewer** hides them, and the page remembers both.
- Fixed: **`show`, `mark` and the other commands no longer take a few trailing digits for a job.** A bare number such as
  `4567` used to open whichever job's posting id merely ended in it, even at another company. It now has to be a whole
  posting id (or a full key); otherwise nothing matches and you are asked for the full key.
- Changed: **the page's i (About this tab) sits just right of each page's title**, and **the top bar's Check for new
  jobs shows on Today only** (a running check stays in view on every tab). Elsewhere, Settings, Skills, Referrals and
  the notes after watching a company or saving have their own Check now, and a check that ends after you've moved on
  leaves you where you are.
- Changed: **"2 new updates" is a button in the top bar**, right of Check for new jobs (at the bar's end on other
  tabs), instead of a pill hanging under the header. It still only opens the update window.
- Fixed: the top bar's line about a check takes two rows at most, so it no longer makes the bar taller.
- Fixed: **one state's or city's pay range no longer replaces the US-wide one.** A range written "$90,000/year -
  $140,000/year" is now read, and when a posting gives one place's range ahead of the country's, the country's is the
  posted pay (your home state's own tier still wins at a board check). A board's jobs are corrected at its next check.
- Fixed: **an Eightfold job's clearance fields are kept in its text** ("Final clearance: Top Secret", "Clearance
  required to start: None", "Telework: ...", when the board sends them), and a final clearance other than None is a
  clearance knockout. Jobs already stored get them with `jobwatch fetch --reread BOARD`, which now also keeps a
  stored posting's text when that read can't read it again.
- Fixed: **a card's Why no longer reads as if pay were the only reason to apply.** Where the bottom line already gave
  the advice's reason, the Why row showed just "In its favor: the posted pay ..." and never what the fit rests on.
- Changed: **a card's Why is now a list, like its Gaps**: one point per bullet, what your resume shows first, then
  extras such as pay, with reasons against or to ask first marked. The details dialog has the list too, and
  `jobwatch advice KEY` prints the same points.
- Changed: **the Ask Pip button rests as just Pip's face.** Hover it, or reach it with the keyboard, and "Ask Pip"
  rolls out to the left (it simply appears with reduced motion). With Pip hidden, the plain icon does the same.
- Fixed: **safer by default ahead of wider use.** The page and the digest can't be shown inside another site's frame,
  and a prep sheet or digest opened from the page runs no scripts. A job's link must be a web address (https://...),
  also when it comes from an alert email. Reading boards and postings, and the Solve in browser window, open only
  pages on the internet, never this computer, its local network or a file, redirects included. The MCP tool that
  saves an application package keeps only a document file, never a hidden one or a folder. Backups are readable by
  you alone. The browser extension (0.15.1) reads a posting only in a tab jobwatch opened for it.
- Changed: the release and CI workflows pin each GitHub Action to an exact commit (Dependabot proposes updates), and
  the MCP Registry publisher download is checked against its known checksum.
- Fixed: **comparing offers, Claude no longer fills the gaps get_comps leaves.** Each pay gap against an offer now
  says what its sum can't count (a posted base, a bonus or equity nobody recorded, each side's sign-on), so an unknown
  part isn't read as none, and a total missing its bonus or equity says it may be higher. A final round says when they
  decide after it is not recorded, an application with nothing since says a reply isn't recorded either, a negotiation
  lists the offer and the ask in no order (so an ask isn't read as a counter-offer) and says whether it is still open
  is not recorded, company health separates where two companies differ from where they are the same and says a
  funding stage tells nothing of size, runway or track record, and the suggestion gives a range with its middle
  instead of the middle alone (on the Comps tab too).
- Changed: **the header's update pill reads just "2 new updates"**, and **the update window is easier to read**: each
  change as a card with its kind's icon and colour, Pip in a coloured head, a Deploy button that stays in reach, the
  seconds and a tip while it installs, a short "Updated!" before the page reloads, and a plain word when there is
  nothing to deploy or it failed.
- Changed: **every tab's title has a bar beside it in the colour of the tab's icon** (neutral in Mono and in the
  Table view), and the Queue's **Add a job** moved down to the **Cards / Table** row.
- Changed: **Ask Pip's window is now chatdock's**, a chat window shared with other local apps (copied into
  `jobwatch/static/chatdock` by `chatdock vendor`; a test fails if the copy is edited by hand). It looks and works as
  before: drag, resize, expand, the waiting bubble and the stats line.
- New (with `llm.order`): **jobwatch notices when cloud credits run out, and when they come back.** Once the local
  model is answering because every cloud step is out (credit, quota, cap or key; not a network blip), calls go straight
  to it. The page checks daily at 8:00, and **Check now** (beside a locally made score, in Ask Pip and in Settings) or
  `jobwatch cloud-check` checks at once with a tiny made-up question, says per model what holds it back, and offers to
  rescore what the local model scored. See [One order of AIs](docs/guide/chat.md#when-cloud-credits-run-out).
- New: **a monthly Claude credit covers resume-kit's own scores.** `resume score` (and its `score_version` tool) asks
  the new `jobwatch resume-credit` command whether Claude may score and reports what it used, so the caps and the
  ledger count it. Needs the matching resume-kit.
- Fixed: **Deploy on the header's update pill opens the window first.** It started the deploy on that one click; now it
  shows what is changing, and nothing starts until you press Deploy there.
- Changed: **Ask Pip's answers are much shorter**: the answer first, about 120 words, at most a few one-line bullets,
  no headings or general advice. Ask for more to get the fuller answer; drafts and question lists still come whole.
- Changed: **the line under a chat reply is shorter and names who answered** (such as "Sonnet 5.5 · Claude API"), with
  **TTFT** and **TPS** in place of the longer labels; hover any part for what it means.
- Fixed: **tokens per second under a Claude reply was inflated.** The count includes the thinking done before the first
  visible word, but was divided by the time after it. It is now measured over the whole time the model was writing.
- Fixed: **Ask Pip comes back as you left it**: the large view is remembered too, not only where the small panel sits
  and its size (closing it or reloading never opens it by itself). Double-clicking its header no longer sends it back
  to the corner and forgets your place; **Back to the corner** and Home still do. The resize handle is easier to see.
- New: **one order of AIs** (`llm.order` in the watchlist; unset, nothing changes). Ask Pip, follow-up and contact
  drafts, application answers, prep sheet drafts, mock interviews, the story finder and checks, title suggestions,
  cover letters, recruiter replies, resume headlines and fit scores all go to the first that can answer, for example
  Claude, then agy, then the model on your computer, and each says who answered and why an earlier one didn't. Cloud
  steps get your notes and stories in full, not an allowlist. Claude keeps to the API credit's dates and caps, and all
  its spend goes in the same ledger; agy runs with every tool denied. Passwords, keys, ID and account numbers, and
  lines matching your private `llm.never_send` file, are never sent to either. Score again holds a Claude pick to the
  credit's dates and caps, and `/api/rescore` names the order and why the last run got no score, for other tools.
- Fixed: **a link in a chat reply can't carry your data off unseen.** Words planted in a posting could talk a model
  into a link whose address held your notes, hidden behind its label. A reply's link is now clickable only when its
  address is one jobwatch's own data held (the job's links, ones in your notes or resume; never one from a posting's
  text) or the page's own; any other shows as text, the whole address in sight. Images are never loaded.
  `scripts/agy_isolation.py --links` checks that agy, locked down, can't fetch an address.
- Fixed: **two quick picks in Settings → UI no longer undo each other.** A second pick made while the first was still
  saving was saved without it, so a switch went back on. Picks now count at once and are saved one at a time.
- **Waiting for Ask Pip** now shows the same loading panel as elsewhere, where the answer will appear: one job-hunt
  line at a time, a new one every 10 seconds, with a progress bar of the seconds gone against how long recent
  first words took, and what the model is doing (waiting for a fit score, loading, reading your data).
- **A model on your computer is sent much less with each chat question**, so it answers far sooner: only the parts of
  your data the question is about, long notes cut short, the last 5 messages, and an answer of up to 600 tokens
  (about 450 words; a `chat.max_tokens` of your own still wins). Claude is sent what it was before.
  `scripts/time_chat.py` shows the size of the prompt, section by section.
- New: **jobwatch finds the companies for you.** The first run's third step is now **Where to look**, not a list of
  companies to type. With only your titles and places, it reads a bundled directory of public boards: venture funds'
  portfolio boards, HN's Who is hiring and the boards of large employers in healthcare, retail, logistics,
  hospitality and finance. Each board with a matching role is watched, and its jobs show on Today within a minute
  or two. The step shows the boards read, the companies and matching jobs as they're found, and the seconds. It never
  holds you up. Adding a company you'd love to join is a small optional extra. The words say what it reads (public
  boards, never LinkedIn or Indeed) and that alert emails bring in the rest. A page with nothing watched offers
  **Find companies for me**. From the command line: `jobwatch discover [--add]`; `jobwatch directory [--resolve |
  --check --mark]` maintains the directory. See
  [Finding companies for you](docs/guide/watchlist.md#finding-companies-for-you).
- Fixed: **jobwatch no longer requests a LinkedIn, Indeed or TheLadders page you hand it.** Some ways in checked the
  site and others didn't: the assistant's `find_board` (and `jobwatch find`, the page's board search) with a LinkedIn
  company page's link read that page. The refusal is now in the one place every page is read from. Indeed alert
  emails' tracking links are still followed to the job's address.
- The Claude Desktop guide explains **the warning Claude shows on install**: what jobwatch reads, writes and sends,
  what it doesn't do, and how to switch it off or remove it. The download links point to it, and the extension's
  short description no longer says only "your data stays on your computer", nor do the site and README: they say
  what a cloud AI, Claude included, receives.
- Fixed: **a new watchlist no longer reads and writes another one's data.** `jobwatch -c new/jobwatch.yaml ui` (or
  `init PATH`, `find --add`, `$JOBWATCH_CONFIG` with the MCP server) with no file there yet used the default database.
  When that database already exists, a watchlist created anywhere but `~/.config/jobwatch/config.yaml` now gets
  `state:` and `cache:` of its own, in a `<name>-data` folder beside it; `jobwatch init --share-data` shares the default
  one on purpose, and `init --force` keeps the file's `state:` and `cache:` lines. Watchlists you already have are read
  as before. The startup line of `jobwatch ui` and the page's settings (`database`) name the database in use, and the
  NOT LIVE strip no longer says "your real data" of a page with its own.
- New: **Today and the Queue as a plain table**, for when cards are more than you want: a **Cards / Table** switch
  (or **Settings → UI → Lists**, `display: {list: table}`), the same filters, search and Undo, sortable columns you
  can show or hide, a sticky head, keys to move and act (Q queue, S skip, Z snooze), a title that opens the details,
  and a **CSV** of what's listed. Applications' table gains **Columns** and **CSV**. In every CSV jobwatch writes,
  Insights and `jobwatch rejections --csv` too, a cell that a spreadsheet would run as a formula now gets a `'` in
  front. `scripts/screenshots.py --table` takes its pictures.
- New: **an API credit that renews each month**: `claude:<model> monthly DAY` in `scoring.fallback`, capped per cycle
  by `scoring.credit.monthly_usd`. It scores first in every cycle, and as the renewal nears the unspent part raises
  the day's cap so it doesn't expire unused. Entries with `until` work as before.
- Fixed: **resume scores could skip the Claude credit without saying so.** With a credit in the watchlist and Claude
  on resume-kit's list (a bare `claude` too, which resume-kit alone refuses), jobwatch now puts the credit first while
  its caps allow, counts what the score cost in the credit's ledger (with a shortlist-ai that reports its tokens),
  and keeps why a preferred scorer was left out or failed: in the job's **Details**, `jobwatch show` and Activity.
  `jobwatch scored --resume` lists resume scores with who made each.
- Fixed: a score by a bare `agy` entry read " (agy)"; and "· not set up" on a chain step was squeezed into the step
  number's badge.
- **Ask Pip is on every tab** once your watchlist is set up, with suggested questions that fit the tab; an open panel
  and its conversation stay as you change tabs. The chat now reads your queue and your next interview rounds too, and
  on a company's page that company's matching jobs.
- New: the Ask Pip panel can be **dragged by its header, resized from its corner and expanded** into a large view to
  read in (all with the keyboard too; place and size kept in the browser, never off screen), and it keeps what you
  typed when closed. It has a gradient header where Pip thinks (with the seconds) and cheers a reply, and colourful
  suggested questions. `scripts/screenshots.py --chat` takes its scenes.
- Changed: **Insights' date range is a bar of its own under the header**, in an accent-bordered, tinted group: quick
  chips (This week, new; 30 days, 90 days, This year, All time), From and To date fields and a coloured CSV button.
  It stays in place when the tab's data can't load. The "Show all", scorer and "Show all time" controls on the tab are
  coloured to match.
- Fixed: **updating the live page waits for the tests.** `jobwatch deploy`, the page's update button and the 6:00 job
  deployed origin/main while CI was still running or had no result. They now take the newest commit whose CI passed and
  name the newer changes still being tested or failed; when none passed, or the results can't be read, nothing changes.
  Anything else takes `jobwatch deploy --untested`, or **Update anyway** in the page's **Settings → UI → Updates to
  this page**, under plain words on what isn't verified; each unverified change's test state and time are there too.
  The page's header offers only what passed and shows nothing while nothing has. A checkout with no CI deploys as before.
- Fixed: **cover letters follow a merged job and are in the backup.** Merging two entries for one opening left the
  old entry's cover letter versions behind under its old key, and `jobwatch backup` didn't hold the `covers` folder.
- CI on main no longer cancels a run when the next push arrives, so every pushed commit gets a result.
- Fixed: **Intel Macs couldn't install jobwatch without Rust**: the newest `cryptography` (it comes with `mcp`)
  ships no wheel for them, so pip, uv and the Claude Desktop extension tried to build it. On Intel Macs jobwatch now
  keeps to `cryptography<49`.
- Changed: **the Claude Desktop extension builds into a checked, self-contained file.** `scripts/build-mcpb
  --from-checkout` puts this checkout's jobwatch inside the `.mcpb`, so it installs before a release. Every bundle
  now carries locked dependencies and its Python version (3.13, fetched by uv), packs only its own files after a
  check for keys, tokens and local paths, builds to the same bytes from the same commit, and is installed with an
  empty home and only uv, with every Mac, Windows and Linux kind checked for ready-built wheels. It no longer asks
  the computer for a Python of its own. A new CI workflow does this on each system.
- New: the [Claude Desktop guide](docs/guide/claude-desktop.md) says what you need, gives the app's current install
  steps with a drawing of them, and says what the extension doesn't do.
- New: **the title and text filters read as words, not regular expressions**. Settings > Your search, the Filters
  dialog, Today's summary and the first run show each rule as word chips (`×` takes one out; `recruit…` for a word that
  may go on, `(maybe relevant)` for an optional one), and a rule with conditions as a card ("Has director · and one of
  manager · unless it has engineer…"). Words typed in the box under a list are matched exactly as typed (`C++`, `Sr.`
  need no escaping) and as whole words. A pattern that can't be put in words faithfully is an advanced rule, shown by
  what it finds and lets through among your saved jobs, with a name you can give it (`filters.labels`). Try a job
  title says whether it would show and which rule decides; Advanced opens the patterns themselves in a large dialog.
  A rule nobody edits is saved exactly as written. The Warnings list works the same way. `jobwatch rules` prints the
  same reading (`--counts`, `--try`, `--examples`).
- New: **pay in other currencies is read from a posting's text**, as each place writes it (`€60.000 – €75.000`,
  `CHF 120'000`, `₹25-30 LPA`, `€4,500 per month` as the year it comes to), and other dollars by their mark (`CA$`,
  `A$`, `S$`, `$120,000 - $150,000 CAD`): such pay used to be skipped or kept as US dollars. A single figure counts
  only beside a pay word. Hacker News pay pieces (`€80k`) and Google's line for a role's own country count too.
  `Los Angeles, CA $150,000` stays US dollars, and `CAD software` isn't a currency. `scripts/intl_compare.py` now
  reads one copy of the state file on both sides and counts pay that was read where none was (`no pay → USD`).
- Fixed: **a job in another country got an H-1B pay estimate** from US filings (the employer's anywhere in the US).
  A job whose places name only other countries ("Berlin, Germany", "Remote - India") now gets none.
- New: the fit scorer is told **a country other than the US** when your profile's place names one ("Pune, India"):
  "Based in India", "Open to remote work within India", as a US state already was.
- New: **job hunting outside the US.** `filters.remote_country` takes any country or region, by name or code
  (`Canada`, `UK`, `IN`, `DE`, `EU`), not only US or any: a remote job then counts when it's open there, in a region
  that takes it in ("Remote - EMEA" for Germany, "Remote - APAC" for India) or worldwide, and "Remote - US" no longer
  passes for someone in Toronto. When nothing says where a remote job is, it shows: no job is hidden on a guess
  about its country. Settings → Filters lists the countries, and the first run's "How do you want to work?" card has
  an "Another country" chip. Companies with an office near you and remote-by-arrangement wording count in your
  country. See the guide's Outside the US.
- Fixed: **the pay floor compared figures across currencies as if they were dollars.** A posting paid ₹30L passed a
  $150K floor, and one paid €140K was hidden under it. `min_salary` is now in your country's currency (or
  `filters.currency`), and a posting in another one is converted at an approximate rate that ships with jobwatch
  (the ECB's reference rates of one day; nothing is looked up when the filters run). It is hidden only when more than
  10% under once converted, its reason says "about" (`pay €60K–€70K, about $70K–$82K`), and a currency with no rate
  is never hidden for its pay. `filters.fx_rates` sets your own rates, taken as given. US-dollar pay is compared
  exactly as before. `scripts/fx_rates.py` refreshes the bundled rates.
- Changed: **pay shows in its own currency**: `€80K–€95K`, `£65K`, `₹25L–₹30L` (lakhs; crores as Cr), instead of a
  dollar sign with the code after (`$80K–$95K EUR`). Dollars read as before, other dollars too (`$150K–$196K CAD`).
- New: `scripts/intl_compare.py` counts what these rules change on your own stored jobs, against the code before
  them (each job judged under both, as stored and with its pay read again from its text), by what its pay is in.
  Counts only: no job, company or figure is printed.
- Fixed: **unticking a company in Today's Companies list only hides it from Today.** It used to add the company to
  **Leave out companies** (`filters.exclude_companies`), so its jobs were no longer scored, notified or put in
  digests. The ticks are now kept in your browser and never write the watchlist (a `display.today_hidden` list an
  earlier build saved there moves to the browser and is taken out); a line above the list says what is hidden, with
  **Show all**. Names already under Leave out companies stay there: to only hide one, delete its line there, save, and untick it
  on Today.
- New: `jobwatch hidden --without NAME` says what taking a company off Leave out companies would bring back, and how
  many fit scores would then be waiting, without changing anything.
- **Settings → Your search** uses the page's width: Keywords is a compact grid, each word with a one-click
  three-star importance and its remove button beside it (Enter adds the next), and cards that sat alone in half a row
  on the Today, People and Skills tabs of Settings span it.
- New: **Settings → UI → Style: Vivid, Calm or Mono**. Vivid is the page as it was, and the default. Calm is soft and
  muted: less colour, fewer gradients and glows. Mono is a plain black-and-white page: Pip, the pictures and confetti
  are gone rather than greyed, and what colour said is said by shape or mark as well: a strong fit score is a filled
  disc and a weak one dashed, errors carry a warning sign, tags to look at get a heavier or dashed edge, and Insights'
  bars are solid, striped, dotted and outlined. It applies at once, in light and dark, and leaves your other UI
  switches as saved, so Vivid or Calm brings the art back (`display: {style: calm}` in the watchlist).
- Changed: **the Claude directory's copy of the plugin no longer says how to add a server**, which the directory
  refuses: its README and skill name the full jobwatch plugin, which has the tools, and give no install commands.
  `python3 scripts/skill_plugin.py --check FOLDER` lists what the directory would refuse.
- New: **a gentler first run**. The setup questions are no longer one long grey form: each is a small card with its
  own icon, marked Optional until it's answered. Preferences are chips you tap in order (1st, 2nd, 3rd; tap again to
  take one out, "I don't mind" is a chip of its own) instead of rows of dropdowns, the resume has a drop zone with
  pasting as the other way, and Pip sits beside Save with a short line for each answer and dots for how many are
  done. The answers are stored as before, and a step opened again shows them. Fixed on the way: the first press of
  Back or Skip on a step could be lost. `scripts/screenshots.py --onboarding` takes the four steps.
- Fixed: **Today could take minutes to load**. A board added since the last check (one a check had just started
  watching, say) set off a whole check of every board, again after each restart: now only the new boards are read.
  And while a check saves after every board, Today's calls no longer judge the whole list of jobs one after another:
  calls that are waiting share one run. `scripts/time_today.py` times them.
- Changed: **the chat is Ask Pip**, with Pip's face on its button; with the mascot turned off (Settings > UI) it reads
  Ask jobwatch, with the plain icon.
- New: **Quick triage reads and scores**. A job with no posting text has Read posting there too (R), with Paste the text
  instead and the bot-check ways past; Score and Score again are there as well (F). A run keeps its spinner while you
  step to other jobs, and the view fills in when it lands. Must-haves say "Not known yet" for a posting with no text,
  not that it lists none.
- Fixed: **the same opening showed as a second card**. A copy from a VC portfolio board, an alert or LinkedIn whose link
  carries the posting's own id (`gh_jid` and the like) folds into the job from the company's board, taking its state and
  text; tracking parameters don't matter, and a title alone never merges. Read posting on such a careers-site link reads
  the text from the board's own API. A board posting of a job you already applied to (hand-added ones too, by req or
  posting id) folds into your application; until it does, its card offers no Queue or Apply. `jobwatch dupes --merge`
  shows what it would fold, and changes nothing without `--apply`.
- Fixed: **"hold off" cards without a Snooze button**. Every card told to hold offers Snooze, whether it waits on roles
  you queued or applied to, and the job comes back when those settle or in 3 weeks. A "possible duplicate" whose title
  differs only by level says so, not "same title".
- Fixed: **the loading panel was white on white**: it has an accent border, a deeper shadow and dims the page behind.
- Changed: **Play brief sits beside Quick triage** over Today's cards, both in colour; the brief opens under them.
- Fixed, from a first run: company names taken from a board's name are capitalised ("Initech Labs"); `jobwatch init`
  writes the watchlist where the page looks (`~/.config/jobwatch`, or `./jobwatch.yaml` when one is there already);
  Today's greeting no longer promises new roles when none match; Interviews points to the prep sheet guide instead of a
  watchlist key; the sleeping mascot's "z Z" is drawn, not text; Settings names the AI quota pools in words.
- New: **job titles match their words in any order**. `backend engineer` now finds "Software Engineer, Backend" as
  well as "Senior Backend Engineer"; before, a title had to hold it word for word, so a first search often found
  nothing. Out of order, a posting that is another kind of job with the same words is left out ("Sales Engineer,
  Security" for `security engineer`, "Product Operations Manager" for `product manager`). A title in quotes, or a
  regex, still matches only as written, and `exclude_titles` exclude exactly what they did. The fetch, Today, the
  digest, tracks, set_search and `find --roles` all use the one rule. `jobwatch title-order` shows what it adds on
  the jobs already stored (`--titles` tries other titles), and changes nothing.
- Fixed: **a request made while the watchlist was being saved could be told there was no watchlist**: the old file was
  moved aside before the new one took its place. It is now copied to `.bak`, so the watchlist is never missing.
- Fixed: **a backfill of resume scores filled Activity with red rows about applications already decided**. The rows of
  `resume-score --missing` now say Backfill (past applications, for analysis; nothing reopened), and a sent resume
  that today's fact checks no longer pass is skipped quietly, in one row per batch.
- Fixed: **`jobwatch company` with a short name matched across two words** (the end of one run into the next). Part of
  a name now counts only inside a word or from the start of one, on the command line, the page and `get_company`.
- Fixed: **an old role newly matching a searched board read as "posted today"**.
  Its date is now the board's own, or unknown when the board gives none. Only boards that list every role still count
  an old role new to them as reposted. `jobwatch posted-dates --reposts` sets the dates already written that way to
  unknown.
- New: **Read posting gets past a "prove you're human" check with you**. When a posting's site answers jobwatch with
  a bot check, the card offers Open in my browser (the extension's Save this posting sends the text back, and the
  card fills in and scores the job) or Use a jobwatch window (pass the check there; jobwatch reads the posting), with
  the seconds counting and a Cancel. Paste the text instead stays. jobwatch never answers a check itself.
- Fixed: **unticking a company in Today's Companies could do nothing for minutes**: the save waited behind a mailbox
  read or a board check, which held the same lock over their network work (and a restart lost it). A save now waits
  only for another write of the watchlist, and a check or mail read that adds a board reads the file afresh, so
  neither overwrites the other. The company's cards go at once; a save that takes a moment shows its seconds above
  the list, and one that fails puts the cards back and says why there. Adding a suggested company no longer holds
  every other save while its board is looked for.
- New: **`jobwatch posted-dates`** finds the roles a board's first read stored as "posted today" though they were
  older, reads each one again from its board, and with `--apply` writes the true date, or leaves it unknown where
  the board no longer says. Read-only otherwise; `--save` and `--from` apply exactly what you checked, and
  `--check-pages` compares a sample with the postings' own pages. Nothing but the posting date is touched.
- Fixed: **a job kept from your link or an alert before its board was first read** made that first read give every
  older role that day's date.
- New: **an eval of what the plugin promises**: `scripts/plugin_eval.py` runs `claude plugin eval` cases (never
  applies, status emails only propose, no invented proof or contacts, and more) against the real MCP server on
  made-up records, with no network.
- Fixed: **a rejection that "decided not to move forward with your application" was read as its own thank-you** and
  proposed nothing.
- Fixed: **Claude recorded a pasted status email without asking** when told "update my tracker". The server's
  instructions, the tool and the skill now say to show the change and wait for your yes.
- The `get_comps` tool now gives each process's next interview round, and whether it is the last.
- Fixed: **Claude comparing offers stated things the records don't hold**: a negotiation that "moved", "3 of 3
  rounds done", a follow-up day read as the company's deadline, "no equity" for equity nobody typed, a company
  called smaller or faster-growing. `get_comps` now says each fact in words that need no working out (rounds done
  and left, where a base came from, each offer's yearly total against the others with the difference worked out,
  each company's kept health against the offer's company fact by fact)
  and names what isn't recorded (`not_recorded`, `not_kept`, "not recorded (unknown, not zero)"); it is also about
  a fifth of its old size. `get_company` gives the company's health, or says nothing is recorded about it, and
  `get_rounds` and `list_applications` count the rounds out too. `scripts/plugin_eval.py show --steps` lists a
  failed run's tool calls and `why` asks a judge for its reasons.
- Fixed: **a plain install (no `jobwatch[score]`) left fit scores blank without saying why**, and a digest with
  `scoring.top` set stopped with an error instead of listing the jobs. Today, the digest, `jobwatch unscored` and
  `jobwatch init` now say how to add the scoring add-on, with pip or uv.
- New: **set your whole search from a chat** (MCP tool `set_search`): job titles, places, least pay, keywords and
  your resume's text, in plain words. Until now the Claude Desktop extension could add employers but not say what
  you were looking for without editing a file. A short word like "RN" is matched whole, never inside "intern".
- New: [a plain-words guide to the Claude Desktop extension](docs/guide/claude-desktop.md), a made-up nurse's demo
  (`scripts/demo/nurse.py`), and `scripts/clean_install.py`, which installs the built extension with no developer
  tools around.
- Changed: **less of a software-only page.** Today's Top pay chips step up from your pay floor when it is under
  $150K (a $78K floor gives $90K+ to $150K+), the Roles checkboxes (kinds of tech work) stay away when no job is
  any of them, and the first-run title hint leads with a nurse.
- New: **a drill video reads a repeated answer once**. Before rendering, `jobwatch prep ... --drill` finds the
  questions whose answers are the same or near-copies (one inside the other, a sentence split or lightly reworded),
  asks them together ("Or asked as ...") over that answer, keeps a sentence only one of them had, and prints what it
  put together, the time saved and the sentences to check. `--club-judge` also asks the local model server on your
  computer about answers told again in other words; `--no-club` reads everything.
- New: **Pip in the browser extension** (0.14.4): the toolbar and store icons, the side panel and the options page,
  where it reads, waits, dozes while jobwatch isn't running, worries and celebrates. Hiding the mascot in jobwatch
  hides it there too (`/ext/ping` says so).
- Fixed: a YAML mistake in the watchlist left every call from the extension without an answer.
- Added: **Taleo career sections** (`taleo:<company>/<section>`, from
  `<company>.taleo.net/careersection/<section>`). Searched by your title words, newest first; matching postings are
  read from their own pages, with pay where the text states it, and a posting that says it is no longer available
  is closed. A link to one job is read too, and a lookup by name tries the common section names. Taleo Business
  Edition isn't covered.
- Fixed: **on a board's first read, every role but one that was posted more than 14 days earlier read as "posted
  today"** (all sources). A first read now keeps the board's own dates. Roles already stored keep the date they got.
- Added: **coming back after a career break.** A new choice in setting up and in Settings → Your goals
  (`goals.returning`). Return-to-work programs (returnships) then pass your title filters, and big boards are searched
  for them too. Every such posting gets a green **Returnship** badge, from its title or its opening paragraphs; look-
  alikes such as "return on investment", "returns processing" or a workers' compensation "return to work coordinator"
  don't.
- Added: **a list of return-to-work programs**, beside that choice (See return-to-work programs) and as
  `jobwatch returnships`: real programs, each with its official page and the day it was last read.
  `jobwatch returnships --check` reads the pages again and says which are gone or changed; `--mark` dates the rest.
- Fixed: a Radware "Verifying your browser" page counts as a bot check, not as the page asked for.
- Fixed: **a "Remote" job whose only office is remote in another country passed a US remote filter** ("Remote" with
  the office "Remote Canada"). A bare "Remote" whose other places all name another country is remote there.
  `scripts/remote_abroad.py` counts the stored jobs this changes.
- Fixed: degree abbreviations. "MS Office" and "MS SQL" are no longer a master's; "BA in History", "B.A", "MS,
  Computer Science", "M.Eng in ..." and "B.Tech in ..." are read as degrees.

- Changed: **a card's Why row and bottom line say what makes a job a fit, never the score again.** "A strong fit
  (96/100)" beside a ring that says 96 is now "Your resume shows Python services and Kubernetes operations": the
  requirements the score found met, core ones first, else the scorer's own summary. A score that kept neither says
  nothing for the fit ("Queue it."). No line repeats the score or the must-haves count the card already shows.
- Fixed: **a company unticked in Today's Companies kept cards on screen** until the fresh list came, seconds on a big
  watchlist and never when it timed out. Its cards now go at once, and it shows unticked under Hidden straight away.
- Fixed: **a LinkedIn job read in your browser lost the pay and posted age its page shows**, so it said "pay unknown"
  and "date unknown". Read posting now sends both (extension 0.14.3), and a job-list import or alert email keeps them
  when its card shows them, a single figure ("$150K/yr") included. They fill gaps only, the date is shown as
  approximate, and the company's own board replaces both. `jobwatch card-facts` sets them by hand, and `--gaps`
  counts the LinkedIn jobs still missing them.
- Removed: **the Keywords chips in Today's sidebar**, which narrowed the list to jobs mentioning every keyword picked.
  Your keywords still rank the jobs (Settings), and each card still shows the ones it mentions.
- Fixed: `jobwatch ats` counted a name spelled out before its acronym twice ("Agent Development Kit (ADK)" gave "ADK"
  and a bare "Development Kit", which as a gap then matched any other kit). The acronym is the one keyword now.
- Changed: **the tabs follow the job hunt, each with its own icon**: Today, Queue, Applications and Interviews, then
  Referrals, Company, Comps and Skills to look things up, then Insights, Activity and Settings. Links to a tab work as
  before. Up to 1440px wide the tabs have a row of their own, so the page never scrolls sideways.
- Fixed: **scrolling over a dialog scrolled the page behind it** once the dialog reached its end. The page now holds
  still while any dialog is open, and the wheel over a dialog's header scrolls the dialog.
- Fixed: **dialogs and cards grew in from a sliver** after the Insights tab came in (its bars' animation had taken
  the name of theirs), and the page was wider than a 1280 or 1440px window.
- New: **must-haves you'd answer No to are flagged and left out of the picks**. A posting that requires what your own
  files say you lack (years managing people against `leadership.direct_reports: false`, a tool you have 0 years of,
  more years of a topic than you have, a degree above yours, an active clearance) shows the posting's line on its
  card and leaves Today's picks, Apply next, the card's advice and the morning digest, each saying how many it left
  out. Nothing is hidden: Apply anyway keeps a job in the picks for good. Alternatives, examples, list items,
  preferences and familiarity are never flagged, and a file that says nothing is never a No. Office and relocation
  requirements count only with `knockouts: {location: on}` (new watchlists have it). `jobwatch knockouts` lists them.
- New: **Quick triage on Today**: the jobs Today shows, one at a time and large, decided from the keyboard. Q queues,
  S skips, U takes the last call back (Put back on any decided card), the arrows step, D opens the details and O the
  posting. Each card has what decides a quick call: pay, the place and its office days, the fit and its gaps, who
  you know there and the must-haves the posting states. Pip cheers you on. Nothing is applied or sent.
- New: **the hard requirements read years managing people and relocation** ("5+ years managing engineers", "must be
  willing to relocate"), relocation against your applicant answer; a relocation package offered is not one. They
  show in the keyword check and in Quick triage.
- New: **a livelier first run**. The welcome opens with a "Let's start" button, a three-panel cartoon of how jobwatch
  works (Pip picks companies, sorts the matches, cheers as you press Submit) and a row showing which of the four steps
  you're on; each step's Save and Skip stay in sight while you fill it in. The column is centred and follows the page
  width setting, and nothing moves when your computer asks for less motion. `scripts/demo/seed.py --fresh` makes a
  first run to look at.
- Fixed: **the extension answered another country's right to work from your settings**: "Are you authorized to work
  in Canada?" got your own country's Yes, and an earlier answer to it was offered too. Your settings now answer only
  for your own country (applicant `country`), or with none set for the job's: a question naming another country, or
  asking about "this country" for a job placed in another one, is left blank with a note saying why. `jobwatch
  legal-answers` lists such answers to check instead of agreeing with them, and `/ext/context` gives the job's country.
- Fixed: **a sent application's kept answers could be replaced by one line** when the extension's panel was open on
  the job's site later: a sign-in (Email, then its button) or a Next sent that page's answers, which replaced every
  answer the application went with. Once an application is sent, a later page only updates the questions it asks.
- Fixed: **a "may you work" question worded around sponsorship was read as the sponsorship question** ("Will you be
  able to work in the US with no sponsorship required?", "free of any sponsorship requirement", "Select No if you
  will require sponsorship"), so the extension could fill No (no sponsorship needed) where No says "I can't work
  here", and `jobwatch legal-answers` called that answer right. These wordings are now left for you to answer.
- Fixed: **passport, driver's license, bank account and routing number fields were read and kept** with an
  application, and offered back to the next form's same question. They are now treated like password and social
  security fields: never read, kept or offered, masked where an earlier version kept one, and listed and removed by
  `jobwatch secret-answers`.
- Fixed: **the cover letter claim check let two kinds of claim through**: a sentence that also looks ahead ("I'm
  excited to bring the platform I deployed in production") was skipped as a look ahead, and a number no line of your
  resume or stories carries (the posting's "12 years") passed on your own work when the rest of the sentence traced.
  Both are now flagged, and a draft writes them again from your resume or cuts them.
- New: **an Insights tab**: your applications as numbers, trends and comparisons, worked out on your computer. Tiles
  (sent, heard back, reached a person, rejected unseen, still open, median days to a rejection), the funnel from
  applied to offer, applications and replies by week or month, reach rate by month (young months marked) and time to
  a rejection; then each kind side by side (how you applied, application system, level, kind of work, fit, keyword
  coverage, resume score, posting age, cover letter, taken down, questions answered No, pay against your target) and
  a "what this suggests" list that only calls something a pattern once it holds after allowing for every comparison
  made. Click any number to see the applications behind it. Dates, a CSV download, how much each figure rests on and a
  button that fills missing keyword checks for free. Days when many rejections were marked at once are left out of the
  timing. `jobwatch insights` prints the same (`--from`, `--to`, `--check`, `--csv`, `--format json`, `--skip`).
- New: **Apply in the Prepare (Review) dialog**, the next step once the package is ready: the card's own button, opening
  the application form in a new tab with the dialog left open. Until then it reads "Apply anyway" and says why.
- New: **`jobwatch legal-answers`** checks the work authorization, sponsorship and visa answers kept with your sent
  applications against your applicant settings, read the way the extension reads them: the wrong ones, the ones to
  read yourself (an inverted or two-part question, an answer that isn't a plain yes or no), and how many applications
  have none kept. An extension before 0.14.2 could answer "Will you require work authorization?" as "may you work".
  Read-only, and no other answer is shown; `--skip` leaves a job unopened.
- Fixed: **pressing Score on a card covered the job's title** with a wide "Scoring…" button. The score's place now
  shows the same ring, with the seconds inside, as a job being scored; nothing else moves.
- Fixed: **Applications drew cards with Table selected** when a stage under Rejected was picked by how far it got
  (such as "Rejected without an interview"). Every view now takes both.
- New: **the Applications table has the fit score, resume score and keyword pass as sortable columns**, with the
  source, and for rejections the day it was marked and the days it took. A missing number is a dash that says why,
  with a button where it can be worked out (nothing is scored by itself); a line above the table gives the medians,
  how many lack each, and checks the keywords of all that can have them, on your computer. `jobwatch applications
  --coverage` prints the same counts.
- New: **`jobwatch rejections`** compares the applications rejected without reaching a person with the ones that
  reached one: keyword coverage, fit and resume scores, posting age, days (or hours, from your mail) to the rejection,
  and, kind by kind, the applicant tracking system, referral, board, level, domain, pay, place, cover letter, headline,
  taken-down postings and requirement questions answered No. Counts what's missing, flags small groups and counts the
  tests that would pass by chance. `--csv` and `--html` write a row per application and a page of charts.
  `jobwatch resume-score` takes several jobs, and `--missing` leaves out the ones already scored.
- Fixed: **the browser extension did not see yes/no questions drawn around radio buttons hidden from screen readers**
  (Workable forms), so it neither filled, listed nor recorded them. A sponsorship question that never says
  "sponsorship" ("Will you require work authorization...") is read as one, not as "may you work", whose answer is the
  opposite. **A work authorization or sponsorship question is now answered only on a plain wording**: one asked another
  way round ("can you work without sponsorship?"), two questions in one, or an earlier answer that only reads alike is
  left blank, and the panel lists it, with any required question still empty, to answer yourself. The resume is no
  longer named after a photo box that comes before it (extension 0.14.2).
- Changed: **an application the extension records keeps what was sent**: every answered question (LinkedIn address,
  contact details and pay figure included; never the voluntary self-identification ones), across a form's steps; the
  resume that was on the form, which stops being marked an auto draft, or the name of one jobwatch has no copy of; a
  cover letter attached or pasted; a dated note; and the day applied on the resume-kit version that built the resume
  (needs a resume-kit with `resume applied`). No next step or follow-up day is set: nobody has answered a cold
  application. The panel says what was recorded. New: `jobwatch applicant` shows which of your details are set,
  never their values.
- Fixed: **the keyword pass listed words from a posting's notices to applicants** (a link word in capitals, "Privacy
  Notice") as keywords and must-haves. Privacy, equal-opportunity, accommodation, pay-range, interview-process and
  scam-warning text and headings shouted in capitals now give none; a requirement about privacy still counts. Check a
  job again to refresh a saved result.
- Fixed: **a tailored resume could go out with a headline and summary written for another role**: a drafted version
  kept whatever the version it extends had. With a resume-kit that has `resume wording`, Prepare now has a model write
  them for the posting from your confirmed facts (the resume scores' writers, without Claude; resume-kit refuses a title
  you never held, a claim outside your facts or a guardrail hit, and the model tries again). Where none passes, the
  resume is held as not ready: the Prepare dialog shows the headline and summary, whose they are and why, with **They
  fit this job** and **Edit** (your words, checked only by the guardrails, then rebuilt), and the extension's resume row
  says so and isn't ticked until you tick it. Settings > Writers lists the new task.
- Fixed: **"page 2 is 76% full; add content…" was a dead end**: a build whose last page ends in blank space (or
  spills) is now filled with the confirmed facts closest to the posting (`resume fit-page`) and built again.
- Fixed: **the resume score listed "based in the United States" as missing**: the screener blinds the resume's own
  location, and only the fit score was told where you are based and may work. The resume score now sends those same
  lines (town and state, remote within the US, US work authorization; never your address, status or citizenship). Needs
  a resume-kit with `resume score --context`; with an older one it scores without and says so.
- Changed: **the Prepare dialog is headed by its job**: logo, position title, company, location, pay, the fit ring and
  a link to the posting, staying in view while the dialog scrolls. The keyword pass opened from it has the same head.
- Changed: **a queued job's card has one button for its documents**, reading **Prepare**, or **Review** once a resume
  is built, with a dot for ready, needs a decision or failed (the tooltip says what). The resume and cover letter chips
  and what they held (open the PDF, rebuild, read, edit, copy and redraft the letter, the last check) are in the
  dialog's rows.
- Fixed: **Score resume failed with "shortlist-ai not found" when jobwatch ran as a service** (the page under launchd
  or systemd), though jobwatch had the scoring add-on: resume-kit is now told to use jobwatch's own `shortlist` unless
  `RESUME_KIT_SHORTLIST` names one. With none anywhere, the error says what to install.
- Fixed: **a drafted cover letter could claim the job you were applying for, end without your name, or keep sentences
  that failed the claim check** under a warning. Such sentences are now written again from your resume line or cut
  (listed with the reason), doubled words are collapsed, the letter is signed, and a warning no longer quotes an
  unrelated resume line.
- New: **tailoring ends with a keyword pass you can act on** (`jobwatch tailor`, **Prepare**, `tailor_resume`, and the
  ATS badge). It shows **x of y real keywords** in the resume's text, with the figure before your last change and the
  must-haves, and sorts each missing keyword: one a fact of yours shows (in the same or other words) is added with one
  click, confirmed from that fact and put on a skills line of the job's resume-kit version, then rebuilt within the
  page target; one nothing shows asks whether it's true of you, and only your own words add it; **Not true of me**
  keeps a real gap; **Not a requirement** stops a word counting (at two jobs, everywhere; `jobwatch ats --ignored`
  lists them). The posting's hard requirements (years, degree level, clearance, citizenship, sponsorship, on site) are
  shown apart, against your profile and answers. No model and no setup beyond resume-kit; adding needs a resume-kit
  with `resume add-term`. New: `jobwatch ats KEY --add/--confirm --said/--gap/--ignore/--undo/--remove`, the
  `set_keyword` MCP tool and `POST /api/ats/term`. The badge reads **Keywords 7/12**, never a percentage to pass.
- Changed: **the dev page (`jobwatch dev`) tailors on a copy of resume-kit's files**: with the watchlist in resume-kit's
  content folder, its versions and confirmed keywords are copied into the snapshot and resume-kit is pointed at the
  copy, so Prepare and the keyword pass work on dev offline (never `resume score`) without changing the real ones.
- Fixed: **a requirements heading such as "How to be successful in this role"** was read as responsibilities, so its
  years and keywords didn't count as asked for. **"Node.js" was also counted as "Node"**, a second keyword.
- Fixed: **the ATS check counted a lab's or department's name, a degree's list of fields and lone fragments** ("Reasoning
  Lab", "Product", "Computer") as keywords, and counted "JAX or PyTorch" as two. They're no longer keywords, and an
  any-of list counts once.
- Security: **fit scores now need shortlist-ai 0.3.1 or later** (the `score` and `local` extras). Its agy backend
  denies every tool on each call, so text in a posting or resume can't make agy use them. Its scoring changed too, so
  scores can differ from earlier ones: `pip install -U "jobwatch[score]"` (or the `uv tool` equivalent) brings it in.
- **Security fix: a password typed into an application form (a Workday account's, say) was saved in plain text with the
  form's answers**, and shown wherever they were. Password, passcode, one-time-code, security-answer, social security and
  card number fields are now never read by the extension (told by input type, autocomplete or label) or saved from
  anywhere else. One saved before is shown as hidden and never offered back. `jobwatch secret-answers` lists the jobs and
  field labels that hold one; `--remove` deletes them. Backups made earlier still hold them: change such a password
  (extension 0.14.1).
- Changed: **Prepare no longer starts work when pressed**. The button carries a small circled i and opens a dialog:
  tailored resume, ATS check, resume score and cover letter, each with what it does, where it stands (or why it
  failed), how long it takes and what it would replace, plus **Do what's missing**. Work starts only from a button
  there, shows its seconds and carries on with the dialog shut. A cover letter edited on the page is kept as its own
  version before a new draft; a draft never overwrites an earlier one. The resume score can now be started on the page.
- Fixed: **the ATS check listed team names and halves of product names as keywords**. A team's or department's name
  ("the Billing & Ledger team", "Initech Security Group") is no longer read as a tool, capitalized words side by side
  are one name, and tools a posting offers as examples ("such as A, B, or C") are one keyword that any of them
  answers. Kept results keep their old figures until the check is run again.
- New: **every claim in a drafted cover letter is traced to your resume and stories** before you use it. The code
  matches each claim sentence to the lines behind it and flags one that doesn't trace, says more than its line
  (deployed, in production, led, rolled out...), names a team the line doesn't, puts a number on the wrong work, or
  joins two separate lines into one piece of work; then the local model checks each sentence against its lines (always
  the local model, whatever `reply.backend` says). Each flag names the sentence and the closest resume line, and is
  kept with the letter's version, so the Prepare chip shows the claims to check after a reload. `jobwatch cover KEY
  --check [FILE]` checks a saved version or a letter you edited; `--no-verify` skips the model pass. The drafting
  prompt now says to keep each claim as strong as its line, one piece of work per sentence, and cover letters are
  drafted by the local model only.
- Fixed: **a resume build that spilled past its page target stayed with the job** after a good rebuild, beside the good
  PDF, and a later spilled rebuild became the resume the extension attaches. A good build now moves the spilled copy
  aside, and a spilled one never goes ahead of a good one.
- Changed: **the browser extension's review needs no ticking**: one **Fill N** button fills every sure answer. Matches
  to check (a past answer that reads only somewhat alike, a guess from a field's name, pay) say why and wait in their
  own group until you press **Use**; fields with nothing to fill are grouped, collapsed, under "Need you", and typing an
  answer there includes it. Any row has **Skip** with Undo, and fields already filled on the page are grouped apart,
  untouched (extension 0.14.0).
- New: **the extension's resume card attaches the job's tailored resume, or builds one**: a hand-tailored one is
  always used first; with none it tailors one through resume-kit, with a spinner and the seconds, labeled **Auto
  draft** (it keeps the general headline and summary). It shows the file with Open, Swap and Remove, the ATS keyword
  score, and the resume score, which starts in the background and fills in when ready. A build that fails says why,
  and the general resume is used only labeled as such. New `POST /ext/resume-score`; `/ext/context` sends the resume's
  `auto_draft` and `general`, and `/ext/resume` takes `general=1`. A package's tailored file keeps an `auto_draft` mark
  until resume-kit's version has its own headline or summary (resume-kit's `list --json` `own_summary`).
- New: **an ATS badge beside the resume score** ("ATS 47%") wherever a check is kept: job cards, the company page,
  applications and Details. It takes the score's colours, says "older" once the posting or the resume has changed, and
  opens the missing words with Check again. It replaces the percentage chip on a queued card.
- Changed: **a queued card's foot is compact**: Apply and I applied, then the prepared documents as one group with
  Prepare again as an icon beside them, then Snooze, Remove and Details as icons at the right.
- Fixed: action buttons took the Activity list's styles: their icons were one accent colour (Apply's was hard to see)
  and they sat higher than their neighbours.
- Changed: **the Claude directory's copy of the plugin shows no command that downloads and runs a package**, which the
  directory refuses: its README and the skill say to install jobwatch first (`uv tool install jobwatch` or
  `pipx install jobwatch`), then add the installed `jobwatch-mcp`.
- Fixed: **the ATS check no longer counts ordinary words as missing tools**: Title Case headings, bullet lead-ins
  ("Drive Business Impact: ...") and job titles or levels are left out, and a cloud product such as "Amazon Bedrock" or
  "Vertex AI" is one keyword, found with or without the vendor's name. Run the check again to refresh a kept result.
- Fixed: **the browser extension put a past answer like "04/2023-Present" into a Workday date's Year box**, which the
  form rejected as an invalid date. A split From / To date (Month and Year boxes) is now one field, filled key by key
  from that job's own start and end month; each Work Experience entry's title, company and location come from that job
  in your profile (profile.yaml's `roles:`), never from your home or an earlier form, and "I currently work here" is
  ticked from the role's dates. A box named only Month, Year, Day or From never takes a past answer, and a past answer
  is offered only when it has the field's shape. A resume goes only into an upload its label or section calls a resume
  or CV. `/ext/context` sends `work_history` (extension 0.13.8).
- New: **a due follow-up has a Done button on its application card**: it dates a "Followed up" line in the note and
  asks right there when to check in next (in a week, a date you pick, or none), with Undo.
- Changed: **a source badge's tooltip says first what it means**: "LinkedIn alert: from a job-alert email", "LinkedIn
  list: read from a list page open in your browser", and so on.
- Changed: **the interview-round dots say where each round stands**: done is a green disc with a check, the next one
  booked a pulsing ring, one whose time passed with no outcome an amber diamond, one not scheduled a grey dashed
  circle, and the final round's flag takes the same colour. The pill shows only the dots: hover it or reach it with
  Tab for the rounds in words ("2 done · next: round 3, final"), hover a dot for that round, and click it for the
  details. Screen readers hear both, and the Details timeline uses the same colours.
- Fixed: **some careers sites failed with CERTIFICATE_VERIFY_FAILED while they opened fine in a browser.** Some
  Pythons (the ones uv installs, on macOS) check against a certificate file that lacks newer roots. HTTPS and IMAP are
  now verified against the operating system's own trust store (new dependency: truststore); verification stays on and
  `SSL_CERT_FILE` still adds your own certificates. `scripts/tls_audit.py` says which hosts this settles.
- New: **SAP SuccessFactors careers sites can be watched** as `sitemap:` boards: their job links (the title first, a
  long id last) and their pages' microdata are read, and a page saying the posting is gone counts as closed. When a
  lookup by name finds nothing, `jobs.<name>.com` and `careers.<name>.com` are tried for such a site.
- Changed: **past rounds are no longer offered on their own.** The "Found N rounds in your notes" line on
  Applications and in the Details dialog is gone, and the MCP `get_rounds` tool no longer returns `proposed`. Ask when
  you want them: **From notes** in an application's Details dialog, or `jobwatch rounds --backfill`. A scheduled round
  is still kept, and is done once its time has passed and the step is replaced.
- Fixed: **rounds read from notes could count one call twice.** A round already recorded on another application at the
  same company is no longer proposed; one that only may be counted already starts unticked, says why, and is written
  from the command line only with `--unsure`. `jobwatch rounds --recheck` also lists rounds that look counted on two
  applications. The dialog's singular and plural wording is fixed.
- New: **`jobwatch place --alert-tags` corrects the jobs a LinkedIn alert's search tagged remote** while they name a
  city: a dry run until `--apply`, which sets hybrid or on-site where the job's own words say so and otherwise only
  drops the tag.
- Fixed: **a place corrected with `jobwatch place` could come back wrong**: a process still running an older jobwatch,
  or a copy of the job read before the correction, wrote the remote tag back. What you set by hand is now held in the
  state file itself, against every later write. `jobwatch text-gaps` also lists a job a LinkedIn alert tagged after it
  first came in another way.
- Fixed: **Posted within let every job with no posting date through, under any window.** Such a job can't be newer than
  the day jobwatch first saw it, so that day now counts, for Today's chip, the morning brief and
  `filters.max_age_days`; its card says **date unknown** beside the place (a queued card's reason line no longer
  repeats it).
- Fixed: **`jobwatch score --limit 0` scored everything due**, paid calls included, and so did `score --compare 0`.
  Both are now refused before anything is scored or changed, as is a negative number there or in `digest --score`
  (where it scored all but that many). `digest --limit 0`, which listed every job and marked them all shown, is
  refused too.

- New: **agy can write follow-up, thank-you and contact-note drafts when Claude can't** (`reply: {followup_agy:
  true}`, off unless set). The order is Claude, then agy, then the local model. agy is given exactly the allowlist
  text Claude is given, runs in an empty folder with every tool denied for that call, and a failure or timeout falls
  through to the local model. `scripts/agy_isolation.py` checks the lock-down with a made-up code word.
- New: **Settings > AI & fit scores > Which model writes what**: each kind of writing with its models in order, what
  leaves your computer for the drafts, and what the ledger says an ending API credit has spent against its caps.
- Fixed: **Claude was asked for an email when drafting a contact note.** It now gets the contact note's own ask.
- Changed: **follow-up, thank-you and contact-note drafts stay on an API credit that ends.** When fit scores run on a
  dated Claude entry (`claude:<model> until YYYY-MM-DD`), Claude writes these drafts only while that credit is open
  and under its caps, and what they cost goes in its ledger (`jobwatch credit`); after that the local model writes
  them, so a draft never bills past the credit. Without a dated entry nothing changes.
- Fixed: **Score again offered scoring.backend first while a dated Claude entry scored first.** The dialog now lists
  the chain in the order a job meets it, so the credit's model is the one picked until its day comes.

- Fixed: **a board that only shared a company's slug was suggested as theirs.** A lookup by name now leaves out a
  Workable or Recruitee board whose roles all name another company as the owner. Recruitee boards found by name before
  are forgotten once and looked for again.
- Fixed: **`--no-staffing` couldn't undo a guess.** It now says the company isn't a staffing firm: the mark comes off
  and jobwatch stops guessing it is (the watchlist's new `not_staffing_firms` list). Undo in the page puts back what
  was said before.
- Changed: **Pip's speech bubble waits until you ask.** It rolls out of Pip when the pointer or the keyboard's focus is
  on Pip, stays while you cross to its speaker, and rolls back a moment after you leave (Esc rolls it up at once). It
  still comes out by itself, briefly, for news: a list just cleared, new jobs a check found, a save done or failed.
  With reduced motion it simply shows and hides.
- Fixed: **an on-site job could be tagged remote** by a LinkedIn alert whose search merely had the word "remote" in it.
  A search's word now counts only for a card that names no city and no "(On-site)" or "(Hybrid)", and never adds the
  tag to a job already known to be in a city or set as on-site. New: **`jobwatch place KEY [PLACE...] --onsite`**
  corrects a record, and `jobwatch text-gaps` lists the jobs tagged remote on an alert's word alone.
- Fixed: **a job's title kept opening the job site's page after the browser extension sent the employer's own posting**
  for a job that already had that text. The employer's page becomes the title's link and the job site's stays second.
  New: **`jobwatch relink --keep-text`** moves a link without reading it.
- Fixed: **rounds "inferred from your notes" that never happened**: someone's later word on how a round went was a
  second round, and a line that only named a coding assessment, said it was coming or was being put off, made it done.
  A sentence listing rounds with their days now gives each. New: **`jobwatch rounds --recheck`** lists the rounds once
  written from notes that the notes no longer read as saying; it changes nothing.
- Fixed: **an employer could be tagged a staffing firm** over words that say nothing of the kind: the footer menu of a
  LinkedIn page read while it was still loading ("Talent Solutions"), a line turning agencies or C2C away, a request
  for time at a staffing agency, a team named Talent Solutions, a chip's C2C link, or work done "on behalf of our
  client". Posting text is now stored without a site's sidebar and footer. New: **`jobwatch staffing-why`** shows the
  wording each guess rests on, and **`jobwatch trim-pages`** cuts the footer off text kept before (a dry run unless
  `--apply`).
- Fixed: **a follow-up reminder could be rewritten as another application's**, leaving two of one and none of the
  other, when a reminder was added or deleted while jobwatch was reading them. A read now holds only if the list stayed
  the same throughout, a reminder is changed only when its own notes still name the application, and the page, the
  command line and the MCP server write Reminders one at a time.
- Fixed: **`jobwatch mark` could hang for two minutes and then leave the reminder as it was** with a few hundred
  reminders. With full Reminders access, jobwatch now reads and writes through EventKit, which takes about a second.
- New: **`jobwatch reminders sync --dry-run`** lists what a sync would create, update and delete, and changes nothing.
- Fixed: **an interview's "Start here" prep sheet stayed on an earlier round's after the application moved up.** The
  Interviews card and the Details dialog now pick the sheet written for the round ahead, as the round's own button
  already did, and also match it by the kind of round its title or file name says. The sheets of other rounds (dated
  for another day, another kind, an earlier interviewer, or untouched since an earlier round ended) are under
  **Earlier sheets** and never the one to start with. A round with no sheet says **No prep sheet for this round yet**,
  with the file name and title that would link one and a button to build one from the posting; on the Applications
  card and in `jobwatch rounds KEY` too. Sheets you write yourself are still yours to write: a new stage only changes
  which one is picked.
- Fixed: **an interview card could show no kind of round** when the next step didn't carry one, though the round
  booked for that day did. The badge falls back to it.
- Fixed: **a card's round pill could break into two pieces** beside a long title. It now sits after the company line,
  and no pill breaks inside itself: it moves to the next line whole.
- Fixed: **an application with no posted pay showed no pay at all.** The Interviews and Applications cards, the
  table and the Details dialog now show the posted pay, else what a recruiter told you, else an estimate marked
  **est.** (its tooltip says where it comes from; nothing is saved), else **pay not posted**.
- New: **`jobwatch ratings`** takes a job site's star rating off company names kept with one ("Initech 3.9"), in the
  watchlist's board names and the stored jobs. A dry run unless `--apply`; a copy of the database is made first; names
  ending in a number of their own ("Web 3.0") are left alone. A company suggested from such a name is also watched
  without it.
- New: **Pip makes cozy little sounds.** Each trick has its own soft chirp, coo or trill, made in the browser as it
  plays (Web Audio: no files, nothing fetched), only on a click or key press on Pip, each under a second and quiet, and
  a new one cuts the last, so quick clicks never pile up. On by default; the small speaker in Pip's bubble or
  **Settings → Today & display → Mascot sounds** mutes it, remembered in that browser. A hidden mascot is silent.
- New: **Play brief on Today reads you the morning**, about 45 seconds of it: the interviews and calls coming up, the
  follow-ups due, the best new matches and the queue, written by template from jobwatch's own data (no model, and pay
  is never said). The words are shown with the sentence being read lit, Pip talks beside them, and Pause, Stop and
  Close work; it never plays by itself. The voice stays on your computer: Kokoro where it is installed (an Apple Silicon
  Mac with `pip install 'jobwatch[video]'`), with the seconds counted while it is made, else a browser voice that runs
  on the computer, never an online one; with none, the brief says so and is only shown.
- Changed: **Pip moved to the top right of every tab's header**, with its speech bubble to its left and Today's Play
  brief under the bubble, so the headline starts flush left, in line with the content below. The unit keeps its spot and
  size from tab to tab, and Pip's bubble and confetti open leftward and downward there.
- Fixed: **the mock interview and the rehearsal page could read your questions with an online voice.** They used the
  browser's default voice, which in some browsers sends the text to a cloud service. Now they use only a voice that
  runs on your computer, and say so when there is none.
- Fixed: **the first Kokoro voice on a computer could fail with "No virtual environment found"** when jobwatch ran from
  an environment that wasn't activated: its English dictionary now installs into jobwatch's own.
- New: **Pip does tricks.** Click the page's mascot, anywhere it appears, for a hop, a spin, a flip, a wing flap, a
  wave, peekaboo, a dance, a shake that sheds a few feathers or a burst of confetti, never the same one twice running,
  with a short cheerful line in a speech bubble. Keep clicking and it giggles, gets dizzy and then goes back to work;
  now and then there is a party hat. Pip's eyes follow the pointer a little while it rests on it. Nothing on the page
  moves: the bubble and the loose bits lie over it, take no clicks, and go after a few seconds or on Esc. Pip is a
  real button (Tab, then Enter or Space) and the line is read out politely. With reduced motion a click changes Pip's
  face and shows the line, nothing moving. Nothing is sent or saved. Hiding the mascot hides it all.
- Fixed: **reloading or updating the extension left errors behind** ("Extension context invalidated") on pages it was
  already on, such as a LinkedIn tab being re-checked. The copy of the extension left on a page now stops quietly: no
  error, no more looks at the page, no timer; a tab with Read posting's banner says to press it again. A job page being
  read automatically at that moment is dropped by the new copy, its tab closed only if it is still just as the
  extension opened it, and it no longer counts toward the day's stop (nor after a restart of Chrome, where the old tab
  number could have named one of your tabs). A form you were filling is picked up again when you click the icon, and
  jobwatch's own page goes back to opening a posting in front until you reload it. Extension 0.13.7.
- Fixed: **Claude never saw the end of the MCP server's instructions.** Claude Code cuts them at 4,096 characters
  and they had grown to 5,450, so the end was lost, with the rule that jobwatch never applies by itself. They are now
  under 3,000, the rules first and then the order the tools are used in; what each tool does stays in its own
  description.
- New: **`jobwatch scores --drift` says why the fit scores moved**, read only: their median and share of 80+ and 90+
  week by week (all scores, and first scores only), by who scored, by the context sent and by scorer; jobs scored more
  than once, each score against the one before, by what changed between them (who, resume, scorer, context); the mix
  of roles before and from a day (`--split`), with the later share of 90+ reweighted to the earlier mix and how many of
  the jobs that came in were scored; and what the 90+ scores rest on (an earlier score under 80, two must-haves or
  fewer, a must-have met only by a quote from the profile facts or the project digest).
- New: **`jobwatch scores --stale --by local` (or claude, agy) picks the scores one backend made**, with --min and
  --queued as before. A dry run unless --apply, since scoring them again spends credit: how many it would mark, how
  many of them are 90+, and about what scoring them again costs at the Claude API's recorded cost per score.
- Fixed: **a skipped job's card said "Queue it, but it's a stretch".** Skipped is decided, like applied: no suggestion
  and no bottom line, on the company page's Closed group too, and its Queue button is the way back (no Apply beside it).
  A posting confirmed closed has no Queue or Apply either. A job never scored that is on-site only elsewhere now says
  "Skip it: on-site in ..." instead of "Queue it, but it's a stretch" (nothing spoke for it: no score, nobody there).
- New: **"tagged remote, but its text ties it to offices in ...: confirm your place works first".** A posting an alert
  or board calls Remote whose text says remote only within commuting distance of its offices, or "join our team in our
  ... offices", and names none of your places, no longer gets a plain "Apply: a strong fit": it says to ask first.
- Fixed: **the pay an Indeed page shows only in its header never reached jobwatch.** The extension's reader took the
  description alone; it now keeps the header's pay as a "Pay:" line before it (never Indeed's estimate), and reading a
  posting again fills a missing pay without replacing the saved text. `jobwatch repay KEY --text FILE` reads a pay from
  text you give, the saved text left as it is. Extension 0.13.7.
- New: **`jobwatch text-gaps`** lists the jobs whose saved text states a pay they don't have, or ties a remote tag to
  offices. Read-only; `--apply` sets the pays.
- Fixed: **reading postings by itself stopped for the day on removed postings.** A LinkedIn job whose page says "Job id
  provided may not be valid or the job posting has been removed." or an Indeed job that answers "We can't find this
  page" counted as a page with no text, two of them stopped the day, and the same jobs came back every few days to
  stop it again. Such a page is now the site's answer about that job: it is marked as may have closed (off Today and
  the reading list), a re-check a day later confirms it, and reading goes on. Extension 0.13.6.
- New: **the stop's notice on Today lists the pages behind it**, each a link to the job's page with why it had no
  posting, and has **Open the tab**, which brings the tab the stop kept open to the front (before, only the side panel
  had it, and Today showed only Resume and Off).
- Fixed: **the "Reading postings: 17 of 50 today · next in 4s" chip made Today's row dance** as its seconds counted
  down, digits being of different widths. Its numbers now sit in fixed-width slots of even-width figures, so the chip,
  its buttons and what sits beside it hold still, from 9s to 10s and from minutes to seconds too. The seconds on busy
  buttons and spinners and the loading panel's "24 / 99 seconds" hold their width the same way.
- New: **`jobwatch scores --recompute` works stored fit scores out again from their own verdicts, free.** When
  shortlist-ai changes how verdicts become a number (its weights or core caps), each job's newest score gets the
  number the scorer in use makes of it, with no model call: a dry run that says how many move and by how much, then
  `--apply`. A recomputed score keeps the day it was made and stays stale if it was. Fit scores now keep which
  requirements are core (the role's central skill, which caps the score), and "Why this score" marks them ★ core.
- Fixed: **a page nobody had touched could count as in use.** Some browsers send a pointer move of their own as a page
  opens, at the corner; it no longer holds off the daily update. The note of your input now also finishes loading,
  where it could stay open for as long as the page did.
- Fixed: **on a busy computer, part of the page could fail to load**, such as the "updates ready" chip never showing.
  jobwatch let only 5 connections wait to be taken, and a page opens more than that at once, so some were reset. 128
  can wait now.
- Fixed: **`jobwatch backup` could write for days into a folder that never left the computer.** It made the folder it
  was given, synced drive and all: with the link at `~/Google Drive` gone, it built a plain folder there and filled
  it. It now never makes a synced drive's own folder (such as `~/Google Drive/My Drive`), refuses a plain
  `~/Google Drive` on a Mac where Google Drive streams from `~/Library/CloudStorage`, and exits with the reason;
  Today doesn't count copies in such a folder as backups.
- Fixed: **`jobwatch ui --copy` and `timing --copy` left their copy of the database behind when killed** (hundreds of
  MB each). A `kill` or a closed terminal now ends them like Ctrl+C, and the next one clears what a process killed
  outright left.
- Fixed: **equity noted as "per year or grant not confirmed" was counted as a yearly figure** and added to the total a
  year, because "per year" was read on its own. Words that leave the period open ("per year or grant", "annual or
  total", "a year, not confirmed", "vesting not confirmed") now leave the equity or a dollar bonus "not valued", with
  the reason, and out of the total. A range of equity ("30-40K a year") also gives a range now, not its high end.
- Fixed: **a thank-you in your notes could be offered as an interview round.** A line that records a message (a
  thank-you, a follow-up, an email or text, "sent to the panel") is no longer read as a round that was held, nor is one
  that only points back at a round you already have. Someone named Will no longer makes a line read as a round still to
  come.
- Fixed: **"Rounds found in your notes" couldn't be put away.** Not now and Close in the list only closed it, and the
  line stayed. They now put those offers away for good, kept by jobwatch rather than the browser, and Review opens one
  list however often it is pressed. A round you delete is never proposed again.
- `jobwatch notes KEY --reword OLD --to NEW` changes one passage of a note and keeps the note as it was for `--undo`.
- Fixed: **a tab left open overnight stopped the 6:00 deploy.** `jobwatch deploy --if-idle` skipped with "you are in
  the page" because anything the open page asked for counted as use, and it asks for notices every minute with nobody
  there. Only your own mouse, keys, wheel or touch in the prod page count now.
- Fixed: **a card's menu of prep sheets could spill past the card.** In a smaller window, or where the scrollbar takes
  room of its own (Linux, Windows), the Choose a sheet menu ran past the card's right edge. It now moves left to end
  inside the card.
- Fixed: **a dry run of search words on big boards could run for hours and show nothing.** Reading an Eightfold
  board's postings in full (`--read`) asked for them back to back, so the board answered "slow down" and every one of
  up to 300 postings was waited on for a minute or more; nothing limited the whole run, and its results came only at
  the very end. Those reads are paced now, each board is given a time limit (`--max-seconds`, 600) and is left alone
  once it keeps saying "slow down", every step is said as it happens, `--cut` prints each board's result as soon as it
  is done, and an interrupted or killed run keeps what it found. Each result says how long the words add, and `--gap`
  spaces the requests further apart for a board that still says "slow down". A check holds a board with search words to
  20 minutes the same way, keeping what it read and closing nothing it didn't reach.
- Fixed: **a company's hidden roles could show placeholders counting seconds for good.** Pressed while the page was
  drawn again (a refresh, a fresh copy of the company), the request went with the old page and the new list never
  asked. The list drawn now asks again and fills in. Loads also stop waiting: a tab read after 3 minutes, the hidden
  roles after 60 seconds and a board lookup after 2 minutes say so in place, with Retry (a lookup by name opens the
  link box), instead of counting seconds while a request that was lost (jobwatch restarted) never answers.
- Fixed: **a company named with its initials beside it is the same company's page.** "Initech Data Systems / IDS"
  from a job alert and "The Initech Data Systems" on its watched board were two pages, the first "Not watched".
  They are now one page, watched, and its Watch its board button never adds a second entry: a company whose board is
  watched under another spelling of its name says "Already watched, as ..." and adds nothing (`suggest --add` too).
- Fixed: **a company named with its initials gets its logo.** Some job alerts write a name as "Initech Data Systems /
  IDS" or "Initech Data Systems (IDS)". jobwatch looked for a logo under the name and initials run together, found
  none and showed initials, though it had the company's logo under its plain name. Initials written beside a name,
  either way round, are now set aside for logos; any other second name is left as it is.
- Added: **Pip on every tab.** The page's mascot now sits beside the headline of every tab, in the same spot and size,
  with a mood and a prop for each: excited or focused before an interview and relaxed with none, eager on the Queue,
  hopeful or cheering on Applications, a detective on a company's page, counting coins on Comps, waving on Referrals,
  studying on Skills, busy or dozing on Activity, tinkering on Settings, and worried when something couldn't load (on
  Today too, in place of puzzled). Its one-line bubble is made from what the tab already shows, and the header keeps
  its size, so nothing moves as data arrives. **Settings → Today & display → Mascot** (Show or Hide;
  `display.mascot`) turns it off for a quieter page. `scripts/screenshots.py --headers` puts every tab's header on a
  contact sheet. The README now says what the name means.
- Fixed: **the welcome card on a first run is readable again.** The sheen over every card had replaced its colored
  background, leaving white words on a pale card.
- Added: **where each job came from, and when it was ingested.** Every job card and row says each way jobwatch saw
  it, with an icon: the company's own board by system, a LinkedIn or Indeed alert or list, Hacker News, a VC
  portfolio board, a link or a paste of yours. **Ingested** beside it is when jobwatch first recorded the job, apart
  from when it was posted, with the exact local time on hover. Details lists every source with when, Today can be
  narrowed by kind of source, and `jobwatch show`, `list`, `company`, the JSON output and the MCP tools
  (`sources`, `ingested`) say the same. Older records show what they kept; no time is made up.
- Added: **one entry for one opening.** A job tracked from an alert's or list's own words, and the same posting read
  later from the company's watched board, are merged on the board's key, keeping your status, notes, rounds, scores
  and package and both sources; the old key still finds it. Only on strong evidence (the same link under the same
  title, the requisition id, or the only open posting with that title word for word in the same city), never when
  you've acted on both.
  `jobwatch dupes --merge` is a dry run saying what would merge and what stays apart and why; `--apply` does it.
- Fixed: **a remote Workday job whose location names an office is no longer left out by the place filter.** Workday
  says how much of a job is from home in a field of its own, which wasn't read; now it is, with the posting's
  country, and stored Workday postings are re-read a batch at a time on later checks.
- Changed: **a page that isn't your live one says so.** `jobwatch dev`, `ui --copy` and a demo watchlist, and a plain
  `jobwatch ui` on a computer with a prod page set up, have an amber strip across the top naming which it is, with its
  port, and say it in the tab's title. `ui --no-band` leaves it off for public screenshots.
- Added: **your own title for a job**, for a candidacy that moved to another role. `jobwatch mark KEY --title "Lead
  Software Engineer"` (an empty one clears it) or the card's **Edit** changes what cards, lists, Interviews, Comps and
  the commands show, with "posted as ..." beside it. It survives later board reads, and filters, boards, job alerts,
  emails and duplicate detection still know the job by its posted title too.
- Added: **search words for a board with more roles than one read takes.** A read returns at most 1,000 results a
  search, and a title filter written as a regex is applied only to what was read, so on a very big board a role that
  fits could pass by unseen. `search_words: [robotics, compiler engineer]` on a Workday, Eightfold, Oracle, Amazon or
  SmartRecruiters board asks its own search for each word too and merges the results, each role once (at most 10
  words). Words only add to what a check already asks for, and no role is marked closed for missing from a cut read
  or from a board read by words alone. `jobwatch search-words --cut` lists the watched boards that get cut (with
  `WORD... --dry-run` it tries the words on each of them and says which are worth keeping),
  `jobwatch search-words BOARD WORD... --dry-run` (`--read` to apply every filter) counts the roles a word finds
  that the plain read misses without saving anything, and the same command sets, shows and clears them. Settings has
  a box for them, the MCP server's `add_board` takes `search_words`, a check says when a board's read was cut (in its
  output and on Activity), and `jobwatch why <link>` says when search words would help.
- Fixed: **the companies in Settings are one card each again.** Their names sat in a second box inside the card,
  borrowed from the who-to-contact panel's styling, which cut them short.
- Added: **Pip on Today and on the loading panel.** Beside Today's headline Pip now says one true thing about the page,
  in a speech bubble and with a pose to match: reading while jobs, pay or fit scores are still coming, minding a tray of
  letters when jobs are waiting ("3 new jobs waiting!"), waiting when nothing is new, cheering when everything is
  handled or the day's pace is met, and puzzled when a list, a board check or scoring failed or the filters match
  nothing. The header is the same size from its first draw, so nothing under it moves. Every loading panel, on a tab or
  in a dialog, has Pip holding on to its top edge and reading along; the rotating tip stays the focal point, and while
  Today's panel is up the header's Pip waits faint and still. Both follow the theme and stand still under
  prefers-reduced-motion. Nothing new is fetched for it.
- Fixed: **"Check for new jobs" no longer wraps onto several lines while a tab loads.** The tab's ring and seconds
  squeezed the button on a laptop-sized window, which made the top bar taller and moved the page under it. The label
  stays on one line, the tabs sit a little closer under 1380 px, and under 1180 px they get a row of their own.
- Fixed: **a list piped into a command that stops reading early (`jobwatch search widget | head`) no longer ends in a
  `BrokenPipeError` traceback.** Every command now ends quietly, with exit status 1, once its reader has left.
- Fixed: **a big searched board no longer closes roles it merely didn't get to.** A check reads at most 1,000 results a
  search on a board it searches or pages through. With no plain title word to search for, that is the first 1,000 of
  the whole board, and every role past them was marked closed while still posted. A role missing from a list that was
  cut now stays as it was.
- Added: **`jobwatch why <posting link>` says why a role you saw elsewhere isn't tracked.** It reads the posting from
  its link, says what your filters make of it, and lists its board the way a check does: the words searched, how many
  of the board's roles are read, whether this one is among them and how far back the read reaches. Read-only.
- Added: **`jobwatch rounds KEY --profile "Name=URL"` keeps an interviewer's LinkedIn profile link without making them
  a contact.** Their name under **With** on the card then opens the profile instead of a people search, for every
  application at that company, and they never show on Referrals, in "You know" lines or as someone to ask for a
  referral. `--profile "Name="` forgets it; repeat `--profile` for several people.
- Added: **Pip, the page's mascot, and a lively empty Queue.** An empty Queue now shows Pip (an original little bird,
  drawn in the page, in three moods: waiting, celebrating, curious) peeking over an empty tray, a warm headline, one
  plain line on what to do and one button, **Find jobs on Today**, on a calm neutral card. Clearing the last queued job
  makes Pip cheer. Pip wears the theme's colours in light and dark, bobs and blinks gently, and stands still under
  prefers-reduced-motion. `mascot(mood)` and `livelyEmpty(...)` in the page are the reusable parts for other empty
  states.

- Added: **Vercel AI Gateway is a preset in Settings → AI & fit scores → Cloud providers.** Pick it and the base URL
  (`https://ai-gateway.vercel.sh/v1`) and the name `vercel` are filled in, and the provider's keychain item is
  `vercel-ai-gateway` (not `jobwatch-vercel`), the one shortlist-ai's `--backend vercel` and `shortlist vercel-eval`
  read, so one `security add-generic-password -s vercel-ai-gateway -a "$USER" -w` serves both. Models are gateway ids
  (`amazon/ergo-1.0`, `alibaba/qwen3.7-flash`); a preset that names a keychain item writes it into the provider's
  block when it is added.
- Changed: **an application card's With and Pay fields.** **With** puts one person on each line: the name linked to
  their LinkedIn (their profile when jobwatch knows it from your connections or from someone added by hand with
  `jobwatch referrals --add NAME --company CO --url linkedin.com/in/...`, else a LinkedIn people search for the name and
  company, with a tooltip saying which), a role in parentheses as muted text after the name, and a trailing word such as
  "coordinating" as a small tag; text that is not a name stays as written. **Pay** spans the card's full width and shows
  one fact a line, only the ones with a figure: Published, Told, Asked, Offered, then by the year Base, Bonus,
  Equity, One-time sign-on and a bold Total a year (left out when only the base is known), never a 4-year total. What
  you typed stays in Comps and the Details.

- Fixed: **the full test suite no longer fails by order, and a refused `jobwatch dev` leaves no dev mode behind.**
  `serve_dev` marked its process as dev (nothing shown, nothing written to Reminders) before checking that the page was
  safe to start, and left the mark when it refused; on a parallel test worker every later test then ran as "dev" and
  `morning`, `reminders` and the MCP tools failed. It now puts the process back as it was, and the tests clear the mark
  at both ends. The extension's pause notice is drawn once when a press and a storage change both refresh it, so the
  "Open the front page" button is not replaced under the pointer.

- Fixed: **an application card's Prep field shows the sheet written for its next round.** The field always showed the
  application's one main sheet, so a card whose next round is the VP round on 12/7 could show the sheet written for the
  earlier panel on 11/30. It now uses the same rule as each round's Prep sheet button, for the round the Next event
  block shows: the sheet with that round's date or interviewer, a small menu of the sheets (title and modified day,
  newest first) when nothing tells them apart, and nothing when the only sheet is dated for another day. With no round
  ahead it shows the main sheet as before. Hover the field for the sheet's title. On a phone the menu fits inside the
  card instead of running under the page's scrollbar. See Tracking, "Interviews".

- Changed: **application cards are labelled fields, the notes are one click away, and a follow-up day always says what
  it is.** Each card on the Applications tab has a **Next event** block (what, when, how, with a live "tomorrow" chip
  that turns amber within two days; from the round's timeline, never read out of free text, which shows as **Next
  step**) and a grid of **With**, **Prep**, **Previous round**, **Follow up**, **Pay** and **Progress**, each left out
  when empty. The note is no longer on the card: **Notes** (with a count) opens a large dialog with a dated timeline,
  newest first, with arrows between applications, Esc to close and focus back on the button. The page loads cards as
  skeletons first. A follow-up day reads "Follow up Dec 3 · tomorrow", or "Follow up Dec 14 · after the round" when a
  round comes first; one that falls before a scheduled round is hidden (not on a card, not in Your move, the due
  counts, `jobwatch apps`, the digest, the chat or the company and comps lines) and `jobwatch mark --follow-up` and
  `mark_job` warn when you set one, and still save it. The card's fit is the same ring as on a job card (same size,
  colours, tooltip and click to score again; an empty ring when unscored), not a "Fit 85" pill.

- Added: **a round can be flagged as the final one.** `jobwatch rounds KEY --edit ID --final` (also `--add ... --final`,
  `--no-final`, `mark ... --final` and `final` on the `set_round` tool) stores it with the round. The chip then reads
  "Round 3 of 3 · final" instead of "of ?", the last dot is a flag with no dashed dot after it, the card's Next event
  gets a **Final round** badge, and `jobwatch rounds` marks the round "(final)". A round after the flagged one falls
  back to "of ?".

- Fixed: **a round's Prep sheet button opens the sheet written for that round.** With several hand-written sheets for
  one application, the button on a round (Details, Rounds) always opened the application's one main sheet, so the VP
  round could open the earlier panel's sheet. Each round now takes the sheet whose file name or title has its date
  (`12/7`, `Dec 7`, `2026-12-07`) or, when sheets tie, the name of who it is with; never a sheet dated for another day.
  When nothing tells the sheets apart the button is a menu of all of them (title and modified day, newest first), and
  its tooltip names the sheet it opens. A done round opens its own date's sheet too. See Tracking, "Prep sheets".

- Changed: **Comps shows pay by the year, never a multi-year total.** `jobwatch comps`, the MCP `get_comps` (new
  `pay_year` on each opportunity), the Comps page and the Recruiter pay chip now break the pay into labelled parts:
  base (per year), bonus (per year; a "7% target paid twice a year" is 7% of base a year), equity (per year: its value
  over its vesting, 4 years with no cliff counted when none is said, or as it is when said to be yearly; for example
  "1000 ISO at 10 strike + 2000 RSU; secondary 20/share" is $50K, so about $12.5K a year), the one-time sign-on kept
  apart, **total a year** (base + bonus + equity) and **first year** (total a year + sign-on). Equity with no share
  price, no strike or an unclear vesting says "not valued" and why, and stays out of the total, never guessed; a part
  you did not give says "not given", never 0. What you typed is kept as typed. The pay part of the suggestion still
  scores the **base** (the offer, else the base they gave, else the posted range) against `pay.target`, which is a base
  target; when a bonus or equity could be valued, its line adds "total a year $185K (base + bonus + equity)" beside it,
  never scored. An optional `pay.target_total` (a number or a range) says how that total compares ("is 3% under your
  $186K-$196K total target"), also never scored. The weights are unchanged. See Comparing opportunities, "Pay by the
  year".

- Changed: **the Applications tab sorts every application into one place: Open or Closed, with Your move beside them.**
  The top row is All, Open and Closed (Open + Closed = All). Open splits into In progress (Your move, Awaiting their
  verdict) and Awaiting reply (Recent, Gone quiet, which includes snoozed ones). Closed splits into Offer (only when
  there is one), Rejected (by furthest stage reached, a stage nobody reached has no chip), Withdrawn by you and
  Position closed. Your move is a highlight counted once across Open: a round to prep, a follow-up due or a reply to
  send, each with its reason on the card. Every row adds up to its parent, and the page, `jobwatch applications`
  (header line, `--due`, `--cold`, `--status`, `--stage`, `--by-stage`, `--reached`, `--count`, `--width` as before)
  and the MCP `list_applications` (new `place` field) show the same numbers. Old `#applied/needs`, `waiting` and
  `quiet` links land on Your move, Recent and Gone quiet.

- Fixed: **a check on a copy of your data no longer pops a real notification.** Running `jobwatch digest --notify` on a
  copy of the state file once showed a real macOS notification, because nothing said the file was a copy. The copies
  jobwatch makes (`prune`/`remove`'s safety copy, `timing --copy`, `ui --copy`, the dev snapshot) now carry a mark
  inside the file, and on a marked copy, and in dev mode, the morning digest, the closed-posting popup and every
  Reminders write print what they would have shown behind `[not shown: this is a copy]` and show nothing. For a copy
  made by hand with `cp`, `digest --notify`, `run --notify`, `notify-closed` and `reminders sync` refuse when their
  state file isn't the one the page's launchd job runs on, unless `--really-notify` is given. `jobwatch unmark-copy`
  takes the mark off a copy put back as the real file. See Prod and dev, "Copies of the state file".

- Changed: **when the extension's automatic reading stops for a sign-in or a security check, the tab stays open for you.** The
  page (LinkedIn or Indeed) it was reading is kept behind your other tabs, never focused or navigated away, and the panel's
  pause notice gets an "Open the tab" button that brings it and its window forward; if the tab was moved or closed, the notice
  says so and offers the site's front page. Resume, or the next day, closes it, but only if it is still the tab the reader
  opened (its id is kept in session storage) and still on that site; a tab you took to another site is left alone. One kept
  tab for each site. Also, the panel's busy buttons (Draft with jobwatch, Tailor a resume, Fill selected, Add as applied)
  show the spinner and the seconds ("Drafting... 7s"; a still dot with Reduce motion). No new permission; extension 0.13.5.

- Added: **`jobwatch doctor` says why a draft failed, in one screen.** The extension's "Drafting..." that never came
  back used to take a hunt through the UI log and the model server. The command reads the log's errors grouped by root
  cause (a hung-up caller's `BrokenPipeError` fallout folded into "client gave up", each traceback cut to its first real
  exception, with counts and when each was last written), lists the last draft requests slowest first with their time
  and outcome, probes the local model server named by `LOCAL_LLM_URL` (reachable? a tiny completion's time, and
  "cold" when the first call is over 10 s and the second is fast) beside its launchd job's state, adds one line on the
  scoring chain and the Claude credit, and ends with `likely cause:` when a rule fits (a client that gave up before a
  cold model answered, a model server that is down, an API timeout, credit used up). `--since 1h|today`, `--drafts N`,
  `--no-probe`, `--format json`. To feed it, `jobwatch ui` now starts every log line with a local time, writes one line
  for each draft, reply and cover letter the extension asks for (endpoint, backend, milliseconds, ok, error or
  client-gone, and an error's class; never a question, an answer, a thread, a name or a posting), and a caller that
  hangs up before the answer is one short "client gone" line instead of a traceback. The new lines appear once the
  page is updated.

- Added: **the count in "1 application already in flight at Initech" and in a card's Check row ("1 open") is a link.** One
  application opens it (its details dialog); several open the company's page, which lists them. A real link or button
  (Tab reaches it, Enter follows it) that never triggers the card's own click. The words are the same in the CLI, the JSON
  and the MCP tools; the Queue's JSON reasons and flags now carry `keys` (the applications counted) when there are some.

- Changed: **a fit score no longer lists as a gap what your profile facts cover.** With `scoring.context: resume_facts`
  (or `resume_facts_stories`) the scorer already read your profile's confirmed facts, but nothing told it how to weigh
  them, so a requirement only a fact covered ("tie data work to business value", "work with product and design") still
  came back missing. The facts now come under their own label, "Profile facts (also confirmed by the candidate, not on
  the resume)", and the score_system prompt, edited or not, gets two rules whenever facts or a story digest are sent: a
  requirement the resume or the facts cover is judged like any other, never missing only because the resume leaves it
  out; and no line is read past its words (one company is not "across many companies", a skill named is not years of
  it). Every backend (Claude, agy, the local model, a provider) scores through the same prompts. What is sent is
  unchanged: each fact's own resume text only (skills, role bullets, projects, education, certifications, about lines),
  never a YAML comment, a notes or other private key, an entry marked private, a fact a guardrail forbids or anything
  from the answers file beyond where you may work; a new test feeds a made-up profile with all of those through the real
  scoring pipeline and checks no model call sees them. The rules add about 165 tokens (about 2%) to what a score reads;
  `scores --show-context` counts them. **Scores you have keep their gaps until scored again:** neither the rules nor a
  changed profile makes a score stale or puts a job back in the scoring line (`jobwatch score KEY --force`, or
  `scores --stale` on the ones you pick, scores again). `jobwatch score KEY` now prints a scored job's stored score with
  its gaps, and `--force` prints the score it replaced beside the new one.

- Fixed: **Today, Referrals and the rest of the page no longer wait on a second pass of the filters.** Opening Today marks
  the jobs it lists as seen, a write, and that write made the page's next calls (Today's extra part, hidden, Referrals) run
  every filter over the whole table again, seconds on a big one. The remembered pass now carries through that move. The
  pass itself is quicker too: a job's fit score is worked out only for the jobs every other filter lets through, and a
  posting's remote states and remote offer are read once per text. `jobwatch timing --copy --cold --profile PATH` now says
  where the first call of a fresh server spends its time (`--after PATH` first makes the calls before it, `--after-write`
  profiles the call after a write).

- Fixed: **MyGreenhouse's Applications page no longer adds a second record for a company it spells with more words.** Its
  card said "Initech United" for the application tracked as "Initech", so `--add-applications` tracked it again. A card
  now counts as the tracked application when its company is the tracked one with words added or dropped after the name
  (suffixes and case aside) and the title matches; the same title at another company is still missing.
- Added: **`jobwatch remove KEY`** takes one wrongly tracked job out with what was kept about it (a duplicate an import
  added). A dry run unless `--apply`, which copies the database first. A job that holds interview rounds, pay notes, drafted
  replies, a saved package or a note of your own is listed and stays unless `--force`; a job another one points to as its
  twin is never removed.

- Added: **MyGreenhouse (my.greenhouse.io) lists and Applications page, for `import-list`, the MCP `import_job_list` and
  the extension's Read the jobs on this list.** A MyGreenhouse job ("Recommended jobs", a search) is the company's own
  Greenhouse posting (`/jobs/<board>/<id>`): it is read from that board whether the board is watched or not and tracked
  as a new job, and the boards that aren't on the watchlist are listed (`unwatched`; they also show up in the suggested
  boards, one step to add). MyGreenhouse's **Applications page** is a reconciliation, not tracked as jobs: the result says
  which applications jobwatch has the same, under another status, or is missing. `jobwatch import-list FILE
  --add-applications` (the MCP tool's `add_applications`, the panel's **Add N as applied** button, new call `POST
  /ext/add-applications`) records the missing ones as applied; the page says only "Applied: Last week", so the day is worked
  out from it (a week back, a month 30 days), said to be approximate in the job's note, and an application whose age
  can't be read is left unadded rather than dated today. No reminders are made. `/ext/ping` lists a new feature,
  `list-mygreenhouse`. The extension (0.13.5, not yet in the Web Store) reaches MyGreenhouse through activeTab only: no new
  permission, host or content script.

- Added: **a company's page says how many open roles your filters hide, and lists them on request.** In the "Your
  matches" view, a "Hidden by your filters" box beside the page counts them by the filter that hid them (30 by title, 2
  by place, 1 by fit), and "Show them here" lists them below the other roles without leaving the page or changing the
  saved setting. They come 25 at a time, best fit first and then by title, with a title search and a "Show 25 more"
  button, so a bank's thousands of tellers never draw at once. Each card has a chip saying why it was hidden (its
  tooltip is the sentence `jobwatch show` prints), and "Hide them again" folds the list. Skipped roles stay in the
  Closed group; the "every role" view is unchanged. New call: `GET /api/company/hidden`.

- Fixed: **a remote job whose posting text lists the states it is open in is left out for a home state not on the
  list.** A Greenhouse job placed "United States (Remote)" said in its text "eligible for full-time remote work in one
  of our entities: CA, CO, ID, ... and WA", and the home-state rule read only its places, so it was scored a strong
  fit and queued. The text rule now also reads "remote work ... in one of our states/entities/locations: ...",
  "remote in the following states: ..." and "open to candidates in ...", but only for a list of two or more states
  (never a list of offices, cities or one state mentioned in passing). The card says "remote only in CA, CO, ...".

- Fixed: **a job its company took down and posted again now comes in from the next alert as a new, open job.** An
  alert for "Platform Engineer" at Initech matched the old record of the same company and title by name, even though
  that record's posting had closed (a 404, or gone from the board), and left it alone: the live posting under its new
  id was never tracked, so the company page showed only the old one under "may have closed, checking". An alert whose
  job matches a closed one now looks for the posting on the company's own board. Found under a new id, it is tracked
  as a new job with its live link and posted date, and a note says it was posted again (the old record stays closed;
  if the old one was applied to or queued, the new one is flagged as a repeat of it). Found under the old record's
  own id, the old one is reopened. Not found, nothing changes. An open job is matched before a closed one, so a
  later alert doesn't track it twice.

- Fixed: **a job whose client is named says "via <firm>", not "Staffing firm", and shows the client's logo.** After
  `jobwatch client`, the client (not a staffing firm) still wore the "Staffing firm" tag, the "ask the client's name"
  warning and, when the firm was marked, "Marked by you as a staffing firm", because the job's board name is still the
  firm's; and its card could show the firm's logo, because the logo lookup also tried the board name's site. Now the tag
  on the Today, Queue, Comps and Details cards reads "via Initech Staffing" (same calm style and tooltip; no "Mark as a
  staffing firm" toggle on it), the Check line, `show`, `comps`, the prep sheet and Apply next say "via Initech
  Staffing: ask full-time vs contract (W-2, C2C)", and the page, `comps` and the MCP tools carry the firm as `agency`.
  Only a mark of the client's own name makes it "marked". The logo lookup ignores a named-client job's board name; run
  `jobwatch logos --again "Globex Health"` once to drop a firm logo kept under the client's name.

- Fixed: **the Comps tab's Compare "Add" button no longer does nothing in silence.** With an empty box it clicked and
  nothing happened; with a job or company already in the comparison it quietly skipped it. Add is now dimmed, with a
  tooltip ("Type a job or company first"), while the box is empty and turns on as soon as something is typed or a
  suggestion picked; adding one that is already there says "Already in the comparison" and lights its chip for a
  moment. The box's hint is now a plain instruction ("To add a job or company, type its name here, then click Add"),
  and the box is wide enough to show all of it. The picked chips wrap onto more rows (a long "Company: Title" breaks
  inside its chip) so every one stays in view in a narrow window.

- Added: **name the end client of a job found through a staffing firm.** A job from a recruiter is tracked under the
  firm's name, and there was no way to name the client once it came out: `add` refused ("already tracked"), `resolve
  --name` only works for unnamed-client board rows, and nothing renamed. New `jobwatch client KEY "Globex Health"` makes
  the client the job's company (its card, `comps`, `health`, `comp`, `calendar`, the company page, people you know),
  keeps the firm as "via" at the end of the title ("... (via Initech Staffing)") and in the job's new `agency` field, so
  the Staffing firm tag and warning stay (a new "via" kind, never a toggle that would mark the client). The key, status,
  notes, rounds, reminders, calendar events, pay kept with `comp`, package and follow-ups never change; a dated note line
  says what happened, and the output says whether health is kept under the client's name yet. `jobwatch client KEY
  --clear` (or an empty name) puts the firm back and takes the "via" off the title. For jobs added by hand or from an
  alert; a board's job gets its company from the board.

- Fixed: **a posting that states one base figure now has a posted pay, and `relink` reads it.** A posting saying "$180,000
  annual base salary target, plus bonus and equity" kept no posted pay, because only ranges, labelled fields and
  hourly wages were read. A single figure beside a base, starting or target word ("base salary target of $150K",
  "$150,000 base target", "base pay: $150,000", "starting at $150K base") is now the posted pay (low and high the same,
  shown as "$150K"); a bonus, equity, sign-on or company figure ("target bonus of $20,000", "$5,000 sign-on", "raised
  $150M") and a rate ("$25,000 a month") still are not. `relink` says what it found: "posted pay: $180K, read from the
  text", that the job's own pay was kept (a posted pay is never overwritten), or that the text states none. New
  `jobwatch repay KEY` reads the pay again from a job's saved text when it has none.

- Added: **a base a recruiter told shows where a job has no posted pay.** On the application cards, the Interviews tab
  and a job's details, the base kept with `jobwatch comp --base` appears in the pay's place as a dashed "told" chip
  (hover: "From the recruiter, not a posted range"); the Queue and Today cards show it as their Recruiter chip. A posted
  pay always wins and is never overwritten by it.

- Added: **type in what a recruiter said about pay from a job's details.** The Pay details form was only on the Comps
  tab, so a job card had no way to record a recruiter's base, bonus, what you asked for or what they offered. The
  details now have a **Pay details** button beside the pay chips, and the Recruiter, Ask and dimmed Glassdoor chips
  open the same form (a title says "Add what the recruiter said"); a chip that is a link stays a link. It is the Comps
  tab's own form (`compForm`, no second copy of the fields) as a dialog above the details on the dialog stack: Esc
  closes only it, focus goes back to the button, and Save (the same `/api/comp`) draws the chips and the card behind
  again with no reload, with an 8-second Undo. `/api/job` also returns the kept `comp` for the form.

- Fixed: **a job card no longer contradicts itself.** One remote card (header "United States (Remote) +1 more", fit
  100) also said "it's a stretch: on-site in United States; Canada" and showed "In its favor" behind a red cross. Root
  causes, each fixed where it was: (1) a posting that said "there is no minimum in-office requirement" was read as
  asking for office time (`office_time` ignores a negated mention now: "no", "not", "without"); (2) the board's remote
  flag over several places counts as remote when one of them is the whole US ("United States; Canada"), and over
  several others the line says "marked remote by its board, but listed in Austin, TX; Chicago, IL" instead of
  "on-site", beside the chips that say (Remote); (3) the Check line named the places without their "(Remote)", now
  as the chips do; (4) the Why row's icon followed the advice's action, so a skip's "In its favor" got the skip's red
  cross: a line that is only in its favor is ticked and green, a reason to skip is crossed, ask first is amber, score
  first a gauge; (5) the bottom line said "it's a stretch" next to a fit of 100: for a place problem it now says "the
  place is the stretch, not the fit (100/100 is about skills)"; (6) "must-haves 0/0" is "no must-haves found" with a
  tooltip, its ring is no longer called an excellent fit, and the advice says "a high score (100/100), but the posting
  lists no must-haves, so it rests on nice-to-haves" (the scorer, shortlist-ai, marks a requirement a must-have only
  when the posting says required, so a list under "Qualifications" without that word scores on nice-to-haves alone);
  (7) Worth it's tooltip says it weighs the whole job (career, pay, fit, company health), not the fit.

- Changed: **an old posting its board still lists is no longer sent to the bottom of Apply next.** A posting over 60
  days old used to drop to the last group, flagged "check it is still open", whatever its fit. Now, when the board of
  the posting's company is watched, was read in the past 3 days and that read listed the posting (its last-seen stamp
  is the read's, so a job you added by hand or found in an alert after it is not counted), it is known to be open: it
  is ranked by the usual rules, keeps "posted 77 days ago" as a reason and has no flag. An old posting not seen on
  its board's latest read (added by hand, alert-only, a board you do not watch, seen on an older read) still goes
  last with the flag.

- Added: **`jobwatch relink KEY URL` gives a job you already track a better link.** A job tracked from a LinkedIn
  alert kept the LinkedIn link as its own, and its title opened it, even after a recruiter sent the real posting; the
  only ways to change a link were `jobwatch add`, which could start a second application, and `mark --url`, which
  dropped the old link. `relink` makes the new link the job's own, keeps the old one as its second link (the card's
  "Also on" link; `--drop-old` to not), reads the posting's text from the new link when the job has none or has only
  what LinkedIn or Indeed showed (a board jobwatch reads, the page's job-posting markup, or its plain text, as for a
  Breezy page; `--text FILE` gives it instead), and adds a dated note line holding the old link. It never changes the
  key, status, applied day, earlier notes, rounds, package or follow-ups, and a page it can't read leaves the text there
  alone and says so. It refuses a link that is another tracked job's (naming it, and pointing to `jobwatch dupes`),
  a link that isn't http or https, and one with a sign-in in it. `--dry-run` reads the link and records nothing.

- Fixed: **a story no longer "covers" a requirement for years.** A Queue card showed a green "Covered by your stories"
  badge on "7+ years of professional software engineering experience with a strong focus on AI systems", and the
  requirement left the Gaps line, because the local model had said "covered" (the tags pass already held such a
  requirement to partly, the model's verdict wasn't held). A story shows the work, not the years. Now one cap
  (`storyfit.cap`) holds every verdict, whatever its source: a requirement that asks for years ("7+ years", "5 or more
  years", "at least 3 years", "3-5 years", "years of experience", "several years", "a decade") is at most partly
  covered, and it is applied on every read, so evidence you kept earlier is capped with no new story check. The card,
  Details, `jobwatch show`, the digest and the queue text say "Partly: a story shows the work, not the years" (amber,
  the story's title under it); the requirement stays on the Gaps line; the must-haves "with your stories" count and the
  fit with your stories no longer count it as met. A degree or a security clearance is never shown by a story either,
  so no story is offered for one.

- Added: **`jobwatch portals`, the weekly check for a rejection no email announced.** Some companies close an
  application in their applicant portal and never write (a Workday candidate home showing "Process Completed" under
  Inactive, MyGreenhouse showing "Not selected"), so the application sat open here with a follow-up day and a
  reminder. The command lists the applications still at applied, screening or interviewing, grouped by the portal that
  holds each: a Workday tenant's candidate home (from the job's own link), MyGreenhouse, an iCIMS careers site, Lever
  and Ashby (no applicant account: the posting's link), and any other site by its address. Each portal has a line on what
  to look for; each application shows its company, title, the requisition id as the portal shows it (`P748680`,
  `R0123456`, a Greenhouse job id), the day applied and days since, its status and next step, oldest first. `--company
  NAME` narrows it, `--all` adds snoozed ones, `--format json` is for agents, and it ends with the
  `jobwatch mark rejected KEY --add-note ... --next none --follow-up none` line to record one that is closed. It reads
  only what jobwatch keeps: no network, no sign-in, no credentials, and it changes nothing. See
  [Weekly portal check](docs/guide/tracking.md#weekly-portal-check).

- Fixed: **a personality trait is no longer a gap.** A posting's "Positive mindset and can-do attitude", "Self-starter",
  "Team player", "Strong communication skills" or "Passion for ..." has no line on a resume that shows it, so it always
  scored as not met: it sat in the Gaps row and pulled the must-haves count and the fit down. Two changes. The scorer is
  now told to leave such lines out when it turns a posting into requirements (one line jobwatch adds to the
  `job_system` prompt, edited or not; `jobwatch score --show-prompts` prints it; it never makes a stored score stale).
  And every read of a stored score leaves them out of its Gaps, its requirement rows and its must-haves count
  (24/27 reads 24/26 when one of the 27 was a trait), in the page, `jobwatch show`, the prep sheet, the MCP tools,
  `profile-gaps` and the skill gaps (`softtraits.py`: a line of only trait words, or one starting "Passion for", but
  never one with a skill or a work product such as "Technical writing: TDRs and design docs" or "Cross-team
  collaboration"). Nothing is scored again or marked stale, and a stored score is not changed: the fit number is
  still the one the scorer made, trait included, so the must-haves line (hover for the lines left out) can read
  better than the ring. Score a job again to get a fit without it. A posting extracted before this change is
  extracted again when scored again, since the cached requirements are keyed by the prompt.

- Changed: **the position title leads every job card, at the same spot.** A "Staffing firm" tag, an "Already queued
  2026-11-29" badge, "new", "closed", the company page's stage chip and the "+N" more-postings count used to sit before
  the title and push it right, so a scan down a list read titles at a different place on each card. Now the title
  starts in the same place on every card, with the company name right under it, and those chips follow the company,
  place and age on the line below, in the same style (they wrap onto their own line when the line is full). The
  Comps table's column head puts the staffing tag after the title too. Titles still end in an ellipsis when they are
  too long.

- Changed: **the Queue's Why rows and bottom lines no longer sit grey for seconds on a big store.** The second call
  (pay and advice) read every job jobwatch has seen for each card that points at a company's nearby office, and the
  scorer's whole line for each job with no score; both took seconds on 175,000 jobs (19 s cold and 6.5 s warm on one
  such store, now 2 s and 0.4 s). The tech-job count behind "unconfirmed: one tech job seen there" now reads only each
  job's title, places and company, and is kept until a check of the boards changes the jobs (a score or a status
  landing does not recount it); why a job has no score is worked out only when a card needs it, and kept until the
  state file is written. Both are also made as the page starts, so the first visit after a restart finds them done. A
  scored card shows the scorer's summary in its Why row at once, instead of a grey bar, until its advice lands.
  `scripts/time_queue.py` times the call cold and warm, by stage, on made-up data or a copy of your store.

- Fixed: **a recruiter screen booked for 30 minutes no longer shows as an hour.** A meeting with no end time, no
  stored length and no length in its words used to last 60 minutes whatever its kind, so `jobwatch mark --next ...
  --round recruiter_screen` kept a 60 minute round and the Interviews tab and `jobwatch calendar` ended it an hour
  later. Now a recruiter screen or an informal chat defaults to 30 minutes and every other kind stays at an hour (one
  function, `rounds.default_length`, for the calendar feed, the Interviews tab, the details view and the rounds kept
  from a next step; a step with no round is read for the kind from its words). A length you give or the next step
  states ("30min Video Interview", "1 hour", "45 minutes") still wins over any default. A round already stored keeps
  its length: change it with `jobwatch rounds KEY --edit ID --length 30`.

- Added: **an application with no reply for 14 days is cold: quiet, never a follow-up.** One at `applied` with no
  news (a note, a stage change) for `quiet.cold` days (default 14, `cold: 0` turns it off) goes under Quiet and leaves
  "Follow up now", the follow-up counts, the digest, `jobwatch apps --due`, the MCP `due_only` and its Apple Reminder.
  It is worked out each time, so a note, a stage change or a follow-up day ahead brings it back. Left alone: a
  follow-up day you set that is still ahead, screening, interviewing and offer, snoozed ones, and a company where
  someone you know was messaged (or added by hand) within those days. One function (`report.follow_up_due`) decides
  "follow up now" for the Applications page, the tab bar, `jobwatch apps`, the MCP tools, the markdown list and the
  reminders; before, an application quiet for 22 to 44 days still showed under "Follow up now" if an old snooze had
  left a past follow-up day, and "Follow-ups this week" counted it.

- Changed: **the Applications tab has two levels of chips that add up.** The top row is four exclusive groups, **Needs
  you** (a follow-up to act on now, or screening, interviewing, offer), **Waiting** (applied, nothing to do yet),
  **Quiet** (cold, quiet for weeks or snoozed) and **Closed**, with counts that add up to All, and the same four
  numbers as the tiles (the old Live now, Follow-ups due, Follow-ups this week, Gone quiet, Snoozed and Open
  applications tiles counted some applications twice). Pick one and a second row shows its stages with counts; the
  bare "Applied" stage is called **Awaiting reply** on this tab (the status itself is unchanged). The list opens on
  Needs you then Waiting, with Quiet (cold and snoozed together) and Closed folded away; the group is kept in the link
  (`#applied/quiet`) and in the browser. `jobwatch apps` prints the four counts and the MCP `list_applications` gives
  each application a `group`, from the same function (`report.group_of`) as the page.

- Added: **the city in an "ask first" line is a link to that company's jobs there.** "Initech has an office near
  Denver; role is on-site Austin, TX: ask if the Denver office is an option" now shows Denver (in the card's bottom
  line and its Why row) as a link, opened in a new tab. It goes to the search page of the company's own job board
  when that board type takes a place in its address (Avature, Amazon, Google, Jibe, Eightfold), else to a LinkedIn
  jobs search for the company and the city; nothing but those two is in the address. The words are unchanged.
  `jobwatch advice KEY` prints the address on its own line under the verdict, and its JSON and the page's advice carry
  it as `link`.

- Added: **the resume score is kept and shown.** `resume score` (resume-kit and shortlist-ai: a screener's read of the
  resume built for a job, ten minutes or more) used to be read once and thrown away. `jobwatch resume-score <job>`
  now runs it (in the foreground, or `--background`: detached, it keeps the result and logs it in the Activity tab
  itself, so nothing waits for it) or `--record`s one made already (the JSON of `resume score --json`, or the text of
  `--brief`). The score is kept with the job's package (`resume-score.json`), and shown as a second small badge
  ("Resume 87" and the day) beside the fit's must-haves on a card, a **Resume score** section in the Details (what the
  screener says is missing, which are real gaps, the requirements only partly met), `jobwatch show`, a compact badge
  and "resume score 87" in the Applied tab and `jobwatch applications`, and `resume_score` in the MCP
  `get_application_package`. A job with no score has no badge. Needs a resume-kit whose `resume score --json` says
  the version and time (an older one works: the time is then when jobwatch kept it).

- Fixed: **a next step that names a later date no longer loses its day and time.** "Coding interview Fri 12/11
  3:00-4:30 PM ET on Zoom (invite on calendar, moved from 12/7) ... Prep starts 12/1" read as three dates and gave
  "no day yet" (and "time not set" on the Interviews card), while the same step without the extra dates read fine.
  The first date and time the step names are now the round's day and time; a date after the time ("moved from",
  "prep starts", "follow up") is a note. Two days to choose from before the time ("10/15 or 10/16 at 10 AM") still
  give none. A next step that can't be read, set with a round kind, no longer adds a "no day yet" round beside a
  dated round of that kind that is still ahead (added with `jobwatch rounds --add ... --date --time`): it is that
  round. The Interviews tab and the Details banner show that round's day and time, not "time not set".

- Changed: **each rotating tip in the loading panel now says what kind it is.** A small muted label sits above the tip
  text: **Job hunt tip** for encouragement and job-search advice, **Jobwatch usage tip** for a tip about the page. It is
  neutral grey (the icon and the key phrase keep the tip's one accent), the panel keeps its fixed height so nothing
  jumps when the tip changes, and a screen reader reads it first, as "Job hunt tip: ...". The label comes from the
  tip's kind (`KIND_LABEL` in the page), never from the tip's own text.

- Fixed: **a Queue card no longer says the fit twice.** Its reason line read "You know 1 person there; pay above your
  floor; fit 83; 2 must-have gaps" while the score ring beside it already showed 83. The card's line now leaves the
  fit number out (the same way it leaves out the posting's age, which the meta line shows), keeps "not scored yet"
  and the gaps, and is not drawn at all when nothing else is left to say. `jobwatch queue`, the MCP tools and the
  rules text keep the full reasons, fit included.

- Fixed: **a Queue card no longer says its must-have gaps twice.** Its reason line read "Pay above your floor; 2
  must-have gaps" right above the card's own "must-haves 8/10" line. The reason line now leaves the must-have gaps out
  when the card shows that line, and keeps "N hard gaps" (which the line doesn't say) and "not scored yet". A card
  without the must-haves line keeps the gaps clause. `jobwatch queue`, the MCP tools, the digest and the rules text
  keep the full reasons.

- Fixed: **a posted pay never shows "$0K" any more.** A role on a hosted board listed `Pay: Posted $0K–$190K` because
  one of its pay tiers had a typo for a minimum ($95 for $95,000) and the range started at the lowest tier. Now a tier
  with a missing, zero or too-small minimum is skipped, so the role reads `$115K–$190K` from the real tiers, and a
  posting that gives only a top reads `up to $190K`. The rule is shared by every board (Greenhouse, Lever, Workable,
  Workday, alerts and the rest, through `Job.set_pay`): a minimum under $20K a year is dropped, a range wholly under
  it is no pay. A job already stored is corrected by its board's next fetch, which replaces the kept pay;
  `jobwatch pay-check` (read-only) lists the stored jobs that still show one.

- Fixed: **a posting that may have closed is no longer counted as open or as a good fit, and "checking" no longer lasts
  for good.** A Referrals card said "2 good fits of 22 open" when both fits had left the board days before. Now a
  job you never acted on that is still checking counts in neither: the card says "2 may have closed, checking" in a
  small muted line that opens the dialog on a new **May have closed** tab; a company's page lists them in a folded
  **May have closed, checking (N)** group with a line under Not listed, and `jobwatch company` counts them apart from
  the closed ones. Jobs you queued, applied to or are further along with count as before. Three causes behind the
  stuck badge: a careers site whose sitemap lists more roles than jobwatch reads (1,000) had the rest marked closed on
  every fetch (they now count as listed, and a marked one opens again); a role a fetch found gone was never looked at
  again (a later read of the whole board that still leaves it out now confirms it closed, and the daily check looks at
  Today's jobs stuck on checking); and a page that answers 403 to robots stayed *unknown* forever (after three days
  the posting counts as closed, "listing gone, page unreachable"). `jobwatch show`, Details and the company page say
  how a closing was confirmed. `notify-closed --recheck` still reopens what it can't tell.
- Changed: **on/off filters now look like switches, not buttons.** **Ask first**, **Working a job** and **Hide
  companies with no good fits** on Referrals, and the keyword chips on Today, hold a small track and knob before the
  label: the knob sits left when off, right with a tick in it when on, so the state never rests on colour alone. Off is
  neutral, on is the one accent; the chip keeps its height and width when flipped, Space and Enter work with a visible
  focus ring (Today's keyword chips keep the focus after a flip), and the tooltip says whether it is on or off. The sort
  menu and the **Not suggested** chip are unchanged, so choices and links still look different from switches.
- Changed: **Score again uses only the model you pick.** A failure is no longer handed to the next step of your
  scoring chain behind your back (that was how a pick of agy's Sonnet, paused for its quota, came back scored by
  Gemini with no reason given). The dialog says why in plain words ("Sonnet 5.5 · Claude API failed: no answer
  within 120 s (timed out). Try again, or pick another model") and the score the job had stays; Activity has a row
  for it with the reason and "nothing else was tried".
- Added: **the Score again dialog shows its run on the loading panel**: the model's name and where it runs, the
  seconds, a tip. It can be closed while the run goes on, and the ↻ button opens it again on the run, counting from
  when it began. Rows say where each model runs ("Claude API", "agy", "this Mac"), and a model that can't score now
  (its quota pool paused, or a dated Claude credit step past its cap) shows why and can't be picked.
- Fixed: **a Score again call can't hang for half an hour.** Each call gets 120 seconds and one retry (the
  Anthropic SDK's own default was 600 seconds and two retries); agy's timeout is held to the same, and the local
  model's queue is left as it is.
- Fixed: **a fallback's reason is kept where you can see it.** Details shows "<model> stood in. The scorer before it
  couldn't: …" under the score (muted, with an × to put it away), the Activity row for a job scored by a fallback
  has the reason as its detail, and the note under a card's score after a failed Score again stays until you
  dismiss it instead of leaving with the toast.
- Fixed: **Score again on a dated Claude credit step's model counts toward its caps** and records its spend in the
  credit ledger, as when it scores first; it used to skip both.
- Added: **the loading panel's rotating tips now include 19 tips about using the page.** After every two or
  three job-hunt tips comes one usage tip (about one in three or four; a new tip is never the one just shown, and a
  new panel never opens on the last one's). They point at things you may not have found: the Queue's Apply next rules
  behind (i), **Mark as a staffing firm** in Details, the small **LinkedIn ↗** in a card's meta line, **Score again**
  and the stale clock with **Decide…**, **Chance of an offer** on Comps, **Mark rejected** and **Mark withdrawn**
  clearing an ended application's next step, **Add note** on a quiet application and the History it lands in, the
  extension's **Save this posting to jobwatch** and **Read posting ↗**, the `/` key for **Find a company**, the arrow
  keys in **Why this rank**, U, S and N on a referral's pill, a card's Why and Gaps rows, **Check for new jobs**,
  **Posted within**, **Snooze**, the Activity tab and a job's next step on Interviews. Each tip's key phrase is the
  control's own label, and a test checks that every label is on the page or in the extension. The tips are one list
  (`WAIT_LINES`) with a `kind` per tip.
- Changed: **the usage tips name no terminal command.** The people reading them use the page only, so the tips that
  told them to type `jobwatch company NAME --staffing`, `jobwatch tidy`, `jobwatch mark KEY --add-note`, `jobwatch
  board-first` or `jobwatch digest` and `run` are gone; two became tips about the page control that does
  the same (**Mark rejected**, **Add note**), and **Mark as a staffing firm** already had one. A test fails a tip that
  names a `jobwatch` command, a `--flag`, "terminal", "CLI" or "command line".
- Changed: **the people you know at a company are one person to a line, everywhere.** Details lists them under "You know
  3 people here" (or "1 person"): name, role, why, the note you gave them (muted and quoted, wrapping under the name), and
  at the end of the line a ★ for someone you chose to ask first and "Don't use", all on one edge; "more on LinkedIn ↗" is a
  line of its own under the list. A card on Today, Queue and the other tabs shows up to three, one line each, then
  "+N more", which opens Details; the Company tab's panel shows eight, then the rest in place, and the prep sheet's brief
  and a quiet application's bar use the same list. "Don't use" takes the row out where it is (the dialog is not drawn
  again, the next person takes its place on a card, the count follows) and Undo puts it back where it was; the keyboard
  goes from one row's button to the next and on to the link. In text, `jobwatch show`, `queue`, `digest`, `quiet`,
  `company` and the prep sheet print "You know:" with each person on an indented line under it when you know two or more
  (one person stays on one line); the MCP tools' text follows.
- Changed: **the Queue tab no longer opens with an "Apply next" block above the cards.** It repeated the first five
  cards, and each card already carries its Apply next number and its reason line. A muted line under the tab's title
  now says "Ordered by Apply next. Open (i) for the rules." (a real button, reachable by keyboard, that opens the same
  rules dialog as the tab's "i"); it shows only in the Apply next order, and the title line follows the order you
  pick. Held-back and unscored cards, "Not now" and "Out of the queue" keep saying why on the card, and "Not now" keeps
  its heading. On a phone the count and the sort now fill the width. `jobwatch queue` and `list_queued_jobs` are
  unchanged.
- Changed: **the loading panel on Today, the Queue and Activity goes as soon as the cards are drawn, not when their pay
  and advice have landed.** The cards are what you wait for. Each card now holds a quiet placeholder where its pay, its
  Why line and (for a scored job) its bottom line will go, and when the second call lands the cards are drawn again in
  place: no second rise-in, the values fade in, and a note you were typing stays put. The tab's own ring and seconds in
  the header stop with the panel. A second call that fails leaves the cards and says so inline, with Retry. Where the
  order needs the second call (Top pay or Worth it on Today, a pay chip, Worth it on the Queue) the panel still waits
  for it, and the list shows placeholders until then, never a wrong order. Apply next's order is in the first call, so
  it is there at once. Activity draws its events as they land and adds the other programs' logs when they do.
- Added: **every tab, and a dialog that loads, shows the loading panel, not only Today.** Interviews, Queue,
  Applications, Company, Comps, Referrals, Skills, Activity and Settings (and the dialogs for a job's details, a prep
  sheet, a mock interview, the story finder and the jobs a filter hides) now show the same calm panel when their data
  takes more than a second: a progress bar with the seconds, and a job-hunt tip every 10 seconds, with a line saying
  what is loading ("Loading your queue"). One `waitScreen` function builds it for all of them (Today's was refactored
  onto it). It never flashes for a fast load, stays at least 0.4 s once shown, is replaced by the tab's own error and
  Retry when the call fails, and is gone the moment you leave the tab, so there is only ever one. Where a tab loads in
  parts (Today, Queue, Activity) the bar moves as each part lands, and a new panel never opens on the tip the last one
  ended on. A tab with its last data kept opens on it with no panel, as before.
- Changed: **a job's second link ("LinkedIn ↗", "Indeed ↗") is now quiet text at the end of the meta line, and every
  board job has one.** It no longer sits as a boxed chip before the title: on Today and Queue cards, Details, and the
  Applications cards and rows it is a plain muted link after the age ("Initech · Boulder, CO · 9d ago · LinkedIn ↗"),
  the accent only on hover and keyboard focus, wrapping cleanly at 390 px and adding no height on a wide screen. Its
  tooltip says "Also posted on LinkedIn". A job read straight from a company's board (Greenhouse, Lever,
  Workday and the like) has no LinkedIn page, so the same link now opens a LinkedIn job search for it (its title and
  company only, never notes, pay or contacts; tooltip "Search LinkedIn for this job: hiring team, people you know"). A
  real LinkedIn or Indeed link a job already has wins over the search.
- Fixed: **a Queue card no longer says the posting's age twice.** The meta line under the title shows "6d ago", and the
  Apply next reason line below it said "posted 6 days ago" again. The card's reason line now leaves the age out (an
  undated posting still says "posting date unknown"); the block at the top of the Queue, `jobwatch queue`, the MCP
  tools and the About dialog keep it. The order is unchanged. `apply_next` gains `card_reasons` for the page.
- Added: **the board backfill also looks up the LinkedIn and Indeed jobs whose text the extension already read.** Until
  now a job with text, at a company whose board isn't watched, was never looked for on the company's own board, and its
  title kept opening LinkedIn or Indeed. At every check, after the backfill for jobs with no text, the jobs that matter
  (queued, applications under way, and Today's new or shown jobs at or above a good fit) are looked for the same way:
  the board known for the company or one looked up under its name (the same few look-ups a check, the same week of
  rest for a company with no board, a job looked for lately waits a day), an agency's listing skipped, and only exactly
  one title match in a place that agrees counts. A match makes the company's posting the title's link, keeps LinkedIn as
  the second link and notes it; its text, pay and place come from the page only when that text is at least as complete
  as the one read, and then the job's score is marked stale (never scored here). An application under way keeps its
  text, notes and status. `jobwatch board-first` now counts what this would do, `board-first --text` is a dry run that
  looks live (`--apply` records it; `--text-scope queued|all`, `--limit`, `--again`), and Activity says "Matched 2
  LinkedIn/Indeed jobs that already had text to the company's own board".
- Added: **`jobwatch board-first --scope queued` (or `all`) says why a queued job's title still opens LinkedIn or
  Indeed.** It lists those jobs, with or without posting text, by what jobwatch knows of the company's board (watched
  with no posting by that title, a board found but not watched, none found, not looked up, an agency's listing). The
  MCP tools `list_queued_jobs` and `list_applications` now carry `alert_url` beside `url` (the company's own posting
  when known; the LinkedIn or Indeed page the job came in by), as the page's cards and `jobwatch queue` already did.
- Fixed: **a posting's own "Salary" field is read as pay, and a Zoho Recruit page is a posting jobwatch can read.** A job
  whose page lists "Salary" (or "Salary range", "Compensation", "Base pay") on one line and a bare number under it
  (`175000`, or `150000 - 180000`) showed "pay unknown": the figure has no dollar sign, so no reader saw it. It is now
  a yearly pay in dollars for a posting in the US or with no country stated. Nothing under 20,000 (an hourly wage, a
  month), over 10,000,000 or backwards is read, and the zip code, dates, ids and phone numbers beside it never are.
  New: a link to one job on a company's Zoho Recruit careers page (`<tenant>.zohorecruit.com/jobs/Careers/<id>/<slug>`)
  is read without a browser, from the data in the page (its text, place, posted day and pay), and counts as the
  company's posting; Zoho shows "no longer available" to a link without its `?source=` query, so jobwatch adds
  `?source=Careers` to one that has none, and the daily check sees the posting open or gone. Giving a job that came
  from LinkedIn or Indeed the company's link (`jobwatch mark KEY --url LINK`, or the link box on its card) now replaces
  the text and pay LinkedIn showed with the company page's, opens the company's page from the title and keeps the
  LinkedIn link as the second link; a page jobwatch cannot read keeps both links and the LinkedIn text.
- Added: **Mark a company as a staffing firm.** `jobwatch company "Acme Tech Group" --staffing` (`--no-staffing` takes
  it off), a "Mark as a staffing firm" button in a job's details (saves at once, with Undo) and the MCP tool
  `set_company_staffing` write the new `staffing_firms` list of the watchlist, keeping your comments and layout (the old
  file is kept as `.bak`). Every job from a marked company, on every tab and in `show`, `queue`, `comps` and the digest,
  carries the staffing warning and a neutral "Staffing firm" tag whose tooltip says whether you marked it or jobwatch
  guessed from the posting; Apply next puts its jobs after other companies' that are equal so far (below the place
  rule), flagged "staffing firm: ask the client's name", never left out; `suggestions.auto_watch` never watches its
  board on its own. The existing wording guess stays. The Queue's About dialog and the applying guide list the new rule.
- Changed: **Apply next counts only recent contacts as a referral, and sinks a place that needs an exception.** A
  contact counts for the order only if you messaged them in the past `apply_next.referral_days` days (365 unless the
  watchlist says otherwise; someone you added by hand counts from the day you added them; 0 counts everyone). The rest
  still show on the card, and the line says "You know 12 people there, none recently contacted" with no boost; among
  those that count, more people, the closer tie and the more recent message go first. A job whose place does not work
  for you (not remote, not one of `filters.locations`: the check behind the card's "location: ..." warning) goes right
  after the referral rank, below the jobs that work whatever their freshness, pay or fit, and says "location needs an
  exception". It is never left out: an exception can be asked for. A note line "resume" no longer lifts an "Out of the
  queue" hold: only "back in the queue", "in the queue again", "off hold" or "resume applying" do.
- Added: **The Queue tab's "i" (About this tab) explains the Apply next rules in plain words**: the numbered order,
  how a weak role at a busy company is held back, what lands under Not now, and that it is an order, not a go. The days
  and thresholds in it (and in docs/guide/applying.md) come from the code's own constants and your setting, and tests
  keep them the same.
- Fixed: **a big Avature portal is no longer read nine jobs at a time up to a blind page limit and called the whole
  board.** With no plain title words, a plain word in your `filters.locations` is now the portal's search word, so
  only those places are listed. A list that stops at the page limit (20 pages, or the board's `max_pages` in the
  watchlist, up to 5000) before the portal's own total keeps what it read, closes nothing it did not read, and says
  "read 180 of 10+ results ... raise this board's max_pages in the watchlist, or narrow its location filter" in the
  check, the page and `jobwatch solve`. A result's title is the link in its heading, not the longest link of its
  card. New: `jobwatch discard BOARD` lists the jobs a board's read saved that your filters would not keep (with how
  many were scored), and `--apply` drops them after a copy of the database; jobs you acted on, noted, queued or
  scored stay. `jobwatch fetch --only BOARD` reads one board, as the page's Retry now does.
- Added: **Apply next, an explainable order for the queue.** The Queue tab opens with the first five jobs to apply to,
  each with one plain line of reasons ("You know 3 people there; posted 4 days ago; pay above your floor; fit 94"),
  then the rest in that order; `jobwatch queue` and the MCP tool `list_queued_jobs` give the same order and lines. The
  order is: people you know there first, then the newest postings, then pay against `pay.floor`, fit and gaps, with
  ties broken by posting date and key. A weak role at a company where you already have an application in flight is held
  back and flagged, and a posting over 60 days old or that may have closed says "check it is still open". Duplicates,
  closed postings, applied jobs and notes that say "Out of the queue" or "On hold" are left out under **Not now**, with
  the reason. Only an order: nothing is queued, skipped or blocked.
- Fixed: **"Based in the United States" no longer shows as a gap for someone who lives and may work there.** The fit
  scorer's profile drops the home location on purpose, and a resume has no work authorization, so a posting's location,
  work-authorization or "based in <country>" requirement could never be met. In every `scoring.context` setting the
  scorer is now also told where you are based and may work: the country, the place and its state (from the profile's
  `Town, ST` contact line or `location:`), that remote work in that country is fine, and whether you need visa
  sponsorship (from `work_authorization` in an `answers.yaml` beside the watchlist or in resume-kit's content folder).
  Never an address, status, citizenship or date; a file that isn't there says nothing, and nothing is guessed. The
  preview (`jobwatch scores --show-context`, Settings) shows these lines. shortlist-ai's scoring prompt now treats such
  requirements as facts to check against them, not skills to find in the work history. Scores made before stand as
  made, false gap included, until they are scored again (the ↻ button, **Mark stale**, or `jobwatch score --rescore`);
  `jobwatch score --keep-old` would keep them as they are. A score made now records a new context id.
- Fixed: **a rejected or withdrawn application no longer keeps what belongs to a live one.** Marking one so,
  by any route (`jobwatch mark`, the Applications page's status select, the MCP `mark_job` and `mark_company_jobs`, a
  status email), still left its next step ("Wait for the recruiter's feedback..."), follow-up day, bell and reminder,
  and "1 round done · none scheduled" on its card. It now clears them in one place (the store's status change): the
  next step, follow-up day, the round and length that went with the step, its Apple Reminders reminder and its
  rounds still ahead (a round dated in the past stays, shown as not marked done). The note, done rounds, the
  "Rejected <day>" chip,
  "Furthest: ..." and the status history stay, and moving the application back brings nothing back. Its card shows no
  next-step line, follow-up chip or bell, and its rounds chip reads "1 round done". Closed by company is left as it
  was: a posting taken down can still be an application with an interview ahead. New `jobwatch tidy` (`--dry-run`
  first, `--format json`) does the same for rejected and withdrawn applications from before: it lists each one it
  changes, touches nothing else, and a second run finds nothing.
- Changed: **Comps compares what a job is worth, and keeps the interview stage out of it.** The stage no longer feeds the
  suggestion (the "how far along" part, 10%, is gone and the other four weights are scaled to add to 1; a `progress`
  weight in an old watchlist is ignored) and no longer orders the columns: they run best value first, ties by the day
  you applied. Stage, applied day, next step and a new **Next decision** date now sit in their own "Where it stands"
  block, in plain grey, never a coloured badge on the column. New: **Chance of an offer**, your own low, medium or
  high estimate with a small control on each row (or `jobwatch comp KEY --likelihood high`, or `set_comp`), saved at
  once and never computed; and one calm **timing note** at the top of the tab and of `jobwatch comps` (and `timing`
  in `get_comps`) when two live applications decide more than 14 days apart.
- Added: **`jobwatch solve BOARD --trace FILE` explains a zero.** Besides each link the window read, the trace now has
  what each step of an Avature board's strategies found (the sitemap index and its sitemap, the feed, every search
  page: size, title, how many links and how many go to a posting, the markup around the first, the new roles, and
  when the page limit cut the list short), the window's own page (title, text, whether it still shows a bot check,
  link counts, cookie names, never their values) and the board's search page as a visitor sees it once it has
  settled. It names the jobwatch version and the folder it ran from, so a command that runs an older checkout shows.
  A link's answer also notes the bot-check headers the site set.
- Changed: **the LCA chip says whose filings it shows.** A figure with no filings by the job's employer (other
  employers' filings for the title, in your home state) read "LCA $119K mkt", which looked like this employer's own
  figure. It now reads "LCA $119K, all employers", its hover starts "No H-1B filings found for this employer. This is
  what other employers pay for this title (a market figure, not this company's).", and Details, the Comps text, the
  digest and `jobwatch show` say the same. An employer's own figure keeps its "med" chip, and its hover and working now
  say "this employer's own filings" and name the employer.
- Fixed: **a Today card no longer says its reason twice.** The bottom line ("Skip it: ...", "Score it first: ...")
  carries the call and its reason, but the Why row above it was built from the same advice and said the same
  sentence. The Why row now leaves out what the bottom line already says and shows what it doesn't: another reason,
  the thing that speaks for the job anyway, or, when there is nothing of that, what the fit score rests on (the
  scorer's own summary), or the dash for a job with no score. With no bottom line (a snoozed job) it keeps every
  reason. `jobwatch advice KEY` follows the same split, so its advice and verdict lines don't repeat each other.
- Changed: **the check before a push is fast, and the full suite runs in CI.** The tests run in parallel
  (pytest-xdist, `-n auto`, now in the `dev` extra) in CI and in `scripts/check --full`. The pre-push `scripts/check`
  runs ruff, a smoke subset of the tests (`pytest -m smoke`: every module imports and every command starts, the page
  loads, the store opens and migrates, the watchlist saves unchanged, deploy and the MCP server work, the package
  builds) and the privacy audit, which every mode of the check still runs. `--serial` runs one test at a time.
  `jobwatch deploy` (and `--dry-run`) now says whether the commit it puts in prod passed CI, through `gh`: a warning
  when CI is red, still running or missing, never a stop (without `gh` it says the status is unknown).
- Changed: **a card's duplicate warning moved into its Note row.** "Already queued 2026-11-25: same opening as <title>.
  Don't queue it twice." is now the first line of the card's Note (above any dated note lines), in the warning color
  (dark enough to read in the light theme too), and no longer repeated in the Check row, which keeps the pay, place and
  flagged-text warnings. It is said in plain words: the other job's key and the matching posting id are left out of it
  (the pill's tooltip still has the whole line). The orange pill stays at the top. Details and the written queue
  report (Markdown) say the same, in the same place.
- Removed: **the green "On the company's board" pill** before a card's title. The title already opens the company's
  own posting, so the pill said nothing new; a job found only on LinkedIn keeps its "No posting text" note.
- Added: **an "i" on every tab.** A small button at the top right of the page (the same place on all ten tabs, also
  while a tab loads or before anything is watched) opens a large "About this tab" dialog: what the tab is for in one
  sentence, what you can do there, a few tips, a link to the matching guide page, and the tutorial video for the tab
  (Today, Interviews, Queue, Applications, Comps, Referrals and Settings have one). Nothing is requested from GitHub or
  YouTube until **Watch the video** is pressed; the video plays in the dialog from a
  `youtube-nocookie.com` frame (each tutorial has its YouTube id in the file), or from the project's Pages site when a
  video has none, and **Open on YouTube** / **Open on GitHub** is always there. Esc and a click outside close it and focus returns to the button; it sits on the page's dialog stack, works in
  both themes, with reduced motion and in a narrow window. The tutorial list is one file, `jobwatch/data/videos.json`
  (served at `/api/videos`), and a test keeps it in step with the README's video links and the tabs' entries.
- Fixed: **an Avature portal whose sitemap and feed answer empty is read from its search page.** Some portals answer
  both with HTTP 200 and nothing in them, so jobwatch read 0 jobs and called it a success. Such a portal is now listed
  from its public search page (SearchJobs, the page a visitor sees): each result's posting link and title, 50 a
  request, page by page, at most 20 pages per title word, never a `qtvc=` link.
- Fixed: **Solve in browser no longer calls a read of 0 jobs a success.** When the window gets past the check but the
  board lists nothing, the card and `jobwatch solve` say "Read nothing", whether jobwatch has read jobs from that
  board before, and what the window asked and got; Activity says it once, the command exits with 1, and no clearance
  is kept (an earlier one is dropped). `jobwatch solve BOARD --trace FILE` writes each link read in the window and the
  window's own text at the end, as JSON.
- Added: **Solve in browser, for a board Blocked by a "prove you're human" check.** The board's card (Activity's
  Boards needing attention, and Settings) has a Solve in browser button with a line saying what it does. It opens the
  board's careers page in a browser window of jobwatch's own (its own profile per board, never your browser's), waits
  while you pass the check there, with the seconds on the card, then reads the board in that window through its
  usual source, saves its jobs as a check would and says on the card what it read. It gives up after 5 minutes,
  reading nothing. Later checks read that board in the same profile without a window while the site's clearance
  lasts; when the site asks again, the board is Blocked again, Activity says so once and the card says when the
  check stopped working and offers the button again. A check never opens a window by itself, and jobwatch never
  answers a check itself. From the terminal: `jobwatch solve BOARD` (`--timeout`, Ctrl-C safe). Needs
  `jobwatch[browser]` (Playwright and its Chromium); without it the button and the command say how to install it.
  Sites decide how long a clearance lasts, and some challenge every visit. See
  [When a board fails](docs/guide/watchlist.md#when-a-board-fails).
- Added: **a loading panel on Today's first load.** While the first list is on its way (nothing kept from an earlier
  visit), a centered panel sits over the placeholders: a progress bar with "24 / 99 seconds" (the expected time is how
  long the last first load took in this browser, 30 seconds on a first visit), and under it a job-hunt tip or word of
  encouragement ("A referral beats ten cold applications") that changes every 10 seconds. Past the expected time the bar slides and says "Still working, 105 s" rather than sitting at 100%.
  It shows after the first second, stays until the cards have their pay and advice too (not just the first draw of the
  list), goes at once when a part can't come, honours reduced motion, and works in both themes and at
  narrow widths.
- Changed: **the loading panel's tips are its focal point.** Each of the 29 tips is now a tinted card under the title,
  with a colored icon badge, large text with the key phrase in bold accent color (a different theme color from tip to
  tip) and a fixed height, so the panel doesn't jump as tips change; the progress bar and seconds sit below it, quieter.
  A new tip slides in softly (not under reduced motion). The tips are small objects (icon, accent, text, key phrase) in
  `WAIT_LINES`, and a browser test checks their contrast in both themes.
- Changed: **a job's title opens the company's own posting, not LinkedIn.** The title link (Today, Queue,
  Applications, Interviews, the company page, Details' Open the posting) and Apply go to the posting on the company's
  board whenever jobwatch knows it, and only a job it hasn't found there keeps the LinkedIn or Indeed link. The title's
  tooltip says where it opens ("Opens the posting on the company's board" or "Opens the LinkedIn posting"), and a job
  that has both shows the other as a small **LinkedIn ↗** (or Indeed) link beside its title; the digest and queue
  Markdown say "Also on:" with it. A job the browser extension read from LinkedIn used to keep LinkedIn's link for
  good: at every check it now gets the company's posting as its link when the postings kept from a watched board have
  one with its title, in a place that agrees (the same rules as the board-first match; two candidates is no match),
  with no request to any site. Its text stays as read, a note and Activity ("Linked 2 LinkedIn/Indeed jobs to the
  company's own posting") say what moved, and the LinkedIn link is kept in a new `alert_url` field (older matches
  are found from their note). Where jobwatch knows no board posting, Apply still opens LinkedIn, where the extension's
  Open the company's posting button gets to the company's page.
- Changed: **the loading panel is calmer.** The tinted gradient card, thick side border, bordered badge and marker
  highlight were too much color at once. The panel is now a plain card (the theme's surface, a hairline border, a
  soft shadow); each tip uses one accent, a clean saturated one per theme (indigo, violet, emerald, orange, rose, sky,
  teal), in two places only: its icon, in a soft circle, and its semi-bold key phrase, both 4.5:1 or better on the
  panel. The tip is larger, in the normal text color and balanced to about 38 characters a line; the bar is slim and
  the app's indigo, and the seconds are small and muted. The panel also no longer sits clipped under the header: it
  keeps clear of it as the page scrolls and is pulled into view when the page puts it below the fold (the header's
  height is now tracked on every page, not only Settings). A browser test keeps gradients, side borders and highlights out.
- Added: **a cue sheet for the interview.** `jobwatch prep KEY --cues` writes a one-page, large-print sheet to keep
  beside a notebook and pen: each likely question, one bold cue word to write down when they ask, and a short label
  for the story of yours to tell, under bold capital headings (Tell me about a time, Technical questions, Why us, The
  basics). No story text, numbers or scripts. The cue word and the story come from rules on this computer, with no
  model: a theme for a behavioral question, the noun a technical one leans on, and the story in your story file that
  names the topic in its skills or shares its words (a line with no story shows just the question and cue word).
  It writes HTML for US Letter (`-o FILE`, `--open`) and a PDF beside it when Chrome, Chromium or Edge is found; the
  type steps down from 18 pt (one column, then two, to 12 pt) to the largest size that prints on exactly one page,
  and when even 12 pt needs a second page the command says so and exits non-zero instead of splitting it. Command
  line only for now. See [Prep sheets](docs/guide/interview-prep.md#cue-sheet).
- Added: **gaps as bullets, in tiers.** A job's gaps are one small bullet each (a gap the scorer joined with " · " is
  split, "(nice to have, partly)" stays with its gap) on the job cards, in Details, Comps, the prep sheet and the CLI,
  instead of one long line. A card with more than four gaps shows three and a "+N more" button that opens Details.
  Each gap carries a tier: HARD (red; a specific hands-on tool, skill or credential your profile doesn't show),
  SOFT (amber; your years, seniority or adjacent work would honestly cover it, and Details says what covers it) or
  CLOSE (green; nearly met, a wording or evidence gap), hard first, with a tooltip on each tag. A gap one of your
  guardrails forbids claiming is always HARD, checked in code on top of the scorer's answer, so a guardrail added
  later applies to scores already made. The tiers come from shortlist-ai (this needs a version that returns them;
  an older one gives plain gaps, which show as before), so they appear on jobs scored from now on; existing scores
  are not scored again, and show untiered except where a guardrail applies. The must-haves count and the verdict
  wording are unchanged. Changing the scorer's prompt gives it a new id: `jobwatch scores --keep-old` keeps the
  earlier scores as current.
- Fixed: **Today no longer reloads when a read ends with no score either.** A closed posting read (or a score that
  failed or was skipped) used to draw the whole Today list again. Now that card alone says why ("Read: the posting is
  closed (Nov 28), so it was not scored", "Scoring failed: ..."), where it stands; the other cards, the scroll and the
  filters stay.
- Added: **a Coding assignment round.** A take-home project or a timed online coding test (CodeSignal, HackerRank) is
  not a live technical interview, so it is now its own kind of round, `coding_assessment` ("Coding assignment", a
  clipboard icon in lime): in the Timeline's add and edit forms, `jobwatch rounds --add/--kind`, `mark --round`, and the
  `set_round` and `mark_job` MCP tools. In the order of a process it sits after the recruiter screen and before the
  hiring manager, so it counts as the furthest stage reached when nothing later is on record. Under Rejected and
  Withdrawn there is a Coding assignment pill (shown when it has some, or when picked); `jobwatch applications --stage
  coding_assessment` and `--by-stage` list it. `jobwatch rounds --backfill` now proposes one from a dated History line
  that mentions CodeSignal, HackerRank, a coding assessment or assignment, a take-home or an online assessment, unless
  the line only says one was sent, is due or is awaited; still a dry run until `--apply`.

- Fixed: **Today no longer reloads when a score arrives.** After Read posting (or the scorer's "score" event) the
  whole Today list was fetched and drawn again, so the card you were reading could jump or leave your view. Now only
  that card is drawn again, where it stands; the list, its order, the scroll, the filters and open cards stay until you
  refresh. Coming back from a posting opened in front redraws that one card too.
- Added: **see how far each rejection got.** `jobwatch applications --status rejected --status withdrawn --reached
  interview` lists the applications that got to an interview stage and ended, one line each (when, status, furthest
  stage, rounds, company and role) with the evidence in brackets: "screening 11/12", "rounds done: recruiter screen
  11/12, tech interview 11/20", "notes say held: Recruiter screen 11/9", or a round "scheduled 11/18, not marked done".
  `--stage technical` (or any round kind, `unknown`, `none`) keeps one furthest stage; `--count` and `--width` work as
  in `activity`; the command now opens the database read-only. On the Applications tab, picking **Rejected** or
  **Withdrawn** shows a row of smaller pills under the first: Interviewed (any), one per furthest stage with its count,
  Unknown stage and No interview yet; each lists cards with the evidence and a **Timeline** button. Nothing is guessed:
  a status or a round never marked done says an interview stage was reached but not how far, an interview with nothing
  recorded can't be found, and the docs say how to record it. jobwatch now keeps every status change (a new
  `status_history` table, started from the stage each application is at).
- Changed: **Live and Waiting are pills.** On the Applications tab the grey All / Live / Waiting switch is gone; Live and
  Waiting are pills right after All, styled like the status pills (dot, label, count, with the old help line as a
  tooltip), and they work like any other pill: one at a time, with Clear filters.
- Fixed: **the Referrals page gave the UTC day a job was first seen**, so after 7 PM Eastern it said tomorrow. It now
  shows the day on this computer.

- Fixed: **a job card's chips ran under the score ring.** With several chips ("Already queued", "On the company's
  board", Closed, Possible duplicate) the last one was drawn under the ring and cut ("✓ On the company's b"), and the
  line under the title ended in "…". The header is now balanced: the logo on the far left, the ring (with the model that
  scored it under it) on the far right in a column of a fixed width, and the title, chips and meta between them. Chips
  wrap onto another line as whole pills, the title drops to its own line (two lines on a phone) instead of shrinking
  to nothing, the meta line wraps, and the light "must-haves 4/5 · worth it 42" line sits under them, no longer beside
  the ring. Checked on Today, the Queue and Applications cards, light and dark, at 1280, 900, 600 and 390 wide.
- Changed: **the job card's score box no longer says the number twice.** The "86/100 Excellent fit" pill beside the
  score ring is gone: the ring already shows the number and the green, amber or red band. The fit word ("Excellent
  fit", "Strong fit", "Fair fit", "Weak fit") is now the ring's tooltip and its screen-reader label, so colour is not the
  only signal. The freed space shows the job's Worth it score under "must-haves 10/14" ("worth it 74", the Comps tab's
  own score, with its parts on hover), on Today and the Queue once the pay and the rest have loaded, and on every
  card whatever the order (before, only while the Worth it order was on, as a chip by the title).

- Added: **what the fit score sees, and an opt-in to show it more than the resume.** New `scoring.context`:
  `resume` (the default: nothing changes), `resume_facts` (adds your resume-kit profile's skills lines, role bullets,
  projects, degrees and certifications; never contact details, private keys, or a line your `guardrails.yaml`
  forbids; lines the resume already says are left out) or `resume_facts_stories` (also a digest of your stories: one
  resume-style line each, made by plain code, never a model; a title, tag or sentence with a name, an internal name, a
  figure or a capitalised word the resume and facts don't use, an `avoid` detail or a note to yourself is dropped,
  down to the story's skills alone; full stories never leave your computer). `scoring.context_deny` lists words no
  fact or digest line may carry. Settings → AI & fit scores → What the scorer reads about you previews exactly what is
  sent, with its size in tokens and a Copy button, and switching to more asks first (only **Send this** saves).
  `jobwatch scores --show-context [--context MODE] [--json]` prints the same; `jobwatch score KEY --context MODE
  --dry-run` tries one job without saving. Each score records what it read (under "Why this score"); a change of
  setting stales no score, and `jobwatch scores` counts the ones made with another. The dev snapshot copies the
  profile's guardrails. Needs a shortlist-ai that takes `context` (`shortlist-ai jobs --context FILE`).
  docs/guide/fit-scores.md#what-the-fit-score-sees.

- Changed: **the company's own board comes before reading LinkedIn or Indeed.** A LinkedIn or Indeed job with no
  posting text is looked for on the company's own board before the browser extension may read it: the company's posting
  is the original text, its link is where you apply (not Easy Apply), the board check notices when it closes, and it
  costs your LinkedIn account nothing. At every check, the alerts backfill now matches a job at a watched company to
  the board's jobs jobwatch already keeps (at once, asking nothing), looks up a board under the name of a company with
  none known (5 companies a check) and keeps what it finds, or that it found nothing, so a company with no board isn't
  looked up again for a week (before, every check looked again and kept nothing). A match needs the same company and
  the one posting with the title, in a place that doesn't contradict the alert's; two candidates is no match, and a
  board only guessed from the name counts only for a title of three words or more, word for word. An agency's listing
  that doesn't name its client is never looked up. A matched job gets the posting's text and link (the LinkedIn link
  stays in its note), an "On the company's board" chip on its card, and leaves the extension's read queue and re-check
  list; a board you don't watch becomes a suggestion (Companies to watch, with the job on it), joining the watchlist
  only by the `suggestions.auto_watch` rules. A job not looked for yet waits for that look, two days at most, before the
  extension reads or re-checks it. Activity: "Matched 3 LinkedIn/Indeed jobs to the company's own board (1 found a new
  board)", linked to your jobs (the old "Found N alert jobs" line linked to the board's copies). New
  `jobwatch board-first` shows how the jobs the extension would read fall (watched board, a board found before, none
  found, not looked up yet, an agency's listing), and `--probe N [--bucket B]` looks at N companies live, writing
  nothing. docs/guide/reading-postings.md.

- Added: **`jobwatch profile-gaps`: gaps your profile already covers.** A fit score reads only the resume file, so a
  skill resume-kit's `profile.yaml` states but the resume leaves out comes up as a gap job after job. The command reads
  every scored job's gaps, pulls out the skill and tool names (the learning catalog's skills, and names in a list:
  "FooQL, Barpy, bazkit"), counts the jobs that list each and sorts them into three lists: in your profile but not on
  your resume (fix candidates, with the fact ids), on your resume but still a gap (the scorer wants more than the
  name), and in neither (real gaps). `--job KEY` shows one job's gaps with the scorer's reason for each, `--resume FILE`
  checks a rebuilt resume first; `--format json`, `--min-jobs`, `--top`, `--profile`. Scores nothing.
  docs/guide/skills.md.

- Fixed: **a failed pay lookup showed "[object HTMLCollection]" where Today's cards go, and a page opened while jobwatch
  was starting gave up at once.** With Top pay or Worth it picked (or a pay chip on) while the pay-and-advice call had not
  come, the list placeholders were handed to the page as a live DOM list, which printed as that text; lists like it now
  flatten to their nodes (and `tests` fail any browser page whose text holds "[object "). A read that can't reach jobwatch
  at all (the server still starting) is tried again after 2s, 4s, 8s, 8s and 8s, with a pill that says so and counts the
  seconds, before the inline "Couldn't load..." with Retry shows (in plain words, not "Failed to fetch"); the list or
  placeholders stay.

- Fixed: **the morning digest failed with "table morning_digests has no column named total" on an older state file.** The
  column was never added to files made before it existed; it is now (older digests get their count from the matches they
  listed), and a test checks that every column of every table is in its first shape or has a migration, and that the
  oldest shape of every table opens.

- Fixed: **prod's virtualenv has the scoring add-on.** `jobwatch deploy --install` built prod's `.venv` with the base
  dependencies alone, so after the switch Settings listed Claude API and Antigravity as "Set up" and every score
  failed ("scoring needs shortlist-ai"). Prod's virtualenv now gets the `dev`, `score`, `local` and `lca` extras, `video`
  and `browser` when the main virtualenv has slidecast and playwright, and an add-on the main virtualenv runs from a
  local checkout (shortlist-ai) editable from it. `--install`, a deploy (when `pyproject.toml` changed or prod's
  virtualenv lacks something the main one has) and the new `jobwatch deploy --repair-env` (that step alone, safe to
  run again, restarts nothing) do it. `jobwatch deploy --status` prints the environment (the scoring add-on, its
  version, the Claude client), and the safety gate fails, leaving prod as it is, when prod's virtualenv still lacks the
  add-on after the install step. docs/guide/prod-and-dev.md.

- Changed: **the "ask if the office is an option" advice says when the office is unconfirmed.** A company counted in
  `nearby_offices` from one tech job seen in your places, or from none, now reads "...ask if the Denver office is an
  option (unconfirmed: one tech job seen there)" (or "no tech job seen there") until two tech jobs were seen there; a
  company in `known_offices` is never marked. docs/guide/applying.md.

- Added: **`jobwatch company` and `jobwatch list` show each job's location, and `--where TEXT` filters by it.** A job's
  status line (`company`) or title (`list`) ends with ` · Denver, CO` when its place is known (two places, then `+N`).
  `jobwatch company NAME --where TEXT` lists every job there whose location holds the text as a whole word, in any case
  (closed postings and roles the filters leave out too, like `--status`, which it combines with); repeat it for any of
  several places. `jobwatch list --where TEXT` does the same across all companies. `--count` on either prints just
  how many jobs it lists. docs/guide/tracking.md.

- Changed: **posted pay hides the estimates (LCA, Levels, Glassdoor).** When a posting lists its pay (a range, a single
  figure or one end of it, hourly included), the job's pay row is the Posted chip with Recruiter and Ask beside it: no
  LCA, Levels or Glassdoor chip or dashed placeholder on the card, in the Details dialog or in "How the pay was worked
  out", and the pay chip's figure is the posted one. They are estimates, so they show only for a job with no posted pay,
  and come back if the posted pay goes away. The H-1B lookup is skipped for a posted job on Today, the Queue and the
  Company page (and `get_job`, `list_queued_jobs`, `get_comps` and `jobwatch show` have no `lca_pay` or LCA/Levels/
  Glassdoor source for it); `jobwatch lca` still works out any job. A job with no posted pay is unchanged. docs/guide/comps.md.

- Added: **prod and dev pages, so a change being tried never restarts the page you use.** Prod
  (`jobwatch.localhost:8765`) and the scheduled jobs run from a checkout of their own (`jobwatch-prod`, a git worktree
  with its own virtualenv), set up with `jobwatch deploy --install` and switched over with `jobwatch deploy --switch`.
  `jobwatch deploy` fast-forwards it to origin/main (or a tag or commit) after a quick safety gate on a temporary
  checkout of that commit (it compiles, `jobwatch --version` runs, the new `tests/test_page_smoke.py` passes), restarts
  the page alone, waits for it and prints the changes; a failing gate, or a prod checkout that is dirty or diverged,
  changes nothing and exits non-zero. `--status`, `--dry-run` and `--rollback` (the last ten deploys are kept), and a
  daily launchd job at 6:00, `jobwatch deploy --if-idle`, which skips while the page was used in the last 10 minutes;
  both say what they did in Activity ("Deployed prod: 3 changes", "Deploy skipped: you are in the page"). The prod
  page's header shows "3 updates ready · Deploy now" when origin/main is ahead: a dialog of the changes, with Deploy
  (its seconds counting, the page reloading when prod is back) and Later. `jobwatch dev [--tree PATH]` starts the dev
  page (`jobwatch-dev.localhost:8888`, the launchd job `io.github.jobwatch.ui-dev`) from any checkout, on a snapshot
  of the store and watchlist (`--refresh-data` takes a new one): it refuses to start on the real store, no store in it
  opens a file in the real store's folder, there is no background work, and connections off this computer and programs
  that reach accounts (`osascript`, `security`, `agy`, `claude`) are refused unless `--online`. It says DEV in its tab
  title, an amber icon and an amber strip that stays in view. See docs/guide/prod-and-dev.md.

- Fixed: **the LCA chip opens a search on h1bdata.info, never a DOL spreadsheet.** A click on a chip with no employer
  to search for opened `dol.gov/media/LCA_Disclosure_Data_FY2026_Q4.xlsx` in Chrome's viewer, which fails ("Whoops. We
  ran out of memory") on a 100,000-row Excel file, and "Source file" linked it too: a link a reader cannot open is not a
  source. Now an employer's chip opens h1bdata.info's search for that employer and title (all years), and a market
  chip (other employers' filings in your home state) opens the title's search over every employer, in the job's city
  when the posting names one: h1bdata.info's city field takes a city's name alone and it has no state field (checked
  once, with its robots.txt: "Software Engineer" in Boulder lists 275 filings, and a title alone lists them across
  every state), so the hover says what the page lists ("every employer's filings for this title in Boulder; the figure
  covers CO", or "in any state"). The hover and "How the pay was worked out" say the figure is U.S. DOL LCA disclosure
  data (FY2026 Q4) and that h1bdata.info is a third-party site that republishes it, not the DOL. The DOL file is now
  only a labelled download at the end of the working ("Download the DOL file: FY2026 Q4 (Excel, 100 MB+): too large
  for a browser to open"), with `download` set, and `jobwatch lca` / `show` print it as a download line; the chip's
  `url` field is gone from `pay_sources`. Still no link anywhere to the DOL's page of every file. Tests render every
  chip state, with and without an h1bgrader page, and require no `.xlsx`, `dol.gov` or `/agencies/` in any chip link.

- Added: **a company's page on h1bgrader.com, beside the h1bdata.info search on its LCA chip.** h1bgrader.com is a
  second third-party site that republishes the DOL data, with a page per employer and year; its addresses carry an id
  the site makes (`/h1b-sponsors/initech-4l0y3do1kx/lca/2026`), so jobwatch cannot build one from a name (and never
  fetches the site). Paste the company's page address once, in the Company tab's health form ("H-1B (LCA) page on
  h1bgrader.com") or with `jobwatch health COMPANY --lca-page URL`; it is checked (https, h1bgrader.com,
  `/h1b-sponsors/<slug>`), kept without its year in your state file with the company's other notes, and the employer's
  chip then says "also: h1bgrader.com, this employer's FY2026 filings" in its hover and lists the link in the working,
  for the newest fiscal year the figure uses. With none kept, nothing is shown (no address is guessed), and market chips
  never get it.

- New: **a LinkedIn or Indeed job taken down is found by the extension's automatic reading, not only when you press Read
  posting.** The scheduled daily posting check can't read those two sites, so a closed job on Today, in the Queue or
  among your applications lingered until you opened it. With Read postings automatically on, the extension (0.13.4) now
  also re-checks the LinkedIn and Indeed jobs you already have: it opens the page in a background tab, looks only at the
  top card and the closed wording, and tells jobwatch closed or open. Closed marks the job closed as Read posting does
  (a queued job or an application becomes a closed-posting notice); open notes the look. A re-check never saves the
  posting's text again and never starts a score; a page that fails or shows a sign-in is never taken for a closed one
  (it counts toward the day's stop). The order: open applications, queued jobs, then jobs to read, then Today's jobs
  (fit 70 and up first), each at most once in 24 hours and never one confirmed closed. One budget with reading (25
  pages a day for each site, 50 in all, the same 2 to 3 minute pace). Activity gets one entry a day, "Re-checked N
  LinkedIn/Indeed postings: M closed", and Settings shows "Reading postings: 7 of 50 today (5 reads, 2 re-checks)".
  Only an extension that asks (`recheck=1`) is handed re-checks, so an older one only reads. No new permission.

- Fixed: **the last button of Today's "Top pay" choice ($300K+) spilled out of its rounded box.** The five buttons were
  wider than the 310px sidebar (less its panel padding and scrollbar), and a button could not shrink below its text. Every
  segmented control in the app (Where, Fit score, Top pay, Posted within, the sort, Skills' How soon, Activity's Show,
  Settings' Theme and Page width) now fits its box at any width: the buttons share a row equally, a label that does not
  fit steps down one font size, then the buttons wrap onto more rows, as even as they can be (3 + 2, never 4 + 1), and
  only a label wider than the whole control is cut short with an ellipsis (its full text in the tooltip). The selected
  state, focus ring and gloss are unchanged. `tests/test_segmented_fit_browser.py` walks every control in Chromium at
  Standard, Wide and Full page widths, 900px and 360px, in both themes, with the sidebar's scrollbar present, and with
  a pay label as long as "$1,000K+".

- Fixed: **no LCA chip links to the DOL's page of every file any more.** The page that lists every fiscal year's
  files for every employer shows no figure, so a pay chip that opened it looked like proof and was not. With no
  specific destination (the h1bdata.info search, or the DOL file the filings are in) the LCA chip is a plain one:
  its hover says in words where the figure comes from ("U.S. DOL LCA disclosure data: no single page shows it"), and
  "How the pay was worked out" says the same with no link. Other employers' filings in your home state link nothing,
  unless the DOL file is known (then it is the file, labelled so). New: **`jobwatch lca update --links`** fills in,
  for a cache made before each filing's file was kept, the address of each file and which file each filing is in,
  from one read of the DOL's page (robots.txt first, the page's own links, nothing downloaded or re-indexed); a year
  the page no longer lists, or whose newest file is for a quarter that ended after the cache was made, is said and left
  unlinked. `jobwatch lca` says how many filings have no file address. `lca_pay.url` is `null` when no file is known.
  Tests render every LCA chip state and require the page's address in no link, tip or report line.

- Fixed: **Read posting on a closed LinkedIn or Indeed posting still looked like it was scoring.** The server did the
  right thing (it marked the job closed, kept the text and scored nothing), but the extension's page bridge dropped
  its `not_scored` and `scoring` fields on the way to jobwatch's page, so the card said "Posting read: scoring it now…",
  its ring spun for minutes ("taking longer than usual") and its advice said "Score it first". Now the bridge passes
  them through (extension 0.13.3), the page treats a read that reports `closed` as not scored even from an older
  extension, the server sends every open page a `read-finished` event when a read ends with no score coming (closed, no
  text, nothing lined up), and the card says "Read: the posting is closed (Nov 28), so it was not scored" with a
  small secondary **Score anyway** (it still scores that one job on purpose), the advice asked for again. A card's
  scoring ring that hears nothing for three times a score's usual time (at least 90 seconds) stops and says so, with
  a Score button, instead of spinning on. A job found closed that already has a score shows a calm "Scored while
  closed" note next to the Closed chip; the score is never removed.
  The extension (0.13.3, no new permission) also reads the page's top card as well as its text, looks once more a moment
  later for a notice drawn late, and sends the notice's words (`closed_text`). The server marks a job closed from an
  extension's `closed: true` or from any closed notice on a line of its own in the text it is sent. The wordings
  ("No longer accepting applications", "Not currently accepting applications", "This job is no longer available",
  "This job has expired (on Indeed)", "Job expired", "Applications closed", "This position has been filled"...) are one
  list, `jobwatch/closed_phrases.py`, repeated word for word in the extension and checked against it by a test.
  Reload the extension on chrome://extensions after pulling.

- Fixed: **the count on the Applications tab (follow-ups due) was white on near-white (1.08:1), unreadable.** The gloss
  layer had replaced the pill's amber gradient with a sheen and left nothing behind it. Every tab count is now a
  tinted pill with a visible edge, 12px bold tabular digits and text of 7:1 or better in the light and dark themes
  (colours in `--pill-*` and `--due-*`): indigo for Interviews, amber for the follow-ups due, and the Queue, the list
  to act on, stays the solid purple with white text (5.2:1, from a slightly deeper purple). `tests/test_tab_counts.py`
  reads the painted pixels in Chromium (system, forced, at rest, open tab, hovered) and requires 4.5:1.

- Added: **`jobwatch activity` searches, trims and counts, so it needs no grep, cut or tail.** `--match REGEX`
  keeps the entries whose text matches (case-insensitive; with `--details`, their detail lines too; repeat it for any
  of several; an invalid regex is a plain error). `--limit` now applies after the match: the newest N matches, still
  listed oldest first. `--width N` cuts each line to N characters with an ellipsis (0, the default, cuts nothing) and
  `--count` prints only how many entries match. All of them combine with `--since`, `--kind`, `--notable` and
  `--details`. The page's Activity tab has no search box, so it is unchanged. Guide: The page, Activity.

- Fixed: **a job you score no longer vanishes from Today before you have read the score.** When a score came in (the
  Score button, Read posting's automatic score or the background scorer) and put the job under your fit filter (the
  saved minimum, or the Fit chip), the card disappeared on the spot. It now stays where it is, with its ring and gaps,
  and a calm chip where the fit pill goes: "Below your fit filter (75): leaves Today on refresh" (its hover says why).
  It leaves at the next refresh: opening Today again (another tab and back, Check for new jobs, a reload) or changing a
  filter, search, sort or page. The page drawing itself again for another score doesn't move it, and the cards around it
  don't shift. Skip is unchanged: that card still goes at once, with its Undo. The tiles and the hidden-by-filters counts
  are not held back. Guide: The page, Today.

- Fixed: **"no board found for <company> under its name: give `jobwatch find` a link…" was a toast with a command
  you can't run from the page.** Many boards (Workday, Oracle, Jibe, Avature, an iCIMS or careers-site one on the
  company's own address) can't be found from a company's name, only from a link. Now, when a company's board isn't
  found by name, where **Watch its board** was (the Company page, and **Find it from a link** on a company in
  Companies to watch) a box says so in plain words, with the reason, and asks for a link to the careers page or to
  any one of its jobs. **Find board** (with the seconds ticking) shows what it found ("Workday board, 100+ open
  roles") with a few of its job titles to check it by; **Watch this board** adds it (comments and layout in your
  watchlist file are kept, the old file saved as `.bak`), **Not this one** asks for another link, and an **Undo**
  stays for eight seconds. Errors stay in the box. Adding a job from a link (Add a job, Add an application, or a link
  given to a job added by hand) whose company's board isn't watched offers **Watch <company>'s board** right there:
  one click when the link names the board (a Greenhouse or Workday job), looked at first when it is the company's own
  site; never automatic. Companies you add from Today and onboarding show a failure in place, not as a toast. The
  API says `board_not_found_by_name` (a `code` beside `error`) for the name that finds nothing; the command line keeps
  its own wording. New: `POST /api/boards/watch` and `/api/boards/unwatch`; `/api/find` also gives each board's
  `entry` and `what`; `/api/add` and `/api/posting` give `board_offer`. The story chip's missing-story message no
  longer tells the page to run a command. add_board's help and the guide said comments in a hand-written watchlist
  aren't kept; they are. Guide: Companies to watch, "When a board can only be found from a link".

- Changed: **the LCA chip opens the filings behind the figure, not the DOL's generic page.** The DOL publishes H-1B
  filings only as spreadsheets per fiscal year and quarter and has no page per filing, so the chip now opens
  h1bdata.info (an independent site that republishes those files) on its search for the employer and job title, with
  one row per filing and a page per case number; its hover says it is a third-party site, that the figure itself comes
  from the DOL's data and from which file ("FY2026 Q4 disclosure file"), and lists the example case numbers. "How the
  pay was worked out" shows **Source file: DOL FY2026 Q4** (the authoritative one), the example filings by case number
  (employer, title, place, wage, level, start year, file; a copy button and a link to each case), and a "See these
  filings on h1bdata.info" link. Other employers' filings (your home state's market) open the DOL file; a cache from
  before this change opens the DOL page until `jobwatch lca update` records each filing's file. Only addresses are
  built: nothing is fetched until you click. `lca.db` now keeps each filing's file and each file's address; `lca_pay`
  carries `files`, `search_url` and, per example, `case`, `employer`, `level`, `file` and `case_url`. Guide: Comps,
  "Pay chips link to their sources".

- Changed: **Today's top is one slim line.** The long strip that repeated your filters (also in Settings, and the
  sidebar's chips) is gone: you get a **Filters** button with how many filters are in force, and the "N roles hidden
  by your filters" chips beside it (each still a peek at those jobs). **Filters** opens a large dialog (Esc or a
  click outside closes it) that says each filter in plain words and edits a part in place with an Undo, the same
  settings as Settings → Your search. **Show the filter summary on Today** in that dialog (kept in this browser)
  brings the strip back; its parts open the dialog on that part.
- Fixed: filter patterns are read as words, not regex. A title pattern like `^(?!.*(product|program)).*engineer` showed as
  "(?!.*?:product, program)..."; it now reads "engineer, without “product”, “program”", `\b(intern|new grad)\b` reads
  "intern, new grad", and a pattern that is more than words (a count, a character class) stays whole in a code box
  instead of being cut up.
- New: **failing boards are handled, not just repeated** (guide: The watchlist, "When a board fails"). Before, a board
  that failed only had a counter, and Activity listed the same raw line at every check for as long as it did ("Failed:
  lever:acme: https://...: HTTP 404"). Now a timeout, a dropped connection or a server error (500, 502, 504) is
  asked again within the check, twice at most, after about 3 and 6 seconds (jittered; Retry-After honoured; a 429 or 503
  is waited out as before); a 404, 410,
  refusal or unreadable answer never is. Every failure has a kind said in plain words in Activity and Settings ("Not
  found (404): this board no longer exists at that address", "Slow: timed out", "Blocked", "Unreadable: the site's job
  list is malformed"), the raw error one click away. Each failure is said when it starts and when it changes, not at
  every check; **Boards needing attention** on Activity's Job Boards list holds every board that needs you. A board
  that is not found or blocked in 3 checks in a row over at least 2 days is **paused**: kept on the watchlist, skipped,
  asked again once a week, resumed by itself when it answers. A slow or erroring board is never paused; it shows "slow
  2 of last 5 checks". Retry now (one board, with a ticker), Resume and Remove (each with Undo) are on Activity and on
  the board in Settings. State is in the database (new columns on board_checks); the watchlist file is never changed
  by a pause.
- Fixed: **a site's bot challenge is "Blocked", not an XML error**. A careers site behind a bot-protection check (AWS
  WAF and the like) answers a sitemap request with a short HTML page of scripts, often as HTTP 200 or 202; that read
  as "mismatched tag: line 21, column 2" at every check. It is now recognised by its headers or markup and reported
  as Blocked. A sitemap that really is malformed (cut short, an unescaped `&`, a stray tag) is read link by link
  instead of failing; a gzipped sitemap is unzipped, and one cut short gives what was read.
- iCIMS list pages are read with a 60 second timeout (was 30): a tenant's list can be slow to build, and timeouts
  are now retried too.

- New: **the pay chips link back to their sources**, so a figure can be checked and trusted. On every card and in a
  job's details, the Posted chip opens the posting, Levels the Levels.fyi page the figure was read from, LCA the U.S.
  Department of Labor's H-1B disclosure data (the hover says how many filings and from which years; base pay only),
  and Glassdoor a Glassdoor salary search for the company and title (the figure is the one you typed in; Glassdoor has
  no stable page per company, so it is a search link). Each opens in a new tab and shows a small arrow-out icon and an
  underline on hover; the hover says what it shows. Recruiter and Ask come from your own notes: never a link ("From
  your notes"). A job with no known address (one added by hand) has a plain chip, never an empty or "#" link. "How the
  pay was worked out" gets a Sources line, and the Comps table's Glassdoor row links to the same search. Showing a
  link contacts no site (nothing is prefetched); the Glassdoor search is built only from the company and title on the
  card. Levels.fyi lookups stay off unless you turn on `pay.levels`. `get_job`'s `pay_sources` entries carry `href`
  and `tip`; each Comps row has `glassdoor_url`. Guide: Comps, "Pay chips link to their sources".

- New, off until you turn it on: **Read postings automatically** (Settings > Applying; guide: Reading postings by
  itself). For jobs from LinkedIn and Indeed alerts and lists that have no posting text, the browser extension (0.13.2)
  does what the Read posting button does without your pressing it: jobwatch picks the next job worth reading (it passes
  your filters, has no text, isn't closed, a duplicate, snoozed or skipped, and its company has no board jobwatch
  watches; best first) and the extension opens it in a tab behind your others, copies the text and closes the tab.
  Slow and small by design, with limits that Settings can only tighten, never pass: one job at a time, a random 2 to 3
  minute pause, 25 a day for each site and never more than 50 a day together, only while Chrome is open and you aren't
  using LinkedIn or Indeed. At the first sign of trouble (a sign-in or security page, HTTP 429/999/403, an account
  notice, two pages in a row with no posting) it stops for the day with a badge and a message on Today and in the side
  panel ("Auto-read paused: LinkedIn asked for a sign-in. Resumes tomorrow, or press Resume after you check LinkedIn.").
  Today and the side panel show "Reading postings: 3 of 12 today · next in 2m" with Pause, Resume and Off; Activity
  lists every read and every stop; the extension's options page has a kill switch. LinkedIn may restrict accounts that
  look automated, which the Settings card and the guide say first. Only the posting's text and the job's number go to
  jobwatch on your computer; the extension adds the `alarms` and `idle` permissions and no new site. Scoring follows
  your usual automatic-scoring rules and caps.

- Fixed: on a job from a VC portfolio board with no posting text, "Add the posting" did nothing. Pressing Save sent
  the link to a rule that a board sets its job's link, which refused it with a message naming the job's internal key
  that vanished in seconds. Now a job from a board offers only what can work. **Read posting** reads the posting at
  the board's link when that is the company's own page, or (when the link only lists the job) asks for the company's
  own page in a box labelled "only used to read the text"; the text can be pasted instead. The page is read for its
  text, pay, places and posted day, and the job's link stays the board's ("Read 4,100 characters from globex.example;
  the job's link stays the board's"). A page that carries the job as JobPosting markup is read where its robots.txt
  allows it; one that can't be read says why in words and asks for the text. An error stays under the form, in plain
  words with the company and title and never the job's key, until the next try; Save shows a spinner with the seconds
  and then "Saved: now scoring". The button is on every card with a link and no text (Today, Queue, a company's page,
  Applications, Details); LinkedIn and Indeed links still use the browser extension. A job added by hand keeps its
  form, and its link can still be set; a board job's link can't be changed anywhere else, and those refusals now name
  the company and title.
- Closed postings are no longer fit-scored, so no tokens are spent on a job nobody can apply to. Pressing Read posting
  on a card used to read the posting, find it closed and then score it anyway. Now a job whose posting is closed (found
  closed on two looks) or being checked (found closed once) is skipped by everything automatic: the background scorer,
  `jobwatch score` (and `--rescore`, `--redo-kept`, `--incomplete`), the digest's `--score N`, MCP's `score_top` and
  Read posting. Read posting checks the page it just read first (the site's closed banner, a 404 or 410, a short page
  saying the position is filled or no longer accepting applications, or the board's mark), keeps the text, marks the job
  and says so: "Read it: the posting is closed (Nov 28), so it was not scored." The card says "Closed Nov 28: not
  scored. Press Score to score it anyway." A job already lined up when it closed is dropped at its turn. Score on the
  card, Score again, and the new `jobwatch score KEY --force` still score one on purpose; a job found open again scores
  as any other. `jobwatch scores --closed` (and `score --cost`, and a line in Settings > Scoring) shows how many scores
  this spared. See [Closed postings are not scored](docs/guide/fit-scores.md#closed-postings-are-not-scored).
- Tabs show something at once instead of a blank page. Each tab draws its heading, filters and shimmering placeholders
  the size of the real cards and tiles (still under reduced motion), then fills each part as its data arrives. Today
  and the Queue ask for the jobs (`?part=list`) and for what takes longer (`?part=extra`: pay, advice, worth it, why a
  job has no score, what it waits on) at the same time, so the cards appear first and those parts fill into them; the
  call with no `part` still gives both, and the two together are exactly that. Today's filter line, the pace line,
  the snoozed jobs, "What the filters hide" and Applications' calendar link no longer hold anything up. Opening a tab
  you've seen shows its last data immediately, with a small "Updating…" pill while a fresh copy loads (nothing is
  redrawn when it hasn't changed, and an action clears what was kept). A part that can't load shows where it goes with
  Retry, the rest stays, and no tab is ever a blank pane. A late answer for a tab you already left draws nothing.
  Opening the page shows "Starting… 12s" with the seconds until the program answers, and tries again by itself.
- Faster after a restart: the store's indexes (`jobs (status, first_seen)`: a posting's text sits before the status in
  a row, so each lookup by status read every posting) and the work nobody waits for (scoring what came in while the
  page was down, syncing Reminders, the first board check) now start after the page's first tab has been answered
  (or after 20 s with no page), not while it is loading.
- `jobwatch timing` says what each tab waits on before its first data (the heading and placeholders are on screen at 0 ms),
  and takes `--copy` (time a copy of your store, leaving it alone), `--combined` (also the one-call forms Today and the
  Queue had), `--profile /api/queue` (the functions a call spends its time in) and `--cold` (a page opening on a
  freshly started server: page, API, Today's first data, then what building the indexes saves).
- Every spinner and wait on the page now shows the seconds it has been running, so a slow job reads as working, not
  stuck: "12s", then "1m 05s", with tabular digits so the width holds. It is inside the ring on a job being scored,
  and beside the words on the pressed button of a card ("Queuing… 3s"), Check for new jobs, Score, Read posting,
  Prepare, Draft follow-up, the chat's thinking line, a loading tab, dialog or panel, a save, an upload and the
  model tests in Settings. Where there is a real estimate (the last few runs of the same job in this browser; the
  chat's own record is the same one) it adds "of about 40s", and well past it says "taking longer than usual" in
  the same calm voice. One shared timer drives every ticker, stops in a background tab and counts right when the
  tab returns; screen readers hear when a wait starts and ends, never each second (the ticker is aria-live off; the
  button's or ring's name changes every 10 seconds at most); with reduced motion the ring holds still and the
  number keeps counting.
- A company's logo on a card now goes to its Company tab, as the name beside it does: on Today, Queue, Applications
  (cards and table), Interviews and the Company tab's job cards the logo is a button ("See everything at Initech"; click,
  Enter or Space; it lifts and rings on hover and never opens the card's Details). Dialog heads, the Comps columns and
  Referrals (whose logo already goes there) keep a plain logo.
- Your stories can answer a fit score's gaps. A fit score reads only the resume, so something you did that lives in
  one of your stories came back as a gap. `jobwatch scores --story-check` checks each requirement a score judged
  missing or partly met against your stories, on your computer only: by their skills and words, and by the local
  model when it's on this computer or your network (any other address is refused; your stories never go to the fit
  scorer). A dry run by default (how many jobs gain, the top 10 by change); `--apply KEY ...` or `--all` keeps the
  result beside each score as story evidence, never in it. The page then moves a covered gap to "Covered by your
  stories" (green chips that open the story in a large dialog; amber "partly" chips), the ring and Details show
  "7/10 from the resume · 9/10 with your stories", and `jobwatch show` and the digest say the same. Settings →
  Display → "Count your stories toward must-haves" (`display.story_fit`, off at first) shows the fit with your
  stories beside the score ("68 · 74 with stories") and lets the fit minimum and Today's Fit chip compare it.
  Scores are never changed or made again. See [Your stories and the gaps](docs/guide/fit-scores.md#your-stories-and-the-gaps).
- A Referrals card's people pill is a small chip with the people icon and the count, on the company name's row at the
  right (the name is cut short, the stage badge stays clear), with the words in its label and tooltip.
- Add someone who isn't a LinkedIn connection. A friend, an ex-colleague or someone you met in person can be added by
  hand: `jobwatch referrals --add "Jane Doe" --company "Globex"` (with `--title`, `--note`, `--reach`, `--url`,
  `--email`, `--phone`; `--remove` forgets one), the `add_contact` and `remove_contact` tools, or the **Add a person**
  button in the Referrals toolbar and a **+** on each company card (and the Company tab). The dialog is large (Esc
  closes it), asks for a name and a company (the box suggests the companies you track and takes any text), optionally a
  title, a note and how you reach them (WhatsApp, Text, Email, Phone or In person: shown as "reach on WhatsApp"), a link,
  an email and a phone, and says "Already in your connections" for someone already listed. A saved person is on the
  company's card with the muted Ask? pill and an "added by hand" tag, and a toast with Undo for 8 seconds. Their dialog
  edits or deletes them (Undo too); a LinkedIn connection can only be skipped. They are kept in jobwatch's own state, so a
  new LinkedIn export never drops them, match a company by its normalized name like a connection ("Globex",
  "Globex Corporation"), rank as a close tie (like five messages: above an endorsement or a bare connection, below real
  correspondents and anyone you chose Ask first) and appear everywhere connections do: the Referrals tab, "You know"
  lines and queue warnings, Who to contact, the Company tab and `jobwatch referrals`. They also work with no LinkedIn data
  at all. A company with someone added by hand is never hidden by "Hide companies with no good fits".
- The Company tab shows the company's people once. The "People you know" panel on the left keeps them (Use, Don't use,
  "more on LinkedIn"), and the job cards no longer repeat the same names under a People row. "Who to contact" is per job,
  so it moved to each card's action row next to Details and opens as before. Cards on the other tabs are unchanged.
- The Referrals tab shows what suits you, one card per company, and explains itself to someone starting out.
  With no LinkedIn data it says what Referrals is (who could refer you to a job you track), how to get people
  here (LinkedIn's "Get a copy of your data", then the upload in Settings > People & pay, with links), and that your
  file is read on your computer only; with connections but nobody at a tracked company it says that and where to add
  companies. With no Fit minimum set it uses 60 and says so in a note with a link to where to set one.
- A person's choice on Referrals is one pill in place of the Use / Don't use buttons and the clear x: "Ask?" (grey
  outline, nothing chosen), "★ Ask first" (purple) and "Skip" (muted, struck through). A click opens the person's
  dialog on a large three-way control, Ask first / No preference / Don't use, each with a line saying what it does to
  the "You know" lines, the order and referral drafts; a choice saves at once ("Saved"), the arrow keys change it and
  Clear returns to no preference. With a pill focused, U, S and N set Ask first, Skip or no preference without opening
  anything. The tooltips and a one-line legend under the subtitle (dismiss it with Got it, remembered) explain it, and
  the pills carry the person's name for screen readers ("Jane Doe: ask first. Change"). The stored values (use, skip)
  are unchanged, so Today, Queue, Company and the "You know" lines work as before.
- Setting someone to Skip no longer makes them vanish: a toast says "Won't suggest Jane Doe. Undo" for 8 seconds (on
  Referrals, and on a job card's "Don't use" on Today and Company), a "Not suggested (N)" chip in the Referrals
  toolbar (hidden at 0) opens and scrolls to that section, each person there has the Skip pill and opens the dialog
  to change it, and a search finds skipped people too (the section opens by itself).
- Referrals cards group the people. People who know the same company are no longer repeated: the card has the
  company's logo and name (they open its Company tab, as a name on Today does), "12 people you know", and
  its jobs once: "23 good fits" (a job you queued or applied to, or a fit at or above your Fit minimum, else the fit
  chip Today opens on, else 60; never an unscored job, nor one the title filters turn down), the best three of
  them, then "112 not scored yet" and "of 270 open" as small grey text. Below the jobs, a slim row for each of the
  first three people (avatar, name, the choice pill, title, "messaged 4x, last Jun 2022", a note button),
  the closest first, then "+ 8 more people". A card is as tall as its content needs and the cards in a row match the
  tallest, so a row of small companies stays short: a company with no good fit is just its header strip and its people,
  with no empty block or sentence. Names and titles are cut with an ellipsis, the whole of them on hover.
- A "Hide companies with no good fits" chip (eye-off icon, remembered in the browser, off at first; an earlier "no
  openings" choice carries over) hides the companies whose card reads "No good fit yet"; one with an application in
  flight (queued, applied, screening, interviewing) or a person you set to Ask first is never hidden. The count says
  "(3 hidden: no good fits)", a search matching a hidden company offers "Show it", and when over a quarter of the
  companies have none the tab offers to hide them. /api/referrals marks each job's posting closed or not. The page's scrollbars are the themed thick ones throughout (a test checks no Referrals scroller
  overrides them).
- The Company tab has a "Careers ↗" chip in its header: the company's job board or careers page in a new tab (the
  board you watch, else the company's own site its jobs link to, never LinkedIn's or another job site's, else the
  careers site your watchlist gives its board or the website its logo came from, else a web search labelled
  "Search careers" with only the company's name in it). /api/company sends it as careers.
- Everything on a Referrals card but the company's name and logo (the Company tab) opens a large dialog: the "12 people you
  know" pill opens the company's Overview (counts, what you're working, best fits, people, the health kept in Comps),
  the buttons its Good fits, Applied and queued, Not scored, All and People tabs (each searchable), a person's name,
  avatar, pill or note button their details (your choice first, a note to save, title, how close you are, LinkedIn, their jobs
  and a draft referral request), a job its details. Esc, a click outside and Tab work in each, the arrow keys step to
  the next company or person ("3 of 12"). Dialogs now stack properly: the newest is in front and alone takes Esc and
  focus, so a job opened from a list shows its details above it (they used to open behind), and Esc peels them off one
  at a time. A posting with no link says so instead of showing a dead link.
- Referrals stays quick at any size: 24 cards at a time with "Show 24 more companies", a dialog lists 100 rows at a
  time, and the search folds each person's text once, so typing over hundreds of companies is instant. A search box
  above the cards (press / to focus, Esc to clear) finds a person by name, company or title, in any word order,
  ignoring accents; the company's card stays with just the people who matched, highlighted. A sort (Best fit first,
  Most good fits, Most people you know, Last messaged, A-Z) and Ask first / Working a job filters sit beside it, and
  the count reads "12 of 31 companies · 73 people". /api/referrals sends the fit minimum used (and whether you set
  it), each listed job's fit, place, pay, day and whether its title is off-target once by key, the company health
  you kept.
- Settings > Applying no longer refuses its own save with "applicant.hispanic is text, got False". YAML 1.1
  (what reads the watchlist) takes an unquoted No, Yes, on or off for a boolean, and the page wrote a typed "No"
  bare. Now every applicant field accepts a boolean as the word it was (Yes or No; yes or no for the yes/no
  questions; NO and ON as a country and a state code), a save writes any text that would misread (No, off, NO, 2)
  in double quotes, also when the file already carried it bare, and the page shows a bare No as "No". Other text
  settings (a company called On, employer, focus, locations, remote_country, learning.near) read NO and ON as
  codes where that is what they mean, and elsewhere say which field is wrong and to put it in quotes.
- The Comps tab reads at a glance. The suggestion is a strip of four gradient tiles (jobs compared, best score,
  highest pay told, closest to your target) over one card per job: a gold, silver or bronze rank medal, the company's
  logo, a score ring coloured by value, the stage as a badge, five slim bars (Career, Pay, Fit, Progress, Health), a
  pay gauge (Offered, Told, Posted or Est., against your target as a shaded band; a contract rate in amber) and one
  short headline, with the rules under "How ranks are worked out". "Why this rank" opens a large dialog (Esc, the
  backdrop or Close shut it; the arrow keys step through the ranked jobs, "2 of 5"): the score ring, each part's bar
  with its input, share and points, the missing-part fixes, the enlarged pay gauge and the company health the rank
  used, so the cards stay compact and line up. The
  compare columns carry the same medal, ring and stage badge. A part with no real value still takes the default 50,
  but never quietly: its bar is hatched amber, the ring has an asterisk, the card says how many are assumed, and a
  button per missing part (Add health, Add kind and role, Add pay, Read posting to score fit) opens the editor that
  supplies the real value, which removes the default. `jobwatch comps` says "not found, default 50 assumed" for each,
  and `jobwatch comps --missing` lists, per job, what to run to find each real value. The suggestion's API rows gain
  `status`, `url`, `pay` (the figure on the gauge), `assumed` and `fill`, and the suggestion `target_low` and
  `target_high`. The dialog's left column ends with the missing-part fixes, or, when nothing is missing, with
  "What would move this score" (the next stage, pay at your target, a weak part at 70, as points from the same
  weights). The compare table's row labels each have a tinted icon chip, coloured by group (money green, process
  purple, fit amber, people blue, the company teal). A company's Sources are one link per line wherever they show
  (the table, the dialog), labelled by site, opening in a new tab; only http and https addresses become links.
  Every dialog's Close chip is lighter, with an accent edge and X and a glow on hover and focus, in both themes
  (a test checks its contrast).

- Interview rounds, as a timeline. Each application can show its rounds in the Details dialog and on the Company tab:
  the done rounds (day, kind with its own colour and icon, who you met, how it went), the next round highlighted
  (day, time, length, how far off, who, where, your prep sheet), a dashed "Later rounds: not scheduled yet" node
  (jobwatch never invents a round; a posting that names its process shows only a "typical, not confirmed" hint), a
  one-line chip such as "Round 3 of ? · next: Panel Mon Nov 30" and a strip of dots on the Applications and Company
  tabs. A new application starts with an empty state that says how to begin, and **Add round** is a short form with
  kind (each explained on hover), date, time, who and where; Enter saves, Esc cancels. **Open** shows a round in a
  large dialog on top of the Details dialog (Esc closes the top one only) where you can edit it, mark it done with how
  it went, or delete it. Rounds are stored as records now: `mark --next ... --round ...` keeps the meeting as a
  scheduled round, and it becomes done when its time has passed and the step is replaced. `jobwatch rounds KEY` lists
  them and `--add`, `--edit`, `--done` and `--delete` change them. For notes you already have, `jobwatch rounds
  --backfill` proposes the done rounds the dated History lines describe (a dry run; `--apply --only KEY...` writes
  them, tagged "inferred from your notes"), and the Applications tab offers the same as a dismissible "Found N
  rounds in your notes" line: nothing is added until you press Add. New MCP tools `get_rounds` and `set_round`, and
  `list_applications` carries each application's `rounds` summary.

- The pay chips no longer say "pay unknown" when a source has a figure. The job's Details dialog now gets the
  posting's top pay, and the Posted chip carries it, so a posting that states its range only in its text (a Workday
  "Pay Range" block) is a pay clue wherever the chips show; a recruiter's figures count too. The Ask chip shows what
  you asked a recruiter for (`jobwatch comp KEY --asked 240K`) instead of Levels.fyi's suggested ask. The chips are
  read when a card or the dialog opens: after `jobwatch comp`, reopen the job to see the new Recruiter and Ask chips.

- `jobwatch rehearse` and `jobwatch prep --rehearse` open the rehearsal page only when you run them at a terminal.
  From an agent, a script, CI or a pipe they write the page and open nothing, so regenerating it no longer pops a
  browser tab. `--open` opens it anyway; `--no-open` still suppresses it at a terminal.

- The page is glossier: buttons, chips, badges, stat tiles, cards, panels, score rings, the open tab, Close and
  dialogs carry a top-edge highlight, a soft diagonal sheen and layered shadows with an indigo glow, in the light and
  dark themes; a bright band sweeps across buttons and tiles once on hover (static gloss only when your system asks
  for less motion). Table cells stay flat, and white text on a filled surface keeps 4.5:1. The scrollbar is thick
  (18px, 14px inside dialogs, tables and the sidebar), coloured and shiny on the page and on every scrolling pane,
  dialog and table (indigo to violet to teal, brighter with a glow on hover; Firefox gets the accent colour), and the
  page keeps its gutter so nothing jumps when a tab grows long enough to scroll, and the prep sheets' page has it too.

- `jobwatch grep COMPANY -t TERM...` lists a company's tracked jobs whose saved posting text holds any of the terms
  as whole words ("ITAR" is not found in "military"; a term in capitals matches in capitals only, so "EAR" is not
  "ear"; "U.S. Person" also finds "U.S. Persons"). Closed postings are left out (`--closed` adds them, `--open` keeps
  only those with no closed mark), jobs whose text was pruned are counted, and `--live` reads each posting from its
  own page now instead, saying whether the kept text had the term too, so a requirement added after the first
  look shows. Nothing is saved. `--format json` has the snippets and the pages that couldn't be read.

- A job being scored now shows a spinner instead of small print. When Read posting has read a posting, or the
  background scorer has the job, the card's score spot holds an animated ring in the card's colors (a pulsing dot when
  your system asks for less motion) and the "Posting read: scoring it now…" line under the buttons is gone;
  "Scoring…" is its tooltip and screen-reader name. The Score button already shows a spinner and stays off while it
  runs. The spinner clears when the score arrives or the scoring fails (the error shows as before).
- Rows from a source that doesn't name its client (Ladders, or a name ending in Staffing or Recruiting, on a job from
  an alert, a list or a link) are hidden from Today as "client not named", unless the posting names its client
  ("Client: Globex") or you name it (`jobwatch resolve --name KEY COMPANY`). They stay on the company page and in
  search. `jobwatch resolve` matches each such row to a named company's copy of the same opening (same title, pay
  range within 1% and remote setting, across companies, which `dupes` doesn't do) and prints the pairs
  (`--explain` says how the nearest same-title jobs differ for rows with no twin); `--apply` marks the
  unnamed copy skipped with a note naming its twin (the twin, queued and applied jobs are never touched). The staffing
  warning now also fires on "For our client, we are seeking ..." and "For our client, a leader in the X space", and
  `auto_watch` leaves Ladders alone like any agency.
- `jobwatch resolve --apply --only KEY [KEY ...]` applies just the pairs whose keys you name (the keys the dry run
  prints, either the unnamed copy's or its twin's); the other pairs stay as they are. A key that names no pair is an
  error and nothing is applied.
- A scorer out of quota or credit is paused on its own, on every path that scores (a card's Score button, the
  page's background scorer, Read posting, the ↻ rescore, `jobwatch score`, `jobwatch credit --test`). The pause is on
  the whole quota pool: `claude_api` (Claude's API), `agy_claude_gpt` (every agy Claude and GPT model),
  `agy_gemini` (every agy Gemini model), `local`, or a provider's own, so a second step on the same quota is skipped
  with no call. It lasts until the time the error names (agy's "Resets in 138h16m", "it refreshes in 5 days, 10
  hours", a 429's Retry-After, Google's retryDelay), or an hour when it names none (the reason says so); then one
  call tries again, and a step that scores clears its pool's pause. A run that scores some jobs and then hits the
  limit pauses it too, and a run stops calling once one job finds the step out. The Claude credit's daily cap pauses
  `claude_api` until midnight Eastern and its total cap until you resume it. Pauses live in the state file with an
  absolute UTC time, so they outlive a restart and end on the clock; a row with an unreadable time counts as none.
  `jobwatch scorers` opens with each pool as a flag (available: yes, or no and back at when, and why), and
  `--pause`/`--resume` take `--pool NAME` for a whole pool. Settings' AI & fit scores card shows the pools as green
  or amber dots with the time each is back, and a paused step's tag gives the date as well as the time.
- A stale score no longer hides its number. The amber "stale" badge was drawn over the ring and covered the score
  (85/100 read as the word "stale"). The ring now shows the number as usual with a small clock icon on its rim
  (amber for an older resume, rose for a score marked stale), and the tooltips are the same.
- The Queue card's button reads "Remove" instead of "Remove from queue" (the tooltip and screen-reader name keep the
  full words), which saves room beside I applied and Snooze.
- A company's page folds its skipped jobs and closed postings into one dimmed "Closed (N)" group under the live
  cards. It starts collapsed, a click opens it, and the browser remembers which. The tiles above still count them.
- `jobwatch scorers` lists each step of the scoring chain, active or paused until a time with why and whether a run
  or you set it, from the state file alone (no page token, no model call). `jobwatch scorers --pause STEP --until
  "YYYY-MM-DD HH:MM" [--reason TEXT]` holds a step by hand, for one you know is out of quota, so the chain skips it
  with no call and no failed batch first; `--resume STEP` ends the pause.

- A job that was never scored no longer gets a green "Queue it" on its pay. With only the pay to go on, the card's
  bottom line is an amber "Score it first (press Score on the card): the posted pay goes up to $195K, within your
  target" ("Read posting scores it" when the posting text isn't there yet), the Why row says "Score first: ...", and
  Queue stays available. A score coming in replaces it with the real advice; a stale score counts as a score. Skip
  reasons (under the pay floor, applied before, turned down, on-site elsewhere) and a contact you know there are
  unchanged. `jobwatch advice` counts these as "score first".
- A new resume no longer makes fit scores stale, hides them or asks for new ones. Every rebuilt resume used to give
  every job a new score key, so each card read "not scored yet", Today lost its scores and a re-score paid for the
  lot (two rebuilds one morning cost about $4). Now each job keeps its newest score whatever resume made it, shown
  with a small amber "stale" badge (hover: "scored under an older resume") when that resume is older. A stale score
  filters, ranks and advises like any other; "No score yet" is only for jobs that never had one; nothing is scored
  again on its own. A new shortlist-ai (its version, prompts or scoring code) no longer flags a score either.
- Staleness is a decision you make, with the number in front of you. Today says "N scores predate your resume"
  (Settings → AI & fit scores → Scores and your resume has it too) and **Decide…** offers **Keep scores** (the
  current resume becomes the baseline; nothing is scored or paid) or **Mark stale** for every score, those at the
  Fit minimum or 60+, the queued jobs', or both of those, with a reason. Marked scores show a rose badge ("marked
  stale on 2026-11-26: new summary") and are scored again by the background scorer (when on), the Score button,
  `jobwatch score --rescore` and `--batch-api`; each new score clears the mark. The shell has `jobwatch scores`
  (which resume made how many), `--keep`, `--stale [--min N] [--queued] --reason WHY`, `--unmark` and `--log`;
  every decision is logged. Existing scores migrate by themselves: the state file gains three small tables, no
  score row changes, and every score made under an earlier resume (today's) shows as stale-badged. The Score button
  on a stale card scores it again. `jobwatch score --rescore` now takes only marked scores and ones another model
  made (a score made under an older resume waits for the decision), and says how many predate the resume. The card's
  advice and bottom line read a stale score like any other and say so ("a strong fit (82/100, stale score)").
- Who to contact. A job card's "Who to contact" button (also `jobwatch contact KEY` and the `find_contact` tool) lists the
  people the posting names (hiring manager, recruiter, interviewers, team lead; read by a plain parser, no model), the
  ones your notes name at the company and the people you know there (Connections.csv), with four LinkedIn people
  searches for you to open (jobwatch never reads linkedin.com). A button beside each person drafts a note to them: a
  LinkedIn note of 300 characters or less and a short email, ending with an ask (a referral to this role for someone you
  know, a short chat or the right way to send a resume for a manager or recruiter). Claude writes it from an allowlist
  (company, title, stage, day applied, the first name, what the person is to the job); with `reply.followup: local`, no
  key or no Claude answer, the local model writes it from the resume's confirmed lines, else a fixed template. A
  warning lists a stock opener, a figure the tracker doesn't hold or pay talk. It says first when you've already
  applied to the job or its duplicate. Nothing is sent or saved.
- A morning digest. After the day's first scheduled check, jobwatch shows a macOS notification naming the best new
  matches (title, company, fit or pay) that pass your pay floor, places and filters and aren't applied, skipped or a
  duplicate, and keeps the list as a page that clicking the notification opens (with terminal-notifier installed; else
  the notice alone). Nothing new, nothing shown. `jobwatch digest --notify` does it by hand (`--dry-run` shows what it
  would say, `-o FILE` writes the page); `morning: {notify: off, top: 3}` in the watchlist turns it off or sets how
  many it names.

- A score made from a card's Score button, or by `jobwatch credit --test`, is now an Activity row like every other
  score. It was saved with no row, so `jobwatch activity --since today --kind score` and the Activity tab said nothing
  about those scores.

- Today's Fit score minimum (60+, 70+, 80+) now hides the jobs with no score yet. The "No score yet" switch turns to
  Hide when you pick one, so 80+ no longer lists unscored cards, and the Showing line counts them out. Pick Show by
  hand and it stays until the fit changes; back on Any, the switch is what this browser had kept (a choice made under
  a fit minimum isn't kept).
- A card's suggestion and bottom line now follow its score. A card drawn before its job was scored said "Queue it: the
  posted pay goes up to ..."; when the score (a 40, say) came in, only the rings changed, so a weak fit sat over a
  green Queue. The page now asks `/api/advice` for the card's lines again whenever a score arrives (the Score button,
  Read posting, Rescore).
- A job that is on-site only outside your places gets a skip reason, not a Queue. A board's remote flag over two or more
  other places (or over one, when the posting asks for office time) passed the place filter, and good pay made the
  advice green. The suggestion now says "Skip: on-site in Austin; Chicago, not Denver or remote" (the first of
  `filters.locations`), and the bottom line says to ask the recruiter about your area or remote first. Remote by
  arrangement doesn't count. `jobwatch advice KEY` shows one job's suggestion and bottom line as its card has them.
- A job that shows only because its company is in `filters.nearby_offices`, yet is on-site somewhere else, is no
  plain Queue either. The card's Why line says why it shows ("Initech has an office near Denver; role is on-site
  Austin, TX: ask if the Denver office is an option", in amber) and the bottom line reads "Queue it, ask first: ...".
  It still passes the place rules; `jobwatch advice` counts these as "ask first".
- Read posting now scores its job at once. When the extension saves a posting's text (or the company's board replaces
  it), that one job is scored in the background with the scoring chain (`scoring.backend`, then `scoring.fallback`,
  the dated Claude entry first, under its caps), whatever `scoring.auto` says: it only controls the bulk scorer. The
  card says "Posting read: scoring it now…" instead of "in line to score", and the score (or why it failed, as for
  Rescore) replaces it with no click on Score. A job with its text but no current score (or a stale one) is scored
  by a read too; one already being scored isn't scored twice, and the bulk scorer skips it.
- Pay alone no longer says "Queue it". The posted pay (or Levels.fyi's ask) reaching `pay.target` counts as a reason
  to queue only when the job's fit score is 60 or more, or it has none yet; a poor match that pays well now reads
  "Skip it: not a close match". The bottom line could also say a plain "Queue it: the posted pay goes up to ..." for
  a fair fit (it should say "it's a stretch"): the poll that fills in the expected pay read only the current fit
  score, so a job showing an older scorer's score (stale) looked unscored to it. It now reads the score the card shows.
- Dates the page and the commands show for a posting closed, a job first seen or a status change are now your day,
  not UTC's. The store keeps its stamps in UTC and the page cut them to ten characters, so after 7 PM Eastern a
  posting found closed that evening read "closed" with tomorrow's date (and the company page showed "Nov NaN").
  One helper does it in the page (`localDay`) and one in Python (`jobwatch.localday.local_day`); the stored data is
  unchanged.
- A weak fit with no must-haves no longer shows an empty Gaps row. A posting with only an "ideal candidate has" list
  has no must-haves, so its fit had no gaps to list next to a low score. The card now lists the requirements the
  score judged missing, then the partly shown, each marked a nice to have (or a must-have).
- A degree requirement your education already meets no longer shows as a gap. A fit score can lose a degree's level
  on the way ("MS in Computer Science" read as a subject with no level), so "Bachelor's degree in Computer Science
  or a related discipline" came back partly met. Where a gap is a plain degree requirement and the `education:` in
  your profile.yaml (next to the watchlist, else resume-kit's content folder) has a degree at that level or above in
  that field (or a related one, when the posting says "or related"), the gap leaves the card, counts as met in the
  must-haves, and the box and "Why this score" say it was reconciled with your profile. The score is not made
  again. PhD requirements, fields your profile lacks and lines that also ask for years, a certification or a
  clearance are left alone; with no education in the profile nothing changes.
- `mark --note` replaces the whole note, so it used to wipe an application's dated history without a word. It now
  keeps the replaced note (in the database), says how long it was, and `jobwatch notes KEY --undo` brings it back;
  `jobwatch notes KEY` lists the notes replaced. The MCP `mark_job` refuses `note` on a job that already has one
  (use `add_note`) unless `replace_note` is true, and the CLI help says `--note` replaces.
- `jobwatch notes KEY... --from-backup ARCHIVE` reads jobs' notes out of a backup (a file, or the day it was made)
  without touching the database; `--restore` writes the archived note back in front of the note there now, so
  nothing newer is lost (`--dry-run` shows it first).
- Requires Python 3.11 or newer (3.10 reached end of life in October 2026).
- `jobwatch company NAME --status STATUS` (repeatable) lists only the jobs in those statuses, every one of them (closed
  postings and the roles your filters leave out too, none cut), and `--keys` prints just their keys, one a line, for
  scripts. The MCP `get_company` takes `status`.
- `jobwatch mark STATUS --company NAME` gives every job at a company a status in one go, printing the keys changed:
  `--only-status` limits it to jobs now in a status, `--dry-run` shows what would change, and `--add-note`, `--note`,
  `--next`, `--follow-up` and `--on` apply to each. Jobs you applied to (applied or any later stage) are left alone and
  listed unless you give `--include-active`. New MCP tool `mark_company_jobs` (new, shown, queued or skipped).
- `jobwatch import-list --unplaced [--source SITE] [--since DAY]` lists the jobs the imports tracked from the list's
  text alone (not found on the company's board), newest first, with company, title, place, site, key and why (no
  board found under its name, or not on its board); `--format json` too. The reason is now stored with each import; for
  an older job it comes from the kept `import-list.jsonl` run or is guessed. New MCP tool `list_unplaced_jobs`.
- `jobwatch find --try-variants NAME` tries a name's variants in turn (without Inc, LLC, Corp, Ltd or Holding, split
  into words, cut to its first words) and says which one found a board, one call in place of several `find` calls;
  `--add` works on the board found. The MCP `find_board` takes `try_variants`.
- Today's Best fit order now marks a posting down for its age, so old postings stop outranking fresh ones: no
  penalty for the first 7 days, then 0.5 fit points a day off the rank score (a 30-day-old posting needs about 11
  points more fit than a fresh one), and a posting over 120 days old lists below every younger one; a posting with no
  date counts as 14 days old. The fit score and badge don't change, only the order, and `jobwatch digest` and the
  MCP `get_digest` use the same order. `display.age_decay: {grace_days, per_day, cutoff_days}` and Settings tune it
  (`per_day: 0` turns it off).
- Today opens on Posted within 7d (it was Any). A choice you make there, Any included, is kept in this browser, Clear
  filters goes back to 7d, and `display.today_defaults.posted` (or Settings) sets the default (0 is Any). The header
  says how many postings the chip hides, and an empty Today offers Widen to 14 days or Show any age.
- `import-list` (and the MCP `import_job_list`) takes Ladders lists ("Recommended Jobs", a search) as a third site,
  read in your own browser by the same extractor. Ladders shows the companies' own jobs, and you apply on the
  company's own site: the job's link is its board posting when found there, Ladders' page is kept only as a reference
  in the job's note (with its pay estimate), and a job not found on a board has no link and a note saying to apply on
  the company's own site.
- The browser extension's **Read the jobs on this list** now reads Ladders lists too ("Recommended Jobs", a search): a
  page at a time, like Indeed, following the list's Next link, up to the pages you set. It needs no new permission or
  site access: it reaches the Ladders tab only where you clicked the extension's icon, and "Note jobs while I browse"
  isn't offered there. `/ext/ping` lists a new feature, `list-ladders`; an extension paired with a jobwatch without it
  offers no button on Ladders (and says to update), so a Ladders pay estimate never lands in a job's pay. The extension
  is 0.13.0 for the Chrome Web Store ahead of this release: it also carries the unreleased Read posting fixes, ATS
  check and Cover letter, and the panel in a popup window for installed web apps.
- `chrome-extension/tools/package.py` (the Web Store zip) now only refuses an extension that is behind the package, and
  checks the manifest's content scripts are in the zip; `scripts/release.py` leaves a manifest already at the release's
  version, since the store's review takes days and the extension is submitted before the release is cut.
- Fix: a job with no link no longer reads as a repeat of the one before it when a list or alert is taken in.
- Today's **No pay clue** choice now starts on Hide: with a Top pay chip on ($175K+, say), jobs no source has a pay
  figure for stay out instead of listing after the ones with a figure. Show is one click away and, like Hide, is kept
  in the browser. A choice you already made (the page keeps only clicks, never its default) stays as it was.
- Fix: Read posting no longer fails with "unknown message readInBackground" when the extension is older than the page
  (the Web Store build lags, or an unpacked copy was not reloaded). The extension tells the page what it can do; with an
  older one the posting opens in a tab in front as before, the card still fills in when you come back (Today keeps its
  place), and a one-time toast says to update or reload the jobwatch extension.
- Fix: Read posting on a card no longer reloads Today from the top or pulls you to the new tab. With the extension
  (it adds a small script on your own localhost pages, which only your paired jobwatch may use), the posting opens in a
  tab behind the one you are on, is read there, and only that card changes (its text, closed badge and state); the
  scroll position and the card you were on stay put. Without the extension's new version the tab still opens in front,
  but coming back redraws Today where you were.
- Fix: the extension's Read posting now marks a job closed (the card's closed badge, a note, and the on-page banner in
  amber) when the LinkedIn or Indeed page says the posting is closed. It was dropped when jobwatch already had the
  posting's text, when the job was added by that read, and when the job was skipped; the banner line is also found with
  a stray space, icon text or a closing dot around it.
- Fix: the tab Read posting opens now closes itself reliably once the posting is read. The page's own `window.close()`
  is ignored by Chrome for a tab with LinkedIn's redirects in its history, so the extension's service worker closes it
  (`chrome.tabs.remove`, no new permission), and only a LinkedIn or Indeed job tab whose posting it has just given to
  jobwatch; a tab that showed a sign-in wall or a captcha stays open for you. The page's `window.close()` remains as
  the fallback.
- Fix: Read posting no longer fails with "jobwatch took too long to answer" when jobwatch needs more than 20 seconds
  to fill a job in (it looks for the company's own board and scores the job first). The extension waits up to 90
  seconds for that call, and if jobwatch still hasn't answered says to look in Today and press Read posting again.
- Fix: `suggest`, `find` and the MCP `find_board` no longer abort with "'idna' codec can't encode characters: label
  too long" when a company name makes a host label over 63 characters; that guess now counts as no board found.
- MCP: `mark_job` with status `applied` asks for proof of submission through elicitation (confirmation page seen,
  confirmation email seen, or not yet) and records nothing on "not yet", decline or cancel; a client without
  elicitation gets the old behaviour plus a warning. `proof_seen=true` skips the question.
