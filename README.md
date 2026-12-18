# jobwatch

<!-- mcp-name: io.github.vinayvobbili/jobwatch -->

[![CI](https://github.com/vinayvobbili/jobwatch/actions/workflows/ci.yml/badge.svg)](https://github.com/vinayvobbili/jobwatch/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/jobwatch)](https://pypi.org/project/jobwatch/)
[Home page](https://vinayvobbili.github.io/jobwatch/)

Watch the job boards of the companies you care about and get a short, ranked digest of **new** roles that
match you, optionally fit-scored against your resume. jobwatch finds and ranks. It never applies for you.

![jobwatch: watch boards, rank by fit, ask about your jobs, track applications, prep for interviews](https://vinayvobbili.github.io/jobwatch/demo.gif)

With sound (under 3 minutes, made from made-up data):

https://github.com/user-attachments/assets/1608589b-479a-47e9-9f91-fdeb579048d7

[▶ Watch on YouTube](https://youtu.be/B5aZlywJLfU)

## Get started

**No AI needed.** The page (`jobwatch ui`) watches boards, ranks what's new and tracks your applications with no AI
and no Claude account. AI is optional: fit scores, for one, can come from a local model or any OpenAI-compatible
provider.

**Windows**, in a terminal ([uv](https://docs.astral.sh/uv/getting-started/installation/) brings Python with it):

```
winget install astral-sh.uv
```

Open a new terminal, then:

```
uv tool install jobwatch
jobwatch ui
```

If Windows can't find `jobwatch`, run `uv tool update-shell` and open a new terminal.

**Mac or Linux:**

```
curl -LsSf https://astral.sh/uv/install.sh | sh      # or: brew install uv
uv tool install jobwatch      # in a new terminal
jobwatch ui
```

Already have Python? `pipx install jobwatch` works too.

Four short steps, then **Check for new jobs**. `jobwatch service install` keeps
it always running.

To look around first: `jobwatch ui --demo` ([guide](docs/guide/demo.md)).

Fit scores need [shortlist-ai](https://github.com/vinayvobbili/shortlist-ai#readme):
`uv tool install "jobwatch[score]"` (or pip).

**Or run it from Claude:**

- **Claude Code** (the Claude app's Code tab, the terminal, and Cowork): `/plugin marketplace add
  vinayvobbili/jobwatch`, then `/plugin install jobwatch@jobwatch` (or Settings → Plugins → Add marketplace). The
  [plugin](https://github.com/vinayvobbili/jobwatch/blob/main/plugin/README.md) brings the tools and a skill with
  the daily routine, and runs jobwatch with uv. Then ask Claude "watch Stripe for product designer roles".
- **Claude Desktop, no terminal**: [download the extension](https://github.com/vinayvobbili/jobwatch/releases/latest/download/jobwatch.mcpb)
  (`jobwatch.mcpb`), press Install, then say "open jobwatch".
  [Plain-words guide](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/claude-desktop.md), with
  [what Claude's install warning means](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/claude-desktop.md#the-warning-when-you-install).

A chat on claude.ai can't reach jobwatch on your computer.

Also [Codex, Copilot, Gemini or Antigravity](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/mcp.md#other-coding-agents).

Extras: `jobwatch[local]` (fit scores with a local model on any
OpenAI-compatible server, `LOCAL_LLM_URL` if it isn't at `http://127.0.0.1:8010/v1`),
`jobwatch[video]` (drill videos) and `jobwatch[lca]` (H-1B wage filings as a second pay source). Prefer a terminal?
`jobwatch init`, `jobwatch find --add "Globex"`, then `jobwatch run` daily.
[More on the page and the command line →](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/the-page.md)

## Example

A made-up digest entry, as `jobwatch run` prints it:

```
# jobwatch digest

Top 2 of 9 matching job(s). Filtered out: 14 by location, 31 by title.
Scored 2 with shortlist-ai.

### [Senior Platform Engineer](https://jobs.ashbyhq.com/initech/7f3a1c)
Initech; Remote (US) · $180K–$220K · posted 1d ago
**Fit 78/100**, must-haves 4/6 (scored by Qwen3.5-9B · local). Gaps: Observability (metrics, tracing); Led an on-call rotation
Source: Initech's Ashby board
`ashby:initech:7f3a1c`
```

The card behind that score, from `jobwatch show ashby:initech:7f3a1c`, with the resume's own words per verdict:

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

## Why trust it

- About 7,400 tests in 350 modules, none touching the network; CI runs ruff and the suite on Python 3.11 and 3.13,
  and pushes run smoke tests and a privacy audit first.
- Fit scoring was checked on a small eval of 29 expected verdicts: the suggested 16 GB model (Qwen3.5-9B, 4-bit)
  agreed on 28, Gemma 4 12B on 29. Only the 16 GB row of the model table was tested.
  [Fit scores](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/fit-scores.md)

## How the agents work

Guardrails, gates and evals: [one page](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/how-the-agents-work.md).

## Design in 5 lines

1. Poll each company's public board or API once per run, follow robots.txt, back off when asked.
2. Keep only new roles that pass your title, place and pay filters, ranked by keyword relevance.
3. Fit-score only the top few per digest (`scoring.top`, 5 in the example watchlist): your resume against the
   posting's must-haves and nice-to-haves.
4. Quote-verify: each verdict carries the resume's own words, checked against the resume text.
5. A job is scored once, and the score says which model made it, so a new model or an edited resume never triggers
   a surprise bill.

## Limits

- It reads the boards in the table below. A company on any other system isn't watched; add its jobs through
  job-alert emails, a link or pasted text.
- The app never reads LinkedIn or Indeed; the extension does, in your browser, as you ask.
- Fit scores are an LLM's judgment, checked against your resume's text, not against how a recruiter reads it.
- The always-on service needs launchd, systemd or Task Scheduler; elsewhere run `jobwatch ui` when you want the page.

## What it does

| | |
|---|---|
| **Watches company boards** | Greenhouse, Lever, Ashby, Workable, Workday, Eightfold, Oracle, SmartRecruiters, Rippling, iCIMS, Jobvite, Taleo, Comeet, Gem, Recruitee, Avature, Google, Amazon, careers sites with a job sitemap, HN's Who is hiring and VC portfolio boards (one board, hundreds of companies). [Why boards](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/boards.md) · [the watchlist](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/watchlist.md) |
| **Scores fit** | Your resume against each posting: must-haves met, gaps, a score out of 100. On the Claude API, Antigravity, or this Mac. [Fit scores](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/fit-scores.md) |
| **Keeps a short queue** | Today's picks, a queue to apply from, job-alert emails and status emails read for you, reposts caught. [Applying](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/applying.md) |
| **Tailors a resume per job** | With [resume-kit](https://github.com/vinayvobbili/resume-kit) installed, Prepare on a queued job offers a resume from your confirmed facts, checks it and drafts a cover letter when you ask, and keeps them. [Tailoring](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/applying.md#tailoring-a-resume-to-a-job) |
| **Drafts the paperwork** | An ATS keyword check, cover letters, follow-up emails (Claude, optionally agy, or a local model); nothing is sent. [ATS](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/applying.md#checking-a-resume-for-ats-keywords) · [Cover letters](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/applying.md#drafting-a-cover-letter) · [Follow-ups](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/tracking.md#follow-up-and-thank-you-drafts) |
| **Fills forms for review** | A [Chrome extension](https://chromewebstore.google.com/detail/jobwatch-application-fill/abackmpdpfflgiaccgfkababjplgolfi) fills from your details and earlier answers; you press Submit. Extension 0.15.1 suggests answers for you to check, holds pay for your click, leaves no-AI questions to you and records the pay you ask. [Filling forms](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/applying.md#filling-application-forms) |
| **Tracks applications** | Every stage, the next step, follow-ups for the ones gone quiet, a calendar feed. [Tracking](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/tracking.md) |
| **Preps interviews** | A prep sheet per interview, answers drafted from your own stories, a mock interview, a drill video, ranked likely questions. [Interview prep](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/interview-prep.md) |
| **Compares offers** | Pay, career value and company health side by side, and an estimate where a posting lists no pay. [Comps](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/comps.md) |
| **Shows who you know** | Your LinkedIn connections at each company, the people you actually talk to first. [Who you know](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/contacts.md) |
| **Answers questions** | A chat about today's jobs and each posting, and the skills your matches keep asking for. [Chat](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/chat.md) · [Skills](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/skills.md) |
| **Works with assistants** | An MCP server and an agent skill, so Claude can run your search with you. [MCP server](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/mcp.md) |

Files stay on your computer. Fit scores and chat on the Claude API or Antigravity send them the posting and resume
(drafts add stories, past answers). Used from Claude, tool answers go to Anthropic. On-device models send nothing.

**Meet Pip**, the page's little bird, named for the first crack a hatching chick makes in its egg.

## Tutorials

Seven videos of one to two and a half minutes, made from made-up data. [▶ Watch on YouTube](https://www.youtube.com/playlist?list=PLSQHCXnLXiGw)

**Getting started**: install, the four onboarding steps, Today.

https://github.com/user-attachments/assets/15e49d04-1c99-413f-a743-99a1340505b8

**Your daily routine**: 30 minutes a day, 15 on Today and 15 on Queue.

https://github.com/user-attachments/assets/c29c1a9d-ff8e-4b52-9982-8af16c4438ba

**Where the AI runs**: what leaves your computer.

https://github.com/user-attachments/assets/be5e8da6-b1c2-4300-bd90-6ce7a84bf8a0

**Applying**: the queue, job-alert emails, status emails, companies to watch.

https://github.com/user-attachments/assets/3c043a13-c2c1-4631-a49a-584ee5ca10b5

**Tracking applications**: stages, follow-ups, the calendar feed, Interviews.

https://github.com/user-attachments/assets/c2690d96-4639-416a-87b7-dea637bf07cf

**Interview prep**: prep sheets, drafted answers, a mock interview, a drill video.

https://github.com/user-attachments/assets/b6d419d2-3676-43b2-a292-3da9c9cc3460

**Comps and who you know**: pay and company health side by side.

https://github.com/user-attachments/assets/b1733ed2-8100-4d20-9c90-2437d01c5a8f

## Why it doesn't auto-apply

Tools that auto-apply to hundreds of jobs rarely work: recruiters recognize mass applications, some companies cap
how many roles one person can apply to, and forms ask legal questions (work authorization, export control,
signatures) that you answer yourself. jobwatch makes sure you never miss a role worth applying to.
[Getting more interviews](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/more-interviews.md)
has what moves an application from the pile to a recruiter's call.

## The guide

Everything else is in [the guide](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/README.md).
[Development](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/development.md) covers tests and
releases. MIT licensed.
[Privacy](https://github.com/vinayvobbili/jobwatch/blob/main/plugin/README.md#your-data), [support](https://github.com/vinayvobbili/jobwatch/issues).

If jobwatch helps your search, a ⭐ on GitHub is how I know: jobwatch has no usage tracking, so stars are the
only count of who uses it. If it landed you an interview, a [$1 coffee](https://ko-fi.com/vinayvobbili) says so too.

<sub>Listed on:
[M8ven](https://m8ven.ai/mcp/vinayvobbili-jobwatch-1cvk7w?s=readme) ·
[Glama](https://glama.ai/mcp/servers/vinayvobbili/jobwatch) ·
[mcpservers.org](https://mcpservers.org/servers/vinayvobbili/jobwatch) ·
[AI Agents Listing](https://aiagentslisting.com/mcp/jobwatch) ·
[Agensi](https://www.agensi.io/skills/jobwatch) ·
[Serverdex](https://serverdex.io/server/io-github-vinayvobbili-jobwatch)</sub>
