"""A board behind a bot check ("prove you are human"), passed by you in a browser window jobwatch opens.

jobwatch reads boards with its own HTTP client, and a site's bot protection (a firewall or a CDN's bot check) can
answer it with a challenge page in place of the job list (sources.CHALLENGED; failures.py says Blocked). A check
passed in your own browser doesn't help: jobwatch never reads your browser's cookies or profile. `solve` opens the
board's careers page in a visible browser window with a profile of jobwatch's own (one per board, under the cache
folder), waits while you pass the check there, then reads the job list in that window, through the board's own
source, the way a check would (watch.fetch_all), and saves what it found.

The clearance the site gives that window stays in jobwatch's profile, so later checks read the board in the same
profile, headless (read_cleared), for as long as the site honours it. When the site asks again, the board is Blocked
again with when its clearance stopped working (Store.lose_clearance), and Solve in browser is offered again: it is
never opened by itself, and a check never waits on you. jobwatch never answers the check itself, nor hides that its
browser is driven by a program: a person passes it, in the window, or nothing is read.

Needs Playwright and its Chromium: pip install 'jobwatch[browser]' && python -m playwright install chromium."""

from __future__ import annotations

import importlib.util
import json
import queue
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from . import failures, sources
from .config import Board, Config
from .filters import board_reads

INSTALL = "pip install 'jobwatch[browser]' && python -m playwright install chromium"
MISSING = f"Passing a site's check in a browser window needs Playwright and its Chromium: {INSTALL}"
WAIT = 300.0      # seconds the window waits for you to pass the check, then gives up (nothing is read)
SETTLE = 15.0     # seconds a later, headless read waits for a page that is between the check and the site
ROUNDS = 3        # times the window can ask you: the careers page, then the page the site still challenged
POLL = 0.5        # seconds between looks at the window
OPEN_TIMEOUT = 60_000  # ms for the window to load a page
READ_TIMEOUT = 30.0    # seconds for one read in the window

Tick = Callable[[str, float], None]  # (stage: opening, waiting or reading; seconds since the start)


class BrowserMissing(RuntimeError):
    """Playwright or its Chromium isn't installed: the message says how to install them."""


class Stopped(Exception):
    """The window was closed, or Ctrl-C pressed, before jobwatch was done: nothing more is read. Not a
    sources.SourceError, so a check that is stopped records no failure for the board."""


def missing() -> str:
    """Why a browser window can't be opened here (MISSING), or "" when Playwright is installed. Its Chromium is only
    known missing when the window fails to open (BrowserMissing says so then)."""
    return "" if importlib.util.find_spec("playwright") else MISSING


def profile_dir(cfg: Config, entry: str) -> Path:
    """jobwatch's own browser profile for one board: where the clearance a site gives its window is kept. Never the
    person's own browser profile."""
    return cfg.cache / "browser" / re.sub(r"[^\w.-]+", "_", entry)


def board_named(cfg: Config, name: str) -> Board:
    """The watched board with this entry, board or name, as `fetch --only` and Retry now find it."""
    found = next((b for b in cfg.boards if name.lower() in {b.entry.lower(), b.board.lower(), (b.name or "").lower()}),
                 None)
    if not found:
        raise ValueError(f"no watched board named {name}: see `jobwatch list`")
    return found


