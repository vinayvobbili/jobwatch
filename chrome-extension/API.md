# The extension's API (jobwatch side)

The browser extension fills job application forms alongside the autofill people already use (Simplify, Chrome's
autofill, a password manager), which fills the basics. Paired with `jobwatch ui` on the same computer, it fills
what those can't: answers given on earlier applications, drafted answers to new questions, the resume kept for
the job, and any basic field still empty; and it records the application when the person submits it. It needs
jobwatch: without it, it does nothing.

Everything stays on the person's computer: the extension talks to `http://127.0.0.1:<port>` (8765 unless
`jobwatch ui --port` says otherwise) and to nothing else.

## Pairing

`jobwatch ui` shows an extension token in Settings, under **Browser extension**. The person pastes it into the
extension's options once. The token is kept in jobwatch's state folder (`extension-token`), so it stays the same
across restarts; **New token** in Settings replaces it, and the old one stops working.

Every request below sends it as the header `X-Jobwatch-Extension: <token>`. A missing or wrong token gets
`403 {"error": "..."}`. All replies are JSON (`{"error": "..."}` with a 4xx or 5xx status when something's
wrong), except `/ext/resume`, which is the file itself.

## Applicant details

One flat object, as the watchlist's `applicant:` section keeps it. Every field is text; an empty string means
"not set, leave the form's field alone". The extension fills these only into fields that are still empty.

| Field | Example | Notes |
|---|---|---|
| `first_name`, `last_name` | `Jordan`, `Rivera` | |
| `preferred_name` | `Jo` | |
| `email` | `jordan@example.com` | |
| `phone` | `+1 555 0100` | Typed with its country code, except beside a page's own country-code box ("Country Phone Code"): there only the national number goes in, so the code isn't doubled. |
| `address_line_1`, `address_line_2` | `100 Main St`, `Apt 4` | Street address; filled only into a street-address field (never "Email address"), left to you when empty. Used only for filling forms: never sent to a scorer or model. |
| `city`, `state`, `country` | `Boulder`, `CO`, `United States` | |
| `postal_code` | `80301` | |
| `linkedin`, `github`, `website` | full links | |
| `work_authorized` | `yes` / `no` | Legally allowed to work in `country` (the job's when that isn't set); never used for another country's question. |
| `needs_sponsorship` | `yes` / `no` | Now or in the future. |
| `relocate` | `yes` / `no` | |
| `notice_period` | `2 weeks` | |
| `salary` | `180000` or `180K-190K` | jobwatch fills it from `pay.target` (and `pay.target_max`) when unset, never `pay.floor`. The extension offers it unticked. |
| `gender`, `race`, `hispanic`, `veteran`, `disability` | `decline` | Voluntary self-identification. `decline` picks the form's "I don't wish to answer" choice. jobwatch defaults each to `decline`. |

## Endpoints

### `GET /ext/ping`

