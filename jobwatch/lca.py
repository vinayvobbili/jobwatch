"""Base pay filed for H-1B hires, from the U.S. Department of Labor's LCA disclosure data: a second pay source next
to Levels.fyi (levels.py), for personal use.

Every employer that hires on an H-1B, H-1B1 or E-3 visa files a Labor Condition Application naming the job, the
worksite and the wage it will pay. The DOL (OFLC) publishes those filings for each federal fiscal year (Oct 1 to Sep
30) as Excel files, cumulative and updated each quarter, on https://www.dol.gov/agencies/eta/foreign-labor/performance.

`jobwatch lca update` reads that page for the current and the previous fiscal year's newest files (the links are
found on the page, never hardcoded), downloads each one (robots.txt is read first, and requests are a couple of
seconds apart), and keeps only the certified, full-time rows and the columns an estimate needs in a small SQLite
file next to the state file (lca.db). The Excel files are deleted once read. `jobwatch ui` refreshes it about
every 30 days, once it has been asked for by hand. Nothing here is asked of the DOL until then.

An estimate is what an employer filed as the base wage for a title like the job's: a floor the employer promised
an H-1B hire, not total compensation (no bonus or stock), and not a posted range.

The DOL has no web page per filing: its Excel files are the public record, but a file is 100 MB+ and too large for a
browser to open, so no link a reader clicks goes to one. An estimate links to h1bdata.info, an independent site that
republishes the same files, which has a page per case and a search by employer, title and city (no state field): an
employer's filings are searched by employer and title, a market figure (every employer's filings in the home state)
by title alone, in the job's city when it names one. Those links are built here, never fetched (see search_url,
title_search_url and case_url). The cache still keeps each file's address and which file each filing came from, so an
estimate names its example filings by case number and offers each file only as a labelled download, to find a case in
its CASE_NUMBER column.

The DOL's performance page itself (PAGE) lists every fiscal year's files for every employer and shows no figure, so
nothing links to it as evidence. PAGE is only read, by `update` and by `update --links` (link_files), which fills in
the file addresses of a cache built before they were kept with one request to that page and no download.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote, urlencode, urljoin, urlsplit

from . import sources
from .contacts import company_key
from .countries import REGIONS, countries_in
from .levels import seniority
from .models import Job
from .text import in_us, us_states

SITE = "https://www.dol.gov"
PAGE = f"{SITE}/agencies/eta/foreign-labor/performance"  # where the DOL publishes its files: read, never linked to
THIRD_PARTY = "h1bdata.info"  # not the DOL: an independent site indexing the DOL's files, with a page per case
THIRD_PARTY_SITE = f"https://{THIRD_PARTY}"
GRADER = "h1bgrader.com"  # a second independent site republishing the DOL's data: one page per employer and year
GRADER_SITE = f"https://{GRADER}"
CREDIT = "Data: U.S. DOL LCA disclosures"
LABEL = "Base pay filed for H-1B hires (not total compensation)"
FILE = "lca.db"
REFRESH = timedelta(days=30)  # how old the cache may get before the schedule refreshes it
YEARS = 2                     # fiscal years kept: the current and the previous one
PAUSE = 2.0                   # seconds between two requests to the DOL
MIN_FILINGS = 3               # fewer matching filings than this is no estimate
EXAMPLES = 3
US = "US-wide"
MARKET = "all employers"  # the tail of `where` for every employer's filings in the home state
# What a market figure is, in the one wording every place that shows it uses (chip tip, Details, Comps, reports):
MARKET_NOTE = ("No H-1B filings found for this employer. This is what other employers pay for this title "
               "(a market figure, not this company's).")
# Hours in a work year and so on, to turn the unit a wage was filed in into a yearly one:
PER_YEAR = {"year": 1, "month": 12, "bi-weekly": 26, "biweekly": 26, "week": 52, "hour": 2080}
SANE = (30_000, 2_000_000)    # yearly wages outside this are typing errors (a monthly wage filed as yearly...)
COLUMNS = ("CASE_NUMBER", "CASE_STATUS", "FULL_TIME_POSITION", "EMPLOYER_NAME", "JOB_TITLE", "SOC_TITLE",
           "WORKSITE_CITY", "WORKSITE_STATE", "WAGE_RATE_OF_PAY_FROM", "WAGE_RATE_OF_PAY_TO", "WAGE_UNIT_OF_PAY",
           "PW_WAGE_LEVEL", "BEGIN_DATE")


class LcaError(ValueError):
    pass


_last = [0.0]


def _pause(seconds: float):
    time.sleep(max(0.0, _last[0] + seconds - time.monotonic()))
    _last[0] = time.monotonic()


def cache_path(cfg) -> Path:
    """The cache, next to the state file."""
    return Path(cfg.state).expanduser().with_name(FILE)


# -- which files

_LINK = re.compile(r"""href=["']([^"']*LCA_Disclosure_Data_FY(\d{4})_Q([1-4])\.xlsx)["']""", re.I)


def find_files(html: str, years: int | None = YEARS) -> list[tuple[int, int, str]]:
    """(fiscal year, quarter, link) of the newest file of each of the last `years` fiscal years on the page (all of
    them for None), newest first. Quarters are cumulative, so the last one out for a year has all of it."""
    best: dict[int, tuple[int, str]] = {}
    for href, fy, q in _LINK.findall(html):
        if (int(q), href) > best.get(int(fy), (0, ""))[:2]:
            best[int(fy)] = (int(q), urljoin(PAGE, href))
    return [(fy, best[fy][0], best[fy][1]) for fy in sorted(best, reverse=True)[:years]]


def quarter_ends(fy: int, quarter: int) -> datetime:
    """The day a fiscal quarter ends (fiscal year FY runs Oct 1 of FY-1 to Sep 30): its file can't come out before."""
    year, month, day = (fy - 1, 12, 31) if quarter == 1 else (fy, *{2: (3, 31), 3: (6, 30), 4: (9, 30)}[quarter])
    return datetime(year, month, day, tzinfo=UTC)