class Browser:
    """A Chromium with jobwatch's own persistent profile, run in a thread of its own: Playwright's sync API must be
    used from the thread that started it, while a board is read from a check's worker threads. `call(fn)` runs
    fn(page) there and returns what it returns (or raises what it raised); `get` reads a link in the page, as
    sources' readers do. `prepare(context)` runs once the browser is up, before any page is opened (tests route
    its requests to a made-up site). Closing it (or `stop`) fails whatever waits on it with Stopped."""

    def __init__(self, profile: Path, headless: bool = False, prepare: Callable | None = None):
        self.profile, self.headless, self.prepare = profile, headless, prepare
        self.asked: list[dict] = []  # each link read in the window and how it answered (asked_entry), in order
        self.stop = threading.Event()
        self._jobs: queue.Queue = queue.Queue()
        self._ready: Future = Future()
        self._thread: threading.Thread | None = None

    def __enter__(self) -> Browser:
        self.open()
        return self

    def __exit__(self, *exc):
        self.close()

    def open(self):
        """Start the browser (once); raises BrowserMissing, or the error it failed with."""
        if not self._thread:
            self._thread = threading.Thread(target=self._run, name="jobwatch-browser", daemon=True)
            self._thread.start()
        self._ready.result()

    def close(self):
        self.stop.set()
        self._jobs.put(None)
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(15)

    def call(self, fn: Callable):
        if self.stop.is_set() or not (self._thread and self._thread.is_alive()):
            raise Stopped("the browser window is closed")
        fut: Future = Future()
        self._jobs.put((fn, fut))
        return fut.result()

    def get(self, url: str, timeout: float = READ_TIMEOUT, body: dict | None = None):
        """A link read in the window, with the clearance its profile has: like sources.get_text for a page or a file,
        like sources.get_json for JSON (and `body` POSTs it as JSON). Raises what sources' readers raise."""
        return self.call(lambda page: _in_page(page, url, timeout, body, self.asked))

    def window(self, chars: int = 20000) -> dict:
        """What the window shows now (for --trace): its link, title, the page's text as a person reads it, whether it
        still shows a bot check, the page's size, how many links it has and how many go to a posting, the markup
        around the first of those, and the names (never the values) of the cookies its profile holds."""
        def look(page):
            html = page.content()
            seen = page.evaluate(_LOOK)
            return {"url": page.url, "title": page.title(), "text": seen["text"][:chars],
                    "bot_check": sources.challenge_page(html), "html_chars": len(html), "links": seen["links"],
                    "job_links": seen["jobs"], "job_link_samples": seen["samples"], "forms": seen["forms"],
                    "paging": seen["paging"], "markup": sources._around_job_link(html),
                    "cookie_names": sorted({c["name"] for c in page.context.cookies()})}
        return self.call(look)

    def look_at(self, url: str, settle: float = 10.0) -> dict:
        """Take the window to `url` and say what it shows once the page has settled (a page that fills its list in
        with a script has it then), for --trace. A page that won't load says why instead."""
        def go(page):
            from playwright.sync_api import Error

            try:
                page.goto(url, wait_until="domcontentloaded", timeout=OPEN_TIMEOUT)
                try:
                    page.wait_for_load_state("networkidle", timeout=settle * 1000)
                except Error:  # a page that never goes quiet: what is there is what is looked at
                    pass
            except Error as e:
                return {"url": url, "error": str(e).splitlines()[0]}
            return None
        failed = self.call(go)
        return failed or self.window()

    def _run(self):
        try:
            from playwright.sync_api import Error, sync_playwright
        except ImportError:
            self._ready.set_exception(BrowserMissing(MISSING))
            return
        try:
            with sync_playwright() as p:
                try:
                    # the full Chromium, headed or not, so a profile made in the window reads the same headless
                    context = p.chromium.launch_persistent_context(
                        str(self.profile), headless=self.headless, channel="chromium", no_viewport=not self.headless)
                except Error as e:
                    if "Executable doesn't exist" in str(e) or "playwright install" in str(e):
                        raise BrowserMissing(MISSING) from None
                    raise
                try:
                    if self.prepare:
                        self.prepare(context)
                    page = context.pages[0] if context.pages else context.new_page()
                    self._ready.set_result(None)
                    self._serve(page)
                finally:
                    try:
                        context.close()
                    except Error:  # the person closed the browser already
                        pass
        except BaseException as e:
            if not self._ready.done():
                self._ready.set_exception(e)
        finally:
            self.stop.set()
            self._fail_waiting()

    def _serve(self, page):
        while True:
            item = self._jobs.get()
            if item is None or self.stop.is_set():
                if item:
                    item[1].set_exception(Stopped("the browser window is closed"))
                return
            fn, fut = item
            try:
                fut.set_result(fn(page))
            except BaseException as e:
                fut.set_exception(e)

    def _fail_waiting(self):
        while True:
            try:
                item = self._jobs.get_nowait()
            except queue.Empty:
                return
            if item:
                item[1].set_exception(Stopped("the browser window is closed"))