`{"ok": true, "version": "0.9.0", "features": ["posting", "import-list"], "look": {"mascot": true}, "drafts": {"label": "Claude", "local": false}}`. Used by the options
page to test pairing. `drafts` says where a form draft is written: `label` names the AI for the panel's "Suggest
answers?" card, and `local` (every step on this computer) lets the panel suggest answers without asking first. An older
jobwatch sends none: the panel then asks. `look` is the page's look from jobwatch's settings, each `true` or `false`; the extension follows
`look.mascot` (`false` hides Pip, the mascot, in the side panel and on the options page; the toolbar icon stays), and
with an older jobwatch, which sends no `look`, Pip is shown. `features`
names what jobwatch offers beyond filling: the side panel shows **Save this posting to jobwatch** only when it has
`posting` (`POST /ext/posting`), so an older jobwatch, which sends no `features`, gets no button that would fail. The
other names: `import-list`, `reply`, `ats` (`POST /ext/ats`), `cover` (`POST /ext/cover`) and `list-ladders` (a jobwatch
that takes Ladders records in `POST /ext/import-list`: it keeps a Ladders job's page only as a reference note and its pay
estimate out of the job's pay; without it the panel offers no Read the jobs on this list on a Ladders list),
`list-mygreenhouse` (a jobwatch that takes MyGreenhouse records, jobs and applications, in `POST /ext/import-list` and has
`POST /ext/add-applications`; without it the panel offers no button on my.greenhouse.io) and `auto-read` (`GET /ext/read-queue` and `POST /ext/read-report`, below: the extension offers reading postings by itself only
to a jobwatch that has them).

### How a page is matched to a job

`context`, `resume`, `tailor`, `draft`, `ats` and `cover` all take the page's `url` and, optionally, the `company` and
`title` the page shows (the extension sends them on a page that is not LinkedIn or Indeed; on those two it sends the
address only). The job is found, in this order, by:

1. the posting id of a supported board's address (`matched_by: "board"`), also when the job was kept from another board
   and its note names this form as its application form (kept there by a name match or the person's choice, below);
2. a link jobwatch stored for the job (`"link"`);
3. a LinkedIn job number (the address's `currentJobId` or `/jobs/view/<n>`, in the job's link or in the note saying where
   an alert found it) (`"linkedin"`), or an Indeed `jk` or `vjk` (in the job's link, or a note) (`"indeed"`);
3a. `context` only: `&job=<key>`, the job whose Apply button on jobwatch's own page opened this tab (the extension
   remembers it per tab, apply-bind.js). The person's own word, so it comes before a kept form address or a name, on any
   host: `matched_by: "opened"`. The page's address (https, not LinkedIn or Indeed) is kept in the job's note ("Its
   application form: <link>", without its query and, with a query, with it too), so later calls with no `job`, and
   Submit, find it by that address (`"form"`);
4. company plus normalised title (`"name"`): not on linkedin.com or indeed.com, and not when a job of the page's own
   supported board has that title (another posting id there is another opening). It takes the one open job at that
   company with that title, or of several the one queued or applied to; a closed job is never matched this way. When
   that still leaves several, nothing is guessed: `context` lists them in `choices` and the person picks one
   (`POST /ext/choose`). A form on a supported board told by its name is kept on the job at the first `tailor`, `ats`,
   `cover` or `resume-score` call, so its later steps find the job by the address alone.

`matched_by` is in `job` (`context`) and in every `ats` and `cover` answer, so the panel can tell the person when a job
was matched by name alone. A page with no match: `job` is `null` (`context`), or `404 {"error": "jobwatch doesn't track
this job yet: save the posting to jobwatch first"}` (`ats`, `cover`), or, when its name fits several jobs, `404
{"error": "jobwatch has 2 open jobs at … named …: choose which one this form is for on the resume card"}`. `/ext/submitted` and `/ext/answers` still match by
address only (a wrong name match there would mark the wrong job applied).

### `GET /ext/context?url=<the page's address>&company=&title=`

What jobwatch knows for the application on that page.

```json
{
  "job": {"key": "ashby:initech/4f1c…", "title": "Platform Engineer", "company": "Initech",
          "status": "queued", "url": "https://jobs.ashbyhq.com/initech/4f1c…"},
  "applicant": {"first_name": "Jordan", "...": "..."},
  "resume": {"name": "resume.pdf", "type": "application/pdf", "tailored": false},
  "answers": [{"question": "Notice period?", "answer": "Two weeks.", "company": "Globex",
               "title": "SRE", "applied_at": "2026-09-14"}],
  "can_tailor": true
}
```

- `job` is `null` when the page isn't for a job jobwatch can tell (then `/ext/submitted` adds it). Otherwise it carries
  `matched_by` (see above) and `country`: the one country its places name ("canada", "united states"), "" when they
  name none, a region or more than one. The panel answers a work authorization or sponsorship question from the
  settings only for the person's own `country` (or, with none set, the job's), never another's. `countries` is every
  country the places plainly name; with the person's own among them, "to work in this location" takes their answer.
- `resume` is the one saved with this job's application package if there is one (`tailored: true`), else the
  watchlist's `resume:`; `null` when there's neither. A tailored one also says `auto_draft`: true when its headline
  and summary weren't written for this job (another resume's, and nobody approved them), with `review`: what to tell
  the person (whose they are, the headline, and to approve or edit them in the Prepare dialog); such a resume isn't
  ready to send, so the panel doesn't attach it unless the person says so. And `general`: the watchlist resume's file
  name, to swap in instead (`null` when there's none).
- `choices` (new) is `[]` unless `job` is `null` because the form (on a supported board) has a company and title that
  fit several open jobs, none of them alone queued or applied to: then `[{"key", "title", "company", "status",
  "where"}]`, one per job, for the resume card to ask which one the form is for. The general resume is held meanwhile.
- `can_tailor` is true when jobwatch knows the job and resume-kit is set up: `/ext/tailor` can make one.
  `kit_ready` (new) is true when resume-kit is set up, whether or not the job is known: on a press of Fill this
  application for a job jobwatch doesn't track, the extension then saves the posting (`POST /ext/posting` with
  `only_with_text`) and builds the resume. An older jobwatch sends no `kit_ready`, and the general resume goes in.
- `answers` are the form answers kept from earlier applications, newest first, each in full. A password, passcode,
  social security or card number is never among them, and `/ext/answers` and `/ext/submitted` keep none that is sent.
- `work_history` is the profile's roles (profile.yaml's `roles:`, beside the watchlist or in resume-kit's content
  folder), newest first, for a form's Work Experience entries: `[{"title": "Platform Engineer", "company": "Initech",
  "location": "Boulder, CO", "start": {"month": "04", "year": "2022"}, "end": null, "current": true}]`. `location` is
  that job's own place (the role's `location:`, else the place after the company in `org:`, else `""`); a month the
  profile doesn't give is `""`. `[]` when there is no profile. A form's split Month / Year date is filled from these,
  never from `answers`. `"description"` on a role fills the entry's Role Description: the role's first four `bullets:`
  (profile.yaml; those the job's tailored resume shows, when it has one, and never two wordings of one) as written, one per line starting "- ", at most 1000 characters and never cut mid-bullet; `""` when the
  role has no bullets, and the box is then left to the person, never written from the title. An entry is the form's own heading ("Work Experience 2", also when
  the heading sits beside the fields' box rather than around it), never the site's id counter; the person's "Add Another"
  is never pressed, and the next entry is read once it is on the page.
- `education` (new) is the profile's `education:` list (same file as `work_history`), as listed: `[{"school":
  "Springfield State University", "degree": "BS in Computer Science", "level": "Bachelor's", "field": "Computer Science",
  "year": "2017"}]`. `level` is Bachelor's, Master's or Doctorate, read from the degree line, `""` when it names none;
  `field` is the entry's `field:`, else the subject after "in" in the degree line, else `""`; `year` is the last year in
  `dates:`. `[]` when there is no profile. It fills a form's Education entry (School or University and Field of Study
  search boxes, the Degree list); it is read from the person's own profile and used only to fill the form, never sent to
  a model. An older jobwatch sends none, and the boxes are left to the person.
- `certifications` (new) is the profile's certifications (jobwatch/certs.py: `certs:`, with `cert_details:` and the
  `cert_files:` folder), as listed: `[{"id": "initech-analyst", "name": "Initech Certified Analyst", "issuer":
  "Initech", "issued": {"month": "03", "year": "2019"}, "expires": {"month": "03", "year": "2022"}, "status":
  "expired", "credential_id": "IA-1001", "url": "", "file": true, "file_name": "initech-analyst.pdf"}]`. `expires` is
  `null` for one that doesn't expire; `status` is worked out from `expires` when there is one. `file` only says whether
  a certificate file is registered (its place on disk is never sent); `GET /ext/cert` gives the file. `[]` when there
  is no profile. It fills a form's certification entries (name, issuer, number, issued and expiry months) and their
  documents box; an older jobwatch sends none. Every registered file also goes into an upload box that takes several
  files and asks for certifications ("Resume/CV and Certifications"), beside the resume.
- `languages` (new) is the profile's `languages:` list (jobwatch/languages.py), as listed: `[{"name": "Spanish",
  "level": "Native"}]`, `[]` when there is none. It fills a form's Languages entries, one per language: the language and
  its proficiency from the form's own lists (a level only when a choice clearly says it), the "fluent" box for Native or
  Fluent. A Websites section gets one entry per `applicant.website` and `applicant.github` link the form doesn't hold
  already or ask for in a box of its own; LinkedIn is never added there.
- `pay` is the figure to suggest for a desired-pay question (jobwatch/paysuggest.py, plain rules, no model call):
  `{"value": 170000, "why": "The posting's range is $150K to $190K, so I chose the midpoint, $170K, which is within
  your target.", "panel": "..."}`. `value` is `null` when there's nothing to suggest (an hourly or monthly posting,
  another currency, a job abroad without dollar figures, a range under the floor, no range and no target) and
  `panel` says why. `why` goes on the form, in the suggestion's popover; `panel` only in the side panel, and only it
  may mention the floor. A salary set in the applicant's details wins.