def file_label(fy: int, quarter: int) -> str:
    return f"FY{fy} Q{quarter}"


def search_url(employer: str | None, title: str | None) -> str | None:
    """h1bdata.info's search for the employer's filings with a title, as the filings spell them (form read from the
    site's own links: index.php?em=&job=&city=&year=); None without both. Never fetched here."""
    employer, title = " ".join((employer or "").split()), " ".join((title or "").split())
    if not (employer and title):
        return None
    return f"{THIRD_PARTY_SITE}/index.php?" + urlencode({"em": employer, "job": title, "city": "", "year": "All Years"})


def title_search_url(title: str | None, city: str | None = None) -> str | None:
    """h1bdata.info's search for every employer's filings with a title (and in one city, when given), for a figure
    that is no one employer's. Its city field takes a city name alone ("Boulder": "Boulder, CO" finds nothing) and it
    has no state field, so a state can't be asked for: with no city the search covers every state. None without a
    title. Never fetched here."""
    title, city = " ".join((title or "").split()), " ".join((city or "").split(",")[0].split())
    if not title:
        return None
    return f"{THIRD_PARTY_SITE}/index.php?" + urlencode({"em": "", "job": title, "city": city, "year": "All Years"})


def grader_page(url: str | None) -> str:
    """An employer's page on h1bgrader.com, as the person pasted it (https://h1bgrader.com/h1b-sponsors/<slug>/lca/2026
    or the page without the tail), kept as `https://h1bgrader.com/h1b-sponsors/<slug>`. The slug carries an id the site
    makes (initech-4l0y3do1kx), so jobwatch can't build it from a name: the person pastes it. ValueError for anything
    else. Never fetched."""
    parts = urlsplit((url or "").strip())
    path = [p for p in parts.path.split("/") if p]
    if (parts.scheme != "https" or (parts.hostname or "").lower() not in (GRADER, f"www.{GRADER}") or parts.port
            or len(path) < 2 or path[0] != "h1b-sponsors"
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,120}", path[1])):
        raise ValueError(f"an LCA page address looks like https://{GRADER}/h1b-sponsors/<company>-<id>/lca/2026 "
                         "(open the company's page there and copy its address)")
    return f"{GRADER_SITE}/h1b-sponsors/{path[1].lower()}"


def grader_url(page: str | None, year: int | None = None) -> str | None:
    """The person's h1bgrader.com page of one employer's LCA filings for a fiscal year (the trailing /lca/<year>
    swapped in); the employer's page itself without a year; None when no page was pasted (never guessed)."""
    try:
        base = grader_page(page) if page else None
    except ValueError:
        return None
    return base and (f"{base}/lca/{year}" if year else base)


def case_url(case: str | None) -> str | None:
    """h1bdata.info's page for one case number (details.php?id=I-200-...); None for anything that is no case number."""
    case = (case or "").strip()
    if not re.fullmatch(r"[A-Za-z]-\d{3}-\d+(?:-\d+)?", case):
        return None
    return f"{THIRD_PARTY_SITE}/details.php?id={quote(case, safe='')}"


# -- reading a file

def yearly(amount, unit) -> int | None:
    """A wage filed per hour, week, bi-week, month or year, as a yearly one; None when it isn't a plausible one."""
    try:
        n = float(str(amount).replace(",", "").replace("$", ""))
    except ValueError:
        return None
    per = PER_YEAR.get(str(unit or "").strip().lower())
    return round(n * per) if per and SANE[0] <= n * per <= SANE[1] else None


