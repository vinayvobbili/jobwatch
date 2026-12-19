# Prep sheets

[← jobwatch guide](README.md)

**Tutorial: interview prep** (1¼ minutes): prep sheets, answers drafted from your stories, a mock interview, a
drill video, finding a story.

https://github.com/user-attachments/assets/25277241-223c-4e11-9917-efef5171d210

Before a recruiter call or an interview, open the application's **Details** and press **Prep sheet** (or run
`jobwatch prep c1`). One page, ready to print, with:
- the stage, next step and your notes;
- each requirement and responsibility in the posting, next to the line on your resume closest to it (the
  resume you sent, if you kept it), or a plain "nothing close" so you can prepare a story or an honest answer;
- skills they ask for that your resume doesn't show, with the fit score's missing must-haves;
- a company brief: what the posting says about the company in its own words, its place and team, your notes
  on the job and who you know there. It's drawn from the posting and your notes only (nothing is looked up
  on the web) and says so;
- pay: the posted range, your target (`pay.target`, a number or a range) and your floor (`pay.floor`), with how each sits against the
  range. The floor is marked private: it is on your own sheet and nowhere else (see below);
- what you sent;
- questions to expect and questions to ask, for a screen or for interviews.

**Questions for this role.** `jobwatch prep c1 --questions` (or **Write questions for this role** on the page)
has the chat's model write the questions this role is likely to bring up from the posting's asks, each probing
one of them. Only the posting goes to the model (no resume, no stories, nothing of yours), and a question with a
number the posting doesn't contain is dropped. They're kept per job and posting text, so opening the sheet again
doesn't call the model, and a changed posting asks afresh. With no model, or nothing usable, the generic screen
or interview questions stand and the sheet says why. `prep.role_questions(cfg, store, key)` returns them for
anything else that wants them (such as a mock interview).

