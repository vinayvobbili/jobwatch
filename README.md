# jobwatch

<!-- mcp-name: io.github.vinayvobbili/jobwatch -->

[![CI](https://github.com/vinayvobbili/jobwatch/actions/workflows/ci.yml/badge.svg)](https://github.com/vinayvobbili/jobwatch/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/jobwatch)](https://pypi.org/project/jobwatch/)
[Home page](https://vinayvobbili.github.io/jobwatch/)

Watch the job boards of the companies you care about and get a short, ranked digest of **new** roles that
match you, optionally fit-scored against your resume. jobwatch finds and ranks. It never applies for you.

<p align="center">
<a href="https://youtu.be/B5aZlywJLfU"><img src="https://vinayvobbili.github.io/jobwatch/demo.gif" width="640" alt="jobwatch: watch boards, rank by fit, ask about your jobs, track applications, prep for interviews"></a>
</p>

<p align="center"><b>▶ 8 videos with sound</b>: the full tour and 7 how-tos, made from made-up data (<a href="https://www.youtube.com/playlist?list=PLSQHCXnLXiGw">playlist</a>)</p>

<table>
<tr>
<td align="center" width="25%"><a href="https://youtu.be/B5aZlywJLfU"><img src="https://vinayvobbili.github.io/jobwatch/jobwatch-demo.jpg" width="200" alt="Video: the full tour"><br><b>Full tour</b></a><br>2:47</td>
<td align="center" width="25%"><a href="https://youtu.be/cEMEMSc0jfY"><img src="https://vinayvobbili.github.io/jobwatch/tutorials/jobwatch-01-getting-started.jpg" width="200" alt="Video: getting started"><br><b>Getting started</b></a><br>1:50</td>
<td align="center" width="25%"><a href="https://youtu.be/jKg6kQv1zRI"><img src="https://vinayvobbili.github.io/jobwatch/tutorials/jobwatch-02-daily-routine.jpg" width="200" alt="Video: your daily routine"><br><b>Daily routine</b></a><br>1:55</td>
<td align="center" width="25%"><a href="https://youtu.be/KobZq4U9P6Q"><img src="https://vinayvobbili.github.io/jobwatch/tutorials/jobwatch-03-where-the-ai-runs.jpg" width="200" alt="Video: where the AI runs"><br><b>Where the AI runs</b></a><br>1:16</td>
</tr>
<tr>
<td align="center" width="25%"><a href="https://youtu.be/wC_5XKZ6qlQ"><img src="https://vinayvobbili.github.io/jobwatch/tutorials/jobwatch-04-applying.jpg" width="200" alt="Video: applying"><br><b>Applying</b></a><br>2:22</td>
<td align="center" width="25%"><a href="https://youtu.be/qmLw7GJMcxc"><img src="https://vinayvobbili.github.io/jobwatch/tutorials/jobwatch-05-tracking.jpg" width="200" alt="Video: tracking applications"><br><b>Tracking</b></a><br>1:11</td>
<td align="center" width="25%"><a href="https://youtu.be/UgZR6iPOwvQ"><img src="https://vinayvobbili.github.io/jobwatch/tutorials/jobwatch-06-interview-prep.jpg" width="200" alt="Video: interview prep"><br><b>Interview prep</b></a><br>1:14</td>
<td align="center" width="25%"><a href="https://youtu.be/w7HE9gjp-Ew"><img src="https://vinayvobbili.github.io/jobwatch/tutorials/jobwatch-07-comps-and-contacts.jpg" width="200" alt="Video: comps and who you know"><br><b>Comps and contacts</b></a><br>1:11</td>
</tr>
</table>

<details>
<summary>Or play them here, without leaving the page</summary>

**Full tour**

https://github.com/user-attachments/assets/1608589b-479a-47e9-9f91-fdeb579048d7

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

</details>

## Get started

Mac or Linux, in a terminal (no AI or account needed):

```
curl -LsSf https://astral.sh/uv/install.sh | sh      # or: brew install uv
uv tool install jobwatch      # in a new terminal
jobwatch ui
```

Four short steps, then **Check for new jobs**. Just looking? `jobwatch ui --demo` ([guide](docs/guide/demo.md)).

<details>
<summary>🤖 <b>Run it from Claude</b>: Claude Code, or Claude Desktop with no terminal</summary>

- **Claude Code** (the Claude app's Code tab, the terminal, and Cowork): `/plugin marketplace add
  vinayvobbili/jobwatch`, then `/plugin install jobwatch@jobwatch` (or Settings → Plugins → Add marketplace). The
  [plugin](https://github.com/vinayvobbili/jobwatch/blob/main/plugin/README.md) brings the tools and a skill with
  the daily routine, and runs jobwatch with uv. Then ask Claude "watch Stripe for product designer roles".
- **Claude Desktop, no terminal**: [download the extension](https://github.com/vinayvobbili/jobwatch/releases/latest/download/jobwatch.mcpb)
  (`jobwatch.mcpb`), press Install, then say "open jobwatch".
  [Plain-words guide](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/claude-desktop.md), with
  [what Claude's install warning means](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/claude-desktop.md#the-warning-when-you-install).

A chat on claude.ai can't reach jobwatch on your computer.

</details>

<details>
<summary><b>Windows</b>, or pipx</summary>

In a terminal ([uv](https://docs.astral.sh/uv/getting-started/installation/) brings Python with it):

```
winget install astral-sh.uv
```

Open a new terminal, then:

```
uv tool install jobwatch
jobwatch ui
```

If Windows can't find `jobwatch`, run `uv tool update-shell` and open a new terminal.

Already have Python? `pipx install jobwatch` works too.

</details>

<details>
<summary><b>More</b>: Codex and other assistants, fit scores, extras, always-on, command line</summary>

- [Codex, Copilot, Gemini or Antigravity](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/mcp.md#other-coding-agents).
- AI is optional. Fit scores need [shortlist-ai](https://github.com/vinayvobbili/shortlist-ai#readme):
  `uv tool install "jobwatch[score]"` (or pip). They can come from a local model or any OpenAI-compatible provider.
- Extras: `jobwatch[local]` (fit scores with a local model on any OpenAI-compatible server, `LOCAL_LLM_URL` if it
  isn't at `http://127.0.0.1:8010/v1`), `jobwatch[video]` (drill videos) and `jobwatch[lca]` (H-1B wage filings as a
  second pay source).
- `jobwatch service install` keeps it always running.
- Prefer a terminal? `jobwatch init`, `jobwatch find --add "Globex"`, then `jobwatch run` daily.
  [More on the page and the command line →](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/the-page.md)

</details>

<details>
<summary><b>Why trust it</b>: tests, the scoring eval, how it works, its limits</summary>

- About 7,400 tests in 350 modules, none touching the network; CI runs ruff and the suite on Python 3.11 and 3.13,
  and pushes run smoke tests and a privacy audit first.
- Fit scoring was checked on a small eval of 29 expected verdicts: the suggested 16 GB model (Qwen3.5-9B, 4-bit)
  agreed on 28, Gemma 4 12B on 29. Only the 16 GB row of the model table was tested.
  [Fit scores](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/fit-scores.md)
- How the agents work, with guardrails, gates and evals:
  [one page](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/how-the-agents-work.md).

**Design in 5 lines**

1. Poll each company's public board or API once per run, follow robots.txt, back off when asked.
2. Keep only new roles that pass your title, place and pay filters, ranked by keyword relevance.
3. Fit-score only the top few per digest (`scoring.top`, 5 in the example watchlist): your resume against the
   posting's must-haves and nice-to-haves.
4. Quote-verify: each verdict carries the resume's own words, checked against the resume text.
5. A job is scored once, and the score says which model made it, so a new model or an edited resume never triggers
   a surprise bill.

**Limits**

- It reads the boards listed under [What it does](#what-it-does). A company on any other system isn't watched; add
  its jobs through job-alert emails, a link or pasted text.
- The app never reads LinkedIn or Indeed; the extension does, in your browser, as you ask.
- Fit scores are an LLM's judgment, checked against your resume's text, not against how a recruiter reads it.
- The always-on service needs launchd, systemd or Task Scheduler; elsewhere run `jobwatch ui` when you want the page.

## What it does

| | |
|---|---|
| **Watches company boards** | Greenhouse, Lever, Ashby, Workable, Workday, Eightfold, Oracle, SmartRecruiters, Rippling, iCIMS, Jobvite, Taleo, Comeet, Gem, Recruitee, Avature, Google, Amazon, careers sites with a job sitemap, HN's Who is hiring and VC portfolio boards (one board, hundreds of companies). [Why boards](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/boards.md) · [the watchlist](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/watchlist.md) |
| **Scores fit** | Your resume against each posting: must-haves met, gaps, a score out of 100. On the Claude API, Antigravity, or this Mac. [Fit scores](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/fit-scores.md) · [an example](https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/fit-scores.md#an-example) |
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