# Words an employer's name has in the DOL's files and not on its job board ("Globex Systems, Inc." and "Globex"):
_EXTRA = {"systems", "usa", "us", "america", "americas", "international", "intl"}
_DBA = re.compile(r"\bd\s*/?\s*b\s*/?\s*a\b\.?", re.I)


def employer_key(name: str) -> str:
    """contacts.company_key, and without words like "Systems" too: "Globex Systems, Inc." -> "globex". An employer
    that files under a legal name goes by its trading name: "Globex Holdings LLC d/b/a Globex" -> "globex"."""
    key = company_key(_DBA.split(name)[-1].strip() or name)
    return " ".join(w for w in key.split() if w not in _EXTRA) or key


def job_keys(job: Job) -> list[str]:
    return [k for k in dict.fromkeys(employer_key(n) for n in (job.display_company, job.company)) if k]


def _year(value) -> int | None:
    if hasattr(value, "year"):
        return value.year
    m = re.search(r"\b(20\d\d)\b", str(value or ""))
    return int(m.group(1)) if m else None


def read_rows(path: Path):
    """The certified, full-time rows of an LCA disclosure Excel file as (case, employer, title, city, state, wage
    from, wage to, level, year), streamed so the hundreds of megabytes are never all in memory."""
    try:
        import openpyxl
    except ImportError:
        raise LcaError("reading the DOL's Excel files needs openpyxl: pip install 'jobwatch[lca]'") from None
    wb = openpyxl.load_workbook(path, read_only=True)
    try:
        rows = wb.worksheets[0].iter_rows(values_only=True)
        head = [str(c or "").strip().upper() for c in next(rows)]
        missing = [c for c in COLUMNS if c not in head]
        if missing:
            raise LcaError(f"{path.name}: no {', '.join(missing)} column; did the DOL change its layout?")
        at = {c: head.index(c) for c in COLUMNS}
        for row in rows:
            cell = {c: row[i] if i < len(row) else None for c, i in at.items()}
            # "Certified - Withdrawn" and "Certified - Expired" aren't hires that went ahead.
            if str(cell["CASE_STATUS"] or "").strip().lower() != "certified" \
                    or str(cell["FULL_TIME_POSITION"] or "").strip().upper() != "Y":
                continue
            unit = cell["WAGE_UNIT_OF_PAY"]
            low, high = yearly(cell["WAGE_RATE_OF_PAY_FROM"], unit), yearly(cell["WAGE_RATE_OF_PAY_TO"], unit)
            employer, title = str(cell["EMPLOYER_NAME"] or "").strip(), str(cell["JOB_TITLE"] or "").strip()
            if not (low and employer and title):
                continue
            yield (str(cell["CASE_NUMBER"] or "").strip(), employer, title, str(cell["WORKSITE_CITY"] or "").strip(),
                   str(cell["WORKSITE_STATE"] or "").strip().upper(), low, high,
                   str(cell["PW_WAGE_LEVEL"] or "").strip(), _year(cell["BEGIN_DATE"]))
    finally:
        wb.close()


SCHEMA = """
CREATE TABLE filings (case_no TEXT PRIMARY KEY, fy INTEGER, employer TEXT, ekey TEXT, title TEXT, city TEXT,
                      state TEXT, low INTEGER, high INTEGER, level TEXT, year INTEGER, q INTEGER);
CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT);
"""  # `q`: the quarter of the file a filing was read from; a cache from before it has no such column


def index_file(db: sqlite3.Connection, path: Path, fy: int, say=print, quarter: int | None = None) -> int:
    """Add a file's rows to the cache; how many were kept. A case in two files stays as the first one had it."""
    keys: dict[str, str] = {}
    kept = seen = 0
    batch = []
    for case, employer, title, city, state, low, high, level, year in read_rows(path):
        seen += 1
        if employer not in keys:
            keys[employer] = employer_key(employer)
        batch.append((case, fy, employer, keys[employer], title, city, state, low, high, level, year, quarter))
        if len(batch) >= 5000:
            kept += _insert(db, batch)
            batch = []
            say(f"  indexing FY{fy}: {kept:,} certified full-time filings so far")
    kept += _insert(db, batch)
    return kept


def _insert(db: sqlite3.Connection, batch: list[tuple]) -> int:
    before = db.total_changes
    db.executemany("INSERT OR IGNORE INTO filings VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", batch)
    return db.total_changes - before


