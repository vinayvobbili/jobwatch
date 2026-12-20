# Fit scores

[← jobwatch guide](README.md)

The fit score is how well *you* match a posting, from your resume. A different score, the **resume score** (a small
"Resume 87" badge beside it on a card), is how the resume tailored for one job reads against that posting; see
[The resume score](applying.md#the-resume-score).

**Tutorial: where the AI runs** (1¼ minutes): the Claude API, Antigravity or this Mac; the fallback chain; what
leaves your computer.

https://github.com/user-attachments/assets/db201362-1e47-4c32-8319-a05973984112

Keyword relevance is fast and explainable, but it can't tell "uses Kubernetes" from "5+ years running
Kubernetes in production". With `resume:` set and `scoring.top` (or `--score N`), the most relevant new
jobs are scored with [shortlist-ai](https://github.com/vinayvobbili/shortlist-ai):

1. It turns the posting into must-have and nice-to-have requirements.
2. It judges each requirement against your resume, with quotes it checks against the resume text.
3. It lists the must-haves the resume doesn't show.

Each job is scored once. jobwatch never scores a job again on its own, since every score made again costs
again: after a fallback stood in, after you switch models, or after you edit your resume, the score stays,
saying who made it, until you ask. The local backend takes a minute or two per job, so keep `top` small. On the
page, a tag under each score names the model and where it ran: "Sonnet 5.5 · API", "Sonnet 5.5 · agy",
"Gemini 3.8 Flash · agy", "Qwen3.5-9B · local". A score made under an older resume keeps showing, with a small
amber clock on its ring ([more below](#a-new-resume-and-the-scores-you-already-have)).

**A score is relative, not absolute.** The AI models run generous, so several jobs can score 90 to 100 and the number
alone can't rank the top. What counts is the order. When two jobs have the same score, jobwatch puts first the one
with more must-haves met, then the one whose posted pay reaches your pay floor and target, then the one with people
you know, then the newer posting (Today, the digest, `jobwatch digest` and `get_digest` all follow it). A small
**Top 4%** chip under the ring says where the score stands among your own scored, open jobs; it shows only for the top
quarter and only once about twenty jobs are scored. The score itself is never changed.

To score a job again, hover its score and press the small ↻ button: a dialog lists the models it can be scored
with (your scoring chain first, then agy's other models, Claude's and this Mac's), each saying where it runs
("Sonnet 5.5 · Claude API" is not "Sonnet 5.5 · agy": the second runs on agy's quota) and what it costs. A model
that can't score now says why on its row and can't be picked: its quota pool is paused until a time, or a dated
Claude credit step has reached its daily or total cap.

The job is scored in the background with the one you pick, and no other: you chose it, so if it fails, the job
is never handed to the next step of your chain. The dialog stays open on the loading panel, naming the model and
counting the seconds; you can close it and the run goes on (the ↻ button opens it again on the run). Each call to
the model gets up to 120 seconds and one retry. When it's done, the new score takes the old one's place on the page
(the page hears it from jobwatch over Server-Sent Events, `/events`). When it fails, the dialog says why in plain
words, such as "Sonnet 5.5 · Claude API failed: no answer within 120 s (timed out). Try again, or pick another
model", and the score the job had stays. Activity has a row for it with the reason. A Claude pick that is a dated
credit step counts toward that step's caps, as it does when it scores first. `jobwatch score --rescore` does it
for many jobs at once.

A score made by a fallback (the background scorer, when a step before it couldn't) says so: Details shows "Gemini
3.8 Flash · agy stood in. The scorer before it couldn't: …" under the score, muted, with an × to put it away, and
the Activity row for it has the reason too. Every call for a job goes to the model scoring it, the "N+ years"
check included: shortlist-ai asks that model which of your roles count toward the years a posting asks for.

While `jobwatch ui` runs, it scores every matching job in the background, one at a time: the jobs you've
queued first (they're the ones you're about to apply to), then Today's, most relevant first. It runs when
the page starts, after each "Check for new jobs", when you queue a job, and after you add a new resume. Today shows
how many are left, and a button brings in the new scores when you're ready (the cards don't move on their
own). The local model server queues a chat reply or a "Score" click with the background scoring. It's on by default
with `scoring.backend: local`. With `claude` every score is a paid API call, so turn it on with
`scoring.auto: true`. `jobwatch score [--limit N]` does the same in the terminal.

The page is meant to sit close to idle. With nothing left to score it runs no scoring thread. The local model
(several GB) lives in the shared local model server, not in jobwatch: the server loads it when a request comes
and unloads it when idle (`scoring.unload_after` is ignored now). A long line of jobs is scored in batches:
`scoring.batch` jobs in a row (default 10; 0 for no rests), then a rest of `scoring.rest` minutes (default 10)
before the next batch; a new check for jobs or resume starts the next batch at once. `jobwatch service install`
runs the page at a lower priority (nice 10, low-priority disk), so scoring stays out of your way; run it again
to apply that to a service installed earlier.

A job the scorer failed on (no reply, a bad answer) isn't tried again for 3 days, so a down model doesn't make
every pass start with the same failures; that is remembered across restarts, and a change to the resume, the
prompts or the model tries it at once. Its card shows the error.

A card with no score says why: in line to score (and where), no posting text, the same role scored before
this posting came in, or a failure. A job from an alert email may have only its title: "Add the posting"
takes a link to the company's posting (read when it's on a board jobwatch reads) or the pasted text, and so
does `jobwatch mark <key> --url <link>`. `jobwatch unscored` lists them all.

Nobody has to press anything for a job whose link jobwatch can read: every check reads the posting text of Today's and
queued jobs that have none (a board that refused a read, text `jobwatch prune` dropped, a title the watchlist didn't
want when it was listed), queued ones first and then the newest, and the scorer takes them newest first. The one-time
catch-up for a backlog is `jobwatch text-fetch` (a dry run that prints counts) and then `jobwatch text-fetch --apply`;
`jobwatch text-cover` counts Today's candidates by source: how many lack text, a score or a recent look. LinkedIn and
Indeed pages are never read here. For an alert job at a company whose board is watched, a model picks the company's
posting from the ones kept there when the title rules can't (see Reading postings by itself).

A job from a watched board can have no text too: a VC fund's portfolio board lists a job with its link alone. Such a
job's link is the board's and never changes, so its card offers only what can work. When the board's link is the
company's own posting, **Read posting** reads it in one press (and **Paste the text instead** is beside it). When
that link only lists the job (the fund's own page, an aggregator), **Read posting** opens a box labelled "Link to the
company's own posting (only used to read the text)", next to a box to paste the text. Either way the text is saved
as the job's, its pay, places and posted day fill in, and the job is scored; the card says "Saved: now scoring", and
"Read 4,100 characters from globex.example; the job's link stays the board's" says where it came from. A page that
carries the job as standard JobPosting markup (most careers pages do) can be read, where its robots.txt allows it. If
a page can't be read, the reason stays under the form (with the company and title, never an internal key) until your
next try: paste the text instead. The same Read posting button is on every card whose job has a link and no text:
Today, Queue, a company's page, Applications and Details.

Why an alert job has no text: the email carries a title, company and place (sometimes pay), and LinkedIn and
Indeed show a posting only to a signed-in browser, so jobwatch can't fetch it. `jobwatch fill-text` fills what
it can without you: from the company's own board, then the job's own link. For a LinkedIn or Indeed link, the
card says so and has a **Read posting** button: it opens the job in a new tab of your own browser and the
jobwatch extension copies the posting's text to jobwatch and closes the tab (you must be signed in there). With
the newest extension the tab opens behind this one and only the card changes; with an older one the tab opens in
front, and jobwatch says once to update or reload the extension. To have the extension do this for you, slowly and a few
a day, see [Reading postings by itself](reading-postings.md) (off until you turn it on; read its risk note first).
`jobwatch fill-text --open` lists those links, and `jobwatch fill-text --set KEY --page-text FILE` saves the text
of a page you or an assistant read in the browser (the description is cut out of the page; a sign-in wall or a
captcha is refused).

Each score keeps its reasons: every requirement, its verdict (met, partly, missing) and the resume's words
behind it. They're under "Why this score" in a job's details, at the end of `jobwatch show <key>`, and in
the MCP `get_job` result. Scores saved before jobwatch kept these have only the summary.

### An example

A made-up digest entry, as `jobwatch run` prints it:

```
# jobwatch digest

Top 2 of 9 matching job(s). Filtered out: 14 by location, 31 by title.
Scored 2 with shortlist-ai.

### [Senior Platform Engineer](https://jobs.lever.co/initech/7f3a1c)
Initech; Remote (US) · $140K–$170K · posted 1d ago
**Fit 78/100**, must-haves 4/6 (scored by Qwen3.5-9B · local). Gaps: Observability (metrics, tracing); Led an on-call rotation
Source: Initech's Lever board
`lever:initech:7f3a1c`
```

The card behind that score, from `jobwatch show lever:initech:7f3a1c`, with the resume's own words per verdict:

```
Fit 78/100, must-haves 4/6 (scored by Qwen3.5-9B · local)
  met     [must] 5+ years running Kubernetes in production  "Ran 40-node Kubernetes clusters for 6 years at Globex"
  met     [must] Terraform or similar infrastructure as code  "Wrote the Terraform modules behind 120 services"
  met     [must] Python for tooling and automation  "Python: CLI tools, CI pipelines, internal APIs"
  partly  [must] Observability (metrics, tracing)  "Set up Prometheus dashboards for the payments team"
  met     [must] Incident response  "Cut mean time to recover from 90 to 25 minutes"
  missing [must] Led an on-call rotation
  met     [nice] Postgres operations  "Tuned Postgres replicas serving 5K queries per second"
```

`filters.min_fit` (the Fit slider in Today's Filters dialog, and in Settings next to how many picks Today shows)
hides jobs scored below it, counted as "fit" in the hidden roles. Jobs not scored yet still show, since
scoring catches up in the background.

Each score says which model made it (on the ring's tooltip, and in `jobwatch show <key>`). `jobwatch score
--backend claude --model claude-sonnet-5-5` scores with another backend or model for that run only, the
watchlist keeping its own; its scores sit next to the others, so check first that the two grade alike:
`jobwatch score --compare 10 --backend claude` scores 10 already-scored jobs again, from the lowest score to
the highest, and shows each old and new score, the mean difference and which ones land on the other side of
`min_fit`. It saves nothing. With Claude every score is a paid API call.

`scoring.backend: agy` scores with Google's Antigravity CLI (`agy`) on your own subscription login: no API key,
text only, about 35 seconds a call, so up to three run at once. `scoring.model` picks its model (an id from
`agy models`; default `claude-sonnet-5-5-medium`). Each call runs sandboxed in an empty temporary directory, and
it uses your subscription's quota. `agy` can't run the chat, which stays on `claude` or `local`
(`chat.backend`).

### Which local model to run

`scoring.backend: local` talks to any OpenAI-compatible server at `http://127.0.0.1:8010/v1` (or `LOCAL_LLM_URL`):
`vllm-mlx serve`, `mlx_lm.server`, LM Studio, or Ollama (at `http://127.0.0.1:11434/v1`, with `scoring.model`
set to the tag). The page's "On this Mac" card (Settings › Where the AI runs, and onboarding) reads this
computer's memory and suggests one from this table, with the command that serves it. Only the 16 GB row was
tested; the others are suggested, sized by memory.

| Memory | Mac with Apple Silicon (MLX, runs on the GPU via Metal) | Windows, Linux or Intel Mac (Ollama) | Also good: Gemma 4 (MLX first, then Ollama) |
|---|---|---|---|
| 8 GB | Qwen3.5-4B, 4-bit: [`Qwen3.5-4B-MLX-4bit`](https://huggingface.co/mlx-community/Qwen3.5-4B-MLX-4bit) | [`qwen3.5:4b-q4_K_M`](https://ollama.com/library/qwen3.5:4b-q4_K_M) | E2B: [`gemma-4-e2b-it-4bit`](https://huggingface.co/mlx-community/gemma-4-e2b-it-4bit); [`gemma4:e2b-it-q4_K_M`](https://ollama.com/library/gemma4:e2b-it-q4_K_M) |
| 16 GB (tested) | Qwen3.5-9B, 4-bit: [`Qwen3.5-9B-MLX-4bit`](https://huggingface.co/mlx-community/Qwen3.5-9B-MLX-4bit) | [`qwen3.5:9b-q4_K_M`](https://ollama.com/library/qwen3.5:9b-q4_K_M) | 12B, tested: most accurate (29/29 vs 28/29), about 50% slower, +1.7 GB: [`gemma-4-12B-it-4bit`](https://huggingface.co/mlx-community/gemma-4-12B-it-4bit); [`gemma4:12b-it-q4_K_M`](https://ollama.com/library/gemma4:12b-it-q4_K_M) |
| 24-32 GB | Qwen3.8-27B, 4-bit: [`Qwen3.8-27B-4bit`](https://huggingface.co/mlx-community/Qwen3.8-27B-4bit) | [`qwen3.8:27b-q4_K_M`](https://ollama.com/library/qwen3.8:27b-q4_K_M) | 26B-A4B: [`gemma-4-26b-a4b-it-4bit`](https://huggingface.co/mlx-community/gemma-4-26b-a4b-it-4bit); [`gemma4:26b-a4b-it-q4_K_M`](https://ollama.com/library/gemma4:26b-a4b-it-q4_K_M) |
| 48 GB and up | Qwen3.6-35B-A3B, 4-bit: [`Qwen3.6-35B-A3B-4bit`](https://huggingface.co/mlx-community/Qwen3.6-35B-A3B-4bit); 8-bit with 64 GB or more: [`Qwen3.6-35B-A3B-8bit`](https://huggingface.co/mlx-community/Qwen3.6-35B-A3B-8bit) | [`qwen3.6:35b-a3b-q4_K_M`](https://ollama.com/library/qwen3.6:35b-a3b-q4_K_M); 8-bit: [`qwen3.6:35b-a3b-q8_0`](https://ollama.com/library/qwen3.6:35b-a3b-q8_0) | 31B: [`gemma-4-31b-it-4bit`](https://huggingface.co/mlx-community/gemma-4-31b-it-4bit); [`gemma4:31b-it-q4_K_M`](https://ollama.com/library/gemma4:31b-it-q4_K_M) |

On computers with 48 GB or more, 35B-A3B-style models (about 3B active parameters) are the fastest choice.

On an Apple Silicon Mac, use MLX: it's built for Apple's chips and runs faster than Ollama there. Ollama is for
computers MLX doesn't run on.

On Apple Silicon, serve a row with `vllm-mlx serve mlx-community/<repo> --port 8010`; elsewhere,
`ollama pull <tag>`. That is the same command for a Gemma 4 repo: vllm-mlx recognizes a gemma-4 name, loads it
through mlx-vlm (which it installs) and serves it text and all on the same port. The 8 GB row's Gemma is E2B, not
E4B, because E4B's 5.2 GB of weights would crowd an 8 GB computer. The 16 GB row was compared on a 16 GB Apple Silicon Mac against a 6-bit build of the same
model and Gemma 4 12B (4-bit) on 29 expected requirement verdicts: 28, 27 and 29 agreed, at 27, 36 and 42
seconds a call and 7.5, 9.7 and 9.2 GB. The gap was within noise, so the faster and smaller 4-bit Qwen stays the suggestion, and Gemma 4 12B
(the most accurate, about 50% slower, 1.7 GB more) is the "also good" for that row.
The page only notes when a model you already set is larger than the suggestion for your memory.

To score with Claude and keep other backends for when it can't, set `scoring.fallback: local`, or a list tried
in order, `scoring.fallback: [agy, local]` (Claude, then agy, then the local model; `scoring.agy_model` is the
model agy uses as a fallback). Without a key, out of credit, out of quota or with the API down, the next
backend scores the job, and a backend that fails moves it on to the one after. The score says so ("fallback",
and which model made it) and stays: it's scored again only when you ask (the ↻ button, or `jobwatch score
--rescore`). `scoring.daily: 40` caps the jobs the page scores with the main backend a day; past it the
fallback scores them (or, with no fallback, they wait for tomorrow). The cap holds back background scoring
only: `jobwatch score` scores what you ask, and counts it. `scoring.per_company: 25` caps the jobs the page
scores from one company a day, so one big board can't fill the line; the company's other jobs say so
("hit today's cap"), wait for tomorrow, and score at once when you press Score (0, the default, sets no cap;
Settings has it too). After switching backend or model, `jobwatch score
--rescore 50` scores Today's and queued jobs again, best first, where another model made the score (or you marked
it stale, below) and it's at least 50.

A fallback entry can name its model, so one backend is tried on another model first. agy keeps a separate
quota per model family, so when its Claude models run out its Gemini ones still answer:

```yaml
scoring:
  backend: agy
  model: claude-sonnet-5-5-medium
  daily: 150                                       # then Flash, keeping Sonnet's quota for other work
  fallback: [agy:gemini-3.8-flash-medium, local]   # agy's Gemini, then this Mac
```

### Any OpenAI-compatible API (a free cloud tier, say)

`scoring.providers` defines an API by name; the name is then a backend in `scoring.fallback` entries (and
`scoring.backend`), always with its model, `name:model`. One block works for any hosted API that speaks the
OpenAI chat-completions protocol (a free cloud tier, Google's Gemini OpenAI-compatible endpoint, Groq):

```yaml
scoring:
  providers:
    acme:
      url: https://api.example.com/v1     # the API's base: jobwatch adds /chat/completions
      keychain: jobwatch-acme             # macOS keychain item with its key (default: jobwatch-<name>)
      # workers: 2                        # calls at once; free tiers allow few
      # response_format: json_schema      # json_object or none, if the API rejects strict schemas
      # account_url: https://example.com/account   # shown as an "Account" link on the provider's card in Settings
  backend: claude
  fallback: [acme:some-model-id, local]   # the model id as the provider lists it
```

Put the key in the keychain with `security add-generic-password -s jobwatch-acme -a "$USER" -w` (it asks for the
key; `ACME_API_KEY` in the environment works too and is read first). It is sent as `Authorization: Bearer <key>`
and never printed or logged. A 429 or quota error, a 5xx, or a refused key pauses that step (10 minutes for a
5xx, otherwise until its reset or an hour) and the next entry scores; an empty or unreadable answer is a failed
score, not a score. The postings and your resume go to that provider.

`jobwatch scorers` lists each step of the chain, active or paused (until when, why, and whether a run or you set
it), without a page or a model call. Hold a step you know is out, such as agy's Sonnet until its weekly reset, so
no batch of jobs fails against it first: `jobwatch scorers --pause agy:claude-sonnet-5-5-high --until "2026-12-01
22:00" --reason "weekly quota"` (your local time); the chain skips it like one a run found out of quota.
`jobwatch scorers --resume STEP` ends the pause. With `llm.order`, jobwatch also notices when every cloud model is
out and asks again daily or when you say ([When cloud credits run out](chat.md#when-cloud-credits-run-out)).

A run pauses a whole quota pool, not one step, since the steps on one account run out together: `claude_api`
(Claude's API, also paused by the credit's daily cap until midnight Eastern and by its total cap until you resume
it), `agy_claude_gpt` (agy's Claude and GPT models), `agy_gemini` (agy's Gemini models), `local`, and a provider's
own. `jobwatch scorers` lists them first as flags (available: yes, or no and back at when, and why), Settings shows
them as green or amber dots, and `--pause --pool agy_gemini --until ...` or `--resume --pool agy_gemini` hold or
free one by hand. A pause ends on the clock at the time the error named (an hour when it named none), even across a
restart; a step that scores clears its pool's pause.

To test one on jobs you have already scored, without saving anything:

```
jobwatch score --compare 20 --backend acme --model some-model-id
```

Or set it up in Settings, with no file editing and no shell: **Settings → AI & fit scores → Cloud providers**.
Pick a preset (OpenRouter, Groq, Google AI Studio, Vercel AI Gateway, or Custom for any other OpenAI-compatible API) to fill in the base URL, name it, paste the key
(it goes to the macOS keychain item `jobwatch-<name>` and is never shown again; the Vercel preset uses the item
`vercel-ai-gateway`, which shortlist-ai's `--backend vercel` reads too), pick a model from the list the API
gives (or type its id), press **Test** (OK, auth failed or rate limited), then **Add to chain** and Save. The step
appears in the chain above, where ← → reorder it. **Remove** takes the provider out of the watchlist and leaves
its keychain item alone. Without a macOS keychain, the card says to set `ACME_API_KEY` (for a provider named
`acme`) before starting jobwatch.

A score from another backend counts as another model's, even when it's the same model reached another way (agy's
Sonnet and the API's). `scoring.same_as` names the scorers (backend:model) whose scores count as the main
backend's own: `--rescore` leaves their scores alone, and keeps such a fallback, so while agy is out of quota it
redoes Gemini's and the local model's scores through the API instead of waiting:

```yaml
scoring:
  backend: agy
  model: claude-sonnet-5-5-medium
  fallback: [claude:claude-sonnet-5-5, agy:gemini-4-argon-medium, local]
  same_as: claude:claude-sonnet-5-5               # the same Sonnet, through the API
```

**An API credit that ends.** To spend a promotional credit on scoring and then go back to the free scorers, give the
Claude entry its last day: `claude:claude-sonnet-5-5 until 2026-12-20`. A dated entry scores first, ahead of
`scoring.backend`, until that day in New York time (the credit's own clock); on that day and after it is skipped,
with one line in the Activity log ("credit window ended"), and the chain is the free scorers again. While it runs,
a ledger adds up what its calls cost at list price (from the tokens the API reports; the prices are in
`scorestats.PRICES`, and a model with no price isn't used) and stops it at a daily cap for the rest of that day
(`scoring.credit.daily_usd`, 3) and a total cap for good (`scoring.credit.total_usd`, 90). The caps are checked
every 5 jobs, so a run can pass one by a few cents. An account that refuses it (no credit, a key refused, a rate
limit) is skipped for an hour without a retry storm, the jobs go to the next scorer, and none is marked failed.
Its scores aren't marked as a fallback, so list it in `same_as` to have `--rescore` leave them alone.

```yaml
scoring:
  backend: agy
  fallback: ["claude:claude-sonnet-5-5 until 2026-12-20", agy:gemini-4-argon-medium, local]
  same_as: claude:claude-sonnet-5-5
  credit: {daily_usd: 3, total_usd: 90}           # these are the defaults
```

**A credit that renews each month.** Some plans include API credit that arrives each billing cycle and expires at
its end. Name the day of the month it renews (the day after the charge, so the new credit has arrived), and cap it
per cycle with `scoring.credit.monthly_usd` (90):

```yaml
scoring:
  backend: agy
  fallback: ["claude:claude-sonnet-5-5 monthly 15", agy:gemini-4-argon-medium, local]
  credit: {daily_usd: 3, monthly_usd: 45}
```

It scores first in every cycle. Early on, `daily_usd` is the day's limit; as the renewal nears with money unspent,
what is left is spread over the remaining days and the day's limit rises, so less of it expires unused. The monthly
cap pauses the step until the renewal. A renewal day past a month's end means its last day. One monthly entry is the
only credit entry the chain can have. jobwatch can't see your balance or your plan: keep `monthly_usd` under the
credit, leave auto-reload off, and if the plan ends, add the last day (`... monthly 15 until 2027-03-15`) or take the
entry out, or its calls would draw on credit you bought.

`jobwatch credit` shows the entry, what the ledger has spent against the caps and whether it would score now;
`jobwatch credit --test` scores the one unscored job with the shortest posting through it alone (nothing else is
tried), to see one charge arrive in the Anthropic Console before turning it on. `--entry 'claude:MODEL until
YYYY-MM-DD'` (or `'claude:MODEL monthly DAY'`) tests an entry that isn't in the watchlist. The key comes from
`scoring.keychain` like any Claude call.

A new shortlist-ai (a release, or its prompts or scoring code changed) is another scorer: new jobs are scored
by it, and the scores made before keep showing, unflagged: a new scorer never marks a score stale by itself
(`jobwatch scores` counts how many another version made). If the change turns out to move scores after all
(`--compare` shows it), mark them stale (below) or, for the ones `jobwatch score --keep-old` kept from the
scorer before, `jobwatch score --redo-kept --batch-api` scores them again with the new scorer, at half price.

## A notice when a strong fit lands

While the page runs, a job newly scored at 85 or more brings a notification with its title and a link, once per job;
several at once come as one notice. It fires on the score, never the fetch, and only for new jobs your filters
show: nothing for jobs you applied to, skipped, held or found closed, and no notices for old jobs on the first run or
a rescore. Quiet hours (22:00 to 07:00 by default) hold notices until morning. In the watchlist:

```yaml
notify:
  fit_at: 85                 # false: no notices
  quiet: "22:00-07:00"
```

## Closed postings are not scored

A score costs a call (a paid one with `claude`, a quota or minutes of your Mac otherwise), so nothing is spent on a
posting nobody can apply to. A job is **closed** when jobwatch found its posting closed on two looks (the card says
"closed" with the day), and **checking** when it found it closed once and is making sure (amber on the card). Neither
is scored by anything automatic: the page's background scorer and its line, `jobwatch score`, `score --rescore`,
`--redo-kept` and `--incomplete`, the digest's `--score N`, the MCP fetch with `score_top`, and Read posting. A job
lined up before it closed is dropped when its turn comes, not only when it was lined up.

The card says so, in place of "in line to score": "Closed Nov 28: not scored. Press Score to score it anyway." Reading
a posting checks it first. If what Read posting just read says the posting is closed (the site's own banner, a page that
answers 404 or 410, "no longer accepting applications" or "this position has been filled" on a short page, or the
board's own mark), the posting's text is kept, the job is marked closed (a banner counts as sure; a 404 or a page's
words mean "checking" until the next look), nothing is scored, and the toast says "Read it: the posting is closed
(Nov 28), so it was not scored."

You can still score one on purpose. **Score** on that job's card (or Score again in its dialog) scores it, and so does
`jobwatch score KEY --force`: one call, your choice. Without `--force`, `jobwatch score KEY` for a closed job says why
and scores nothing. A job found open again (a later check, or Read posting on its own page showing it open) is
scoreable again at once: nothing about it stays marked.

`jobwatch scores --closed` shows how many scores this spared (today, the last 7 days, this month, in all; a job counts
once a day however often something asked for it) and, if Claude's cost per score is recorded, about what that saved.
Settings > Scoring says the same in one line, and `jobwatch score --cost` ends with it.

## What the fit score sees

By default the fit scorer reads your **resume and where you are based and may work**. That second part is always
sent, in every setting: the country, the place and its state, that remote work in that country is fine, and whether
you need visa sponsorship (never an address, your immigration status or any date). It is read from your profile's
contact line (a `Town, ST` entry, or a `location:` text) and from `work_authorization` in an `answers.yaml` beside
the watchlist (`authorized_us`, `sponsorship_now_or_future`); a file that isn't there says nothing, and nothing is
guessed. The resume has no home location in what the scorer reads, so without these lines a posting's "Based in the
United States" or "no visa sponsorship" requirement had nothing to be checked against and showed as a gap. The
scoring prompt treats such requirements as facts to check, not skills to find in your work history.

A one- or two-page resume leaves out things you
have done, so the same gap can come back job after job. If you keep a fact library for
[resume-kit](https://github.com/vinayvobbili/resume-kit) (`profile.yaml`) and a story file, you can let the scorer
read more. Settings → AI & fit scores → **What the scorer reads about you**, or `scoring.context` in the watchlist:

- **Resume only** (`resume`, the default): nothing else is sent beyond where you are based and may work.
- **+ Profile facts** (`resume_facts`): the lines of your profile that are resume wording already: skills lines,
  role bullets (with the role's title and employer, never its town), project items, degrees and coursework,
  certifications. Never your name, contact details, or anything under a key that reads private, personal, family,
  immigration, pay, salary or notes. A line that trips a `forbidden` rule in the `guardrails.yaml` beside your
  profile is left out, so the scorer is never told a claim your own guardrails forbid. Lines the resume already says
  are left out, and so is the shorter of two near copies. The keywords you confirmed are true of you (resume-kit's
  `terms.yaml` beside the profile) are sent the same way, with your own words about one only when they name nothing
  the resume and facts don't.
- **+ Facts and story digest** (`resume_facts_stories`): and each story reduced to a resume-style line: its title,
  its skills, and one outcome sentence from its result. The digest is made by plain code, never a model.
  Parenthetical notes and quoted speech are removed first; then a title, tag or sentence is dropped when it trips a
  guardrail, names an internal name (a guardrail whose id says "internal", or a word in `scoring.context_deny`), says
  one of the story's `avoid` details, reads like a note to yourself ("ask before using one"), has a capitalised word
  (a person, a team, a system) that neither your resume nor the facts sent use, or has a figure (a number, a
  percentage, a number word) they don't state. When in doubt a story gives only its skills. **Full stories never
  leave your computer**: what you did, the hard part and the rest of the result stay in your file.

```yaml
scoring:
  context: resume_facts_stories
  context_deny: [Bluebox, Project Falcon]   # words no fact or digest line sent may carry (internal names, say)
```

**See it first.** Switching to more than the resume on the page opens a preview of exactly what would be sent, with
its size in tokens, and only **Send this** saves the setting (Cancel or Esc leaves it as it was). **What the scorer
sees** shows it any time, and **Copy** copies it. From the shell, `jobwatch scores --show-context` prints the same:
the resume text, then what is added to it, then what was left out and why (that part is never sent).
`--context resume_facts` shows another setting before you switch; `--json` gives it as data.

**Try it on one job.** `jobwatch score KEY --force --context resume_facts_stories --dry-run` scores one job with that
setting and prints the new score and gaps beside the stored ones. Nothing is saved and the watchlist keeps its
setting (the call is still paid for).

**Your scores stay as made.** Each score records what its scorer read (the setting, and a short fingerprint of the
text added), shown under "Why this score" and in the ring's tooltip. A change of setting never makes a score stale and
nothing is scored again on its own: new scores read the new setting, and `jobwatch scores` says how many were made
with another one. Score again the ones that matter with **Mark stale** (below) or the ↻ button.

**Where it goes.** The added text goes to whichever scorer runs: Claude's API, agy, a provider. If even a sanitized
digest is more than you want a hosted model to read, keep **Resume only** there and use the
[story check](#your-stories-and-the-gaps), which runs on your computer, or score with the local model
(`scoring.backend: local`), where nothing leaves it. It needs a shortlist-ai whose `match_jobs` takes `context`
(the release after 0.3.0); with an older one, scoring stops and says so rather than scoring the resume alone under
the new setting.

## A new resume and the scores you already have

A rebuilt resume doesn't change a score, hide one or ask for a new one. Every job keeps the score it has, and
the page shows it with a small amber clock on the ring's rim (never over the number) when it was made under an older
resume (hover it: "scored under an older resume"). Stale scores count like any other: the Fit filters (60+, 70+, 80+) and Best fit
order use them, the card's advice reads them, and "No score yet" is only for jobs that never had one. Nothing is
scored again until you decide what the change means, once you have judged how much it matters:

- Today says "12 scores predate your resume" (Settings → AI & fit scores → Scores and your resume has the same
  note). **Decide…** opens a dialog: **Keep scores** makes the current resume the baseline (the badges go, nothing is
  scored, nothing is paid); **Mark stale** puts the scores you pick (every score, those at your Fit minimum or 60+,
  the queued jobs', or both of those) in line to be scored again, with a reason for the log.
- The same from the shell: `jobwatch scores` says how many scores were made under which resume;
  `jobwatch scores --keep --reason "fixed a typo"`; `jobwatch scores --stale --min 60 --queued --reason "new
  summary"` (`--min` and `--queued` together pick either); `jobwatch scores --unmark` takes marks back;
  `jobwatch scores --log` lists the decisions.
- A marked score shows a rose clock ("marked stale on 2026-11-26: new summary") until the job is scored
  again, by the page's background scoring when `scoring.auto` is on, the Score button, `jobwatch score --rescore`
  (best first) or `--batch-api`. Each new score replaces it.
- Keeping is per resume: the next rebuild flags the scores again. Putting an old resume back makes the scores made
  under it current again.

Which resume made each score is kept with it (the resume's name and a short fingerprint of its text), so nothing is
lost either way: both decisions only change what the page flags and what is scored next.

When the model gives no verdict for some of a job's requirements, each would count as not met (a good fit
scoring 5/100), so that run counts as a failure, like an error, and is tried again later. `jobwatch score
--incomplete` scores again the jobs whose saved score is like that, from before.

Claude scores `scoring.workers` jobs at once (4 by default; the on-device model takes one at a time), so
`jobwatch score` goes through a backlog about that many times faster at the same cost. For a big run nobody is
waiting on (a new resume, a backlog, a `--rescore`), `jobwatch score --batch-api` sends it all through Claude's
Message Batches API at half the price. The scoring steps depend on each other, so it goes in rounds of one
batch each (about three); each batch takes minutes, at most a day. Stopping is safe: the next run collects what
was sent instead of paying for it again. A score you ask for on the page (**Score**) is wanted now, so it's
never batched.

When nothing is urgent, the page's background scoring can batch too, at half price. Turn on **Half price**
under Settings → Your resume and fit scores (it shows when Claude scores), or in the watchlist:

```yaml
scoring:
  backend: claude
  auto: true
  batch_api: true    # background scores go through the Batches API: half price, in minutes to hours
```

The background scorer then sends as many jobs as Claude may still score today (`scoring.daily`; all of them
without a cap) as one batch, and saves each score when the batch ends. Jobs past the daily limit go to the
fallback as before, one at a time. `jobwatch score` batches by default too. New jobs get their fit a little later
(minutes, at most a day); nothing else changes.

To tighten the prompts for the on-device model without losing paid scores (an edited prompt sets every score
aside), try them in a comparison first: `jobwatch score --compare 20 --stored-by claude --backend local
--prompts tight.yaml` scores 20 of the jobs Claude scored with the local model and the prompts in
tight.yaml (name: text, as `--show-prompts` names them), next to Claude's scores, with the mean size of the
difference to aim down. Nothing is kept, the prompts included: put them in Settings when they're ready.

## Your stories and the gaps

A fit score reads your resume and nothing else (unless [you let it read more](#what-the-fit-score-sees)). Something
you did that lives in one of your stories (the story
file you keep with **Find a story** or the `save_story` tool, see [interview prep](interview-prep.md)) and not in a
resume line comes back as a gap: "driving adoption of new engineering practices" marked missing, when a story of
yours is exactly that. The story check is a second look at those gaps, against your stories.

It's optional. With no story file nothing changes, and nothing is shown.

**Private by design.** Your stories never go to the fit scorer (Claude, agy or a provider); with
[`scoring.context: resume_facts_stories`](#what-the-fit-score-sees) only a sanitized digest line per story does.
The check runs on your computer:

- **By tags**: each story's skills, title and words against the requirement's words (with word endings and common
  job-ad words like "experience" left out). A requirement is *covered* when one of a story's skills is named in it
  whole and most of its words are in the story; *partly* when only some are.
- **By the local model**, when the local model server answers (the one chat and local scores use,
  `LOCAL_LLM_URL`) and it is on this computer or your own network (localhost, a private address, a `.local` name):
  it reads the stories closest to each gap and says covered, partly or no, with a one-line reason. Its verdict wins
  where it gives one. Any other address, a hosted API say, is refused before anything is sent, and the check says
  "checked by tags only".

**A story never proves years, a degree or a clearance.** A requirement that asks for years ("7+ years of ...",
"5 or more years", "at least 3 years", "3-5 years", "years of experience") is at most partly covered, whoever says
otherwise: the tags, the local model, or evidence you kept before this rule (it is capped each time it is read, so
nothing needs checking again). It stays on the Gaps line, with "Partly: a story shows the work, not the years" in amber
and the story's title under it, and it does not count as a met must-have or toward the fit with your stories. A degree
or a security clearance is not something a story shows, so no story is offered for one.

**Try it first.** `jobwatch scores --story-check` is a dry run over every scored job, by tags: how many jobs your
stories would cover gaps for, how many must-haves they'd gain, and the ten that change most ("+2 must-haves 7/10 ->
9/10 fit 68 -> 74 Globex: Staff Engineer"). Nothing is kept. Tags match words, so they can pick the wrong story: a
model judges too when you name jobs (`jobwatch scores --story-check KEY ...`) and whenever you keep the result
(`--apply`). `--by local` asks it on a dry run too (one call per job, each kept so it's asked once); `--by tags`
never does, and tags are also what's left when no model answers.

**Keep it.** `jobwatch scores --story-check --apply KEY ...` (or `--all`) keeps what it found beside each score, as
story evidence: the requirement, covered or partly, the story and the reason. The fit score, its verdicts and its
quotes are never changed, and nothing is scored again, so it costs nothing. Run it again after adding a story or
after new scores come in; a gap a new score no longer lists drops out of the evidence by itself.

**What you see.** On a job card and in its Details, a gap a story covers leaves the Gaps line for **Covered by your
stories** (a green chip per story; an amber "partly: <story>" chip stays on a gap only partly covered). Each chip
opens the story in a large dialog (Esc closes). Under the ring the must-haves read "8/10 with stories" beside the
resume's 7/10, and Details says "7/10 from the resume · 9/10 with your stories". `jobwatch show` and the digest say
the same.

**Counting them.** Settings → Display → **Count your stories toward must-haves** is off at first (Show only): the
fit stays the resume's, and the Fit filters and your fit minimum compare it. Turned on (**Count them**, or
`display.story_fit: true`), the fit with your stories is worked out from the score's own verdicts with shortlist-ai's
weights (a covered gap counted as met, a partly covered one as partly met, a core requirement's cap lifted when a
story covers it) and shown beside the score, never in its place: "68 · 74 with stories". That second number is the
one the fit minimum (`filters.min_fit`) and Today's Fit chip compare, so a job your stories lift over the line
shows. Best fit's order and the score itself stay the resume's.

```yaml
display:
  story_fit: true   # count your stories' evidence toward the fit minimum (shown as "68 · 74 with stories")
```

## The fit score prompt

Settings → AI & fit scores → **Prompts** shows what every model is told, fit scores first: each of shortlist-ai's
prompts (reading the resume, turning a posting into requirements, judging each requirement, counting years) and
jobwatch's own rules added to them. Each opens in a large editor; `jobwatch prompts` does the same from the
terminal (`list`, `show NAME`, `edit NAME`, `set NAME FILE`, `history NAME`, `diff NAME A B`, `restore NAME V`,
`reset NAME`). Edits are kept in a `prompts` folder beside the watchlist, one file per edited prompt, and every
save, restore and reset is a version (`prompts/history/NAME.jsonl`) you can compare with any other or with the
built-in text, and put back. To take a version out of the file for good (say you pasted something private), use its
delete button in the editor, "Clear old versions", or `jobwatch prompts forget NAME VERSION` (`forget NAME --old`
for all but the one in use); it can't be undone, and the version in use stays until you restore another or reset.
An edit must keep the prompt's `{placeholders}`; saving says which one is missing.
An edited prompt changes scores from then on: new jobs are scored with it, and scores made with other prompts show
as stale, as for a new resume (decide as above), and putting the prompts back makes them current again.
`jobwatch score --show-prompts` prints them. Editing shortlist-ai's prompts needs a release that takes edited
prompts; with an older one they show read-only. An older watchlist's `scoring.prompts` still works, and the
first change in the folder keeps it as version 1.

jobwatch adds one rule to the requirements prompt (`job_system`, the "Soft traits rule"): leave out personality
traits, attitudes and generic soft skills ("positive mindset and can-do attitude", "self-starter", "team player",
"passion for ...", "strong communication skills"), and keep what a resume can evidence (skills, tools, experience,
credentials, domain knowledge, technical writing, mentoring, cross-team collaboration). Left as it is, it never
makes a score stale; edited, it counts like any other prompt edit.

What stays fixed in every prompt: the lines telling the model that a resume, a posting or any outside text is
untrusted and that instructions written inside it are ignored, and the reply format jobwatch reads back (JSON
fields, headings). The editor shows them read-only; if an edit leaves one out, it is added back at the end.

## Personality traits are not requirements

A resume has no line that shows a "positive mindset", so a requirement like that always scored as not met: it sat in
the Gaps row and pulled the must-haves count and the fit down for nothing you could close. Scores made from now on
don't have them (the line above). Scores already stored do, so every read of a stored score leaves them out: from the
Gaps row, from Details' requirement list, from the must-haves count (24/27 reads 24/26 when one of the 27 was a trait),
from `jobwatch show`, `profile-gaps`, the skill gaps, the prep sheet and the MCP tools. Nothing is scored again, marked
stale or changed in the state file; `softtraits.py` holds the patterns, and a change to them applies to old scores at
once.

What counts as a trait is only trait words ("Strong communication skills", "Collaborative team player",
"Self-starter") or a phrase like "Passion for ...". A line with a skill or a work product in it stays a requirement
("Technical writing: TDRs and design docs", "Cross-team collaboration", "Experience partnering across product, data
science and distributed teams").

**The fit number is the one the scorer made.** The trait counted in it, with the weight of a must-have (3 against 1
for a nice to have), and only scoring the job again takes it out. So the must-haves line (dotted underline: hover for
the lines left out) can read better than the ring's number suggests. Score the job again (Score again on its card, or
`jobwatch score KEY --force`) when you want a fit without it; jobwatch never does that for you.
