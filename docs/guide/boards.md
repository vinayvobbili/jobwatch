# Why company boards

[← jobwatch guide](README.md)

Most tech companies post jobs through Greenhouse, Lever, Ashby or Workable, and most large employers through
Workday (some through Eightfold, Oracle Recruiting Cloud, SmartRecruiters or a Jibe careers site), and many
small companies through Rippling. Each publishes open roles as public JSON so anyone can build a careers page, with
no API key or scraping; Google publishes its own (with YouTube's and DeepMind's) as an XML feed for job sites,
Amazon's careers site (amazon.jobs, with AWS) answers its own search in JSON, and Avature careers portals
(company career sites on Avature) list every posting in a sitemap for search engines, iCIMS careers sites
(careers-<company>.icims.com) list theirs in plain pages, and Jobvite careers sites (jobs.jobvite.com/<company>)
list every open role on one page, and Taleo career sections (<company>.taleo.net) answer the search their own
page makes in JSON; and a careers site on its own domain that links every posting in its sitemap,
with schema.org JobPosting markup (JSON-LD, or microdata as SAP SuccessFactors sites write it) on each job page,
is a `sitemap:` board; a lookup by name tries `jobs.<name>.com` and `careers.<name>.com` for one when nothing else
turns up. A site whose sitemap links no job pages is read from its search page instead, when that page lists the
roles at `/job-search/` and links each to `/jobdetail/?jobId=…`. HTTPS is verified against your operating system's trust store, as your browser does, and `SSL_CERT_FILE`
adds certificates of your own. Hundreds of startups post once a month
in Hacker News' "Ask HN: Who is hiring?" thread, which HN's search API serves whole.
jobwatch reads those feeds for the companies on your watchlist:

- **Complete and fresh:** a role appears as soon as the company posts it, not when an aggregator picks it up.
- **Pay ranges:** read from the board's structured fields where they exist (Lever, Ashby), otherwise from
  the posting text. An hourly wage counts as the yearly pay it comes to (2,080 hours), so `$75–$80/hr` is
  held to `min_salary` as $156K–$166K.
- **Polite:** one request per company per run on Greenhouse, Lever, Ashby and Workable (a Jibe site: one per 100
  roles). A Workday, Eightfold or Oracle board can
  list thousands of roles, most of them nothing like yours, so jobwatch searches it for your
  `filters.titles` words and reads a posting in full only when its title passes your title filters, once:
  after that, a run costs a few searches per company. Titles written as regexes can't be searched for, so
  keep a plain word or two ("engineer", "data platform") among them. A board that answers "too many
  requests" (HTTP 429) is asked again after a pause; a posting it still won't serve is kept without its text
  and read on the next run. Eightfold boards are read one request at a time; a posting's own "work site" line (days in the office, or
  how much is from home) decides whether it is remote, and up to 100 stored postings per board are re-read each
  run until they have it. Google's feed is every role it
  has, one request (about 20 MB) a run; jobwatch keeps the ones whose titles have your `filters.titles` words,
  in the US unless the board is `google/any`. Amazon is searched like a Workday board, newest roles first and
  100 a request, one request at a time; each result has the role's full text, so nothing more is read. It keeps
  US roles unless the board is `amazon/any`. A SmartRecruiters board is searched the same way, 24 titles a
  page, and each posting it reads is one page. An Avature portal's sitemap is one request a run; a posting
  whose title has your `filters.titles` words and passes your title filters is read from its page, once, two at
  a time. A portal whose sitemap and RSS feed both answer empty is listed from its public search page instead
  (SearchJobs, the page a visitor sees), at most 20 pages per search word (a portal may show only 9 results a
  page). With no title words in `filters.titles`, a plain word in `filters.locations` (`boulder`, not a regex) is
  searched for instead, so a big portal isn't read whole. A list that stops at the page limit before the portal's own
  total says so ("read 180 of 10+ results ... raise this board's max_pages in the watchlist, or narrow its location
  filter") and is never taken as the whole board: nothing unread is closed. `max_pages: 60` on the board's entry
  raises the limit. `jobwatch discard BOARD` lists the jobs such a read saved that your filters would not keep, and
  `--apply` drops them. An iCIMS site's list is a page of 50 roles a request, and its postings are read the same way. A Jobvite site's whole list is one request. A Taleo career section is searched like a Workday board, newest
  roles first, about 25 a request, two requests at a time and half a second apart; a new posting whose title passes
  your title filters is read from its page, once. A sitemap board's sitemap is one request a run (a few, when it's an
  index of sitemaps), and its postings are read like an Avature portal's. HN's Who is hiring is one request to find the thread and one to read it whole.
  `jobwatch fetch --reread <board>` reads a searched board's stored postings again, as after an update that
  reads its pages better.
- **A search reads at most 1,000 results.** On a searched board with more, the rest are never asked for, so a role
  missing from that list isn't taken as closed. With no plain title word to search for, the 1,000 are of the whole
  board, which on a very big one may reach back a day or less. A check says when a board's read was cut. Saw a role
  elsewhere that jobwatch doesn't have? `jobwatch why <posting link>` reads it, says what your filters make of it,
  and says whether a check's read of its board holds it. Nothing is saved.
- **Search words reach past the 1,000.** A title filter that is a regex is applied after the read, so on a very big
  board it only ever sees the newest roles. `search_words` on the board's entry asks the company's own search for
  each word as well, and the results are merged, each role once (see
  [search words](watchlist.md#search-words-for-a-big-board)). Workday, Eightfold, Oracle, Taleo, Amazon and
  SmartRecruiters boards take them.
- **Within the rules:** it reads public APIs meant for this, and follows robots.txt. SmartRecruiters' own API
  host asks crawlers to stay away, so jobwatch doesn't use it: it reads the company's public careers site
  (careers.smartrecruiters.com, and each posting's page on jobs.smartrecruiters.com), which robots.txt leaves
  open. On an Avature portal it reads only the public pages its robots.txt lets robots read (never a link with
  `qtvc=`, never anything behind a sign-in); on iCIMS, the list and job pages, never its sign-in, referral or
  candidate pages; on Jobvite, the list and job pages, never the apply form; on Taleo (which serves no robots.txt),
  a career section's search and job pages, never anything behind its sign-in; on a sitemap board, its robots.txt, the
  sitemap it names and the job pages robots.txt allows. It never fetches LinkedIn or Indeed pages, which forbid it;
  the Chrome extension reads one in your own browser when you ask ([Reading postings](reading-postings.md)).
  Taleo Business Edition sites (`*.tbe.taleo.net`) are another product and aren't read.
  A board whose site asks visitors to prove they are human is Blocked, and jobwatch never answers that check itself:
  with **Solve in browser** (`jobwatch solve BOARD`) you pass it in a browser window of jobwatch's own, and the same
  pages are then read in that window, and in later checks while the site's clearance lasts (see
  [When a board fails](watchlist.md#when-a-board-fails)).