**Ranked questions.** `jobwatch prep c1 --ranked` adds a "Likely questions, ranked" section: technical,
behavioral and why-us questions, most likely first for the stage you are at (a first call leans to why-us and
behavioral, interviews to technical), each marked with the line of the posting it probes. It is written by the
local model only, never Claude, whatever the chat is set to, and from the posting's asks alone, so nothing leaves
your computer (with [`llm.order`](chat.md#one-order-of-ais-llmorder) set, its first step that answers writes them). As with the questions above, a question with a number the posting doesn't contain, a repeat, or one
of no kind is dropped, and the order is the code's, from the model's 1 to 5 likelihood for each. They are kept per
posting, so the next open of the sheet shows them without asking again. To practise them out loud:

```
jobwatch prep c1 --ranked --rehearse        # writes a rehearsal page and, at a terminal, opens it
```

The page is the one `jobwatch rehearse` makes: each question read aloud, a countdown, an optional recording. The
answer side holds only what jobwatch already has, your closest resume line for the ask a question probes, the
posting's own lines about the company for a why-us, or a nudge to pick a story of your own; no model writes your
answers. MCP clients get them from `get_interview_prep(ranked=true)`, as `ranked_questions`.

**Your pay floor stays on your computer.** Set `pay.target` and `pay.floor` (a yearly base, in the posting's
currency) in the watchlist; the target may be a range (`target: 180000-210000`, or `target_max: 210000`), and
the sheet says whether it sits below, inside, across or above the posted range. The sheet shows the floor labelled private. It is never put in a prompt for Claude:
with `chat.backend: claude` the posted range and your target may go in the questions prompt, the floor is left
out, and the sheet says so. The on-device model may see it. `get_interview_prep` over MCP leaves it out too
(`pay.floor_withheld`), since the client may be a cloud assistant.

**Open as page** (or `jobwatch prep c1 --open`) shows it as a standalone HTML page that prints cleanly on Letter
paper; `--format html -o prep.html` saves that page, and the default `--format md` prints Markdown.

Nothing on it is written for you: it quotes the posting and your resume. For an application you added by hand,
jobwatch looks for the posting on your watched boards by the requisition id in its title (`R0123456`,
`REQ-4711`, `Job 20769`), so a Workday posting fetched later fills in the sheet.

## Drafted answers from your stories

`jobwatch prep c1 --draft` adds the one part that is written for you, and only from what you've written
yourself: 6 to 10 questions this role is likely to bring up, each with the requirement it probes, and an
answer outline built from your stories and your resume, naming the stories it used. A question none of them
answers says "no story yet", with one honest line: what's closest, and how you'd ramp up.

Your stories are a YAML file you write once and point the watchlist at (`stories: ~/Documents/stories.yaml`).
Each is a project you'd talk about on a call:

```yaml
- id: alert-dedupe                    # what answers cite it by
  title: Cut duplicate on-call alerts
  did: Built a Python service that groups alerts about the same incident before they page anyone.
  hard: The teams named the same hosts three different ways.
  result: Pages per week went from 120 to 35 in two months.
  skills: [Python, Kafka]             # optional
  avoid: [the vendor's name]          # optional: details you're not sure of, or don't want said
```

[examples/stories.yaml](../../examples/stories.yaml) has a few more, made up. You don't have to write them by hand:
[Find a story](#find-a-story) interviews you and adds one for you. After editing it by hand, `jobwatch stories`
checks it and lists what's there. A mistake in the file (a missing
`result`, two stories with the same id) is reported with the story and what to fix.

The model is told never to invent experience, numbers, employers or credentials, and its answer is checked
anyway before it reaches the sheet:
- an answer citing a story you don't have is dropped;
- a point with a number that's in neither the stories it cites nor your resume is dropped (a number is what
  you'd repeat word for word, so it isn't just flagged);
- a point that says one of a story's `avoid` details is dropped too;
- an answer left with no story becomes "no story yet";
- it's cut to length, and a reply that isn't the JSON asked for gives no drafts.
The sheet says what was taken out. With no model, an error or nothing usable, it keeps the usual questions:
prep never fails because the model did.

It uses the chat's model (`chat.backend`): `local` keeps everything on your computer; with `claude` the
posting, your resume and your stories go to Anthropic. A draft takes a while, so it's kept in the state file
and opening the sheet again reads it; a change to the posting, resume, stories, stage, model or instructions
drafts afresh. Its instructions are the `prep_answers` prompt: edit it under Settings → Prompts or with
`jobwatch prompts edit prep_answers` (keep `{context}`, where the posting, resume and stories go); `prep.max_tokens` (4000) is the longest draft. MCP clients ask for it with
`get_interview_prep`'s `draft_answers`, and for role questions `role_questions`; the sheet it returns has
`brief`, `pay` and `role_questions` as fields of their own.

## Cue sheet

`jobwatch prep c1 --cues` makes a one-page, large-print sheet to keep beside a notebook and pen during the
interview. Each line is a likely question, **one bold cue word** (write it down when they ask: it tells you where
you are) and a short label for the story of yours to tell. There is no story text, no numbers and no script on
it, just the prompts. Lines are grouped under bold capital headings: TELL ME ABOUT A TIME, TECHNICAL QUESTIONS, WHY
US and THE BASICS (pay, location, authorization, timeline), in the order the stage leans to. A question none of your
stories fits shows only the question and its cue word.

```
TECHNICAL QUESTIONS
- Walk me through a Kubernetes outage you ran.  >>  KUBERNETES  (Moved services onto Kubernetes)
- How would you design a detection pipeline for cloud workloads?  >>  DETECTION
TELL ME ABOUT A TIME
- Tell me about a time you disagreed with a product team.  >>  DISAGREEMENT  (Started a design review)
```

It is worked out by rules, on this computer, with no model, so nothing of yours goes anywhere:
- **Questions** are the prep sheet's: the ranked ones when there are any (`jobwatch prep c1 --ranked --cues` writes
  them with the local model first), otherwise the drafted or role questions, otherwise the usual ones.
- **Cue word**: for a "tell me about a time" question, its theme (DISAGREEMENT, FAILURE, AMBIGUITY, MENTORING and
  so on); for a technical one, the noun it leans on most, such as a technology or the thing the posting's line
  names (KUBERNETES, PIPELINE); the basics have a word each (PAY, LOCATION).
- **Story**: the story in your story file that names the question's topic in its `skills`, or shares the most words
  with it, shown by its title cut to a few words. Tag a story's `skills` with a theme (`conflict`, `mentoring`,
  `ambiguity`) to have it answer that kind of question. A story that a drafted answer cites is used as it is.

