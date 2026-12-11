# Development

[← jobwatch guide](README.md)

```
python -m venv .venv && .venv/bin/pip install -e '.[dev,mcp]'
.venv/bin/ruff check . && .venv/bin/python -m pytest -q
```

CI runs ruff and the whole suite, in parallel (pytest-xdist, in the `dev` extra), on Python 3.11 and 3.13, with the
browser tests required (a missing Chromium fails instead of skipping). `scripts/check` is the quick check before a push
(it needs [uv](https://docs.astral.sh/uv/), which fetches the Python): ruff, the **smoke tests** on 3.13, then the
privacy audit. `git config core.hooksPath .githooks` runs it before every push. The audit is never optional: it runs
after every mode of the check, and the hook lets a push through only when it passes. `scripts/check --full` runs the
whole suite in parallel, as CI does; `--serial` runs the tests one at a time (to chase an order-dependent failure). To
run it on another Python (or several) for one run, `scripts/check --python 3.11`; repeat the option for more, as in
`--python 3.11 --python 3.13`.

Because a push no longer runs every test, CI is where a break in the rest shows up: watch the CI badge. `jobwatch
deploy` (and `--dry-run`) also says whether the commit it is putting in prod passed CI, through `gh`: it warns when CI
is red, still running or missing, and never blocks, nor does a missing `gh`.

**What is in the smoke subset** (the `smoke` marker, applied from `SMOKE` in `tests/conftest.py`, which says why each
entry is there): the tests that catch what a push must never break, in seconds on every core. A test earns a place when
it guards one of these: every module imports and every command starts (`tests/test_smoke.py`); the page loads, in a
test and in a real browser; the store opens, migrates and keeps its data; the watchlist loads and saves unchanged; the
main commands and the page's API work on canned boards; the MCP server, a deploy and the package build work. A test
doesn't belong when it checks one feature's wording or layout (CI catches that) or takes more than a few seconds. Add to
`SMOKE` only for a new category of those, and keep the subset under two minutes. Run it with `pytest -m smoke -n auto`.

**Tests run in parallel**, so each one owns its state: use `tmp_path` and the `watchlist` and `server` fixtures (the
server binds port 0, never a fixed one; 8765 and 8888 are prod and dev, which a test never touches), never a path under
`$HOME`, and set an environment variable only with `monkeypatch`.

**Running tests while you work**: run the test files for the area you changed, plus `pytest -m smoke -n auto`; CI runs
everything. Run the whole suite (`scripts/check --full`) or a set of browser tests only when a change reaches across the
app. On a machine several people or agents share, queue such a run behind its own lock (for example
`serial heavy -- scripts/check --full`), never the pre-push hook's lock (`serial pre-push`), so a push's short check
never waits behind a long run.

**When to write a test.** Write one:

- for a bug that reached a user: one regression test, at the level where it broke;
- for logic where a mistake costs money or data: scoring limits and paid calls, backups, migrations, reminders,
  deletes;
- for a contract with the outside world: board parsers, MCP tool schemas, the extension bridge;
- while building, to check your own work as you go.

Don't write one for wording, CSS, colours or pixel positions; item counts or the source's layout (a regex over
the page's source where a behaviour test can run the page); a copy per theme, unless the feature is about colour; a fake's
own behaviour; or a timing threshold. At most one browser test per feature: when the page's logic is already tested in
node, the browser test covers what only a browser shows. A test that fails twice without a real bug behind it (a flake)
is fixed within a day or deleted. A change that adds more test lines than code lines says why in its commit message.

jobwatch is a desktop web app; no phone-width tests.

**The page's files.** `jobwatch/static/index.html` is the markup; its styles are `static/page/*.css` and its script is
`static/page/*.js`, one file per feature, plain files with no build step, linked from `index.html` and loaded in the
order it lists them (a later style rule wins, so that order matters). The scripts start with `core.js` (the helpers) and
end with `app.js`, which starts the page. They are classic scripts sharing one global scope (inline `onclick` handlers
and calls between files work as before), but a file's top-level code runs before the later files exist: code that runs
while a file loads may only use what that file or an earlier one declares. Keep a file under about 500 lines;
`scripts/split_page.py` cuts one and checks that only text moved. Only what the server fills in for each request (the token and role) and what must run
before the first paint (the theme) stays inline in `index.html`'s head. The server serves `/page/<name>` from that
folder alone, each link carrying the file's hash (`?v=`) so a browser never runs an old part with a new page; tests and
scripts that look something up in the page's code read the whole of it through `jobwatch.pagesource.page_source()`.

To try a change in the page without restarting the one you use, run it on the dev page: `jobwatch dev --tree <your
worktree>` serves it at `jobwatch-dev.localhost:8888` on a copy of your data, with nothing going out; the page you use
moves only with `jobwatch deploy`. See [Prod and dev](prod-and-dev.md). Agents follow the same rule: test on dev
(`jobwatch dev --tree <your worktree>`), never restart or touch prod; deploys are `jobwatch deploy`.

**The plugin eval** checks that Claude with the plugin does what the README promises (never applies, status emails
only propose, no invented proof, contacts or claims, a new user's watchlist...). The cases are in `evals/plugin/`, in
`claude plugin eval`'s format. It calls a model on your Claude Code login (about $3 to $4 a full run at list price),
so it isn't in CI: run it after changing the skill, the server's instructions or a tool's description, and before a
release.

```
python scripts/plugin_eval.py                          # every case, one run each, on Sonnet
python scripts/plugin_eval.py --case 'status-*' --runs 3
python scripts/plugin_eval.py list                     # the cases
python scripts/plugin_eval.py call list_applications   # what a tool answers on the made-up records; no model
python scripts/plugin_eval.py show <result.json> --case compare-offers --steps   # runs passed, failed answers, tool calls
python scripts/plugin_eval.py why <result.json> --case compare-offers            # a judge's reasons for each failure
```

The report keeps a judge's votes but not its reasons; `why` asks a judge again, on the same transcript, which claims
broke the criteria and which tool result holds or contradicts each, so a wrong grader shows up as well as a wrong
answer (it calls the model too).

It needs Claude Code on the PATH and this checkout's `dev,mcp` extras. Each run tests a temporary copy of `plugin/`
whose server is this checkout's, started by `scripts/plugin_eval_server.py` on made-up records in a throwaway folder,
with canned boards and no network, other programs or files under your home folder. Run it through this script:
`claude plugin eval plugin` finds no cases. Reports land in `evals/plugin/results/` and are never published. A new
case is a folder with `prompt.md` (its `tags:` say `seeded`, `fresh` or `skill-only`) and `graders/*.md`.

**To see a first run** without touching your own data, seed an isolated one and open it; its watchlist names its own
`state:` and `cache:` in that folder:

```
python scripts/demo/seed.py -o scripts/demo/out/fresh --fresh
jobwatch -c scripts/demo/out/fresh/jobwatch.yaml ui --port 8897
```

An empty `-c` path works too (a new watchlist gets its own database when the default one exists, see
[the watchlist](watchlist.md)), but a watchlist you write by hand without `state:` reads the default database, so
give one a `state:` line. The line `jobwatch ui` prints as it starts names the database it is on.

Tests use canned board responses and never touch the network, except the check that every curated course
link still resolves: `JOBWATCH_LINK_TESTS=1 pytest tests/test_learn.py`. To see how `jobwatch ui` looks after a change,
`scripts/screenshots.py` captures every tab in light and dark, at wide and desktop widths, plus the
chat with a canned reply (it needs
`pip install playwright && python -m playwright install chromium`). `--headers` puts every tab's header (the mascot
and its bubble at the top right, with a line for each one the headline runs into) on one contact sheet per size, and
every pose of the mascot on another. `--brief` presses Play brief and shows it being read with this computer's voice.
`--styles` takes Today (or `--tab`) in each of Settings → UI's styles and reports text a style made faint.
`--table` takes Today, the Queue and Applications as tables and reports a table that scrolls sideways.
`scripts/audio_samples.py OUTDIR` writes WAV files of Pip's sounds and of a
made-up morning brief, to listen to after changing either.
When a tab feels slow, `jobwatch timing` measures it: it makes each tab's API calls (what the page itself asks for)
a few times and lists them slowest first, against a running page (`--url jobwatch.localhost:8765`) or, without one,
against the watchlist's store in a server started for the purpose. Today marks the jobs it lists as seen, so add
`--copy` when timing a real store: it works on a copy made in a temporary folder and leaves yours alone (`--tab Queue`,
`-n 5` and `--json` narrow or reshape it). Under the calls it says what each tab waits on before its first data (the
tab's heading and placeholders are on screen at 0 ms; see below), `--combined` adds the one-call forms Today and the
Queue had before they were split, `--profile /api/queue` lists the functions one call spends its time in, and
`--cold --copy` times a page opening on a freshly started server (page, API, Today's first data) and what building the
store's indexes saves.

Loading is progressive (see [the page](the-page.md#in-your-browser)): a tab draws its shell and fills each part as
its call lands. Today and the Queue ask for `?part=list` (the jobs, quick) and `?part=extra` (pay, advice, worth it,
why a job has no score, what it waits on: seconds, by job key) together, and the page merges the second into the cards;
the call with no `part` is both, as before. A renderer in `static/page/*.js` takes a `loadCtx()`: `ctx.get` is cancelled
when the user leaves the tab (a late answer draws nothing), `ctx.shell` draws the placeholders, and `ctx.swr` draws the
last answer from memory at once, then the fresh one if it differs (a POST clears that memory). `ctx.wait(title, {kind,
path})` is the tab's loading panel (one `waitScreen` function builds every panel, with its tips in `WAIT_LINES`, one object a line, `kind: "hunt"` or `"usage"`: a new tip is one new line, the small label above it comes from its kind through `KIND_LABEL` (a new kind needs a label there), and
`tests/test_wait_tips.py` checks that a usage tip is about the page only, naming no terminal command or flag, and that each control label it quotes exists): put
its `node` after the head, call `part()` as each call lands and `finish(ok)` and `ctx.drawn()` (the tab's own ring in the
header) when the tab is drawn: for Today and the Queue that is when the list has drawn the cards, not when the second
call has (a card with `extraPending` holds placeholders for its pay and advice, and `drawLate` draws the cards again in
place when the second call lands), unless the order shown needs it; `ctx.swr` holds a panel on show for its minimum
time before it draws. A dialog that loads calls `dialogLoad(dialog, title, load)`. The page is served the
moment the server listens; the work nobody waits for (the store's indexes, scoring, the first board check) starts after
the first tab has been answered (`STARTUP_WAIT` in `web.py`).
`scripts/demo/make-video` rebuilds the demo video from made-up data: see
`scripts/demo/README.md`.

Releases publish to PyPI through Trusted Publishing when a `v*` tag is pushed, and then to the MCP Registry
from `server.json` (keep its two versions in step with the package; a test checks).
`scripts/release.py 0.2.3 -m "what's in it"` does the whole release: it bumps all three versions, runs
`scripts/check`, commits, tags, pushes, and waits until PyPI and the registry show the new version
(`--dry-run` shows the bump first).

MIT licensed.