_LOOK = """() => {
  const jobs = [...document.querySelectorAll('a[href*="JobDetail"]')];
  // the page's forms: what a visitor can filter by (field names, a select's options; never what is typed or hidden)
  const forms = [...document.forms].map(f => ({ action: f.getAttribute("action"), method: f.method,
    fields: [...f.elements].filter(e => e.name).map(e => ({ name: e.name, tag: e.tagName.toLowerCase(), type: e.type,
      options: e.tagName === "SELECT" ? [...e.options].slice(0, 80).map(o => [o.value, o.text.trim().slice(0, 60)])
                                      : undefined })) }));
  const paging = [...new Set([...document.querySelectorAll('a[href*="jobOffset"]')].map(a => a.href))].slice(0, 6);
  return { text: document.body ? document.body.innerText : "", links: document.querySelectorAll("a[href]").length,
           jobs: jobs.length, samples: jobs.slice(0, 5).map(a => [a.href, (a.innerText || "").trim().slice(0, 100)]),
           forms: forms, paging: paging };
}"""

_FETCH = """async ([url, body, ms]) => {
  const opts = { credentials: "include", signal: AbortSignal.timeout(ms) };
  if (body !== null) Object.assign(opts, { method: "POST", headers: { "Content-Type": "application/json" },
                                           body: JSON.stringify(body) });
  let r;
  try { r = await fetch(url, opts); }
  catch (e) { return { failed: e.name === "TimeoutError" ? "timed out" : String(e.message || e) }; }
  const headers = {};
  for (const name of ["x-amzn-waf-action", "cf-mitigated"]) headers[name] = r.headers.get(name) || "";
  return { status: r.status, url: r.url, type: r.headers.get("content-type") || "", headers, text: await r.text() };
}"""


def _origin(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}"


def _closed(page) -> bool:
    try:
        return page.is_closed()
    except Exception:  # the browser itself is gone
        return True


def _in_page(page, url: str, timeout: float, body: dict | None, asked: list | None = None):
    """Read `url` from inside the page (its own fetch, so the browser's network, cookies and clearance go with it),
    moving the page to the link's site first when it is on another: a page reads only its own site's links. Each
    answer is noted in `asked`."""
    from playwright.sync_api import Error

    gone = f"{url}: {sources.CHALLENGED} (the browser window was closed before jobwatch finished reading)"
    if _closed(page):
        raise sources.Refused(gone)
    try:
        if _origin(page.url) != _origin(url):
            page.goto(_origin(url) + "/", wait_until="domcontentloaded", timeout=OPEN_TIMEOUT)
        got = page.evaluate(_FETCH, [url, body, int(timeout * 1000)])
    except Error as e:
        if _closed(page):
            raise sources.Refused(gone) from None
        raise sources.Unreachable(f"{url}: {str(e).splitlines()[0]}") from None
    if asked is not None:
        asked.append(asked_entry(url, got))
    return answer(url, got)


def asked_entry(url: str, got: dict) -> dict:
    """One link read in the window, as --trace and "read nothing" tell it: how it answered and how it began."""
    if failed := got.get("failed"):
        return {"url": url, "failed": failed}
    text = got.get("text") or ""
    entry = {"url": url, "status": got.get("status"), "type": got.get("type") or "", "chars": len(text),
             "start": " ".join(sources.without_field_values(text[:3000]).split())[:300]}
    if flags := {k: v for k, v in (got.get("headers") or {}).items() if v}:  # the bot-check headers the site set
        entry["bot_headers"] = flags
    if (landed := got.get("url")) and landed != url:
        entry["landed"] = landed
    return entry


def asked_line(asked: list[dict], base: str = "") -> str:
    """The links a read asked and what each gave, in one line ("/careers/sitemap.xml: empty (HTTP 200); ..."), the
    site of `base` (a link on the board's site) left off."""
    def one(a: dict) -> str:
        where = (a["url"].removeprefix(_origin(base)) if base else "") or a["url"]
        if a.get("failed"):
            return f"{where}: {a['failed']}"
        what = "empty" if not a["chars"] else f"{a['chars']:,} characters" + (
            ", a web page" if "html" in a["type"] else "")
        return f"{where}: {what} (HTTP {a['status']})"
    return "; ".join(one(a) for a in asked[:6]) + ("; …" if len(asked) > 6 else "")