The sheet is written as `cues-<job>.html` in this folder (`-o FILE` names it) and, when Chrome, Chromium or Edge is
installed (or `JOBWATCH_BROWSER` points at one), as a PDF beside it. `--open` shows it. Print the PDF, or the page
from the browser: it is set up for US Letter. The type starts at 18 pt in one column and steps down (then two
columns, down to 12 pt) to the largest size that prints on exactly one page, checked by printing it; no line is ever
dropped. If it cannot fit even at 12 pt, the command says so and exits non-zero rather than running to a second
page: trim the questions and run it again. With no browser the fit is only estimated, and the command says so.

## Mock interview

`jobwatch ask --job c1 --mock` (or **Mock interview** at the top of the prep sheet in `jobwatch ui`) practises
the call one question at a time. The questions come from the prep sheet: one for each requirement and
responsibility in the posting first, then the usual ones for the stage (and the drafted ones, when you've
drafted them). Type your answer, or `skip`, `repeat` or `quit`; a summary closes the session.

Each answer gets short feedback from the chat's model: what landed, what's missing against the posting's asks,
and a tightened version. The model is told to use only facts from your answer, your stories and your resume,
never to invent experience, numbers, employers or tools, and to write "[add a real example of X]" where
something is missing. The code checks the numbers too: a tightened answer with one that's in none of those isn't
offered, and neither is one that says a story's `avoid` detail you didn't say yourself. Saving it is your call (`y/N`, or **Save to the prep sheet**): saved answers are kept with the job's
package, one per question, and show on its prep sheet under **Practised answers**, and in MCP's
`get_interview_prep` as `practised`. It runs on the chat's backend like the rest (`local` stays on your
computer; with `claude` the posting, your resume and your stories go to Anthropic); with none available it says
what to install, before asking anything.

## Drill video

`jobwatch prep c1 --drill drill.mp4` turns the prep sheet into a video to rehearse with. Each question is asked in
one voice, then the screen says **Answer out loud** and holds for 75 seconds (`--pause 60` to change it), then
a second voice reads the answer while its full text is on screen, a page at a time for a long one, so you can
read along as you hear it. `--no-pause` drops the hold, for a quick review.

The answers are only ones the sheet already has: practised answers from mock interviews, then drafted outlines
told with the stories they cite (so run `--draft` first, or practise with `--mock`). A question with no answer is
left out, never filled in. The key can also be a prep sheet you wrote yourself, as HTML: every table with a
"Question" column and an "Answer" column gives one question a row, and so does every question heading
(`<h3 class="q">`) with a "say" block under it (`<div class="say">`), its paragraphs read as one answer. Text in
`class="muted"` (sources, asides) isn't spoken, nor is a paragraph with a `class="fill"` blank you haven't filled
in. Coaching notes are shown with the answer (on its last slide, and on the rehearse page) and never spoken: a
follow-up line like `If they push: "…"`, an aside such as `Then stop and let them lead.` or `Keep in mind: …`, and
an instruction written after a quoted answer's closing quote (`"…" Do not claim X.`):

```
jobwatch prep ~/prep/acme-sheet.html --drill ~/prep/acme-drill.mp4 --no-pause
```

A sheet often asks one thing two ways with the same answer. Before rendering, the drill puts such questions together:
the first, then **or asked as** the others, then the answer once. Answers count as one when they are the same or
near-copies (one inside the other, a sentence split or lightly reworded); a different figure or a "not" keeps
sentences apart, and when one answer has a single sentence the other lacks, that sentence is kept. It prints what it
put together, about how much shorter the video is, and the sentences to check. `--club-judge` also asks the local
model server on your computer (never an online one) about answers told again in quite other words; `--no-club` reads
every answer in full.

