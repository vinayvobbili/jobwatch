# The watchlist

[← jobwatch guide](README.md)

```yaml
companies:
  - greenhouse:globex
  - lever:spotify
  - {source: ashby, board: initech, name: Initech}
  - {board: ashby:acme, careers: https://acme.example/careers}  # job links go to its own site (see below)
  - workable:acme                                       # apply.workable.com/acme
  - {source: workday, board: umbrella.wd5/UmbrellaCareers, name: Umbrella}  # tenant.wdN/site
  - {source: eightfold, board: acme, name: Acme}      # tenant (or tenant/domain), from a link
  - {source: jibe, board: careers.acme.com, name: Acme}  # a Jibe site's host (job links: /careers-home/jobs/...)
  - rippling:acme                                       # ats.rippling.com/acme/jobs
  - google:google                                       # Google, YouTube, DeepMind in the US (google/any: all)
  - amazon:amazon                                       # Amazon and AWS in the US (amazon/any: all)
  - {source: oracle, board: initech.fa.us2/CX_1001, name: Initech}  # pod.fa.region/site, from a job link
  - smartrecruiters:Initech                             # careers.smartrecruiters.com/Initech
  - {source: avature, board: careers.initech.example/careers, name: Initech}  # an Avature portal: host/portal (max_pages: 60 reads more search pages)
  - icims:initech                                       # careers-initech.icims.com (jobs-initech.icims.com: the host)
  - jobvite:initech                                     # jobs.jobvite.com/initech
  - taleo:initech/ex                                    # initech.taleo.net/careersection/ex (company/section)
  - recruitee:initech                                   # initech.recruitee.com
  - sitemap:careers.example.com                         # a careers site whose sitemap links its job pages
  - hn:whoishiring                                      # HN's Who is hiring thread (whoishiring/3: last 3 months')
  - vc:jobs.example.vc                                  # a VC fund's portfolio job board (host of its jobs page)

filters:
  titles: ["engineer", "architect"]       # the title must match one (see Job titles below)
  exclude_titles: ["intern", "manager"]
  exclude_text: ["penetration test\\w*|red team"]   # regexes on the posting's text; a match rejects the job (a job
                                          # listed without its description passes: only text that's there counts)
  exclude_departments: ["sales"]
  locations: ["remote", "Denver", "Boulder, CO"]
  remote_country: US                      # remote roles must be open in the US ("any" to allow all; or a country
                                          # or region: Canada, UK, IN, EU; see Outside the US below)
  home_state: CO                          # leave out remote roles open only in other states (or "Colorado")
  min_salary: 190000                      # the top of a listed range must reach this
  currency: USD                           # what min_salary is in (default: remote_country's own; USD for the US)
  fx_rates: {EUR: 1.08}                   # your own exchange rates into that currency (default: bundled ones)
  require_salary: false                   # true: drop postings without pay
  max_age_days: 30                        # for jobs added by hand, from alerts, HN or a VC board: a board's are open while listed
                                          # (one with no posting date counts from the day jobwatch first saw it)
                                          # whole days, 1 to 365; leave it out for no limit. Settings: "Hide postings older than"
  min_fit: 70                             # hide jobs whose fit score is below this; unscored jobs still show
  max_travel: 25                          # the most travel (%) you'll accept; leave it out for no limit
  nearby_offices: ["Initech"]             # companies with an office near you: their jobs anywhere show, with a
                                          # warning to ask about that office (`jobwatch offices` finds them)
  known_offices: ["Globex"]               # ones you know have a tech office near you: never doubted
  flags:                                  # not filters: a warning on queued jobs whose posting says this
    "active (TS|top secret)": clearance
    "on-?site 5 days": on-site
  labels:                                 # optional names the page shows for a title or text rule (Settings names them)
    '^(?!.*\bsales\b).*\bengineer\b': Engineers, not sales

staffing_firms: [Acme Tech Group]         # companies you mark as staffing firms (`jobwatch company NAME --staffing`)

keywords:                                 # relevance: title hits count double
  LLM: 3
  RAG: 3
  Python: 2
  "re:agent(s|ic)?": 2                    # "re:" prefix = regex

resume: ~/Documents/resume.pdf            # for fit scores
connections: ~/Downloads/linkedin.zip     # who you know at each company (see below)
scoring:
  backend: claude                         # or local (the default), or agy (Google's Antigravity CLI)
  # model: ...                            # the model fit scores use; default: shortlist-ai's for the backend
  top: 5                                  # score the 5 most relevant new jobs per digest
  auto: true                              # the page scores every new match in the background
  # batch: 10                             # ...this many jobs in a row, then a rest (0: no rests)
  # rest: 10                              # ...of this many minutes
chat:                                     # Ask Pip; leave any of these out for its default
  backend: local                          # claude or local; default: scoring.backend
  claude_model: claude-sonnet-5-5
  # essay_model: claude-opus-5-5          # form essays and prep answers by Claude; default: claude_model
  max_tokens: 1500                        # the longest reply
  max_turns: 24                           # the latest messages of a conversation sent with each question
  # prompt: ...                           # its instructions (Settings > Chat); must keep {today} and {context}
stories: ~/Documents/stories.yaml         # your projects, for drafted prep answers (see Prep sheets)
resume_kit: ~/tools/resume-kit/.venv/bin/resume   # resume-kit's command, to tailor a resume (see Applying); default: `resume` on PATH
prep:                                     # drafted prep (`jobwatch prep KEY --draft`), with the chat's model
  max_tokens: 4000                        # the longest draft
  # prompt: ...                           # its instructions; must keep {context}
pay:                                      # expected pay from Levels.fyi: off unless levels is true (below)
  levels: true
  years: 12                               # your years, for a title with no seniority word
  # region: new-york-city-area            # a Levels.fyi location, for remote jobs and ones near you
  ask_over: 10                            # ask this many percent over the level's median base
  round: 5000                             # rounded up to this (0: not rounded)
  today: 15                               # how many of Today's jobs get looked up
  target: 180000                          # your target base (a year): prep sheets and the Comps pay score (or a range: 180000-210000)
  target_total: 196000                    # optional: the total a year (base + bonus + equity) you'd like; Comps shows how a job's total compares, never scores on it
  floor: 150000                           # your private floor: your own sheet only, never sent to Claude (unless llm.order is set)
suggestions:                              # Companies to watch
  half_life: 30                           # days: a job this old counts half as much as today's
  limit: 10                               # how many companies are listed
  auto_watch: false                       # true: each check adds the boards that meet the rules
  min_jobs: 2                             # matching jobs that make a company worth watching
  never_watch: []                         # companies auto_watch leaves alone (agencies, colleges and staffing_firms are anyway)
  watch_always: []                        # companies auto_watch watches even with no matching job today
  vc_gap: true                            # with auto_watch: weekly, watch verified boards of companies seen only on VC lists
slow_boards:                              # a board this slow to read is read less often
  seconds: 120
  every_days: 2                           # 0: every board on every check
learning:                                 # Skills to build
  timeline: quarter
  jobs: 5                                 # example jobs listed with each skill
display:                                  # the browser page
  theme: system                           # system, light or dark
  width: standard                         # standard, wide or full
  mascot: true                            # false hides Pip, the clickable little bird at the top right of each tab
  today: 10                               # Today's picks, and the digest's length; 0 shows every match
  today_defaults: {fit: 80, pay: 175000, posted: 7}  # the Fit score, Top pay and Posted within (days) chips
                                          # Today opens on; fit and pay unset or 0 are Any, posted unset is 7, 0 is Any
  age_decay: {grace_days: 7, per_day: 0.5, cutoff_days: 120}  # how age lowers a job in Best fit's order (the page guide)
  company: matches                        # a company's page: the open roles your filters pass, or all
  list: cards                             # table: Today and the Queue as a plain table (sort, pick columns, CSV)
pace:                                     # applications a day: counted on Today and the queue, never enforced
  daily: 3                                # 0 turns it off, for when job hunting is your full-time job
  max: 5                                  # from this many on, the rest can wait until tomorrow
apply_next:                               # the order of the queue (see the apply queue guide)
  referral_days: 365                      # a contact counts as a referral if you messaged them this recently; 0 counts all
fetch_every: 6h                           # the page checks the boards this often (90m, 1d; off to stop),
                                          # or at set times: 8am, 2pm, 8pm
```