def answer(url: str, got: dict):
    """What sources' readers make of an answer read in the page ({status, url, type, headers, text}, or {failed}):
    the text, the JSON, or the SourceError they would raise for it (a challenge is Refused, as from jobwatch's own
    client)."""
    if failed := got.get("failed"):
        raise (sources.Slow if "timed out" in failed else sources.Unreachable)(f"{url}: {failed}")
    status, text, kind = got["status"], got["text"] or "", (got.get("type") or "").lower()
    sources._not_home(url, got.get("url") or url)
    challenged = sources._challenged(got.get("headers") or {}) or sources.challenge_page(text)
    if status in (404, 410):
        raise sources.NotFound(f"{url}: HTTP {status}")
    if status in (401, 403):
        raise sources.Refused(f"{url}: {sources.CHALLENGED if challenged else f'HTTP {status}'}")
    if challenged:  # often with HTTP 200, 202 or 405
        raise sources.Refused(f"{url}: {sources.CHALLENGED}")
    if status >= 400:
        raise (sources.Busy if status == 429 else sources.ServerError if status >= 500 else sources.SourceError)(
            f"{url}: HTTP {status}")
    if "json" in kind:
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise sources.Unreadable(f"{url}: {e}") from None
    if "html" in kind and (why := sources.unavailable_page(text)):
        raise sources.Unavailable(f"{url}: {why}")
    return text


def _open(page, url: str):
    from playwright.sync_api import Error

    try:
        page.goto(url, wait_until="domcontentloaded", timeout=OPEN_TIMEOUT)
    except Error as e:
        if _closed(page):
            raise Stopped("the window was closed") from None
        raise sources.Unreachable(f"{url}: {str(e).splitlines()[0]}") from None


def _checking(page) -> bool:
    """Whether the window still shows the site's check (or is between pages, as when a passed check reloads it)."""
    from playwright.sync_api import Error

    if _closed(page):
        raise Stopped("the window was closed")
    try:
        html = page.content()
    except Error:
        if _closed(page):
            raise Stopped("the window was closed") from None
        return True  # navigating
    return sources.challenge_page(html) or bool(sources.unavailable_page(html))


def _wait_clear(page, stop: threading.Event, seconds: float, tick: Tick | None = None,
                started: float | None = None) -> float | None:
    """Wait until the window shows the site's own page, not its check: the seconds it took, or None after `seconds`.
    The page is only looked at: whatever the check asks, the person does it, in the window."""
    from playwright.sync_api import Error

    began, started = time.monotonic(), started or time.monotonic()
    try:
        while _checking(page):
            if time.monotonic() - began >= seconds:
                return None
            if stop.is_set():
                raise Stopped("stopped")
            if tick:
                tick("waiting", time.monotonic() - started)
            page.wait_for_timeout(POLL * 1000)  # lets the browser go on with its events, unlike time.sleep
    except Error:
        raise Stopped("the window was closed") from None
    return time.monotonic() - began


@contextmanager
def _noting(trace: bool):
    """The list the board's strategies note what each step read in (sources.note), when a trace is kept."""
    steps: list[dict] = []
    sources.STEPS = steps if trace else None
    try:
        yield steps
    finally:
        sources.STEPS = None


def _never(title: str) -> bool:
    return False


@dataclass
class Outcome:
    """How a solve went: `said` is the one line the card and the terminal show."""
    entry: str
    ok: bool
    said: str
    jobs: int = 0
    new: int = 0
    waited: float = 0.0   # seconds the window waited for you
    seconds: float = 0.0  # in all
    error: str = ""       # the raw error of a read that failed
    asked: list[dict] = field(default_factory=list)  # each link read in the window (Browser.asked)
    window: dict = field(default_factory=dict)       # what the window showed at the end (with trace=True)
    steps: list[dict] = field(default_factory=list)  # what each step of the board's strategies read (trace=True)
    looks: list[dict] = field(default_factory=list)  # what the window showed at the board's own pages (trace=True)


def progress_line(stage: str, seconds: float, wait: float = WAIT) -> str:
    """What the card and the terminal say while a solve runs."""
    s = int(seconds)
    if stage == "waiting":
        return (f"Waiting for you to finish the check in the window… {s} s (it gives up after "
                f"{int(wait // 60) or 1} min)")
    if stage == "reading":
        return f"Reading the jobs in the window… {s} s (leave it open: jobwatch closes it)"
    return "Opening a browser window…"


def _plural(n: int, what: str) -> str:
    return f"{n:,} {what}" + ("" if n == 1 else "s")