To practise out loud a few times instead of watching, `jobwatch rehearse ~/prep/acme-sheet.html` writes
`acme-sheet-rehearse.html` next to the sheet (same cards as the drill) and opens it. One question at a time is read
aloud by a voice of your browser's that runs on your computer, never an online one (the page says so when there is
none; you can turn reading off), then a countdown (90 seconds, changeable) to answer it out loud, with an optional
**Record me** that plays your answer back and keeps it in memory only. **Show the answer**
gives the sheet's answer as a few short key points to say in your own words (a toggle shows it in full). Rate each
card Smooth, OK or Shaky: shaky ones come back a few cards later, and Round 2 goes through the ones still shaky.
Space starts and stops, 1/2/3 rate, the right arrow moves on. An interviewer sits centered above the question, like a video call, so it feels
like the real thing: an original character drawn for jobwatch, who asks, listens while you answer and nods when
you're done. The **Mood** chips pick who: Stern (Director Imara Vale, the default), Jovial, Warm, Skeptical or Calm,
each with their own face and lines. **Show the interviewer** hides them (a plain line says what they're doing
instead), and the page remembers both. Each question is spoken in a natural voice that matches the interviewer's
gender: the page is built with a clip per question from the same local Kokoro voices the drill videos use (needs
`slidecast[mlx]` and ffmpeg; `--browser-voice` skips it), and without a clip the browser's own local voice of that
gender says it. A sheet's interviewer file takes `"gender": "male"` or `"female"`. It is one local file with no server, and nothing is
sent anywhere (it does not use the browser's speech recognition, which is a cloud service). The page opens only
when you run the command at a terminal; from an agent, a script or a pipe it is written quietly, and `--open`
opens it anyway. `--no-open` writes it without opening it even at a terminal, `-o PATH` says where.

To rehearse with the person you will actually meet, put a file named `acme-sheet.interviewer.json` next to the sheet:
`{"name": "Dana Whitfield", "role": "VP Operations", "voice": "Plain words, outcomes first.", "portrait":
"dana.png", "lines": {"asking": "...", "listening": "...", "nodding": "..."}}`. Only `name` and `portrait` (a WebP,
PNG or JPEG beside the file) are required. The page then shows that one interviewer, with that portrait in every
state and the line for each state under the usual chip, and the Mood chips are hidden, since there is no mood to
pick. Without the file the five characters stay as they are. If your watchlist names a folder of your own helper
scripts (`prep: {scripts: ~/Documents/prep-scripts}`) and it has `round_links.py`, `jobwatch rehearse` runs it on the
sheet afterwards, so the sheet's links to its rehearse page stay current; its `say_rules.py`, `say_scoped.py` and
`drill_pace.py` set the natural voice's pronunciations and pace. Nothing that only sits beside a sheet is ever run, so
a prep folder you downloaded can't run code of its own.

**Say it** (or M) records you answering out loud and shows how it sounded, so the answer flows instead of being
recited. It needs `jobwatch ui` running: the recording goes to it (at `http://jobwatch.localhost:8765`, or the
address `--ui URL` gives) and from it only to your speech-to-text endpoint, and neither keeps it. The feedback is
counted in code, with no model reading it: words a minute (110 to 180 sounds natural), filler words (um, uh, like,
you know, sort of, basically), the length against 60 to 90 seconds for a story, whether the first sentence is a
headline (short, and it says the point), which key terms of the sheet's answer you said or missed, and pauses of
2 seconds or more when the transcription has timestamps. What you said shows beside the sheet's answer, and each
try's numbers stay in your browser, so a card shows the trend across tries. If jobwatch ui or the speech server
isn't running, the button says which to start before you speak.

Opened from jobwatch's page (the Interviews tab, or a sheet's link), a rehearse page moves to an address of its own,
`http://jobwatch-rehearse.localhost:8765/prep/<secret>/...`, so the microphone and your ratings work there (old links
to it on jobwatch.localhost forward there). A sheet on jobwatch.localhost is sandboxed, which keeps its scripts away
from jobwatch's page but also leaves it no microphone and no storage. The rehearse address answers nothing but the
rehearse pages jobwatch built and their Say it calls: never jobwatch's page, its API or a sheet's saving. It doesn't
serve the file as it is: jobwatch reads the questions, answers, clips and interviewer back from it, checks them, and
fills its own page with them, so only jobwatch's script runs there. A page that doesn't read back that way (written or
changed by hand) stays sandboxed on jobwatch.localhost; build it again with `jobwatch rehearse`. Every rehearse page
shares that address, so once you allow the microphone there, Chrome allows it for each of them. Opened as a file, a
page works as before.

The endpoint is any OpenAI-style `/v1/audio/transcriptions` (the same one the voice mock interview uses). By
default it is the local model server's (`LOCAL_LLM_URL`, or `LOCAL_STT_URL` for the endpoint itself); set it in the
watchlist to name another:

```yaml
speech:
  url: http://127.0.0.1:8010/v1/audio/transcriptions
```

