# Chat

[← jobwatch guide](README.md)

**Ask Pip** on the page (or **Ask jobwatch**, with the mascot hidden) is a chat with jobwatch's helper. Ask
questions in plain words: "which three should I apply to first?", "what follow-ups are due?", "how well
do I fit this one, honestly?", "what will they ask in interviews?". The chat runs where fit scores do,
unless `chat.backend` says otherwise:

- `local`: a local model server on your computer: run any OpenAI-compatible one (e.g. `vllm-mlx serve`,
  `mlx_lm.server`, LM Studio) and set `LOCAL_LLM_URL` if it isn't at the default,
  `http://127.0.0.1:8010/v1`. Nothing leaves your computer. The server runs whichever model it has and queues
  requests from every program, so an answer may wait for its turn (or for the model to load).
- `claude`: Claude Sonnet via Anthropic's API (`ANTHROPIC_API_KEY`, or the keychain item `scoring.keychain`
  names). Your question, your resume and the jobs it's about are sent to Anthropic.

Settings → **Chat** sets the Claude model (`chat.claude_model`; the local server picks its own, and a
leftover `chat.local_model` is ignored), the longest reply
(`chat.max_tokens`) and how many of a conversation's latest messages go with each question
(`chat.max_turns`). Its instructions are under AI & fit scores → **Prompts** with every other prompt
(or `jobwatch prompts edit chat`), with each version kept: see
[the fit score prompt](fit-scores.md#the-fit-score-prompt). An edit must keep `{today}` and `{context}`, where
the date and the jobs it reads go. An older watchlist's `chat.prompt` still works.

## One order of AIs (`llm.order`)

Instead of one backend, you can name several, tried first to last:

```yaml
llm:
  order: [claude, "agy:claude-sonnet-5-5-high", "agy:gemini-4-hydrogen-high", local]
  never_send: ~/Documents/never-send.txt
```

Unset (the default), nothing changes: each feature keeps its own setting. Set, every model call goes to the first
step that can answer: Ask Pip, follow-up, thank-you and contact-note drafts, application answers, prep sheet drafts,
mock interviews, the story finder, story checks, title suggestions, cover letters, replies to recruiters, a tailored
resume's headline and fit scores. (Resume scores keep resume-kit's own chain.) It takes the place of `chat.backend`,
`reply.backend`, `reply.followup` and `scoring.backend`, and the page and each draft say who wrote it.

For fit scores, the order's agy and local steps become the scoring chain, and a `claude` step uses the claude entry
of `scoring.fallback` with its dates and caps (with no such entry, it is capped by `scoring.credit`).

In Ask Pip, the panel says who it is asking, and under each reply who answered. When an earlier step didn't, a
second line says why in plain words (the cap is spent, the quota is used up, no network); it also says when private
items were left out. The next step is tried only before the first words arrive.

- `claude` or `claude:<model>`: Anthropic's API, on your API credit's terms: a dated or monthly claude entry of
  `scoring.fallback` has to be open, and its caps apply; without one, `scoring.credit.daily_usd` and `total_usd` cap
  it. What every reply costs goes in the same ledger as the fit scores'.
- `agy` or `agy:<model>`: Google's Antigravity CLI, with commands, files, links and MCP servers all denied for the
  call, because the data it reads holds other people's words (postings, notes).
- `local`: the model server on this computer, with the shorter data it can read (below).

**What a cloud step receives:** what the feature needs, in full: your question and the conversation, your resume,
your stories, your applications with their notes, recruiter threads, your answers, and the postings it is about. The
allowlist and local-only rules the other guide pages describe apply only while `llm.order` is unset. That includes
your private pay floor (`pay.floor`), which goes with drafted answers. **Never sent:** passwords, API keys and tokens, social security, ID,
passport, bank account and card numbers, and any line that matches your `never_send` file (an employer's internal
names, say: one phrase per line, any case, or `re:` and a regular expression). These are found by their shape and
labels, which can miss one written some other way, so put anything you know in the file. Keep that file out of any
repository. If it is named but can't be read, nothing is sent and only `local` can answer.

### When cloud credits run out