def download(url: str, dest: Path, say=print, timeout: float = 60) -> int:
    """Stream a file to `dest`, saying how far along it is; its size in bytes."""
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": sources.USER_AGENT})
    done, shown = 0, -1
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, dest.open("wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            while chunk := resp.read(1 << 20):
                out.write(chunk)
                done += len(chunk)
                step = done * 10 // total if total else done >> 26
                if step != shown:
                    shown = step
                    say(f"  downloading {url.rsplit('/', 1)[-1]}: {done / 1e6:,.0f}"
                        + (f" of {total / 1e6:,.0f} MB" if total else " MB"))
    except urllib.error.HTTPError as e:
        raise sources.SourceError(f"{url}: HTTP {e.code}") from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise sources.SourceError(f"{url}: {e}") from None
    return done


def stale(path: Path, now: datetime | None = None) -> bool:
    """Whether the cache exists and is older than REFRESH. One that was never asked for is not stale: the
    schedule only keeps up what was started by hand."""
    if not path.is_file():
        return False
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            row = db.execute("SELECT v FROM meta WHERE k='updated'").fetchone()
        finally:
            db.close()
    except sqlite3.Error:
        return True
    return not row or (now or datetime.now(UTC)) - datetime.fromisoformat(row[0]) >= REFRESH


def update(path: Path, say=print, get_text=None, fetch=None, robots=None, pause: float | None = None) -> dict:
    """Rebuild the cache from the DOL's newest files for the current and previous fiscal year. It's built beside
    the old one and swapped in when done, so a failed run keeps what was there. `fetch(url, dest)` stands in for
    the download. Returns {"files": [...], "rows": n, "bytes": size of the cache}."""
    from .alerts import Robots
    get_text = get_text or sources.get_text
    robots = robots or Robots(get_text)
    gap = PAUSE if pause is None else pause
    fetch = fetch or (lambda url, dest: download(url, dest, say))
    if not robots.allowed(PAGE):
        raise LcaError(f"{SITE}/robots.txt asks robots not to read {PAGE}")
    _pause(gap)
    say(f"Reading {PAGE}")
    files = find_files(get_text(PAGE))
    if not files:
        raise LcaError(f"{PAGE} links no LCA disclosure files (LCA_Disclosure_Data_FY..._Q....xlsx); "
                       "did the DOL move them?")
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(path.name + ".new")
    new.unlink(missing_ok=True)
    db = sqlite3.connect(new)
    done = []
    try:
        db.executescript(SCHEMA)
        for fy, q, url in files:
            if not robots.allowed(url):
                raise LcaError(f"{SITE}/robots.txt asks robots not to read {url}")
            part = path.with_name(f"lca-download-FY{fy}_Q{q}.xlsx")  # openpyxl wants the .xlsx
            _pause(gap)
            say(f"FY{fy} Q{q}: {url}")
            try:
                size = fetch(url, part)
                n = index_file(db, part, fy, say, q)
            finally:
                part.unlink(missing_ok=True)  # hundreds of MB, and everything needed is in the cache now
            db.commit()
            say(f"  FY{fy} Q{q}: {size / 1e6:,.0f} MB read, {n:,} certified full-time filings kept")
            done.append({"fy": fy, "quarter": q, "url": url, "bytes": size, "rows": n})
        db.execute("CREATE INDEX filings_ekey ON filings (ekey)")
        db.execute("INSERT INTO meta VALUES ('updated', ?)", (datetime.now(UTC).isoformat(),))
        db.execute("INSERT INTO meta VALUES ('files', ?)",
                   (json.dumps([{"fy": f["fy"], "quarter": f["quarter"], "url": f["url"]} for f in done]),))
        db.commit()
        rows = db.execute("SELECT COUNT(*) FROM filings").fetchone()[0]
    except BaseException:
        db.close()
        new.unlink(missing_ok=True)
        raise
    db.close()
    os.replace(new, path)
    say(f"Done: {rows:,} filings in {path} ({path.stat().st_size / 1e6:,.0f} MB)")
    return {"files": done, "rows": rows, "bytes": path.stat().st_size}


def link_files(path: Path, say=print, get_text=None, robots=None, pause: float | None = None) -> dict:
    """Fill in, for a cache built before it kept them, each file's address and which file each filing is in, from one
    read of the DOL's performance page (robots.txt first, the page's own links, nothing downloaded and nothing
    re-indexed). A filing with no quarter kept is matched to the newest file the page has for its fiscal year: what
    `update` read then. That holds only when the cache was made after that file's quarter ended (a file can't be
    older than its quarter), so a year whose newest file is for a later quarter than the cache can have read, or
    that the page no longer lists, is left as it was: its chips stay unlinked. Returns {"fetched": pages read,
    "linked": [{fy, quarter, url, rows}], "unlinked": [{fy, rows, why}]}."""
    from .alerts import Robots
    if not path.is_file():
        raise LcaError(f"no LCA data at {path}: run `jobwatch lca update` first")
    db = sqlite3.connect(path)
    try:
        if "q" not in {r[1] for r in db.execute("PRAGMA table_info(filings)")}:
            db.execute("ALTER TABLE filings ADD COLUMN q INTEGER")
        todo = dict(db.execute("SELECT fy, COUNT(*) FROM filings WHERE q IS NULL GROUP BY fy"))
        if not todo:
            say("Every filing's file is already known: nothing to fill in")
            return {"fetched": 0, "linked": [], "unlinked": []}
        row = db.execute("SELECT v FROM meta WHERE k='updated'").fetchone()
        built = datetime.fromisoformat(row[0]) if row else None
        get_text = get_text or sources.get_text
        robots = robots or Robots(get_text)
        if not robots.allowed(PAGE):
            raise LcaError(f"{SITE}/robots.txt asks robots not to read {PAGE}")
        _pause(PAUSE if pause is None else pause)
        say(f"Reading {PAGE}")
        newest = {fy: (q, url) for fy, q, url in find_files(get_text(PAGE), None)}
        linked, unlinked = [], []
        for fy, rows in sorted(todo.items(), reverse=True):
            if fy not in newest:
                unlinked.append({"fy": fy, "rows": rows, "why": f"the page lists no FY{fy} file"})
            elif built is None or quarter_ends(fy, newest[fy][0]) > built:
                newest_label = file_label(fy, newest[fy][0])
                unlinked.append({"fy": fy, "rows": rows, "why": f"the page's newest file ({newest_label}) is for a "
                                 "quarter that ended after this cache was made, so it is not the one read"})
            else:
                q, url = newest[fy]
                db.execute("UPDATE filings SET q=? WHERE fy=? AND q IS NULL", (q, fy))
                linked.append({"fy": fy, "quarter": q, "url": url, "rows": rows})
        if linked:
            kept = db.execute("SELECT v FROM meta WHERE k='files'").fetchone()
            files = {(f["fy"], f["quarter"]): f for f in json.loads(kept[0])} if kept else {}
            files.update({(f["fy"], f["quarter"]): {k: f[k] for k in ("fy", "quarter", "url")} for f in linked})
            db.execute("INSERT OR REPLACE INTO meta VALUES ('files', ?)", (json.dumps(list(files.values())),))
        db.commit()
    finally:
        db.close()
    for f in linked:
        say(f"  {file_label(f['fy'], f['quarter'])}: {f['rows']:,} filings linked to {f['url']}")
    for f in unlinked:
        say(f"  FY{f['fy']}: {f['rows']:,} filings left unlinked: {f['why']}")
    return {"fetched": 1, "linked": linked, "unlinked": unlinked}


# -- matching a job

# Words that say the level, which levels.seniority reads, and filler, left out of a title when comparing titles.
_NOISE = {"a", "an", "and", "of", "the", "for", "in", "to", "at", "remote", "us", "usa", "i", "ii", "iii", "iv", "v",
          "vi", "sr", "jr", "senior", "staff", "principal", "lead", "junior", "associate", "entry", "level",
          "distinguished", "fellow", "director", "head", "hybrid", "onsite", "contract"}
_ABBREVIATIONS = {"swe": ("software", "engineer"), "sde": ("software", "engineer"),
                  "sre": ("site", "reliability", "engineer"), "ml": ("machine", "learning"),
                  "qa": ("quality", "assurance")}


def _stem(word: str) -> str:
    if len(word) > 6 and word.endswith("ing"):
        return word[:-3]
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _words(text: str) -> frozenset[str]:
    out = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        out.extend(_ABBREVIATIONS.get(w, (w,)))
    return frozenset(_stem(w) for w in out if w not in _NOISE and not w.isdigit())  # digits: a posting's id


def title_words(title: str) -> list[frozenset[str]]:
    """The words of a title that say what the work is, as the readings to try: "Senior Software Engineer,
    Platform" -> {software, engineer} (the team after a comma left out), then the whole title's. Seniority words
    (levels.seniority reads those), filler and numbers aren't words of the work."""
    plain = re.sub(r"\([^)]*\)", " ", title)
    head = plain.split(",")[0]
    readings = [_words(head)] if len(head.split()) > 1 else []
    return [r for r in dict.fromkeys([*readings, _words(plain)]) if r]


# Words of a title that name the kind of role, or only loosely the field: sharing them says little. The rest of a
# title's words (security, network, data, machine...) are its specialty, and a match has to keep the job's.
_ROLE = {"engineer", "engineering", "developer", "development", "analyst", "manager", "specialist", "consultant",
         "architect", "programmer", "scientist", "administrator", "designer", "technician", "officer", "professional",
         "member", "technical"}
_FIELD = {"system", "software", "application", "platform", "technology", "information", "computer"}


def _agrees(job: frozenset[str], other: frozenset[str]) -> bool:
    """Whether a filing title keeps what the job's title is about: every specialty word of the job's is in the
    filing's ("Security Systems Engineer" is not "Systems Engineer"), a job with none matches no filing that has
    some, and a filing of role words alone ("Engineer II") shares nothing but the role."""
    mine, theirs = job - _ROLE - _FIELD, other - _ROLE - _FIELD
    if (mine and not mine <= other) or (not mine and theirs):
        return False
    return not (job - _ROLE) or bool((job - _ROLE) & other)


def same_work(job_words: list[frozenset[str]], other: list[frozenset[str]]) -> bool:
    """Whether two titles name the same kind of work: their shared words are most of both (Dice, 0.6), by any of
    the job's readings against the filing's whole title, and the specialty words agree (_agrees)."""
    return bool(other) and any(2 * len(j & other[-1]) / (len(j) + len(other[-1])) >= 0.6 and _agrees(j, other[-1])
                               for j in job_words)


def percentile(values: list[int], p: float) -> int:
    v = sorted(values)
    at = (len(v) - 1) * p
    low = int(at)
    return round(v[low] + (v[min(low + 1, len(v) - 1)] - v[low]) * (at - low))


@dataclass
class Estimate:
    company: str                # as the employer filed its name
    title: str                  # the filing title most of the matches had
    where: str                  # "Boulder, CO", "CO" or "US-wide"
    count: int                  # filings matched
    median: int                 # yearly base
    p25: int
    p75: int
    levels: dict[str, int]      # prevailing wage levels (I to IV) the filings were at, and how many each
    examples: list[dict]        # the newest few: case, employer, title, city, state, wage, level, year, file, case_url
    why: list[str]
    years: tuple[int, int] | None = None  # the years the jobs start in
    url: str | None = None      # the newest disclosure file the filings are in; None when no file is known (never PAGE)
    files: list[dict] = field(default_factory=list)  # {fy, quarter, label, url} of each file they are in, newest first
    search_url: str | None = None  # h1bdata.info's search: this employer and title, or (market) the title alone
    search_city: str = ""       # the one city a market search is limited to ("" = every state: no state field)
    credit: str = CREDIT
    label: str = LABEL
    rows: list[dict] = field(default_factory=list, repr=False)  # every match, newest first (not in to_dict)

    @property
    def market(self) -> bool:
        """True for the market tier: every employer's filings for the title, none of them this employer's."""
        return self.where.endswith(MARKET)

    def line(self) -> str:
        """ "H-1B filings by Initech Inc: median $168K base (25th–75th $155K–$182K), 42 filings (CO)", or for the
        market "H-1B filings, all employers (none by this employer): median $168K base (...), 42 filings (CO)" """
        k = lambda n: f"${n / 1000:.0f}K"  # noqa: E731
        who = ("H-1B filings, all employers (none by this employer)" if self.market
               else f"H-1B filings by {self.company}")
        where = self.where.split(",")[0] if self.market else self.where
        return (f"{who}: median {k(self.median)} base (25th–75th {k(self.p25)}–{k(self.p75)}), "
                f"{self.count} filing{'s' if self.count != 1 else ''} ({where})")

    def downloads(self) -> list[dict]:
        """{label, url} of each DOL file the filings are in, to offer as a labelled download only: a file is 100 MB+
        of Excel, too large for a browser to open. Never the performance page (PAGE), which is no file."""
        return [{"label": f["label"], "url": f["url"]} for f in self.files
                if f.get("url") and f["url"].rstrip("/") != PAGE]

    def to_dict(self) -> dict:
        return {**{k: v for k, v in asdict(self).items() if k != "rows"}, "line": self.line(), "market": self.market,
                "note": MARKET_NOTE if self.market else None}


def describe(e: dict) -> str:
    """One example filing in a line: "Senior Engineer, Austin TX, $150,000 (2026), level II, case I-200-..." """
    return (f"{e['title']}, {e['city'].title()} {e['state']}, ${e['wage']:,}" + (f" ({e['year']})" if e["year"] else "")
            + (f", level {e['level']}" if e.get("level") else "") + (f", case {e['case']}" if e.get("case") else "")
            + (f" in {e['file']}" if e.get("file") else ""))


def _by_recency(row: dict):
    return row["year"] or 0, row["wage"]


class Index:
    """The cache, read-only."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.db.row_factory = sqlite3.Row
        self._states: dict[tuple[str, ...], list[dict]] = {}
        self._files: dict[tuple[int, int], str] | None = None

    @classmethod
    def open(cls, path: Path) -> Index | None:
        """The cache at `path`, or None when it hasn't been made (or can't be read)."""
        if not path.is_file():
            return None
        try:
            db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
            db.execute("SELECT 1 FROM filings LIMIT 1")
        except sqlite3.Error:
            return None
        return cls(db)

    def close(self):
        self.db.close()

    def info(self) -> dict:
        row = self.db.execute("SELECT v FROM meta WHERE k='updated'").fetchone()
        years = self.db.execute("SELECT fy, COUNT(*) n FROM filings GROUP BY fy ORDER BY fy DESC").fetchall()
        rows = sum(r["n"] for r in years)
        try:
            unlinked = self.db.execute("SELECT COUNT(*) FROM filings WHERE q IS NULL").fetchone()[0]
        except sqlite3.Error:  # a cache from before the quarter was kept
            unlinked = rows
        return {"updated": row[0] if row else None, "rows": rows, "years": {r["fy"]: r["n"] for r in years},
                "unlinked": unlinked}

    def files(self) -> dict[tuple[int, int], str]:
        """{(fiscal year, quarter): address} of the files the cache was built from; empty for a cache from before
        it kept them (`jobwatch lca update --links` fills them in without downloading anything)."""
        if self._files is None:
            self._files = {}
            try:
                row = self.db.execute("SELECT v FROM meta WHERE k='files'").fetchone()
                self._files = {(f["fy"], f["quarter"]): f["url"] for f in json.loads(row[0])} if row else {}
            except (sqlite3.Error, ValueError, KeyError, TypeError):
                pass
        return self._files

    def _rows(self, where: str, args: list) -> list[dict]:
        return [{"case": r["case_no"], "employer": r["employer"], "title": r["title"], "city": r["city"],
                 "state": r["state"], "wage": r["low"], "high": r["high"], "level": r["level"],
                 "year": r["year"] or r["fy"], "fy": r["fy"], "q": r["q"] if "q" in r.keys() else None,
                 "words": title_words(r["title"]), "rank": (seniority(r["title"]) or (None,))[0]}
                for r in self.db.execute(f"SELECT * FROM filings WHERE {where}", args)]

    def employer_rows(self, keys: list[str]) -> list[dict]:
        if not keys:
            return []
        return self._rows(f"ekey IN ({','.join('?' * len(keys))})", keys)

    def state_rows(self, states: list[str]) -> list[dict]:
        """Every employer's filings in those states, read once per Index (a home state's market)."""
        key = tuple(sorted(states))
        if key not in self._states:
            self._states[key] = self._rows(f"state IN ({','.join('?' * len(key))})", list(key)) if key else []
        return self._states[key]

    def titles(self, keys: list[str], limit: int = 15) -> list[dict]:
        """An employer's most filed titles, with how many filings and the median base of each."""
        by: dict[str, list[int]] = {}
        for r in self.employer_rows(keys):
            by.setdefault(r["title"].lower(), []).append(r["wage"])
        top = sorted(by.items(), key=lambda kv: -len(kv[1]))[:limit]
        return [{"title": t, "count": len(w), "median": percentile(w, 0.5)} for t, w in top]

    def estimate(self, keys: list[str], title: str, cities: list[str] = (), states: list[str] = (),
                 anywhere: bool = True, market: bool = False) -> Estimate | None:
        """Filings by the employer for the same kind of work at the same seniority: those in one of the cities
        if there are MIN_FILINGS, else in one of the states, else (when `market`) every employer's in those states,
        else (when `anywhere`) the employer's anywhere in the US; None when even that is fewer than MIN_FILINGS."""
        words = title_words(title)
        home_city = next((c.split(",")[0].strip() for c in cities if c), "")
        rank = (seniority(title) or (None,))[0]
        alike = lambda rows: [r for r in rows if r["rank"] == rank and same_work(words, r["words"])]  # noqa: E731
        matches = alike(self.employer_rows(keys))
        cities = {c.lower() for c in cities if c}
        # A cache built before employer_key read a trading name keeps the old ekey, so the employer's own filings in
        # the market's rows are found by name here: they're this employer's, never "all employers".
        own = lambda: [r for r in alike(self.state_rows(states)) if employer_key(r["employer"]) in keys]  # noqa: E731
        tiers = ((lambda: matches, lambda r: r["city"].lower() in cities, "{city}"),
                 (lambda: matches, lambda r: r["state"] in states, "{state}"),
                 *([(own, lambda r: True, "{state}")] if market and states else []),
                 *([(lambda: alike(self.state_rows(states)), lambda r: True, "{state}, " + MARKET)]
                   if market and states else []),
                 *([(lambda: matches, lambda r: True, US)] if anywhere else []))
        for rows, test, tier in tiers:
            near = sorted((r for r in rows() if test(r)), key=_by_recency, reverse=True)
            if len(near) >= MIN_FILINGS:
                where = tier.format(city=f"{near[0]['city'].title()}, {near[0]['state']}", state=", ".join(states))
                break
        else:
            return None
        wages = [r["wage"] for r in near]
        common = lambda field_: Counter(r[field_] for r in near).most_common(1)[0][0]  # noqa: E731
        levels = dict(sorted(Counter(r["level"] for r in near if r["level"]).items()))
        known = self.files()
        label = lambda r: file_label(r["fy"], r["q"]) if (r["fy"], r["q"]) in known else None  # noqa: E731
        examples = [{**{k: r[k] for k in ("case", "employer", "title", "city", "state", "wage", "level", "year")},
                     "file": label(r), "case_url": case_url(r["case"])} for r in near[:EXAMPLES]]
        files = [{"fy": fy, "quarter": q, "label": file_label(fy, q), "url": known[(fy, q)]}
                 for fy, q in sorted({(r["fy"], r["q"]) for r in near if (r["fy"], r["q"]) in known}, reverse=True)]
        years = [r["year"] for r in near if r["year"]]
        seen = ", ".join(f"{lv} x{n}" for lv, n in levels.items())
        same = ", the same seniority as the job's title" if rank is not None else ""
        employers = len({r["employer"] for r in near})
        who = common("employer") if employers == 1 else f"{employers} employers"
        why = [f"{len(near)} certified full-time LCA filings by {who} for titles like "
               f"\"{common('title')}\" ({where}){same}",
               "Each is the base wage the employer filed for an H-1B hire: no bonus or stock, and a floor rather "
               "than a negotiated number",
               *([f"Prevailing wage levels filed: {seen}"] if levels else []),
               "Examples: " + "; ".join(describe(e) for e in examples)]
        company = common("employer")
        market_tier = where.endswith(MARKET)
        return Estimate(company=company, title=common("title"), where=where, count=len(near),
                        median=percentile(wages, 0.5), p25=percentile(wages, 0.25), p75=percentile(wages, 0.75),
                        levels=levels, examples=examples, why=why,
                        years=(min(years), max(years)) if years else None, rows=near,
                        url=files[0]["url"] if files else None, files=files,
                        # other employers' filings in the home state are no one employer's: the search is the title's
                        # (in the job's city, if it names one), never an employer's
                        search_url=(title_search_url(common("title"), home_city) if market_tier
                                    else search_url(company, common("title"))),
                        search_city=home_city if market_tier else "")