def solve(cfg: Config, name: str, wait: float = WAIT, tick: Tick | None = None, by: str = "cli",
          headless: bool = False, prepare: Callable | None = None, trace: bool = False) -> Outcome:
    """Open the board's careers page in a browser window of jobwatch's own, wait up to `wait` seconds for the person
    to pass the site's check there, then read the board in that window and save its jobs as a check would (the
    board's failure ends, a paused one is resumed) and keep the clearance for later checks (Store.set_clearance).
    When the site still challenges the job list itself, the window goes to that page and waits again (ROUNDS in
    all). `tick(stage, seconds)` hears how it goes. Ctrl-C (KeyboardInterrupt) closes the window and reads nothing
    more. A read that lists no jobs is not a success (read_nothing): no clearance is kept. `trace` keeps what the
    window showed at the end in Outcome.window (Outcome.asked always has each link read). Raises BrowserMissing
    without Playwright or its Chromium, ValueError for a board not watched."""
    b = board_named(cfg, name)
    tick = tick or (lambda stage, seconds: None)
    started = time.monotonic()
    since = lambda: time.monotonic() - started  # noqa: E731
    who = b.name or b.board
    url = sources.careers_url(b.source, b.board)
    reads = board_reads(b, cfg.filters_of(b))
    waited = 0.0
    tick("opening", 0.0)
    with _noting(trace) as steps, Browser(profile_dir(cfg, b.entry), headless=headless, prepare=prepare) as browser:
        try:
            browser.call(lambda page: _open(page, url))
        except sources.SourceError as e:
            return Outcome(b.entry, False, f"Couldn't open {who}'s careers page in the window: "
                           f"{str(e).removeprefix(f'{url}: ')}", seconds=since(), error=str(e))
        except Stopped:
            return Outcome(b.entry, False, "The window was closed before the check was passed: nothing was read.",
                           seconds=since())
        for _ in range(ROUNDS):
            try:
                took = browser.call(lambda page: _wait_clear(page, browser.stop, wait - since(), tick, started))
            except Stopped:
                return Outcome(b.entry, False, "The window was closed before the check was passed: nothing was "
                               "read.", waited=waited, seconds=since())
            if took is None:
                return Outcome(b.entry, False, f"Gave up after {int(wait // 60) or 1} min: the window still showed "
                               "the site's check, so nothing was read. Press Solve in browser to try again.",
                               waited=since(), seconds=since())
            waited += took
            tick("reading", since())
            try:  # a look at the list alone (its first page, no posting read, nothing saved): is the window let in?
                sources.fetch(b.source, b.board, browser.get, **reads, wanted=_never, cap=1)
                break
            except sources.Refused as e:
                if not failures.challenged("blocked", str(e)) or since() >= wait:
                    break  # refused outright, or no time left: the read below says so, as a check would
                asked = str(e).split(": ", 1)[0]  # the job list itself is challenged: ask there
                try:
                    browser.call(lambda page, at=asked: _open(page, at))
                except (sources.SourceError, Stopped):
                    break
            except sources.SourceError:
                break
        store = store_for(cfg)
        try:
            seen = store.board_job_count(b.source, b.board)  # before this read saves any
        finally:
            store.close()
        browser.asked.clear()  # from here on, what the read itself asks
        sources.note("the read begins")
        try:
            report = _read(lambda: _fetch(cfg, b.entry, browser.get, by), lambda: tick("reading", since()))
        except Stopped:
            return Outcome(b.entry, False, "The browser was closed before jobwatch finished reading: nothing was "
                           "saved. Press Solve in browser to try again.", waited=waited, seconds=since(),
                           asked=browser.asked, steps=steps)
        window, looks = {}, []
        if trace:
            try:
                window = browser.window()
                looks = [browser.look_at(page_url) for page_url in sources.trace_pages(b.source, b.board)]
            except Exception as e:  # the window is gone: the trace has what was asked
                window = window or {"error": f"{type(e).__name__}: {e}"}
    asked = browser.asked
    traced = {"window": window, "steps": steps, "looks": looks}
    store = store_for(cfg)
    try:
        if b.entry in report.errors:
            kind = report.kinds.get(b.entry) or failures.classify(report.errors[b.entry])
            return Outcome(b.entry, False, f"Still failing: {failures.plain(kind, report.errors[b.entry])}",
                           waited=waited, seconds=since(), error=report.errors[b.entry], asked=asked, **traced)
        if not report.jobs:  # passed, but nothing listed: an empty board and a list that wasn't read look the same
            said = read_nothing(who, url, seen, asked, sources.careers_url(b.source, b.board))
            store.drop_clearance(b.entry)  # one kept from an earlier solve isn't known to let jobwatch in either
            store.log("boards", f"Read nothing from {who} in a browser window", ok=False, by=by, notable=True,
                      detail=[said])
            return Outcome(b.entry, False, said, waited=waited, seconds=since(), asked=asked, **traced)
        store.set_clearance(b.entry)
        # a list that stopped at a limit is never presented as the whole board (fetch_all keeps it as a partial read)
        part = report.warnings.get(b.entry, "").removeprefix("read partway: ")
        part = f" Not the whole board: {part}." if part else ""
        store.log("boards", f"Passed {who}'s check in a browser window: {_plural(report.jobs, 'open job')}, "
                  f"{len(report.new)} new", by=by,
                  detail=([part.strip()] if part else []) +
                  ["Later checks read it in jobwatch's own browser, for as long as the site lets them."])
    finally:
        store.close()
    return Outcome(b.entry, True, f"{who} answers: {_plural(report.jobs, 'open job')}, {len(report.new)} new.{part} "
                   "Later checks read it in jobwatch's own browser while the site lets them.",
                   jobs=report.jobs, new=len(report.new), waited=waited, seconds=since(), asked=asked, **traced)


