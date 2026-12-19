# Prod and dev

[← jobwatch guide](README.md)

For anyone running jobwatch from a git checkout and changing it (or letting AI agents change it). The page you use
should not restart every time a change is tried. So there are two pages:

- **Prod**, `http://jobwatch.localhost:8765/`: the page you use, and the scheduled jobs (alert mail, the closed-postings
  popup, the backup), all run from a checkout of their own, `jobwatch-prod` beside your main checkout. It changes only
  when you deploy.
- **Dev**, `http://jobwatch-dev.localhost:8888/`: where a change is tried, from the main checkout or any worktree, on a
  copy of your data. Restarting it is always fine.

Both are macOS launchd jobs: `io.github.jobwatch.ui` (prod), `io.github.jobwatch.ui-dev` (dev) and
`io.github.jobwatch.deploy` (the daily deploy).

## Dev

```
jobwatch dev                         # start or restart dev from the main checkout
jobwatch dev --tree ../my-worktree   # ... from a worktree, to try a branch
jobwatch dev --refresh-data          # copy your data again first
jobwatch dev --status                # where it runs from, and how old its data is
jobwatch dev --stop
JOBWATCH_DEV_HOME=~/dev-mine jobwatch dev --copy-only   # a snapshot of your own, leaving the dev page alone;
JOBWATCH_DEV_HOME=~/dev-mine jobwatch dev --serve --port 8899   # then a second dev page on it, beside the first
```

Dev never touches your real data or accounts:

- It runs on a **snapshot** in `~/.local/share/jobwatch-dev` (`$JOBWATCH_DEV_HOME`), made the first time and on
  `--refresh-data`: the store copied with SQLite's own backup, the files kept beside it, and the watchlist with its
  `state:` and `cache:` pointed into the snapshot, plus the files it names next to it (stories, connections, the
  profile, prep sheets without their videos). What you change on dev changes the copy.
- It refuses to start pointed at the real watchlist or the real store's folder, and no store in a dev process opens a
  file in that folder, whatever its watchlist is edited to say.
- No background work: no fit scoring, no scheduled board checks or mail reading, no Reminders sync, no pay or logo
  look-ups. Every connection off this computer is refused (the local model, on this computer, still answers), and so are
  the programs that reach accounts or the screen (`osascript`, `security`, `agy`, `claude`). `jobwatch dev --online`
  lifts that for a test that needs it; the background work stays off.
- Nothing shows a notification or touches Reminders from dev, or from any copy (see **Copies of the state file**
  below): the senders print what they would have shown behind `[not shown: this is dev mode]` and stop.
- The page says so: "jobwatch (dev)" in the tab, an amber icon, and an amber strip across the top that stays in view,
  with its port.