def places(job: Job, home_state: str = "") -> tuple[list[str], list[str]]:
    """(cities, states) of a job's locations: "Boulder, CO" -> Boulder, CO. Remote ones name no city. With a
    home state, only it: the person works from there whatever state a remote posting names, so only the job's
    cities in that state count."""
    cities, states = [], []
    for loc in job.locations:
        here = us_states(loc)
        if home_state and home_state not in here:
            continue
        states += here
        head = loc.split(",")[0].strip()
        if head and not re.search(r"remote|united states|usa|hybrid", head, re.I) and not us_states(head):
            cities.append(head)
    return cities, [home_state] if home_state else list(dict.fromkeys(states))


def abroad(job: Job) -> bool:
    """The job is outside the US: its places (or its country) name another country and none is in the US. US
    filings say nothing of pay in Toronto or Berlin."""
    named = [p for p in [*job.locations, job.country or ""] if p]
    if not named or any(in_us(p) for p in named):
        return False
    return any(c != "united states" and c not in REGIONS for p in named for c in countries_in(p))


def for_job(index: Index | None, job: Job, home_state: str = "", *, unposted_only: bool = False) -> Estimate | None:
    """The job's estimate from the cache; None without a cache, a job outside the US (abroad), an employer filed
    under another name, or fewer than MIN_FILINGS matches (then nothing is shown, never a guess). With a home state
    (filters.home_state), only its filings count, never another state's or the whole country's: the employer's there
    first, else every employer's there for the same kind of work and seniority (its market), since few employers file
    three for one title in any one state. `unposted_only`: the page's way, LCA being only an estimate, so a job whose
    posting lists its pay (job.pay()) gets none and the cache is not even read for it."""
    if index is None or (unposted_only and job.pay()) or abroad(job):
        return None
    cities, states = places(job, home_state)
    return index.estimate(job_keys(job), job.title, cities, states, anywhere=not home_state, market=bool(home_state))


def for_one_job(cfg, job: Job, *, unposted_only: bool = False) -> Estimate | None:
    if unposted_only and job.pay():
        return None
    index = Index.open(cache_path(cfg))
    try:
        return for_job(index, job, cfg.filters_for(job).home_state, unposted_only=unposted_only)
    finally:
        if index:
            index.close()


def as_dict(est: Estimate | None) -> dict | None:
    return est.to_dict() if est else None