### `GET /ext/resume?url=<the page's address>&company=&title=`

The resume file `context` named, as bytes, with its `Content-Type` and a `Content-Disposition` filename.
`&general=1` gives the watchlist's resume even when the job has its own. 404 when there's none.

### `GET /ext/cert?id=<a certification's id>`

The certificate file registered for that certification in the profile (`cert_details: <id>: file:`, or `<id>.pdf`,
`.png`, `.jpg` in the `cert_files:` folder), as bytes with its `Content-Type` and filename. Only by id: no path is
taken, and only a PDF or image of at most 10 MB is served. 404 when the certification has no file. The extension puts
it in the form's certifications documents box and sends it nowhere else.

### `POST /ext/tailor`

`{"url": "<the page's address>", "company": "", "title": ""}` (`company` and `title` optional): tailors a resume to that page's job with resume-kit (a minute or two) and
keeps it with the job's application, so `/ext/resume` gives that one from now on. Answers what jobwatch's own
Tailor resume does (`version`, `new`, `auto_draft`, `pages`, `ok`: resume-kit's checks passed, `problems`), plus
`resume`, as in `context`. 404 when jobwatch doesn't track the job; 400 when resume-kit isn't set up or fails.

### `POST /ext/choose`

`{"url": "<the page's address>", "company": "", "title": "", "key": "<one of context's choices>"}`: the person said
which job the form is for. Its address is kept in that job's note ("Its application form: <link>"), so `context` and
every later call find the job by the address (`matched_by: "board"`). Answers `{"key", "said"}`; 400 when `key` isn't
one of the form's `choices`.

### `POST /ext/resume-score`

`{"url": "<the page's address>", "company": "", "title": "", "start": true}`: the resume score (what resume-kit's
screener says of the job's kept resume against its posting, as on the job's card) of that page's job:

```json
{"score": {"score": 74, "met": 5, "total": 7, "date": "2026-11-30", "version": "initech-platform-engineer",
           "by": "local"},
 "running": false, "since": null, "error": "", "file": "Jordan_Rivera_Resume_Initech.pdf"}
```

`score` is `null` until one was made after the kept resume was (an older score is of another build). `start: true`
starts one in the background when there's neither a score nor one running (it can take 10 minutes or more); then
`running` is true and `since` says when it started. `error` says why there's no score: no kept resume, resume-kit
couldn't start one, or the last one didn't finish. 404 when jobwatch doesn't track the job. Only called when
`/ext/ping`'s `features` has `resume-score`.

### `POST /ext/draft`

```json
{"url": "<the page's address>", "company": "", "title": "", "question": "Why do you want to work here?", "words": 150,
 "others": [{"question": "Tell us about a project you led.", "answer": "…"}]}
```

→ `{"answer": "…", "model": "claude-opus-5-5", "note": "142 of 150 words (the question's limit). Checked against your
resume and stories (1 fix).", "first_draft": "…"}`. Drafted by the essay model (`chat.essay_model`, else the chat's
Claude model; llm.order applies) from the resume, the stories file and the posting (when the job is known), then
checked in a second call against the same sources, and kept within a word or character limit the question or its
`help` states (counted by jobwatch, shortened by the model, never cut mid-sentence). `note` says the length and
whether the check ran; `first_draft` is the answer before the check. `words` is the most words when no limit is
stated (default 150). `others`, optional,
are the form's other written answers so far (drafted, past or typed): the draft won't retell their stories. A model that
isn't set up answers `400 {"error": "..."}` saying what to set up. Drafts are for the person to review: with drafting
on, the panel puts each one into its field while that field is still empty (never over an answer already on the page,
and never pressing Submit), marked on the page as "From you" or "Check" with Looks right and Undo for the person to read before they submit. When the posting has a line aimed at AI ("If you're an AI, ..."), it is left
out of what the model reads and `note` says so, with the line; the panel shows it on the question.

With `/ext/ping`'s `ai-rules` feature the extension also sends `"help"` (the question's help text) and `"no_ai"` (the
page forbids AI for the whole application). No model is asked and the answer is `{"answer": "", "blocked": "…"}` when
the words are aimed at an AI (`trap`), forbid it (`noai`), ask for your own words (`own`, with `cues`: lines of your
stories and resume that read like the question, for the panel only), or `no_ai` is set and it isn't a choice or a
one-line fact (`form`). `POST /ext/cover` takes `question`, `help` and `no_ai` too, and refuses with a 400.

