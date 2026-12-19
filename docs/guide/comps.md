# Comparing opportunities

[← jobwatch guide](README.md)

**Tutorial: Comps and who you know** (1¼ minutes): pay, career value and company health side by side, the
weights, and the people you know at each company.

https://github.com/user-attachments/assets/ee7748ae-163b-4027-bb16-a1d6738ad3fc

The **Comps** tab (and `jobwatch comps`) puts your live opportunities, the applications at screening,
interviewing or offer, side by side as columns, best value first: pay as posted, place, fit score with
must-haves and top gaps, and the people you know there. How far along each one is sits in its own block, [Where
it stands](#where-it-stands-and-your-chance-of-an-offer). Pick anything else to compare, any tracked job or
any company by name (even one you haven't applied to), with the box on the tab or `jobwatch comps KEY
--company NAME`; the choice is remembered in your browser. The highest value in a row (pay, base, offered, fit)
is starred.

What a recruiter tells you about pay is kept per job, and what you know of a company per company. jobwatch looks
none of it up: you type it in, or an assistant over MCP searches the web and records it with its source links.

```
jobwatch comp acme --base 165-195K --bonus "10% target" --equity "40K RSUs over 4 years" --signon 15K \
    --asked 210-230K --offered 180K --note "195K most likely their max" \
    --role product --career-note "observability product, staff IC"
jobwatch health "Acme" --kind tech --listing private --stage "Series B, $50M, 2025" --raised "$80M" --revenue "2x YoY" \
    --headcount growing --layoffs none --rating "4.1 Glassdoor" --risk "one big customer" \
    --sources "https://example.com/acme" --as-of 2026-10-20
```

A field you leave out stays; `''` clears it; `--clear` forgets all of a job's or company's. Health older than
90 days (or with no date) is marked stale. Over MCP the tools are `set_comp`, `set_company_health` and
`get_comps`. `get_comps` gives Claude each fact in words that need no working out (rounds done and left, where a
base came from, each offer's yearly total against the others) and names what your records don't hold, such as an
offer's deadline, the steps of a negotiation or a company's size, so Claude says those are unknown instead of
guessing them. Still check by hand what it can't know: an offer's real deadline, its equity terms, and anything said
on a call you didn't record.

## Pay by the year

What you type is kept as you typed it. Everything `comps` prints, the Comps page, the Recruiter chip and `get_comps`
(its `pay_year`) works the pay out **by the year**, never as a 4-year total, in labelled parts that line up from one
job to the next:

```
base (per year): $180K
bonus (per year): $12.6K (7% target)
equity (per year): about $12.5K a year (1,000 ISO x $10 spread + 2,000 RSU x $20 = $50K over 4 years (4-year vesting assumed, no cliff counted))
one-time sign-on: $15K (not in the yearly total)
total a year: $205.1K (base + bonus + equity)
first year: $220.1K (total a year + sign-on)
```

That came from `--base 180K --bonus "7% target paid twice a year" --equity "1000 ISO at 10 strike + 2000 RSU;
secondary 20/share" --signon 15K` (made-up figures). The rules:

- **Base** is the offer if one was made, else the base they gave, else the posted range. A range gives a range.
- **Bonus**: a percent is a share of the base for the year, however often it is paid ("7% target paid twice a year" is
  7% of the base a year). A dollar figure is the year's. A dollar figure that names a split ("7K twice a year") could be
  each payment or the year, so it is not valued.
- **Equity** is its value spread over its vesting: shares times the share price (the secondary, 409A or the like you
  typed, "20/share"), options by what the price is over the strike ("at 10 strike"), or a dollar grant ("$80K RSUs",
  "40K RSUs") as it is. The vesting is the years you said ("over 3 years"); with none said, **4 years, with no cliff
  counted**, and the line says so. A figure said to be yearly ("$25K a year", "30K/yr") is taken as it is. A range
  ("30-40K a year") gives a range. "per Dana" (who told you) is not a rate.
- **A period left open** is never read as yearly: "per year or grant", "annual or total", "a year, not confirmed" and
  the like leave the equity "not valued (per year or grant not said)", and a dollar bonus "not valued (per year or
  total not said)". Type what you learn and it is valued.
- **Sign-on** is one-time. It is shown apart and never in the total a year; only **first year** adds it.
- **Total a year** = base + bonus + equity, each per year, with the parts it added up.
- **Cash first at a private company.** When its health says it is private (`jobwatch health Initech --listing
  private`, or **Public or private?** on its card), its equity is paper: its shares can't be sold yet. The total is
  then the **cash a year** (base + bonus), which every comparison uses, and the equity is added only in a second
  figure, **with paper equity**, shown beside it. A public company's equity stays in the total. Where neither is
  kept, the equity counts as before and the card and Comps ask.

A part with no figure says so and is never counted as 0. Not typed: "not given". Typed but impossible to turn into a
number (no share price, no strike, a vesting that is unclear such as "TBD" or "performance", options given in dollars,
no amount at all, a bonus percent with no base): "not valued", with the reason. It stays out of the total, and the
total's note says "equity not valued (no share price)"; nothing is guessed. Give the missing price or length and it
is valued.

**The pay part of the suggestion** scores the **base** (the offer, else the base they gave, else the posted range)
against `pay.target`, which is a **base** target (a year). The bonus, equity and sign-on never move the score. When a
bonus or equity could be valued, the pay part's line adds a short second clause with the **total a year** for comparison:

```
$150K base told vs your $180K-$210K base target; total a year $185K (base + bonus + equity)
```

Set the optional `pay.target_total` (a number or a range, like `pay.target`) to see how that total sits against what you
want in all: "...; total a year $185K (base + bonus + equity) is 3% under your $186K-$196K total target". It is
shown only, never scored. The weights are unchanged. Hovering a part on the page shows how it was worked
out (the grant, the vesting assumed) and the words as you typed them.

**Pay chips link to their sources.** A job's pay shows one small chip per source (Posted, Levels, LCA, Recruiter,
Glassdoor, Ask). **Posted pay hides the estimates (LCA, Levels, Glassdoor):** when the posting lists its pay (a range,
a single figure, or only one end of it), the pay row is the Posted chip with Recruiter and Ask beside it, and no Levels,
LCA or Glassdoor chip or placeholder appears on the card, in the details or in "How the pay was worked out". They are
estimates, so they show only for a job with no posted pay, and come back if the posted pay goes away. So that you never
have to take a number on trust, each chip that has a public source is a link, marked
with a small arrow-out icon, that opens the page where you can check it, in a new tab. Hover a chip for what it shows.

