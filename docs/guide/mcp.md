# MCP server

[← jobwatch guide](README.md)

`jobwatch-mcp` offers these tools to Claude Code or any MCP client:

- **Watchlist:** `find_board`, `list_boards`, `add_board` (with `search_words` for a board that has
  [more roles than one read takes](watchlist.md#search-words-for-a-big-board)), `remove_board`,
  `list_suggested_boards`, `dismiss_suggested_board`, `set_search` (the job titles, places, least pay, keywords and
  resume text you're looking with, from plain words, so nobody has to edit the watchlist)
- **New jobs:** `fetch_jobs`, `import_job_alerts`, `import_job_list`, `list_unplaced_jobs` (the list jobs not found on
  their company's board, with why), `get_digest`, `get_job`, `list_jobs`, `list_skill_gaps`
- **The page:** `open_page` opens jobwatch's page in the browser ("open jobwatch"), starting it if it isn't running.
  A page it starts runs while the MCP server does, on this computer only; a page already running over the same
  watchlist is opened instead, and one over another watchlist is left alone.
- **Applying:** `mark_job`, `mark_company_jobs` (a status for every job at one company), `list_queued_jobs`, `check_postings`, `add_application`, `list_applications`,
  `get_rounds` and `set_round` (an application's interview rounds as a timeline: add, edit, finish or delete one; `kind` is
  one of recruiter_screen, coding_assessment (a take-home or timed online coding test), hiring_manager, technical,
  system_design, panel, executive, hr, informal or offer_call; a round set at a time something else holds comes back
  with `clashes`), `suggest_times` (free times for the next round, in the recruiter's time zone, as text for your reply),
  `find_duplicates` (`get_job` and `list_queued_jobs` give each job's `duplicate_of`; `get_job`, `list_jobs`,
  `list_queued_jobs` and `list_applications` also give its `sources`, every way it was seen with when, and
  `ingested`, when jobwatch first recorded it), `get_company`,
  `tailor_resume` (with [resume-kit](https://github.com/vinayvobbili/resume-kit): a resume built for one job and
  kept as its resume, ending with its keyword pass), `set_keyword` (what the person decided about one missing
  keyword: add one their facts show, confirm one in their own words, take one off, ignore one, mark a real gap, or
  undo), `rate_contact`, `add_contact` and `remove_contact` (someone you know who isn't a LinkedIn
  connection, added by hand), `read_profile` (the roles on a LinkedIn experience page whose text you pasted: who the
  interviewer is; it never fetches linkedin.com)
- **What was sent:** `save_application_package`, `get_application_package`, `find_past_answers`,
  `get_interview_prep`, `save_story`, `draft_followup` (a follow-up or thank-you email draft for an
  application; nothing is sent), `find_contact` (whom to contact about a job, from its posting, your notes and your
  connections, with LinkedIn searches for you to open, and a drafted note; nothing is sent)

(0.3.0 renamed them to verb_noun: `digest` is now `get_digest`, `job_details` is `get_job`, `apply_queue` is
`list_queued_jobs`, `applications` is `list_applications`, `application_package` is `get_application_package`,
`interview_prep` is `get_interview_prep` and `skill_gaps` is `list_skill_gaps`.) It reads the same watchlist as the
page, `~/.config/jobwatch/config.yaml`, so a search set up on the page is there in Claude too:

```
claude mcp add jobwatch -s user -- jobwatch-mcp
```

To use another watchlist file, add `-e JOBWATCH_CONFIG=/full/path/to/jobwatch.yaml` before the `--`.
`jobwatch mcp` runs the same server. Without installing anything first,
[uv](https://docs.astral.sh/uv/) can fetch and run it:

```
claude mcp add jobwatch -s user -- uvx jobwatch mcp
```

**Notes are history.** `mark_job`'s `add_note` adds a dated line and keeps what's there: it is how news is recorded.
`note` replaces the whole note, so on a job that already has one it is refused (nothing changes) unless the person
asked for it and `replace_note` is true; a note replaced that way is kept, and `jobwatch notes KEY --undo` brings it
back.

**Proof before "applied".** `mark_job` with status `applied` pauses and asks you, through MCP elicitation, "Did you
see a confirmation page or email for this application?": confirmation page seen, confirmation email seen, or not
yet, with an optional note. A confirmation records the job as applied with a dated note of the proof
("Applied: confirmation email seen"). "Not yet", declining or cancelling changes nothing: the job stays as it was
(queued), and the reply says to check for the confirmation first. A job already applied to isn't asked again, and
no other status is. If your client can't show forms (no elicitation support), jobwatch records it as before and
ends the reply with a warning that the proof wasn't confirmed. `proof_seen=true` skips the question when you've
already told the assistant you saw the proof.

It's listed in the [MCP Registry](https://registry.modelcontextprotocol.io) as `io.github.vinayvobbili/jobwatch`.

An assistant that changes jobwatch's own code tries the change on the dev page (`jobwatch dev --tree <its worktree>`)
and never restarts the page you use; that page moves with `jobwatch deploy` (see [Prod and dev](prod-and-dev.md)).

[plugin/skills/jobwatch/SKILL.md](../../plugin/skills/jobwatch/SKILL.md) is an agent skill that tells an assistant
when and how to use these tools (setup, the daily loop, status emails, interview prep, and what never to do for
you). Copy the folder into `~/.claude/skills/`, or zip it for a skills marketplace: `cd plugin/skills && python -m
zipfile -c jobwatch-skill.zip jobwatch`.

## Other coding agents

The same plugin installs from this repository into other agents, one command each, with no account on jobwatch's
side. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first: the server starts with its `uvx`.

| Agent | Command |
|---|---|
| OpenAI Codex | `codex plugin marketplace add vinayvobbili/jobwatch && codex plugin add jobwatch@jobwatch` |
| GitHub Copilot CLI | `copilot plugin marketplace add vinayvobbili/jobwatch && copilot plugin install jobwatch@jobwatch` |
| Gemini CLI | `gemini extensions install https://github.com/vinayvobbili/jobwatch --ref main` |
| Antigravity CLI | `agy plugin install https://github.com/vinayvobbili/jobwatch/tree/main/plugin` |

Each brings the tools and the skill, and reads the default watchlist, `~/.config/jobwatch/config.yaml`. The
installs were checked without signing in to any of them: the plugin installs and lists its server, not that a model
in that agent has worked through a job search.

## Claude plugin and desktop extension

[plugin/](../../plugin) is a Claude plugin with the skill and the server together. In Claude Code:

```
/plugin marketplace add vinayvobbili/jobwatch
/plugin install jobwatch@jobwatch
```

In the Claude app, the same marketplace goes in through Settings → Plugins → Add → Add marketplace; the
server runs in the Code tab. Chat runs plugins in the cloud, where the skill loads but the server can't
reach your computer, so the tools aren't there.

Claude Desktop versions with Settings → Extensions take the desktop extension instead:
[download `jobwatch.mcpb`](https://github.com/vinayvobbili/jobwatch/releases/latest/download/jobwatch.mcpb)
(always the latest release), open it and choose Install; Claude Desktop sets up Python through uv, so nothing else needs installing.
[The plain-words guide](claude-desktop.md) is the page to send someone who doesn't write software; it explains
[the warning Claude shows on install](claude-desktop.md#the-warning-when-you-install).

### Building the desktop extension

`scripts/build-mcpb` builds `dist/jobwatch-<version>.mcpb` from [desktop/](../../desktop); it needs uv, git, Node
(`npx`) and the network. As the release does it, the bundle installs the pinned release from PyPI.
`scripts/build-mcpb --from-checkout` instead puts a wheel of this checkout inside the bundle, so unreleased work
installs like any release; its version names the commit (`0.14.0+1a2b3c4`, with `.dirty` for uncommitted changes),
and only files git tracks go into the wheel.

Either way, only the bundle's own files are packed; the dependencies are locked (`uv.lock`, starting from the
repo's lock, resolved against PyPI whatever index your machine uses); every file is checked for keys, tokens and
your home folder's path; the same commit packs to the same bytes; and the official MCPB CLI validates the manifest.
Then the build installs the result as a machine with no developer tools would (empty home and cache, only uv, as
Claude Desktop brings its own), makes a first run's calls, and checks that Apple silicon and Intel Macs, Windows on
x64 and Arm, and Linux need no compiler. A bundle that fails any of this isn't kept. `--walk` adds a search, a
public board, a fetch and a digest to the trial; `scripts/clean_install.py <file>` runs the trial on a file you
already have. CI's [Desktop extension workflow](../../.github/workflows/desktop.yml) does the `--from-checkout`
build on each of those systems when what goes into the bundle changes, and keeps the Linux job's file as an
artifact (the one file runs on all of them).

## Working through your queue

With a resume tool alongside it (for example [resume-kit](https://github.com/vinayvobbili/resume-kit), whose
`resume draft` starts a tailored version from a posting), an assistant can work through your queue: read
the posting, tailor the resume from facts you've confirmed, check for a referral, and fill in the
application for you to review. You still press Submit.