The drill video needs `pip install 'jobwatch[video]'`, which brings [slidecast](https://pypi.org/project/slidecast/) with
Kokoro voices that run on your Mac (Apple Silicon), and a browser to draw the slides (Chrome, or slidecast's
Playwright extra). Nothing is sent anywhere. The first run fetches the voice model and a small English language
model once.

## Edit a sheet in the browser

A sheet you wrote (`prep.sheets` in the watchlist) opens from the Interviews tab with its own page. If it loads the
`player.js` and `theme.css` that sit beside it, the bar at the top right gets an **Edit** pill, only when the sheet
is opened through `jobwatch ui` (a sheet opened from a file has no server to save to). Edit makes the text in table
cells, list items and paragraphs editable (Enter is a line break, Cmd+B and Cmd+I work, a paste is plain text); tables,
rows, headings, the header line, the video and the bar stay as they are. A changed cell gets a faint highlight.
**Save** writes the changes, **Cancel** (or Escape) throws them away, and leaving the page with unsaved edits asks first.

Save sends only the changed elements, each by its place among the sheet's `td`, `li` and `p` elements in document
order (the page can't send what it shows, since `player.js` adds to it), and jobwatch changes those elements in the
file. Only inline formatting is kept (`b`, `i`, `em`, `strong`, `br`, `code`, `span` with a class, and `a` with an
http, https or mailto link); scripts, event handlers, styles and every other tag are stripped. The old file is kept as
`<name>.html.bak` (one version back), and a save is refused if the file no longer says what the page loaded.

After a save:

- the sheet's `-rehearse.html` page is built again, if it has one;
- `prep_blocks.py --check` runs when the folder your watchlist names as `prep.scripts` has it, and anything it finds shows on the page as a toast; it never blocks the save;
- if the sheet has a `-drill.mp4`, a new one is rendered in the background: one at a time at `nice -n 15`, starting
  20 seconds after the last save, so a run of edits becomes one render (a save during a render queues one more). It is
  written beside the old video and replaces it when done, and slidecast reuses the clips of the cards that didn't change.
  Set slidecast's cache cap for these renders (a launchd-run `jobwatch ui` doesn't read your shell's variables):

  ```yaml
  prep:
    sheets: ~/prep
    cache_max: 15G      # passed to the render as SLIDECAST_CACHE_MAX; unset: slidecast's own default
  ```

- the save and each render show on the Activity tab under **Prep sheets**, and a render that didn't finish says so.

A sheet's page runs its scripts in a sandbox with no access to jobwatch's own page, and is trusted with the secret in its
address (the same one that lets it be read), not the page's token.

## Find a story

A prep sheet shows where you're thin: an ask with nothing close on your resume, a drafted question with "no story
yet". Often there is a story; you just haven't remembered it. **Find a story** (at the top of the prep sheet, or
beside any of those lines) has the chat's model interview you about one of them, and writes what you tell it up
as a story for your story file. From the command line: `jobwatch ask --job c1 --story` lists the gaps to pick
from, or name your own (`jobwatch ask --job c1 --story "running a migration"`).

It asks one question at a time, starting broad: have you done anything like it, even partly, as a participant,
long ago? When you don't remember the details, it may offer what usually happens in a case like yours, under
**Common patterns, not your case**, for you to confirm or not. It's told never to present one as what you did,
to keep your real role (taking part isn't leading, a prototype isn't production), and to leave out what's
unsafe to say aloud: internal system names, people's names, the country of the people involved. With nothing
close, it says so and suggests one honest line instead.

When it has what you did, the hard part and how it ended (or you press **Write it up**), it proposes the story.
The code checks it before you see it: one with a number you never typed isn't offered, and neither is one that
says a detail it listed under `avoid`. You then check every line in the card, edit any of it, and press **Save
to my stories** (`y` on the command line). Nothing is saved before that. It's added to the end of your story file
with comments and the rest left as they were (the old file is kept as `.bak`); with no `stories:` set, it starts
`stories.yaml` beside the watchlist and names it there. Drafted answers and mock interviews use it from then on.

It runs on the chat's backend like the rest: `local` stays on your computer; with `claude` the posting, your
resume, your stories and what you type go to Anthropic. An assistant connected over MCP can run the same
interview itself: `get_interview_prep` returns `story_gaps`, and `save_story` keeps what you confirm.