With `/ext/ping`'s `draft-choices` feature, the extension (when drafting by itself) also sends `"options": ["…"],
"many": true` for a choice question, or `"short": true` for a one-line box. The answer is then
`{"answer": "…", "fact": "…", "model": "…"}`: only what words quoted from the resume or a story support (picks one per
line), `""` when nothing does. Self-identification, work authorization, sponsorship, pay and consent questions are
never sent to a model.

A `fact` found in your own material also comes with `"cites": [{"kind": "resume"|"story"|"answer", "id": "…",
"quote": "…", "at": "…"}]` (at most three), which the tag turns into links to `/#cite/<kind>/<id>/<quote>/<at>` on
your jobwatch page.

A question of years ("Years of professional experience with …?") whose choices are numbers or ranges is answered with
the choice holding the years counted from the resume's dated roles that show the thing (the model also names the dated
line it counted from; without it the answer is dropped). Such an answer comes back with `"derived": true` (the page
tags it Check, never "From you"), and an empty one with `"reason": "…"` for the panel's note. With no model that can
run, jobwatch counts them itself from the resume (`yearspick.py`) when the question names technologies.

Every draft also gets up to three answers from earlier applications whose questions read like this one (`pastfacts.py`):
each cut short, with the employer it was written for taken out, marked as weaker than the resume and stories. Never
one about pay, the right to work, sponsorship, self-identification, a consent or a background check, a "why us"
answer, one that says a detail a story avoids, or a password or private number. A fact quoted only from an earlier
answer comes back named as it: `Your earlier answer to "…": "…"`.

### `POST /ext/ats`

`{"url": "<the page's address>", "company": "", "title": ""}`: the ATS check of the job's resume (the tailored one
kept with the job, else the watchlist's `resume:`), the same check as `jobwatch ats` and the Prepare button on a queued
job's card. A local keyword check with no model; nothing is sent anywhere and nothing is changed.

```json
{"key": "ashby:initech/4f1c…", "company": "Initech", "title": "Platform Engineer", "file": "resume.pdf",
 "tailored": false, "read_with": "pdftotext", "chars": 2400, "score": 50,
 "found": [{"term": "Python", "kind": "must", "count": 3}],
 "missing": [{"term": "Terraform", "kind": "must", "count": 2}, {"term": "Kafka", "kind": "nice", "count": 1}],
 "checks": [], "matched_by": "link", "can_tailor": true}
```