MIN_TEXT = 200  # characters a window's page must show to be taken as the posting's text (as the extension asks)

_PAGE_TEXT = "() => document.body ? document.body.innerText : ''"


def posting_line(stage: str, seconds: float, wait: float = WAIT) -> str:
    """What a card says while a posting's solve runs."""
    s = int(seconds)
    if stage == "waiting":
        return f"Waiting for you to pass the check in the window… {s} s (it gives up after {int(wait // 60) or 1} min)"
    if stage == "reading":
        return f"Reading the posting in the window… {s} s"
    return "Opening a browser window…"


def read_posting(cfg: Config, key: str, wait: float = WAIT, tick: Tick | None = None,
                 cancel: threading.Event | None = None, headless: bool = False,
                 prepare: Callable | None = None, url: str = "") -> Outcome:
    """One job's posting, whose site answered Read posting with a bot check: its link (or `url`, the company's page
    the person gave for it) opened in a browser window of
    jobwatch's own (a profile per site, so a clearance there helps the site's next posting), waited on for up to
    `wait` seconds while the person passes the check, then read there as Read posting reads it (watch.read_text,
    through the window), else the text the page shows a visitor. The job's link never changes. `cancel` set (the
    card's Cancel) closes the window and reads nothing. Saves the text; scoring is the caller's (it is the page's).
    Raises BrowserMissing without Playwright or its Chromium, KeyError for a job jobwatch doesn't have."""
    from .watch import read_text

    tick = tick or (lambda stage, seconds: None)
    started = time.monotonic()
    since = lambda: time.monotonic() - started  # noqa: E731
    store = store_for(cfg)
    try:
        job, _ = store.find(key)
    finally:
        store.close()
    url, who = (url.strip() or job.url or "").split("#")[0], f"{job.display_company}: {job.title}"
    if job.description.strip():
        return Outcome(key, True, f"{who} already has its posting text", seconds=since())
    host = urlparse(url).netloc.lower()
    if not host:
        return Outcome(key, False, f"{who} has no link to open: paste its text instead.", seconds=since())
    try:  # the window opens only what a check would read: a page on the internet
        sources.public_page(url)
    except sources.NotPublic as e:
        return Outcome(key, False, f"Didn't open the window: {str(e).removeprefix(f'{url}: ')}", seconds=since())
    stop = cancel or threading.Event()

    def ticking(stage: str, seconds: float):
        if stop.is_set():
            raise Stopped("cancelled")
        tick(stage, seconds)
    stopped = "Stopped before the check was passed: nothing was read. Try again, or paste the text instead."
    tick("opening", 0.0)
    with Browser(profile_dir(cfg, f"posting-{host}"), headless=headless, prepare=prepare) as browser:
        try:
            browser.call(lambda page: _open(page, url))
            took = browser.call(lambda page: _wait_clear(page, stop, wait, ticking, started))
        except sources.SourceError as e:
            return Outcome(key, False, f"Couldn't open the posting in the window: {str(e).removeprefix(f'{url}: ')}",
                           seconds=since(), error=str(e))
        except Stopped:
            return Outcome(key, False, stopped, seconds=since())
        if took is None:
            return Outcome(key, False, f"Gave up after {int(wait // 60) or 1} min: the window still showed the "
                           "site's check, so nothing was read. Try again, or paste the text instead.",
                           waited=since(), seconds=since())
        tick("reading", since())
        try:
            shown = browser.call(lambda page: page.evaluate(_PAGE_TEXT)) or ""
        except Exception:  # the window was closed as it was read: the posting's own read below may still work
            shown = ""
        store = store_for(cfg)
        try:
            try:
                said = read_text(store, key, url, browser.get)
            except ValueError as e:  # the site's posting isn't readable as data: what the page shows a visitor is
                gone = store.find(key)[1].get("closed")  # its page is gone (404 or 410): no page text stands in
                if gone or len(shown.strip()) < MIN_TEXT or sources.challenge_page(shown):
                    return Outcome(key, False, str(e), waited=took, seconds=since(), asked=browser.asked)
                store.set_description(key, shown.strip())
                said = f"Read {len(shown.strip()):,} characters from the page in the window; the job's link stays"
            store.add_note(key, f"Posting read in a jobwatch browser window, past {host}'s check")
        finally:
            store.close()
    return Outcome(key, True, said, waited=took, seconds=since(), asked=browser.asked)