**Job titles.** A title in plain words matches a posting's title that holds all its words, whole, in any order:
`backend engineer` finds "Backend Engineer", "Senior Backend Software Engineer" and "Software Engineer, Backend".
Out of order, a posting that is another kind of job with the same words is left out: "Sales Engineer, Security" or
"Solutions Engineer - Security" for `security engineer`, "Engineering Manager, Product" or "Product Operations
Manager" for `product manager` (unless your title has that word too). Put a title in quotes (`'"backend
engineer"'`) to match it only as written, or write a regex (`\bsre\b`, `^(?!.*intern).*engineer`), which always
matches as written. `exclude_titles` match as written, never in any order. `jobwatch title-order` shows, on the
jobs already stored, which roles the any-order rule adds for your titles (`--titles` tries others first); it
changes nothing.

**The rules in words.** The page never shows these patterns unless you ask. In Settings > Your search (and the
Filters dialog on Today, and the first run) each list reads as words: a chip per word or phrase (`×` takes one out),
`recruit…` for a word that may go on (recruiter, recruiting), `(maybe relevant)` for an optional word, and a card for
a rule with conditions ("Has director · and one of manager · unless it has engineer…"). Type words in the box under a
list to add them: they are matched exactly as typed (`C++`, `Sr.` and `(contract)` need no escaping), as whole words
(`intern` leaves out Intern, not Internal Tools); end one with `…` (or `...`) to take its endings. A pattern that
can't be put in words faithfully is shown as an advanced rule, by what it finds among your saved jobs, never by a guess
at what it means; give it a name (`labels` above) so it reads well. **Advanced** under each list opens the patterns
themselves. A rule you don't edit is saved exactly as it was written.