`score` is 0 to 100 (must-have terms count double), `null` when the posting names no keywords. Newer jobwatch versions
also send `found_n` and `total` (x of y real keywords: what the panel shows, with words the person ignored left out), each
missing row's `sort` (`supported`: a fact shows it; `ask`: only the person can say; `gap`) with its `evidence` and `add`,
`ignored`, and `hard` (the posting's hard requirements: `[{what, asks, you, status}]`); the panel falls back to `found` and
`missing` without them. `missing` is what a screener would miss; `checks` are formatting problems a parser would trip on. `can_tailor` is true when resume-kit is
set up (`/ext/tailor`). `404` when jobwatch doesn't track the job (see above); `400 {"error": "…"}`, in words for the
panel, when the job has no posting text (press **Save this posting to jobwatch**) or there is no resume or no way to
read it. Only shown when `/ext/ping`'s `features` has `ats`.

### `POST /ext/pick`

`{"asks": [{"question": "Degree", "want": "MS in Computer Science (Master's)", "options": ["Master of Arts", "Master of
Science"]}]}`: for a list whose words don't say which entry is the profile's (a Degree list with several "Master"
entries, a school or certification a search box's list names its own way), a model picks the entry that states the
fact, or none. One call for every ask, through `llm.order` when it is set, else the chat backend (a public user's
default: the local model); each answer is kept by a hash of the question, the fact and the entries, so a list seen again
is answered at once.

```json
{"picks": [{"index": 1, "option": "Master of Science", "by": "Claude"}]}
```

In the order asked; `index` is `-1` (and `option` empty) when no entry fits or several fit equally. `note` says why
nothing was picked when no model could answer. The panel fills a picked entry like any answer from the profile, saying
who picked it; an unpicked list stays the person's. Only used when `/ext/ping`'s `features` has `pick`.

### `POST /ext/match`

`{"questions": ["When could you start?"], "past": ["What is your notice period?", "Years of Python experience"]}`: the
wording of a form's questions that no earlier question words exactly, and of the earlier questions jobwatch holds
answers for (never an answer, a legal, secret or who-you-are question, or an id). A model says which earlier question
each one asks again in other words, or none (`jobwatch/questionmatch.py`), through `llm.order` when it is set, else the
chat backend (a public user's default: the local model). The reply never waits on the model: verdicts already kept
(`question-matches.json` beside the store) come back at once, and the rest are asked in the background, all of a
form's in one call.

```json
{"matches": [{"question": "When could you start?", "past": "What is your notice period?", "by": "Claude", "known": true}], "asking": 0}
```

In the order asked; `known` is false while no verdict is kept (the extension's word match answers meanwhile, and its
next read of the form gets the verdict); `past` is empty for none. A match stays good while its earlier question is
still sent; a "none" only while the earlier questions sent are the same. The extension offers a matched answer through
the same checks as a match by words, unticked, its row saying which model matched it. An older jobwatch without the
call (`404`) leaves the word match alone.

### `POST /ext/cover`

`{"url": "<the page's address>", "company": "", "title": "", "tone": "direct", "emphasis": "my deploy work"}`
(`tone`: direct, warm, formal or concise; `emphasis`, optional, what to lean on): drafts a cover letter for the job
with `cover.draft`, the same function as `jobwatch cover` and the Prepare button's last step, and keeps it with the job
as its next version (`covers/<job>/vN.md`).

```json
{"key": "ashby:initech/4f1c…", "company": "Initech", "title": "Platform Engineer", "tone": "direct", "emphasis": "",
 "letter": "Hello Initech team, …", "warnings": [], "model": "local model", "local": true, "drafted": true,
 "version": 1, "matched_by": "link"}
```

Like `/ext/reply`, it is written by the shared local model only, so the posting, the resume and the stories stay on the
computer; the watchlist's `reply: {backend: chat}` makes the chat's model write it instead, and then `local` is `false`
and `model` names it. A model that isn't running, or a resume with no text, answers `drafted: false`, `letter: ""` and
the why in `warnings`. `warnings` also lists what the code found in a letter (a figure the resume doesn't show, a stock
opener). An unknown tone, or a job with no posting text: `400`; no such job: `404`. A slow local model can take a
minute or two, so the extension waits up to 120 seconds. Only shown when `/ext/ping`'s `features` has `cover`. The
extension puts the letter in the form's cover letter box only when the person presses **Fill the cover letter box** (an
empty textarea; replacing text is a separate press) and never presses Submit.

With `"peek": true` or `"reuse": true` (when `features` has `cover-live`), it is the letter for a form being filled that
has a cover letter field (`coverlive.py`). `peek` never drafts: it answers the job's newest letter when it isn't older
than the resume kept for the job, else `letter: ""` (`older: true` when one exists but is older). `reuse` answers that
same letter, or drafts and keeps a new one. Both add `kept` (an earlier letter, not drafted now), `older` and `check`
(what the final check's letter half says still needs your eye, in words). The extension peeks when it reads a form with
such a field, reuses on the Fill press, and puts the letter in an empty textarea or attaches it as a PDF
(`/ext/cover-pdf`) to an empty file field. A form with no such field makes no call.

### `POST /ext/cover-pdf`

`{"url": "<the page's address>", "company": "", "title": "", "letter": "<the letter as the person edited it>"}`: for a
form whose cover letter box takes a file. Renders the letter with resume-kit's `resume cover` (the resume's letterhead,
its fact guardrails) and answers `{"name": "cover-letter-initech-platform-engineer.pdf", "type": "application/pdf",
"b64": "…"}`. The extension attaches it to the empty cover letter file box, the way it attaches the resume. `404` when
jobwatch doesn't track the job (or an older jobwatch without this call); `400 {"error": "…"}` for an empty letter,
resume-kit not set up, or a claim its guardrails refuse.

### `POST /ext/reply`

```json
{"thread": "Dana Whitfield, Nov 12, 9:41 AM\nHi Jordan, …", "sender": "Dana Whitfield", "company": "Northwind Talent"}
```

`thread` is the text of the one open message thread, as read from the page (`sender` and `company` are optional: what
the page showed). → `{"reply": "…", "notes": ["…"], "warnings": ["…"], "company": "Initech", "model": "local model",
"local": true, "drafted": true}`. By default the reply is written by the shared local model server only (never Claude,
whatever the chat is set to), so the thread stays on the computer. It reads the thread, the resume, the stories and
what's tracked at that company (its applications, notes and pay lines kept with `comp`), under fixed reply rules.
`notes` are one to three things to check before sending, `warnings` are what the code found: an application or
referral in flight at that company (the reply itself says nothing about it), a figure in the draft that isn't in the
thread or the pay lines, or a stock opener. A thread that asks for no AI gets `reply: ""`, `drafted: false` and a
warning instead of a draft, and so does a model that isn't running. The thread isn't kept. Only shown when
`/ext/ping`'s `features` has `reply`. An empty thread: `400`. The extension types `reply` into the message box and
never presses Send.

**Opt-in to a bigger model:** the watchlist's `reply: {backend: chat}` makes the chat's backend and model write the
draft instead (`chat.backend: claude`: Anthropic's model, through the API key the chat already uses; jobwatch adds
no other way to pay or sign in). Then the thread, the resume's text and the tracker's lines for that company leave
the computer for Anthropic; `local` is `false` and `model` names the model, so the panel can say so. `reply:
{backend: local}` (the default) keeps everything local.

### `POST /ext/answers`

Sent the moment the person presses the form's Submit (the form's `submit` event, or a click on its submit button),
from the service worker, so a page that navigates away loses nothing.

```json
{"url": "<the page's address>", "answers": [{"question": "Notice period?", "answer": "Two weeks."}]}
```

→ `{"saved": true, "key": "ashby:initech/4f1c…", "status": "queued", "count": 1}`. The answers, as they stood
(the person's own edits included), replace the answers in the job's package; pressing Submit again (after a
validation error, say) updates the same package. Once the application was sent (applied or further), answers sent
for it (here or to `/ext/submitted`) only update the questions they ask: the rest stay as the application went. The
job's status is **not** changed: only a confirmation page
(`/ext/submitted`) records an application. A page jobwatch doesn't know gets `{"saved": false, "why": "…"}`.

### `POST /ext/learn`

Sent a moment after the person types or chooses an answer by hand into a field of the form (learn.js: a change the
browser made, not the extension's own fill), unless Settings > "Remember what I type by hand" is off. Only those
fields, so unlike `/ext/answers` the answers are **merged** into the job's package by question and nothing else in it
is touched.

```json
{"url": "<the page's address>", "answers": [{"question": "Notice period?", "answer": "Two weeks.", "was": "One month"}]}
```

`was` (optional) is what the field held before the person first touched it, a suggestion say.

→ `{"saved": true, "key": "ashby:initech/4f1c…", "count": 1}`. An empty `answer` (a box the person cleared) takes that
question out of the package. Once the application was sent, the package's record is left alone: what is typed
afterwards is only logged (`learned.json`) and offered from there. The job's status is not changed. A page jobwatch
doesn't know gets `{"saved": false, "why": "…"}` (the whole form is kept at Submit). A password, passcode, social
security, national ID, passport, driver's license, bank account or card number, security answer, date of birth or
self-identification answer is never kept (`secretfields.py`, `learnedanswers.py`). The values are never sent to a
model by this call.

### `GET /ext/learned?url=<the page's address>&key=<a job's key>`

What the panel's **Learned from you** lists: the job the page is for, else the job `key` (a thank-you page's address is
no job's).

```json
{"job": {"key": "…", "title": "…", "company": "…"}, "sent": true,
 "items": [{"question": "Notice period?", "answer": "Six weeks", "status": "changed", "off": false, "edited": true,
            "before": {"answer": "One month", "from": "field"}, "sent": "Two weeks"}]}
```

`answer` is what later forms are offered; `status` is `new`, `changed` or `same`; `before.from` is `field` (what the box
held) or `earlier` (an earlier answer, with `company` when it was another application's); `off` is "Don't reuse";
`sent`, only when it differs, is what went with the application.

### `POST /ext/learned`

`{"key": "…", "question": "…", "action": "edit" | "forget" | "undo", "answer": "…"}` (`answer` for `edit`). Changes
what later forms are offered (`answer-rules.json`, for every application that has that answer) and never the record of
what was sent. → the listing above.

### `POST /ext/interviewer-profile`

Sent when the person presses **Read this profile** in the side panel's Interviews group on someone's LinkedIn profile
(profile-read.js reads the tab, with the access the toolbar click gave it; profile-keep.js sends it). Only shown when
`/ext/ping`'s `features` has `profile-read`. jobwatch never opens LinkedIn itself.

```json
{"name": "Morgan Hale", "headline": "Talent Acquisition Advisor at Globex", "text": "<the Experience part's text>",
 "url": "https://www.linkedin.com/in/morgan-hale"}
```

→ `{"name": "Morgan Hale", "title": "Talent Acquisition Advisor", "company": "Globex", "kind": "recruiter",
"label": "Recruiter", "matched": [{"key": "…", "company": "Globex", "title": "Platform Engineer"}], "message": "…"}`.
The title is the Experience part's current role (the headline when that isn't on the page); a model judges the kind
(recruiter, hiring_manager, peer, executive or unknown), the job words when none answers. It is kept for every open
application whose rounds name the person (by name, or by the profile link kept for them): `matched`, empty when none
does (`message` says to add them to a round first). Only the title, kind, source and time are kept, never the page's
text. No name on the page: `400`.

### `POST /ext/submitted`

Sent after the person submits the form. A page that looks like a confirmation sends it by itself only on a tab where
an application form (one with a name or a resume box) was read or sent, at that step or an earlier one on the same site
(page loads between steps included); anywhere else the panel asks "Was this a job application?" and sends it only on
**Mark as applied**.

```json
{"url": "<the page's address>", "company": "Initech", "title": "Platform Engineer",
 "answers": [{"question": "Notice period?", "answer": "Two weeks."}], "resume": "resume.pdf",
 "files": [{"kind": "resume", "name": "resume.pdf", "b64": "<the file, base64>"},
           {"kind": "letter", "name": "cover.pdf", "b64": ""}],
 "cover_text": "<a cover letter typed or pasted into the form>"}
```

`answers` is every question the form had answered, as sent, but passwords and private numbers and the voluntary
self-identification questions. `files` are the resume and cover letter that were on the form (`b64` empty for a
file over 5 MB, or one the browser couldn't hold: then only its name is known); `[]` says there was none, and
`cover_text` may be left out. Any other file in the resume's box (a certificate) is `{"kind": "other", "name": ...}`,
its name only: jobwatch keeps a registered certificate or a file it already has from its own copy, never counts it as
the resume, and names them all in the reply's `other`. `resume` is the resume's name, all an older extension sends.

→

```json
{"key": "ashby:initech/4f1c…", "status": "applied", "added": false, "answers": 7,
 "resume": {"name": "resume.pdf", "how": "sent"}, "letter": "cover-letter-sent.txt",
 "version": "initech", "warnings": []}
```

The job is marked applied (an application already further along keeps its stage). A page jobwatch doesn't know yet
is added from its link, with `company` and `title` from the page when the link can't be read; `added` says so. In
its package:

- the answers are kept (`answers`: how many it holds);
- the resume that was on the form is the one kept, and an auto draft that was sent is no longer marked as one.
  `resume.how` is `sent` (the one jobwatch had), `different` (another file was on the form, and is the one kept
  now), `unknown` (only its name came and jobwatch has no copy of it) or `none`; `resume` is `null` for an older
  extension naming a file jobwatch doesn't have;
- a cover letter attached or pasted is kept (`letter`: its file's name, or `""`);
- an application just applied for gets one dated note saying what was recorded. No next step or follow-up day is
  set, and one it has stays: nobody has answered yet, so there is nothing to follow up;
- if a resume-kit version built the resume (not your general one), today is recorded as the day applied on it, with
  `resume applied` (`version`: its name, or `""`).

`warnings` says in plain words what couldn't be recorded.

### `POST /ext/import-list`

Sent when the person presses **Read the jobs on this list** on a LinkedIn, Indeed, Ladders or MyGreenhouse list of jobs (only
shown when `/ext/ping`'s `features` has `import-list`, and for Ladders `list-ladders`, for MyGreenhouse `list-mygreenhouse`
too). The extension reads the list's cards with
`job-lists.js`, page after page (the panel's "Pages to read": 4 by default, up to 30), and sends them all at once:

```json
{"records": [{"source": "linkedin", "id": "4100000001", "title": "Platform Engineer", "company": "Initech",
              "location": "Boulder, CO (Hybrid)", "pay": "$120K/yr - $180K/yr", "posted": "2 days ago"}]}
```

A Ladders record (`source: "ladders"`, `id`: the number ending the job's path) also has `url`, the job's page on Ladders. It
is a reference, kept in the job's note and never as where to apply (the jobs are the companies' own); the `pay` is Ladders'
own estimate, so it goes in the note too, not in the job's pay.

A MyGreenhouse job record (`source: "mygreenhouse"`, `id`: the job's number, `board`: the Greenhouse board its link names,
`/jobs/<board>/<id>`; `url` optional) is the company's own Greenhouse posting: jobwatch reads it from that board whether the
board is watched or not, and the answer's `unwatched` lists the boards that aren't (`company`, `entry` such as
`greenhouse:hooli`, `jobs`), which also show up in the suggested boards. A record of MyGreenhouse's Applications page
has `kind: "application"`, `status` ("Applied"), `applied` (how long ago, as the page says it: "Last week"), `active` and
`dream`, and is not tracked as a job: the answer's `applications` compares it with jobwatch's own records: `counts`
(`seen`, `same`, `other`, `missing`, `added`, `repeated`), `missing` (each with `company`, `title`, `applied`, `applied_on`:
the day worked out from the page's words, and `approximate`), `other` (tracked under another status, with
`jobwatch_status`), `added` and every `rows`. Nothing is recorded by the read itself.

jobwatch counts the jobs it already tracks and looks for each new one on the company's own board (see
`jobwatch import-list`); that can take many minutes for a long list, longer than a browser waits. So the extension adds
`"background": true` and the answer is the run, at once: `{"run": "...", "state": "running", "stage": "waiting", "done": 0,
"total": 0}`, then asked after with `GET /ext/import-status?run=...` (below). The same records (or a part of them) sent
while their run is going join it. A jobwatch without runs ignores `background` and answers with the result itself, as
this one does without it. The result → the counts overall and per site
(`seen`, `tracked`, `earlier`, `added`, `unplaced`, `coverage` from 0 to 1: tracked over seen, `note`: "Same list as before: nothing new" when most was imported earlier, `by_source`), `summary` (the text
`jobwatch import-list` prints), and `added` and `unplaced`: the jobs, each with `company`, `title`, `location`, `key`
and, for unplaced ones, `why`. No records: `400`.

### `GET /ext/import-status?run=...`

How far a list import is: `{"run", "state": "running" | "done" | "error", "stage": "waiting" | "boards" | "jobs", "done",
"total"}` (`boards`: companies looked for; `jobs`: jobs taken in), with `result` (what `POST /ext/import-list` answers)
once `done`, and `error` in words for `error`. A run this jobwatch doesn't know (it restarted) is an `error` that says to
read the list again.

### `POST /ext/add-applications`

Sent when the person presses **Add N as applied** after reading MyGreenhouse's Applications page (needs `list-mygreenhouse`).
It sends back the `missing` rows the import answered with: `{"applications": [{"company": "Hooli", "title": "Principal
Engineer", "applied": "1 month ago", "applied_on": "2026-11-01", "approximate": true, "portal_status": "Applied",
"link": "https://my.greenhouse.io/applications/31"}]}`. Each is tracked as applied on `applied_on` (a row with none is
skipped: an application with no day would be dated today), with a note that says where it came from and that the day is
approximate, and no reminder. One already tracked is skipped. → `{"added": [{"key", "company", "title"}], "skipped":
[{"company", "title", "why"}]}`. A body that isn't a list of rows: `400`.

### `POST /ext/posting`

Sent when the person opened a company's posting from a LinkedIn job, or presses **Save this posting to jobwatch**.
Nothing is taken from LinkedIn's pages: `linkedin` is the job's address or number only.

```json
{"linkedin": "https://www.linkedin.com/jobs/view/3900000123/", "page_url": "https://jobs.lever.co/globex/aaaa-1111",
 "company": "Globex", "title": "Machine Learning Engineer", "text": "<the company page's visible job text>"}
```

Every field is optional but one of `linkedin`, `indeed`, `page_url` or `company` with `title` is needed. `indeed` is an
Indeed job's key (the `jk` of its address), sent by Read posting (`read-posting.js`) with the page's description as `text`,
and `closed: true` when the site says the posting takes no more applications, with `closed_text` the notice's words
("No longer accepting applications"). The job is then marked closed (a confirmed mark), keeps the text and is not scored;
the same notice on a line of its own in `text` does the same without `closed`. The answer has `closed: true` and
`not_scored: {code, text, said}`, and every open page of jobwatch hears a `read-finished` event when a read ends with no
score coming. The job is
found by its LinkedIn number (its link, or the note saying where it was found) or Indeed key (its link), else by
`page_url`, else by company and title. It is
filled in, keeping its key, status and notes: from `page_url` when that is a posting on a supported board (read as for
a link added by hand), else from `text`. No job found: one is added. → `{"key": "…", "company": "Globex",
"title": "…", "added": false, "has_text": true, "where": "queue", "said": "Filled in from Lever; scoring now"}`;
`where` is the tab of jobwatch's page the job is on. A page jobwatch can't read, sent with no `text`, answers `400`
saying to use **Save this posting to jobwatch** on it.

`only_with_text: true` (new; Fill this application saving a job it doesn't track, to tailor a resume for it): a job
jobwatch would add with no posting text (no `text`, and `page_url` reads no posting) is not added, and the answer is
`400` saying the page and its link show no job description.

`pay` and `posted` (optional, from Read posting on a LinkedIn page) are what the site shows above the description, in
its own words: `"pay": "$150K/yr"` (a figure or a range, a year or an hour) and `"posted": "Reposted 3 days ago"`. For
a job added by hand or from an alert, jobwatch keeps them only where it has no posted pay or date (the date counted back
from now and marked approximate); a board's posting read later replaces both. Words it can't read are ignored.

`auto: true` (new, with feature `auto-read`) marks a read the extension started by itself (auto-read, below). jobwatch
refuses it with `400` unless Settings has Read postings automatically on, saves the text exactly as for a pressed Read
posting, logs "Read <title> at <company> from linkedin.com" (or `indeed.com`) in Activity, and does not start a score
(`scoring: false`): only the usual automatic-scoring rules and caps apply.

### `GET /ext/read-queue?linkedin=<n>&indeed=<n>&limit=<n>`

Sent by auto-read (`auto-reader.js`) before each read. `linkedin` and `indeed` are how many reads the extension has left
today for each site; a site with none gets no job. `limit` is at most 5. → `{"enabled": true, "limits": {"per_day": 25,
"daily_max": 50, "pause_min": 120, "pause_max": 180}, "waiting": 12, "jobs": [{"key": "…", "site":
"linkedin", "url": "https://www.linkedin.com/jobs/view/3900000123/", "title": "…", "company": "…", "kind": "read"}]}`.
jobwatch chooses: jobs that pass the title, place, pay and fit filters Today applies, with no text, not closed, a
duplicate, snoozed or skipped, not tried in the last 3 days, and at a company with no own board it watches, best first.
With the setting off: `enabled: false` and no jobs. The extension clamps `limits` to its own ceilings (25 a site by
default, 50 in all, a pause never under 60 s) whatever this says.

`recheck=1` (new, with feature `auto-recheck`) says the extension knows the `"recheck"` kind (an older one never asks, so it
is never handed one: it would read the page and save its text). A `"recheck"` item is a LinkedIn or Indeed job to open
again, only to see whether it is closed (the daily posting check cannot read those pages). The list is in this order: open
applications to re-check, queued jobs to re-check, jobs to read (queued first, then Today's best), then Today's jobs to
re-check (fit 70 and up first, then the rest, newest first). A job is re-checked at most once in 24 hours (a read of its
posting counts), never when it is verified closed, and a try that could not tell is not repeated until the next day. Reads and
re-checks are one budget: `linkedin` and `indeed` count both, and the extension's caps are the same for both.

### `POST /ext/read-report`

Tells jobwatch what auto-read did, for Activity (and so a job that gave no text is not handed over again at once).
Either `{"outcome": "no_text" | "trouble" | "cancelled", "key": "…", "site": "linkedin", "reason": "…"}` (logged "Couldn't
read <title> at <company> from linkedin.com: <reason>") or `{"event": "paused" | "resumed" | "off" | "on", "reason":
"…"}`; a `paused` with a reason is a stop for the day, logged as worth a look. → `{"ok": true}`; anything else `400`.

A page that says its posting is gone (0.13.6: LinkedIn's "…the job posting has been removed.", Indeed's "We can't find
this page" or a 404), on a read or a re-check: `{"outcome": "gone", "key": "…", "site": "linkedin", "reason": "…",
"gone_text": "the page's words"}`. The first one marks the job closed but not confirmed ("may have closed": off Today and
the read queue, re-checked a day later), a later one confirms it (a queued job or application becomes a
closed-posting notice), and a re-check that finds the posting again clears it. → `{"ok": true, "closed": "checking" |
"confirmed"}`. An older jobwatch answers `400`, which the extension ignores.

A re-check's answer (0.13.4): `{"checked": true, "closed": true | false, "closed_text": "…", "key": "…", "site":
"linkedin"}`. Closed marks the job closed the way Read posting does (confirmed: the site's own page said so; a queued job
or application becomes a closed-posting notice) and open notes the look (not again for 24 hours; a mark seen once is
cleared). Only this answer is sent: no posting text, and nothing is saved or scored. A re-check that could not tell (the
page failed, or showed a sign-in or a security check) is the same body with `kind: "recheck"` and an `outcome` (or no
`closed`): logged "Couldn't re-check …", nothing recorded but today's try. Activity gets one entry a day, "Re-checked N
LinkedIn/Indeed postings: M closed", with the closed ones listed.