def read_nothing(who: str, careers: str, seen: int, asked: list[dict], base: str = "") -> str:
    """What a solve says when the window got past the check but the board listed no jobs: never a success, since an
    empty board, a list in a place this source doesn't read and a page that wasn't let in all look the same. `seen`
    is how many of the board's jobs jobwatch has read before; `asked` what the read asked and got."""
    before = (f"jobwatch has read {_plural(seen, 'job')} from this board before, so the list wasn't read"
              if seen else "jobwatch has never read a job from this board, so it can't tell an empty board from a "
              "list it couldn't read")
    got = f" What it asked: {asked_line(asked, base)}." if asked else ""
    return (f"Read nothing: {who}'s page opened past its check, but its job list named no jobs (none at all, or none "
            f"with your title words). {before}. Open {careers} to see whether it lists jobs; nothing was saved, and "
            f"later checks don't use the window.{got}")


def store_for(cfg: Config):
    """A store for this thread (sqlite connections stay in the thread that opened them)."""
    from .store import Store
    return Store(cfg.state, education=cfg.education, story_fit=cfg.story_fit, gap_rules=cfg.gap_rules)


def _fetch(cfg: Config, entry: str, get: Callable, by: str):
    """The board read with `get` and saved, as Retry now reads it (watch.fetch_all with only=)."""
    from .watch import fetch_all

    store = store_for(cfg)
    try:
        return fetch_all(cfg, store, get=get, only=entry, by=by)
    finally:
        store.close()


def _read(fetch: Callable, tick: Callable):
    """fetch() in a thread of its own, waited on here with a tick each POLL: Ctrl-C reaches this thread at once,
    and closing the window (on the way out) fails the reads still waiting on it, so the check stops."""
    out: dict = {}

    def run():
        try:
            out["report"] = fetch()
        except BaseException as e:
            out["error"] = e
    t = threading.Thread(target=run, name="jobwatch-solve-read", daemon=True)
    t.start()
    while t.is_alive():
        t.join(POLL)
        tick()
    if "error" in out:
        raise out["error"]
    return out["report"]


def read_cleared(cfg: Config, b: Board, read: Callable, prepare: Callable | None = None):
    """read(get) for a board whose check was passed in a window (Store.set_clearance), with `get` reading in that
    profile, headless. A page between the site's check and the site gets SETTLE seconds; one still showing the
    check raises Refused (the clearance stopped working: the check records it). Without Playwright now, the board is
    read with jobwatch's own client (read(None)); a browser that won't start (its profile open in a solve's window)
    is a failure of its own, which keeps the clearance."""
    url = sources.careers_url(b.source, b.board)
    browser = Browser(profile_dir(cfg, b.entry), headless=True, prepare=prepare)
    try:
        browser.open()
    except BrowserMissing:
        browser.close()
        return read(None)
    except Exception as e:
        browser.close()
        raise sources.SourceError(f"{url}: jobwatch's browser didn't start ({str(e).splitlines()[0]})") from None
    with browser:
        try:
            browser.call(lambda page: _open(page, url))
            if browser.call(lambda page: _wait_clear(page, browser.stop, SETTLE)) is None:
                raise sources.Refused(f"{url}: {sources.CHALLENGED}")
            return read(browser.get)
        except Stopped as e:
            raise sources.SourceError(f"{url}: jobwatch's browser stopped ({e})") from None