jobwatch keeps one flag in its state, `are_cloud_model_credits_available`, on by default. It turns off when the local
model answers because every cloud step of the order was out for credit, a quota, one of jobwatch's caps or a key.
A network blip or a provider's server error alone leaves it on.

While it is off, calls go straight to `local` and the cloud steps are left alone. A step whose return time is known
(a quota reset the error named, the daily cap at midnight Eastern, a monthly credit's renewal) is tried again once
that time passes. Any cloud answer turns the flag back on.

To find out whether they are back:

- **Once a day, at 8:00 local time**, the page (`jobwatch ui`) checks; if the computer was asleep, it checks when it
  next runs.
- **Check now**: beside a score the local model made, in Ask Pip, and in Settings under AI & fit scores. Use it right
  after you buy credit.
- **`jobwatch cloud-check`**: the same from the terminal. `--status` shows what is kept and asks nothing.

A check sends each cloud step one tiny made-up question and nothing of yours, and its cost goes in the credit ledger.
It asks even when a run has paused a step, but not past jobwatch's own caps, a credit entry's end date or a pause you
made by hand. For each model it says whether it is back, still out and why, or held, naming the setting: credit you
buy on the account doesn't raise `scoring.credit` or move the date in `scoring.fallback`. Once the cloud is back, the
check offers to rescore the jobs the local model stood in for (**Rescore**, or `--rescore-local`). Nothing is
rescored by itself.

## The panel

Its button is on every tab once your watchlist is set up. The suggested questions fit the tab you're on, and the
conversation and what you've typed stay as you change tabs or close it (until the page is reloaded).

- **Move it:** drag its header (**Back to the corner** puts it back).
- **Resize it:** drag the handle on its top left corner.
- **Read large:** the expand button opens the conversation over most of the window; Esc, a click outside or the same
  button brings the small panel back.
- With the keyboard, the arrow keys move it when its title has the focus and resize it from the corner handle
  (Shift for bigger steps, Home for the corner).

Where you put it, its size and whether you left it large are kept in the browser: it opens that way next time (never
by itself), and is never left off screen.

## What it reads

It reads today's matching jobs, your queue and your applications (on a company's page, that company's matching jobs
too), or one posting with its fit score and
[what you sent](tracking.md#what-you-sent), plus your resume (the one you sent for that job, when it's kept).
It doesn't read your settings or the Activity tab.
It's told to use only your resume for facts about you and to treat posting text as data, not instructions.
It has no tools, so it can't change, apply for or send anything.

Answers are short: the answer first, about 120 words, a few one-line bullets at most. Ask for more and you get the
fuller answer; a draft or a list of interview questions comes whole. An edited chat prompt replaces these
instructions.

A link in a reply is clickable only when its address is one jobwatch's own data held, whole: the job's links, or one
in your notes or resume, never one from a posting's text. Any other shows as text with its address in full, so you see
where it would go before you copy it: a posting can carry words meant to talk a model into putting your data into a
link. Images are never loaded.

A model on your computer reads slowly, so it is given less than that: only the parts the last two questions are about
(jobs, queue, applications, your skills, your resume), with long notes and postings cut short, the last 5 messages,
and room for an answer of about 450 words, unless you set `chat.max_tokens` yourself. `claude` is sent all of it.
From a checkout, `python scripts/time_chat.py -c your/jobwatch.yaml --copy` shows the prompt's size, section by
section, without sending it.

While you wait, the loading panel stands where the answer will appear: a line about job hunting, a new one every 10
seconds, the seconds gone against how long recent first words took, and what the model is doing.

Under each reply are a copy button and what it took: the model that answered and where it ran, the seconds, TTFT
(time to the first visible word), tokens in and out, and TPS (tokens per second over the whole time the model was
writing, any hidden thinking included). Hover a part for what it means. While a reply is on its
way, a timer shows how long it's been against how long recent replies took. The download button in the chat's
header saves the conversation as Markdown. The same thing works from the terminal:

```
jobwatch ask "What follow-ups are due this week?"
jobwatch ask --job c1 "What should my resume lead with for this one?"
```