**A recruiter's base in the pay's place.** A job whose posting lists no pay, but whose base you kept (`jobwatch comp KEY
--base 180K`, or the Pay details form), shows that base where the pay would be on the application cards, the Interviews
tab and the job's details, as a dashed chip marked "told" (hover: "From the recruiter, not a posted range"). On the
Queue and Today cards it is the Recruiter chip. A posted pay always wins: once the posting lists one, the told base
steps aside and is never written over it.
- **Posted** opens the job posting itself, where the range was printed.
- **Levels** opens the Levels.fyi page jobwatch read the figure from (the company's salary page for that kind of work,
  or its regional page when your region is set), so you can see the level and median it picked. It only appears with
  `pay.levels` on, which is off unless you turn it on.
- **LCA** always opens a search on [h1bdata.info](https://h1bdata.info), an independent site that republishes the DOL's
  H-1B filings: one row per filing, and a page per case number. The Department of Labor publishes them only as
  spreadsheets of 100 MB or more, one per fiscal year and quarter, which a browser cannot open (Chrome's viewer runs
  out of memory), and has no web page for a single filing; so the chip never links to a DOL file. For an employer's
  own filings the search is that employer and job title, all years. For other employers' filings in your home state
  (the chip reads "LCA $119K, all employers"; its hover starts "No H-1B filings found for this employer. This is what
  other employers pay for this title (a market figure, not this company's).") there is no one employer, so it is the
  job title's search over every employer, limited to the job's
  city when the posting names one (h1bdata.info's city field takes a city's name; it has no state field, so a state
  can't be asked for): the hover says what the page lists and that the figure covers the state. The hover also says
  plainly that h1bdata.info is a third-party site, not the DOL; that the figure is computed from the U.S. DOL LCA
  disclosure data (and which file, "FY2026 Q4"); how many filings and from which years; and the case numbers of the
  examples. The site may lag the DOL's newest quarter. In "How the pay was worked out" the example filings are listed
  (case number with a copy button, employer, title, place, wage, level, start year, file), each with its page on
  h1bdata.info, a "Browse these filings" link, and last a labelled **Download the DOL file** (FY2026 Q4, Excel, 100 MB+:
  save it and find a case number in its CASE_NUMBER column), which is a download, never what a click on the chip does.
  When there is no search to offer, the chip is a plain one with no link: its hover says in words where the figure
  comes from ("U.S. DOL LCA disclosure data: no single page shows it"). It never opens the DOL's page that lists every
  year's files for every employer either, which shows no figure and so would only look like proof. A cache made
  before jobwatch kept each filing's file has no file to offer for download until you run `jobwatch lca update
  --links`: one read of the DOL's page, no download, that fills in each file's address and which file each filing is
  in. It is base pay only.
  **Also h1bgrader.com.** [h1bgrader.com](https://h1bgrader.com) is a second third-party site that republishes the
  same data, with a page per employer and year. Its page addresses carry an id the site makes
  (`.../h1b-sponsors/initech-4l0y3do1kx/lca/2026`), so jobwatch can't build one from a name and never fetches the
  site: paste the address of the company's page once, in the Company tab's health form ("H-1B (LCA) page on
  h1bgrader.com") or with `jobwatch health Initech --lca-page https://h1bgrader.com/h1b-sponsors/initech-4l0y3do1kx/lca/2026`
  (any year works: it is kept without the year, and an address that isn't an https h1bgrader.com
  `/h1b-sponsors/<slug>` one is refused). The employer's LCA chip then mentions it in its hover and lists it in "How the
  pay was worked out" as "Also: h1bgrader.com, this employer's FY2026 filings", for the newest fiscal year the figure
  uses. Without one, nothing is shown (no address is guessed), and other employers' filings never get it. It is
  kept with the company's other health notes in your state file, never in the repository.
- **Glassdoor** opens a Glassdoor salary search for the company and job title. The figure on the chip is the one you
  typed in, and Glassdoor has no fixed page for a company that jobwatch could promise, so this is a search that you
  read yourself, not the page the number came from. The link is built from the company and title already on the
  card.
- **Recruiter** and **Ask** are from your own notes and emails, so they are never links; their hover says "From your
  notes". A job you added by hand with no posting link has no link on its Posted chip either.

**Type in what a recruiter said from the job's details.** Open a job's **Details** and click **Pay details** beside
its pay chips, or click the Recruiter, Ask or (dimmed) Glassdoor chip itself (the dimmed ones say "Add what the
recruiter said"; a chip that is a link, such as Posted, stays a link). The same form as on the Comps tab opens as a
dialog above the details: base, bonus, equity, sign-on, what you asked for, what they offered, Glassdoor, role, career
note and a note. Save keeps it (the same as `jobwatch comp`) and the chips and the card behind show it at once, with an
Undo for 8 seconds. Esc closes only the dialog and puts the focus back on the button you used.

Showing a link sends nothing anywhere: no site is contacted until you click it. The same links are in the card's
"How the pay was worked out" (a **Sources** line), and the Comps table's Glassdoor row links to the same search.

**Est. pay.** When a posting lists no pay, jobwatch makes a guess from what it already holds and shows it as one:
an "Est." chip on the job's card (hover for where it comes from), an "Est. pay" line in the digest and queue, a
row on Comps, and `pay_estimate` in the MCP tools `get_comps` and `get_job` (always `estimate: true`, with its
basis). The first source with a figure wins: a base, offer or figure in the note a recruiter gave for this job;
the bases recruiters gave for similar jobs (the same kind of work by title; lowest, middle, highest); the
[H-1B filings](watchlist.md#h-1b-wage-filings-as-a-second-pay-source), the employer's own or, failing that, your
state's for similar work; then Levels.fyi, if `pay.levels` is on. A job with a posted range has no estimate, and
the guess never counts toward the suggestion below. Nothing is looked up or saved:

```
jobwatch comp acme --estimate     # prints the estimate and its basis
```

## Where it stands and your chance of an offer

Comparing value and judging odds are two questions, so Comps keeps them apart. The columns and the suggestion are in
order of what a job is worth if offered. A block under its own caption, **Where it stands**, holds the rest, and
none of it changes the order or the score:

- **Stage**, **Applied** and **Next step**, as you tracked them.
- **Next decision**: the day the process is next likely to move, with where it came from, worked out and not
  typed: the next scheduled interview round, else the follow-up day you set. A date already past is left out.
- **Chance of an offer**: your own estimate, low, medium or high, set with the small control on the row (tap the
  chosen one again to clear it). It saves at once, is marked "Your estimate", and is never computed or guessed.
  From a terminal or an assistant: `jobwatch comp acme --likelihood high` (`--likelihood ""` clears it), or `set_comp`
  with `likelihood`. `jobwatch comps` prints it under "where it stands (not part of the order)".

**The timing note.** When two live applications (not rejected, withdrawn or closed) are expected to decide more than 14
days apart, one line at the top of the tab, and in `jobwatch comps`, names the earliest and the latest company and the
gap: "Initech decides about 12/3; Hooli about 12/26: 23 days apart. You may need to ask the later one to move
faster, or the earlier one for more time." A company with several live jobs counts by its soonest date. With fewer
than two dates, or all within 14 days, there is no note; `get_comps` carries it as `timing`.

## The suggestion

The suggestion at the top ranks the opportunities by plain rules, no model. Its default weights are career value
(25%), pay against your `pay.target`, a base (30%; at target is 80, 10% over 100, 10% under 50), fit score (20%) and
company health (15%: 70 to start, public +10, layoffs -25, shrinking headcount
-10, rating of 4.0+ +10 or under 3.3 -10, a private company with under $20M raised -15, a risk note -10; growing
headcount +10). Pay is the base: what they offered, else the base they gave, else the posted range (the total a
year is shown beside it, not scored; see Pay by the year): the middle of the range, since a nationwide band's top isn't what anyone is paid. Career value
starts from the company's `--kind` (`tech` 80, `consulting` 55, `enterprise` 40: a non-tech business whose IT
builds for itself, like a bank or insurer) and adds the job's `--role` (`product` +15 for building the company's
own product, `customer` +5 for forward-deployed or customer-facing engineering, `internal` -5 for internal tools),
kept between 0 and 100; `--career-note` is a few words of your own, shown but not scored. A part with no real
value to be found takes a default of 50, only as the last resort and never quietly: the page marks its bar as
"not found, default 50 assumed", the card says how many are assumed, and `jobwatch comps` says the same. Store
the real value (Pay details, Company health, a fit score) and the default and its mark go away. Those numbers are one person's goals; say yours with `goals:` (below) and the career part
follows them. Change the weights in the
watchlist; any numbers 0 or more, scaled to add up to 1 (a part you leave out keeps its default, so give all four
to be exact):

```yaml
comps:
  weights: {career: 40, pay: 30, fit: 20, health: 10}
```

The stage is not a part: how far along an application is says nothing about what the job is worth, so it never
moves the score or the order. (Earlier versions weighted it at 10% and listed furthest-along first; a `progress`
weight left in an old watchlist is ignored.) Jobs with the same score keep the order you applied in.

Each opportunity shows its score, every part with the input it came from, and a sentence
on why. `jobwatch comps --missing` lists, per job, each part scored by the default and the exact step that finds
the real value (`jobwatch health ...`, `jobwatch comp ... --role ...`, reading the posting for a fit score).

**Your goals.** Say what you want next, and the career part scores against it instead of the fixed numbers
above (Settings → Your goals, or the watchlist):

```yaml
goals:
  about: "Staff engineer, ten years in security tooling, ready to build product again."
  company_kinds: [tech, consulting, enterprise]   # best first; or: any
  roles: [product, customer, internal]            # what the job builds, best first; or: any
  stages: [growth, startup, public]               # seed to Series B, Series C+, listed; or: any
  track: ic                                       # ic, manager or either
  horizon: "take risks for the next 3-5 years"
  returning: true                                 # coming back after a career break
```

**Coming back after a career break?** `returning: true` (Settings → Your goals, or the first step of setting up)
lets return-to-work programs through your title filters. A returnship is a paid role, often 10 to 20 weeks with a
mentor, for people who stepped away from work to raise a family, care for someone or study. jobwatch spots one by
its title ("Returnship", "ReEntry Program", "Return to Work Program") or by its first paragraphs (a program for
people who took a career break), and gives it a **Returnship** badge whoever you are. It leaves alone the
look-alikes: return on investment, a store's returns, a tax return, a workers' compensation "return to work
coordinator", a reentry program for people leaving prison, and a spacecraft's reentry. Big boards that jobwatch searches by
title words are also searched for "returnship", "return to work" and "reentry". No score changes.

**See return-to-work programs** (beside the choice) lists real programs, each with who it is for, how long it runs,
where, a link to the company's own page and the day that page was last read. `jobwatch returnships` prints the same
list. `jobwatch returnships --check` reads every page again: `ok` (it still describes the program), `gone` (the link
is dead), `changed` (it no longer mentions a return-to-work program) or `unchecked` (the site turned the check away or
is down: open it yourself). `--mark` with it puts today's date on the ones that passed. The list is
`jobwatch/data/returnships.yaml`; a program goes on it only once its official page has been read.

`company_kinds` and `roles` are in order of preference: a kind scores 90, 65 or 40 (first choice best) and a role
adds +10, 0 or -10; one you leave off the list ranks last, and `any` is neutral (65 and 0). Name only one of the
two and the other keeps its fixed rule. Without either, nothing changes from the numbers above. `stages` adds +10,
0 or -10 the same way, for a company whose Company health says how far along it is: public when it's listed, a
startup through Series B, growth stage from Series C on. A company with no stage kept gets nothing either way, and
without `stages` its stage counts for nothing. The suggestion's
input says which choice of yours a job is ("tech company (your 1st choice)"). `about`, `track` and `horizon` are in
your own words and change no score; `about` and the rest are read only if you ask for title suggestions when
setting up. Settings → Your goals also has `pay.target`, a private `pay.floor` (never shown elsewhere) and the
four weights as sliders.

**Worth it.** Today and the apply queue can also be ordered by the same score, with the **Worth it** button (kept
per browser). Every scored card on those two pages shows "worth it N" under its must-haves (once the pay and
the rest have loaded, whatever the order), and hovering it lists the parts. The weights are the same four, scaled to add to 1; pay is the middle of the posted range
(or what a recruiter told you, if kept), career and health come from the company's kept `kind` and health, and
anything with no real value takes the default 50 (the chip's hover says "not found, default 50 assumed"). Only the order changes: fit scores and `filters.min_fit` work as before.