**The Job titles card.** Long title rules ("has engineer, one of these levels, one of these topics, but none of these
30 words") read on one card: a sentence with the counts on top; **Try a job title**, where a title (or several pasted
one per line) says Shown or Left out with its deciding words lit, the rule that lets it through, the word that hides
it, or the rule that came closest and what it still needs; **Never show titles with**, the "but none of" words every
rule has, shown once (taking one out, or adding one, changes every rule, with Undo); each rule folded to one line,
named from its words until you name it, opening to its chips; and a box that finds a word among all the rules. `jobwatch rules` prints the same reading in the terminal (`--counts` for
how each list reads, `--try "Senior Data Engineer"`, `--examples` for what each rule finds in your saved jobs).

Relative paths are resolved from the watchlist's folder. State (which jobs you've seen, applied to or
skipped, and their scores) lives in one SQLite file, by default `~/.local/share/jobwatch/state.db`. Settings
shows where it and the cache are; change them in the file (a new state path starts an empty history).

A **new** watchlist made anywhere but `~/.config/jobwatch/config.yaml` (`jobwatch -c trial/jobwatch.yaml ui`,
`jobwatch init PATH`, `$JOBWATCH_CONFIG`), when that default database already exists, gets its own instead: `state:`
and `cache:` lines for a `<name>-data` folder beside it are written into the file, so a second or trial watchlist never
reads or writes the first one's history. To share on purpose, `jobwatch init PATH --share-data`, or delete the two
lines. A watchlist you already have is read as before.

`pay: {levels: true, years: 12}` (off by default) adds an estimate of a queued or viewed job's level and pay from
the company's public salary pages on Levels.fyi, with a link to the page. The ask it suggests is
`pay.ask_over` percent over the level's median base, rounded up to `pay.round`, kept within a posted range. It's meant for personal use: you're
responsible for checking Levels.fyi's terms. What's read stays in the state file and is never put in a digest.
If Levels.fyi refuses jobwatch's requests (HTTP 403), jobwatch says so on the job and asks nothing for a day.
Data: [Levels.fyi](https://www.levels.fyi).

### H-1B wage filings as a second pay source

`pip install 'jobwatch[lca]'` (it adds openpyxl, which reads the Excel files) and run `jobwatch lca update` once.
It reads the U.S. Department of Labor's
[performance data page](https://www.dol.gov/agencies/eta/foreign-labor/performance) for the newest Labor Condition
Application (LCA) disclosure file of the current and the previous fiscal year (the links are found on the page, never
hardcoded), reads robots.txt first, downloads each file (a few hundred MB; a progress line says how far along) and
keeps only the certified, full-time filings and the columns an estimate needs in `lca.db`, next to the state
file. Yearly wages are used as filed; hourly, weekly, bi-weekly and monthly ones become yearly (x 2080, 52, 26, 12).
The cache also keeps each filing's case number and which file (fiscal year and quarter) it came from, and each
file's address, so a figure can be traced to its filings (see [Pay chips link to their
sources](comps.md)). A cache made before the files were kept gets them back with `jobwatch lca update --links`, which
reads the DOL's page once (robots.txt first, the page's own links) and downloads nothing: each filing is matched to the
newest file the page has for its fiscal year, which is the one `update` read, as long as that file's quarter ended
before the cache was made; a year that does not match is said and left unlinked. The Excel files are deleted once
read, and a failed update keeps the cache it had. `jobwatch ui` refreshes the
cache about every 30 days, but only once you have run `jobwatch lca update` yourself.

A job's estimate comes from filings by its company (matched the way `contacts.py` matches company names, so
"Globex Systems, Inc." is "Globex") for the same kind of work and seniority (senior, staff or lead, principal...),
preferring its city, then its state, then the whole US. With `filters.home_state` set, that state's
filings come first (its cities first), never another state's: a remote job listed in another state is worked from
home, so its pay there is what matters. With too few of the employer's filings there, every employer's filings
in the home state for the same kind of work and seniority are used, labeled "all employers", never the whole US. It shows the median and the 25th to 75th percentile base,
how many filings, the prevailing wage levels (I to IV) filed, and a few examples (title, city, wage, year); with
fewer than 3 matching filings there is none. It is an estimate, so a job whose posting lists its own pay has no LCA
chip or working: it shows only when there is no posted pay. For a job with none it shows on the card and details, in
`jobwatch show`, the queue, `get_job`, `list_queued_jobs` and `get_comps` (as `lca_pay`), whether or not Levels.fyi has
anything or is refusing. `jobwatch lca` still computes it for any job.