Every other page that isn't the live one is dressed the same way, under its own name: **TEST COPY** (`jobwatch ui
--copy`, `jobwatch timing`), **DEMO** (demo mode, `jobwatch ui --demo`: see [Try it with sample data](demo.md); or a demo watchlist from
`scripts/demo/seed.py`) and **NOT LIVE** (a plain
`jobwatch ui`, without `--prod`, on a computer where prod is set up). Where there is no prod, a plain `jobwatch ui` is
your only page and has no strip. `jobwatch ui --no-band` leaves it off, for public screenshots and recordings.
The NOT LIVE strip says whether the page is on your real data or on a new watchlist's own database (see
[the watchlist](watchlist.md)); the line `jobwatch ui` prints as it starts names the database file.

Dev runs the tree's own `.venv` when it has one, else the Python `jobwatch` was installed with, with the tree first on
its path. A tree with new dependencies needs a `.venv` of its own.

## Copies of the state file

To check a fix against your data, run jobwatch on a copy, never on the real state file. A copy made by jobwatch itself
(`jobwatch timing --copy`, `jobwatch ui --copy`, the dev snapshot, and the safety copy `prune` and `remove` make
before they change anything) carries a mark, a `copy_mark` table inside the file, so the mark survives `cp` and a copy
of a copy. A process that opens a marked file shows nothing: `digest --notify`, `run --notify` and `notify-closed` print
what they would have said behind `[not shown: this is a copy]` (and tell no one, save no digest, mark nothing told),
and every Reminders write (`reminders sync`, a follow-up day, the bell) prints what it would have done and stops.

A copy made by hand with `cp` has no mark. So the commands that notify (`digest --notify`, `run --notify`,
`notify-closed`, `reminders sync`) also refuse when their state file isn't the one the page's launchd job runs on,
unless you pass `--really-notify`; `--dry-run` always works. That check needs the page's launchd job
(`io.github.jobwatch.ui`) to be installed: without it, jobwatch can't tell which file is live and doesn't refuse.

A marked copy that you put back as the real file (a restored `.before-prune`) stays silent until
`jobwatch unmark-copy` takes the mark off.

## Deploy

```
jobwatch deploy --status     # prod's commit, and the changes it lacks ("3 commits behind origin/main: ...")
jobwatch deploy --dry-run    # what would deploy
jobwatch deploy              # fast-forward prod to the newest commit of origin/main whose tests passed
jobwatch deploy v0.13.0      # ... or to a tag or commit (whose tests passed)
jobwatch deploy --untested   # ... or to the newest one, tested or not
jobwatch deploy --rollback   # back to the commit deployed before
```

Only commits that change what the page, the command or the browser extension runs count as updates. Commits to tests,
scripts, docs, the site, CI and the like are not listed: while there is nothing else, the page offers nothing and a
deploy (the daily one too) neither moves nor restarts prod. They come along with the next update.

A deploy:

1. fetches origin, and refuses (changing nothing) when prod's checkout has changes of its own or commits origin/main
   hasn't: it only fast-forwards;
   it then picks the commit by its tests (below);
2. runs a quick **safety gate** on a temporary checkout of the new commit: it compiles, `jobwatch --version` runs, and
   `tests/test_page_smoke.py` (the page loads and answers) passes; a changed `pyproject.toml` installs its dependencies
   into prod's virtualenv first. A gate that fails exits non-zero and leaves prod as it was;
3. moves prod to the commit, restarts the page's launchd job alone and waits until it answers. The scheduled jobs run
   prod's Python, so they pick the new code up on their next run;
4. prints what changed and adds a line to Activity ("Deployed prod: 3 changes").

**The browser extension.** If you load it unpacked, you load it from your main checkout's `chrome-extension/`, not from
prod. So a deploy (the button's and the daily one, also when there is nothing new for prod) fast-forwards your main
checkout to the commit prod runs, when that checkout is on `main` with no changes of its own, and Activity says to
reload the extension in chrome://extensions when its files changed. Otherwise the checkout is left alone: the deploy
says why in its output and in Activity, and while the folder is behind, the page shows **Extension not updated** in the
top bar, with what to do (`jobwatch deploy --status` says it too). `--rollback` doesn't move the main checkout back.

Updates that change what Chrome runs of the extension raise the update button, are marked in its window, and say over
**Deploy** that the extension will need a reload. The folder's documents, tools and demo forms don't count, nor does a
`.js` change of whole `//` comment lines. After the deploy, **Reload the extension** stays in the top bar until you
press **I reloaded it** (the page can't see the reload itself).

The last ten deploys are kept in `~/.local/state/jobwatch/deploys.json` (`$JOBWATCH_DEPLOY_STATE`) for `--rollback`,
which skips the gate: those commits passed it when they were deployed.

### Only what passed its tests

The full test suite runs in CI after a push, not before it, so a deploy asks GitHub (through the
[`gh` CLI](https://cli.github.com/), signed in with `gh auth login`) and takes the **newest commit whose CI passed**,
saying which newer changes are still being tested, failed or were never tested:

```
Deployed prod: 2 changes (1a2b3c4 to 5d6e7f8)
...
tests: CI passed on 5d6e7f8 (Show pay on the card): a deploy takes 2 changes
Not taken yet (newer than that):
  - Calmer spinners: still being tested (CI): 7 min 12 s so far, usually about 16 min
```

- **Passed** means the test workflow (`.github/workflows/ci.yml`) succeeded on that commit and no other workflow run on
  it failed or is still going. A commit pushed together with others has no run of its own; a newer one that passed
  covers it.
- When nothing newer has passed, prod stays where it is ("Held back: ..."): `jobwatch deploy` exits non-zero, and the
  6:00 job notes it in Activity and tries again the next day.
- Installing anything else takes your say-so: `jobwatch deploy --untested`, or **Update anyway** in the page's
  **Settings → UI → Updates to this page**. The daily job never does, so a failed commit is never taken on its own.
- When the results can't be read (`gh` missing or signed out, no network), it says so and holds back the same way.
- A checkout where no GitHub Actions workflow runs on a push (a copy of your own without them) has nothing to wait
  for: the newest commit is deployed, and the safety gate is the only check.

If you run your own copy's CI, let every push to the main branch finish its run (no `cancel-in-progress` there), or
commits followed quickly by another are never tested.

**Daily.** `io.github.jobwatch.deploy` runs `jobwatch deploy --if-idle` at 6:00. It skips (and says so in Activity:
"Deploy skipped: you are in the page") when the page was used in the last 10 minutes (`--idle-minutes`): the prod page
touches `page-used` beside the store while you use it. Use means your own mouse, keys, wheel or touch in the page. What
an open tab asks on its own (notices, polls) and what scripts read from its API don't count, so a tab left open
overnight doesn't hold the deploy back.

**From the page.** When changes on origin/main have passed their tests, the prod page's top bar shows a button, "3 new
updates". Pressing it opens a window with what those updates are, newest first, and **Deploy** and **Later**; nothing
starts until you press Deploy there. The count, and what is installed, stop at the newest commit that passed. It is the
same deploy, gate first, and the window counts its seconds against how long the last one took; when prod is back it
says so and the page reloads. If the deploy fails, the window says why and prod runs what it ran before. While nothing
has passed, the header shows nothing, whatever is waiting.

What isn't verified is only in **Settings → UI → Updates to this page**: the newer changes, folded away, each with its
test state and time, and **Update anyway** under plain words on what that installs. Dev, and a page not run as prod,
show nothing of this.

## Prod's virtualenv

Prod's `.venv` is not your main checkout's, so it is built with what the page uses, not only jobwatch's base
dependencies (without the scoring add-on every score fails and Settings lists Claude API and Antigravity as "Set up"):

- the extras `dev`, `score`, `local` and `lca` (`PROD_EXTRAS` in `deploy.py`), plus `video` and `browser` when the main
  virtualenv has slidecast and playwright (they are heavy, so prod gets them only if you do);
- an add-on your main virtualenv runs from a local checkout (shortlist-ai in `~/PycharmProjects/shortlist-ai`, read
  from the virtualenv's own install record) is installed **editable from that checkout**, so prod runs the same code;
  with no such checkout it is the PyPI copy the extra names.

`--install`, a deploy whose `pyproject.toml` changed (or whose prod virtualenv lacks something the main one has) and
`jobwatch deploy --repair-env` do this. `--repair-env` is the install step alone: safe to run again, and it restarts
nothing. A page that is already running does not see a package installed after it started, so restart it afterwards;
a deploy installs before it restarts the page, so the page it brings up has the package (the page's Deploy now does the
same).

The environment is checked, too: `jobwatch deploy --status` prints a line like `environment: scoring add-on shortlist-ai
0.2.0 (from ~/PycharmProjects/shortlist-ai), anthropic 1.17.0`, and says what prod lacks that the main virtualenv has,
with the fix (`jobwatch deploy --repair-env`). The safety gate fails the same way, leaving prod as it is, when prod's
virtualenv still lacks one of them after its install step.

## Setting prod up

```
jobwatch deploy --install    # safe to run again; changes nothing that runs
jobwatch deploy --switch     # when you're not in the page: it restarts once
jobwatch dev --install       # the dev job (the same as `jobwatch dev`)
```

`--install` makes the prod checkout (a git worktree, detached at origin/main), its virtualenv (with
[uv](https://docs.astral.sh/uv/)), and the launchd jobs prod runs, staged beside the deploy history: the jobs you have
installed now (the page, alerts, notify-closed, backup), with their own arguments, run by prod's Python from prod's
folder, the page with `--prod`, plus the daily deploy. It prints what `--switch` will do. `--switch` copies them into
`~/Library/LaunchAgents` (each old one kept as `.plist.before-prod`) and loads each again, the page last.

## For agents

Test on dev (`jobwatch dev --tree <your worktree>`), never restart or touch prod; deploys are `jobwatch deploy`.