It is base pay the employer filed for an H-1B, H-1B1 or E-3 hire: not total compensation (no bonus or stock), and
a floor rather than a negotiated number. Titles are the employer's own, so a match is a guess; read the examples.
`jobwatch lca` says what is kept, `jobwatch lca Acme` lists a company's most filed titles and `jobwatch lca Acme
"Senior Software Engineer"` the estimate with the filings behind it. Data: U.S. DOL LCA disclosures.

`fetch_every` (6 hours unless set, at least 1 hour) is how often the browser page checks the boards while it's
open; `off` (or `0`) leaves it to you and `jobwatch fetch`.

## When a company's job pages are offline

Some companies keep listing jobs on their Ashby board while Ashby's own job pages for them say "Page not
found" (they've moved applying to their own site). jobwatch looks at the board's Ashby page once a day while
it fetches. If it's offline, `jobwatch fetch` warns about that board, and each of its jobs says to apply
through the company's own careers site (on Today, in a job's details, in `jobwatch show` and to an AI
assistant). Add the company's careers site to the board, `{board: ashby:acme, careers:
https://acme.example/careers}`, and its jobs link there instead. If the page can't be read, nothing changes.

## When a board fails

Every check reads each board once. When a read fails, jobwatch says why in plain words, tries again where trying
again can help, and stops asking a board that is gone, so a dead board doesn't fill Activity with the same line forever.

**What it says.** Each failure has a kind. The raw error stays in the details (Activity's "Details", the board's
"Details" fold, `jobwatch fetch`'s brackets).

- **Not found (404)**: this board no longer exists at that address. The company usually moved to another job system:
  find its new board (`jobwatch find "Initech"`) and remove the old one.
- **Slow**: timed out. The site took too long to answer.
- **Busy (429)**: the site asked jobwatch to slow down.
- **Server error (502)**: the site had a problem on its side.
- **Blocked**: the site refuses programs, or shows visitors a "prove you're human" page (a bot challenge). jobwatch
  never answers a challenge itself. When it is a challenge, you can pass it yourself, once, with **Solve in browser**
  (below); a site that refuses programs outright (HTTP 401 or 403, robots.txt) can't be helped that way, and its
  jobs come in through your job-alert emails instead.
- **Unreadable**: the site's job list is malformed or isn't the file it should be. A sitemap that is merely broken
  (cut short, a stray character) is still read link by link; a web page where a file should be is "Unreadable", or
  "Blocked" when it is a challenge page.
- **No connection**, **Unavailable** (maintenance, or a redirect to the home page) and **Wrong address** (the board's
  name isn't in the form its source expects).

**What it does about it.**

- A timeout, a dropped connection or a server error (HTTP 500, 502, 504) is asked again within the same check, up
  to twice, after about 3 and then about 6 seconds (jittered, so boards that failed together don't ask again
  together; a `Retry-After` from the site is honoured, up to 30 seconds). A "slow down" (429 or 503) is waited out
  as before. A 404, a 410, a refusal (401, 403) and an unreadable answer are never asked again: asking won't change
  them.
- Said once. A failure is listed in Activity's check entry when it starts and when it changes, not at every check.
  Boards still failing the same way are counted ("1 board still failing the same way") and listed under **Boards
  needing attention** on Activity's Job Boards list, with what's wrong, how long, and the actions that fit.
- Only a board that keeps failing the same hard way is paused: **not found or blocked in 3 checks in a row, over at
  least 2 days**. Activity says so once ("Paused lever:initech: not found for 3 checks. Resume or Remove it under
  Boards needing attention."). A paused board stays on your watchlist and is skipped by every check; it is asked
  again **once a week**, in case the company is back, and resumes by itself if it answers. A slow or erroring
  board is never paused: it shows how often it failed lately ("slow 2 of last 5 checks"), and only once it has
  failed two checks in a row.

**What you can do.** On Activity (Job Boards) and in Settings (Companies you watch) a board that needs you has a
badge ("Paused: not found", "Slow") and buttons:

- **Retry now** reads just that board, with a ticker of the seconds, and says the result next to the button. A paused
  board that answers is resumed.
- **Resume** reads a paused board again from the next check on. Undo for 8 seconds pauses it again.
- **Remove** takes the board off your watchlist (its jobs stay). Undo for 8 seconds puts it back where it was,
  paused if it was paused.
- **Solve in browser**, on a board Blocked by a "prove you're human" check, opens the board's careers page in a
  browser window of jobwatch's own. Pass the check there yourself (a click, a puzzle); the card counts the seconds
  while it waits ("Waiting for you to finish the check in the window… 42 s"). Once the window shows the site,
  jobwatch reads the board in that window, saves its jobs as a check would, closes the window, and the card says what
  it read. It waits 5 minutes at most, then gives up and reads nothing; closing the window stops it too. From the
  terminal: `jobwatch solve Initech` (`--timeout SECONDS`; Ctrl-C stops it).

**After Solve in browser.** The site's clearance stays in jobwatch's own browser profile for that board (in its cache
folder, `~/.cache/jobwatch/browser/`), so later checks read the board in that profile, without a window, for as long
as the site lets them in. When the site asks again, the board is Blocked again, Activity says so once, and the card
says when the check you passed stopped working and offers Solve in browser again. A check never opens a window or
waits for you by itself.

**Read nothing.** When the window gets past the check but the board lists no jobs, that is not a success: an empty
board, a job list in a place its source doesn't read, and a page that didn't really let the window in all look the
same. The card says "Read nothing", whether jobwatch has read jobs from that board before, and what the window asked
and got ("/careers/sitemap.xml: empty (HTTP 200); …"); Activity says it once, the command exits with 1, and no
clearance is kept (an earlier one is dropped). Open the careers page to see whether it lists jobs. `jobwatch solve
Initech --trace trace.json` writes each link read in the window (how it answered, how it began) and the window's own
text at the end, to see why.

What it can't do, honestly:

- jobwatch never solves, skips or hides from a check: a person passes it, in the window, or nothing is read. Its
  browser doesn't pretend not to be driven by a program, and it never reads your own browser's cookies, profile or
  passwords: a check you passed in your everyday browser doesn't count.
- A site decides how long its clearance lasts: days for some, minutes for others, and some check every visit, or
  challenge a browser without a window again at once. Then each check stays Blocked and you press Solve in browser
  when you want that board's jobs.
- It needs Playwright and its Chromium: `pip install 'jobwatch[browser]' && python -m playwright install chromium`.
  Without them the button says so.

**One posting behind a check.** When Read posting on a card meets a "prove you're human" check, the card says so and
offers a way past it, beside Paste the text instead:

- **Open in my browser** (first when the jobwatch browser extension is connected): the posting opens in a new tab of
  your own browser, which most checks let through without asking. Pass the check there if it asks, then click the
  extension's icon and press Save this posting. The card waits, counting the seconds, and fills in and scores the
  job when the text arrives. Cancel stops the wait; after 5 minutes it gives up. The extension can't read another
  site's page until you click its icon, so this one click is yours.
- **Use a jobwatch window** (first without the extension): the posting opens in a browser window of jobwatch's own,
  as for Solve in browser. Pass the check there; jobwatch reads the posting, closes the window and scores the job.
  The card counts the seconds and has Cancel. One window at a time: other blocked cards wait their turn, so nothing
  opens a stream of windows.

Nothing is deleted without you: pausing only skips the board, and your `jobwatch.yaml` is never changed by it. The
counts live in jobwatch's own database; `jobwatch fetch` lists failed, paused and resumed boards the same way.

## Search words for a big board

One read of a searched board returns at most 1,000 results a search. A company with many thousands of openings may
add that many in a day or two, and a title filter written as a regex is applied only to what was read, so a role
that fits can pass by unseen. `search_words` asks the board's own search for each word too:

```yaml
companies:
  - board: workday:initech.wd5/External
    name: Initech
    search_words: [robotics, compiler engineer]
```

- Each word is one search on the company's side (its idea of a match, usually the title and the posting's text),
  read up to 1,000 results. A board takes at most 10 words. Each costs requests on every check, so a few specific
  ones beat many broad ones.
- Words only add. A check still asks what it asked before (a search for each plain-word title filter, or else the
  whole board's newest 1,000) and merges the words' results with it, each role once. Your filters then judge every
  role as usual.
- `words_only: true` (beside `search_words`) reads the board by its words alone: the whole board and the filters'
  title words are no longer asked for. For a giant board whose roles you want only under a few words; a role that
  matches none of them is never seen, so choose the words wide.
- A role missing from a read that was cut, or from a board read by words alone (no whole-board search), is never
  marked closed.
- Boards of these sources take them: `workday`, `eightfold`, `oracle`, `amazon` and `smartrecruiters`. Other boards
  are read whole, or have no search to ask.

```sh
jobwatch search-words --cut                               # which watched boards have more roles than a read takes
jobwatch search-words --cut robotics compiler --dry-run   # try words on each of them: what they add, which to keep
jobwatch search-words Initech robotics --dry-run          # what a word would find that the plain read misses
jobwatch search-words Initech robotics --dry-run --read   # and read those postings: how many pass every filter
jobwatch search-words Initech robotics "compiler engineer"  # save them (they replace the board's words)
jobwatch search-words Initech                             # show them
jobwatch search-words Initech --clear                     # take them off
```

`--cut` and `--dry-run` save nothing. In the page's Settings, editing such a company shows a box for its words, and
the MCP server's `add_board` takes `search_words`. A check that cuts a board's read says so, in its output and on
Activity, and `jobwatch why <posting link>` says when search words would help.

A big board takes a while: one search can be 100 pages, and an Eightfold board is asked a page a second. So every
read is held to a limit.

- A dry run says each step as it goes (on stderr), and `--cut` prints each board's result as soon as that board is
  done. It gives a board 600 seconds (`--max-seconds`) and stops asking sooner if the board says "slow down" three
  requests running; what it found by then is kept and the words it didn't get to are named. Ctrl-C or a `kill` keeps
  it too. Each board's result says how long the plain read took and how much time and how many requests the words add.
- A board that says "slow down" partway through its plain read isn't compared. Try it on its own with more room between
  requests: `jobwatch search-words BOARD WORD... --dry-run --gap 5 --max-seconds 3600`.
- A check gives a board with search words 20 minutes, with the same "slow down" rule. A list that didn't finish is
  kept as far as it got and closes nothing; postings that weren't read are read at a later check. A board that takes
  two minutes or more is then read every couple of days (`slow_boards`).

## Filters for one board

A board can have filters of its own, for jobs your usual ones would hide: a college's adjunct openings, say,
with other titles and hourly pay (which counts as $35 × 2,080 a year against `min_salary`). Each setting under
the board's `filters:` replaces the watchlist's for that board's jobs only; the ones it leaves out stay the
watchlist's. A YAML anchor lets several boards share them:

```yaml
teaching: &teaching                       # any name; only the boards that use it count
  titles: [adjunct, instructor, lecturer, faculty]
  min_salary: 0
companies:
  - greenhouse:globex                     # the watchlist's filters
  - {board: workday:initech.wd1/Careers, name: Initech College, filters: *teaching}
  - board: icims:globexu
    filters: *teaching
```

They count wherever a job is judged: what a searched board is searched for and which postings are read in full,
Today, the digest, the queue's warnings, a company's page, Referrals and job-alert emails (a job an email links
to on one of these boards). A job from a board that isn't watched is judged by the watchlist's filters, or a
track's. The page's Settings keeps them as written; they're changed in the file.

A **track** does the same for a kind of job, by its title, wherever it comes from: a job-alert email's, one added
by link, a watched board's. A job whose title matches one of a track's `titles` (matched like `filters.titles`) is judged by the
watchlist's filters with the track's `filters:` replacing them one by one; the first track that matches counts,
and a board's own filters come before any track.

```yaml
tracks:
  - name: teaching                        # optional, for you
    titles: ['\b(adjunct|instructor|lecturer)\b']
    filters:
      titles: [cyber, security, computer, information technology]
      min_salary: 0
```

## Staffing firms

A staffing or recruiting agency posts a client's job without naming the client. jobwatch guesses from a posting's
wording ("our client", C2C, a name ending in Staffing), and you can say so yourself: `staffing_firms` is a list of
company names, written the way a card shows them (case, punctuation and "Inc." don't matter, as in
`exclude_companies`).

```yaml
staffing_firms: [Acme Tech Group, Globex Staffing]
```

The easy way to change it is `jobwatch company "Acme Tech Group" --staffing` (`--no-staffing` says it isn't one),
the "Mark as a staffing firm" button in a job's details, or the `set_company_staffing` tool. Each prints what changed
and rewrites the file with your comments and layout kept, leaving the old one as `jobwatch.yaml.bak`. A name you
mark is matched against every job's company, so one command covers every job there.

What a mark does, for every job at that company, on every tab, in `jobwatch show`, `queue` and `comps`, and over MCP:

- the card carries the staffing warning ("ask the client's name, and full-time vs contract") and a neutral
  "Staffing firm" tag; its tooltip says whether you marked it or jobwatch guessed from the posting;
- in Apply next the job goes after jobs from other companies that are equal so far (below the place rule), flagged,
  never left out;
- `suggestions.auto_watch` never adds the company's board on its own, as if it were on `suggestions.never_watch`
  (a board you add yourself is still watched, and an application in flight there still counts).

When the guess is wrong, `jobwatch company "Initech" --no-staffing` (or taking a mark off in the page) adds the
company to `not_staffing_firms`: its jobs are no longer guessed to be an agency's.

```yaml
not_staffing_firms: [Initech]
```

Both are lists of their own, not filters: they are not allowed under `filters:`.

### A company's limit on applications

Some employers refuse an application past a number per window, across all their roles ("we limit applicants to 2
applications across all roles per 60 days"). Say so once and jobwatch counts for you:

```sh
jobwatch limit set Initech 2 60   # 2 applications per 60 days
jobwatch limit list               # every limit, how many are used, when the next opens
jobwatch limit clear Initech
```

Over MCP the tool is `set_company_limit`. Every application there counts from the day it was sent, rejected and
withdrawn ones too. Its jobs then carry a chip after the company line ("2 of 2 used, opens Jan 3"; "1 of 2 used, 1
left" while one is free), the job dialog says to hold off with the days sent, and with every slot used Apply next,
the overnight packets and Batch Prepare's quick picks leave them out under Not now until the day the next one opens.
Prepare and Fill still work: a packet made early waits on its Batch Prepare row, marked with the day.

## Finding companies for you

You don't have to name a company. Give your titles and places and jobwatch finds the companies hiring for them. The
first run's **Where to look** step does this. So does **Find companies for me** on a page that watches nothing yet,
and `jobwatch discover --add`. You can go on while it works: Today fills as companies are found.

It reads a starter directory that ships with jobwatch (`jobwatch/data/directory.yaml`):

- **Feeders.** HN's Who is hiring and eight venture funds' portfolio boards, each one board of many companies.
  Startups and tech companies come in through these.
- **Large employers.** About 60 big employers in healthcare, retail, logistics, hospitality and finance. Those
  whose careers board jobwatch can read (about 16 today) are read. The rest wait in the list until `--resolve`
  finds their board.

Each board is listed for your titles, never read in full:

- A board whose search matches places is searched for each title near each place you named ("Registered Nurse
  Boulder").
- Clinical titles (nurse, therapist, pharmacist...) read only the healthcare employers.
- Your own filters judge each role: title, place, pay and age.

A board with a matching role joins your watchlist, and its roles are kept, so they show on Today right away. The next
check reads them in full. A feeder's matching roles each come in under their own company, which then shows under
[Companies to watch](applying.md#companies-to-watch). The run also turns on `suggestions.auto_watch`, so companies
whose jobs keep coming in are watched by its rules.

```bash
jobwatch discover            # what it would watch, with a few matching roles from each board
jobwatch discover --add      # watch them, and keep their roles
```

What it reads and what it doesn't:

- It reads only public job boards, with jobwatch's user agent and each source's own pace.
- Nothing about you is sent beyond the titles and places it searches for.
- It never reads LinkedIn or Indeed. Their jobs reach you through your job-alert emails (Settings → Alerts), and
  those companies are watched too.
- Coverage is best for tech and for large employers. A small local employer (a clinic, a school district, a city)
  comes in through alert emails, or name it yourself.

### Employers near you

Before the directory, the run looks up employers near the places you named, from public lists of local employers.
Each one is a chip in the **Where to look** step: tap to watch it or stop. Those jobwatch can't read are listed with
the reason, in plain words. `jobwatch nearby` shows the same list (`--boards` looks up each board), and
`jobwatch discover --no-nearby` skips it.

- The first list is Medicare's public list of hospitals (data.cms.gov), for clinical titles. It's read once a month
  per state and kept in the cache. Hospitals are grouped into health systems by name.
- A town with no hospital on the list gets the state's largest systems, said as such.
- Offline, an older copy is used, with its date; with none, it says so and the run goes on.
- Recall is modest: a board is found from the employer's name only, and many health systems use hosted careers sites
  whose address the name doesn't give, or a system jobwatch can't read yet (UKG, Infor and others).

**Add one yourself**, beside the chips (and in Settings → Companies you watch), takes a careers link or a name. A board
found is watched. A company whose board can't be found or read can be kept, link only: its jobs are added with a link
or pasted text, and each check looks for its board again (`suggestions.watch_always`).

A new list is a small plug-in in `jobwatch/nearby.py`: a class with `name`, `tlds`, `wanted(titles)`,
`find(places, cache)` and `keep(name, source, board, roles)`, added to `sources_list()`. The board finder does the
rest. `tests/test_nearby.py` shows the contract with a made-up schools list.

### After you add a job

When you add a job by hand (a link or pasted text), jobwatch offers **Watch {company} for new roles?** once. It finds
the board from the job's link or the company's name. **No thanks** is remembered. A company already watched, or a job
from a watched board, gets no offer. `jobwatch add` prints the same offer as a command.

The directory is a list of public careers boards only:

- `jobwatch directory` lists it.
- `--check` peeks at every board, and `--mark` records the date each one answered.
- `--resolve` looks up the board for each company that has none yet, from its careers page (`look:`) or its name,
  and writes each one as it's found. A board guessed from a name can be another company's, so check a few roles
  on each before committing it. It skips a board named by a generic word (`careers`), and one already listed for
  another company.

## Hacker News' Who is hiring

`hn:whoishiring` watches the latest monthly "Ask HN: Who is hiring?" thread; `hn:whoishiring/3` the last three
(up to 12). It's read from HN's search API (hn.algolia.com), which robots.txt allows: one request finds the
threads and one reads each whole, so a run never asks for a post at a time. Each company's post is one job, named
after its company, with every role its first line names in the title ("Senior Engineer, Designer"; roles
listed further on when the first line has none). The place, remote and pay come from that first line
(`Acme | Senior Engineer | Remote (US) | $180k-$220k | link`), and the post's text is the description. The job
links to the company's own job page when the post has one (a posting on a board jobwatch reads first, then that
board, then a careers page), else to the post on HN. Boards it links to are noted with the job, not read: a
company whose post passes your filters shows up under [Companies to watch](applying.md#companies-to-watch), with the board
its post links to when there is one. A post that's deleted or flagged is gone from the thread, so its job closes;
an edited one is read again. Replies, remarks and job seekers' posts aren't jobs. The first line is free text,
so a post written in sentences may come out as "Open roles (see the post)". Posts aren't fit-scored: one lists
several roles, places and links, which a score would read as one job's must-haves; watch the company's board to
score each role.

## VC portfolio job boards

A venture fund's portfolio board lists the open roles at all its companies, often hundreds of them, on one
page. `vc:<host>` watches one, read like HN's thread: each job comes in under its own company, and the board
its link is on (the company's Greenhouse, Lever, Ashby... posting) is noted with it, so a company whose jobs pass
your filters shows up under [Companies to watch](applying.md#companies-to-watch) with that board. Give the host
of the fund's jobs page (`vc:jobs.example.vc`, its list at `/jobs`), or host/path when the list is elsewhere
(`vc:example.vc/portfolio/jobs/`).

```yaml
companies:
  - vc:jobs.example.vc                     # a Consider or Getro board
  - vc:example.vc/portfolio/jobs/          # a fund's own page, its list not at /jobs
```

Boards built on Consider are read from the search API their page uses, newest first; Getro boards and a fund's
own Next.js page are searched for your title words, or read a page at a time when the list is numbered. A board
is thousands of roles, so it's a feeder of new ones: each check reads the newest (up to 10 pages, stopping at
roles older than the newest one already kept), and keeps the ones posted in the last 14 days whose titles have
your title words. A role that passes your filters is read in full from its own posting when that's on a board
jobwatch reads, so it can be scored; else it's kept as listed. A role missing from a later read hasn't closed
(the board lists only its newest): `max_age_days` hides old ones, and a queued one is checked at its own
posting. robots.txt is read first.

## How locations match

A posting can list several places (`London, UK; Remote-Friendly, United States; Austin, TX`), and each one
is checked:

- `remote` matches a place that says remote and is in `remote_country`, or says only "Remote". It also
  matches a posting whose own remote flag is set and that lists a US location. A multi-country remote
  (`Remote - Canada: Select locations; Canada; US`) matches when the US is one of the countries listed.
- A posting whose location is only "Remote" and whose pay is stated only in another country's currency counts as
  abroad: "pay is in INR, so it looks outside the US". It stays when it names your country, states pay in your
  currency too, or states no pay. With a dollar of your own (CAD, AUD), a plain "$" is not taken as US dollars.
- With `home_state` set, a remote role open only in some states is left out unless yours is one of them,
  and one open only in your state ("Remote - Colorado") counts as remote. The states come from the
  posting's places ("Remote - Texas", or a remote posting that lists only states) and its text ("Remote
  locations: California, USA; Nevada, USA", "remote in CA, NV, OR or WA", "must reside in one of the
  following states: ..."). Peeking at the jobs Today's "hidden by your filters" line counts says why: "remote only in CA, NV, OR, WA".
- Any other entry matches as text, so `Denver` matches `Denver, CO, United States`.

## Outside the US

jobwatch started as a US job hunter's tool, and US rules stay the default: `remote_country: US`, pay floors in
dollars. Someone job hunting elsewhere sets two things, in the watchlist or in Settings → Filters (or on the first
run's "How do you want to work?" card):

- `remote_country`: the country (or region) you can work remotely from, by name or code: `Canada`, `CA`, `UK`,
  `Germany`, `DE`, `India`, `IN`, `EU`. A remote place then counts when it names that country ("Remote - Canada",
  "Toronto, ON" with the board's remote flag), a region it is in ("Remote - EMEA" for Germany, "Remote - APAC" for
  India, "Remote - North America" for Canada) or the whole world ("Remote - Worldwide"). "Remote - US" doesn't. A
  bare "Remote" takes its country from the posting's other places, and when nothing says where, the job shows,
  unless its pay is only in another country's currency (see [How locations match](#how-locations-match)). `nearby_offices` and remote-by-arrangement wording count
  in your country, as they do in the US for a US watchlist. `home_state` is for US states only.
- `min_salary` is then in your country's currency (CAD for Canada, EUR for Germany, INR for India), unless you set
  `currency`. A posting paid in another currency is converted at an approximate rate before it's compared: the
  rates ship with jobwatch (the European Central Bank's reference rates of one day; nothing is looked up when the
  filters run), so a job is hidden only when its pay is more than 10% under your floor once converted, and the
  reason says "about": `pay €60K–€70K, about $70K–$82K`. Set `fx_rates` to use your own rates instead (what one
  unit of a currency is worth in yours: `{EUR: 1.6}` with CAD as yours); those are taken as given. A currency with
  no rate (bundled or yours) is never compared, so its jobs are never hidden for their pay.

Pay shows in its own currency everywhere: `€80K–€95K`, `£65K`, `₹25L–₹30L` (lakhs; crores as `Cr`), and other
dollars as before (`$150K–$196K CAD`). A posting with no currency stated is read as US dollars, as it always was.

Pay written in a posting's text is read in its own currency too, the way each place writes it: `€60.000 – €75.000`,
`60 000 – 75 000 EUR brutto`, `CHF 120'000`, `£50k-£60k`, `₹25-30 LPA`, `INR 25,00,000`, a month's pay as the year
it comes to (`€4,500 per month`), and other dollars by their mark (`CA$`, `C$`, `A$`, `S$`, or `CAD` after the
figures). A range is read wherever it stands; one figure only next to a pay word (salary, pay, base, CTC, package,
gross), so "€2 billion in revenue" or "a £500 equipment budget" is never pay. A Hacker News post's pay piece (`€80k`)
and Google's line for the role's own country (`Canada: $86000 - $88000 (CAD)`) count the same way.

The fit scorer is told the country your profile's place names ("Based in Canada (Halifax, Nova Scotia, Canada)",
"Open to remote work within Canada"), as it is told a US state.

Some things stay US-only: `home_state` and "remote only in CA, NV" (US states), the work authorization lines the
scorer is told (the answers file's fields are about the US), the H-1B pay estimates (US Department of Labor filings;
a job placed in another country gets none) and the Google and Amazon boards' default of US roles (watch `google:google/any` or
`amazon:amazon/any` for all of them).

`scripts/intl_compare.py` shows what these rules change on your own stored jobs, against the code before them,
as counts only.
