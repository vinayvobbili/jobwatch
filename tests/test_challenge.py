"""A board behind a "prove you are human" check, passed by a person in a browser window jobwatch opens (challenge.py):
the window waits for the check to be passed, reads the board there and saves its jobs, later checks read it in the
same profile while the site lets them, and a site that asks again makes the board Blocked again with Solve in browser
offered once more. Also: the time limit, a missing Playwright, and the page's endpoints.

The site is a made-up Initech portal served by Playwright's request routing (nothing leaves the test: any other
request is aborted). It answers every page with a bot check (AWS WAF's markup, HTTP 202) until the browser has the
site's token cookie, which only the check's own page sets, once `passed` is set: that stands in for the person
pressing through the check in the window. The browser tests are skipped where Playwright or its Chromium isn't
installed (`pip install -e ".[browser]"`, then `playwright install chromium`)."""

import functools
import json
import sys
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from jobwatch import challenge, cli, config, failures, sources, watch
from jobwatch.store import Store

FIXTURES = Path(__file__).parent / "fixtures"
INDEX = (FIXTURES / "avature_sitemap_index.xml").read_text(encoding="utf-8")
SITEMAP = (FIXTURES / "avature_sitemap.xml").read_text(encoding="utf-8")
POSTING = (FIXTURES / "avature_job.html").read_text(encoding="utf-8")
BOARD = "careers.initech.example/careers"
ENTRY = f"avature:{BOARD}"
HOST = "https://careers.initech.example"
CHALLENGED = f"{HOST}/careers/sitemap_index.xml: {sources.CHALLENGED}"
TOKEN = "aws-waf-token=initech-ok"
CHECK_PAGE = """<!doctype html><html><head><title></title></head><body>
<div id="challenge-container">Let us know you're human</div>
<script>/* stands in for AwsWafIntegration */
(function again() {
  fetch("/verify").then(r => r.text()).then(t => {
    if (t === "ok") { document.cookie = "aws-waf-token=initech-ok; path=/; max-age=86400"; location.reload(); }
    else setTimeout(again, 100);
  });
})();
</script></body></html>"""
CAREERS = "<!doctype html><html><head><title>Careers at Initech</title></head><body><h1>Find your next job</h1>" \
          "<p>Search our open roles.</p></body></html>"
# The portal's public search page, as a visitor sees it: (id, title) per result, a page of three at a time
RESULTS = [("50001", "Senior Platform Engineer"), ("50002", "Office Manager"), ("50003", "Data Engineer II"),
           ("50004", "Staff Security Engineer"), ("50005", "Payroll Specialist")]


def results_page(offset: int, results=RESULTS, per_page: int = 3) -> str:
    """One page of the search page: each result links to its posting twice (its title, and Apply)."""
    rows = "".join(f'<article class="article--result"><h3><a href="{HOST}/en_US/careers/JobDetail/{t.replace(" ", "-")}'
                   f'/{i}">{t}</a></h3><a class="button" href="{HOST}/en_US/careers/JobDetail/{i}">Apply</a></article>'
                   for i, t in results[offset:offset + per_page])
    form = ('<form action="/careers/SearchJobs" method="get"><input type="text" name="search" value="secret-typed">'
            '<input type="hidden" name="csrf" value="s3cr3t"><select name="3_5_3"><option value="">Any</option>'
            '<option value="1001">Boulder, CO</option><option value="1002">Remote</option></select></form>')
    more = (f'<a class="next" href="{HOST}/careers/SearchJobs/?jobRecordsPerPage=3&amp;jobOffset={offset + per_page}">'
            "Next</a>")
    return f"<!doctype html><html><head><title>Job Search</title></head><body>{form}{rows}{more}</body></html>"


class Site:
    """The made-up portal. `passed`: the person got through the check in the window. `expired`: the site asks again
    whatever cookie the browser has. `lists_empty`: its sitemap and feed answer empty (HTTP 200), and its search page
    lists `results`. `seen`: every request the browser made, with whether it carried the token."""

    def __init__(self):
        self.passed = threading.Event()
        self.expired = False
        self.lists_empty = False
        self.results = RESULTS
        self.seen: list[tuple[str, bool]] = []

    def install(self, context):
        context.route("**/*", self.handle)

    def handle(self, route):
        url = route.request.url
        if not url.startswith(HOST + "/"):
            return route.abort()  # nothing leaves the test
        token = TOKEN in (route.request.all_headers().get("cookie") or "")
        self.seen.append((url, token))
        path = urlparse(url).path
        if path == "/verify":
            return route.fulfill(status=200, content_type="text/plain", body="ok" if self.passed.is_set() else "wait")
        if not token or self.expired:
            return route.fulfill(status=202, content_type="text/html", headers={"x-amzn-waf-action": "challenge"},
                                 body=CHECK_PAGE)
        if path in ("/careers/SearchJobs", "/"):
            return route.fulfill(status=200, content_type="text/html", body=CAREERS)
        if self.lists_empty and (path.endswith("sitemap.xml") or path.endswith("/feed/")):
            return route.fulfill(status=200, content_type="text/xml", body="")
        if self.lists_empty and path == "/careers/SearchJobs/":
            offset = int(parse_qs(urlparse(url).query).get("jobOffset", ["0"])[0])
            return route.fulfill(status=200, content_type="text/html", body=results_page(offset, self.results))
        if path == "/careers/sitemap_index.xml":
            return route.fulfill(status=200, content_type="application/xml", body=INDEX)
        if path == "/en_US/careers/sitemap.xml":
            return route.fulfill(status=200, content_type="application/xml", body=SITEMAP)
        if "/JobDetail/" in path:
            return route.fulfill(status=200, content_type="text/html", body=POSTING)
        return route.fulfill(status=404, content_type="text/html", body="<html><title>Not found</title></html>")


@pytest.fixture
def watchlist(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    # Globex's board answers (the `web` fixture's): a check where no board answers is taken as no network, and records
    # nothing
    path.write_text(f"companies:\n  - {{source: avature, board: {BOARD}, name: Initech}}\n  - lever:globex\n"
                    "filters:\n  titles: [engineer]\n  locations: [remote]\n"
                    "state: state.db\ncache: cache\nfetch_every: off\n")
    return path


@pytest.fixture
def cfg(watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:  # four checks in a row met the site's check, as on the Today card
        for _ in range(4):
            store.save_board_failure(ENTRY, "blocked", CHALLENGED)
    finally:
        store.close()
    return cfg


@pytest.fixture
def chromium():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            p.chromium.launch(channel="chromium").close()
        except sync_api.Error as e:
            pytest.skip(f"no Chromium for Playwright: {e.message.splitlines()[0]}")


@pytest.fixture
def site():
    return Site()


def checks(cfg) -> dict:
    store = Store(cfg.state)
    try:
        return store.board_checks().get(ENTRY) or {}
    finally:
        store.close()


def jobs_saved(cfg) -> int:
    store = Store(cfg.state)
    try:
        return sum(1 for j, _ in store.iter_jobs(include_closed=True) if j.source == "avature")
    finally:
        store.close()


def solve(cfg, site, **kw):
    """challenge.solve on the made-up site, headless (CI has no screen)."""
    return challenge.solve(cfg, "Initech", headless=True, prepare=site.install, **kw)


# -- the whole flow, in a real (headless) browser

def test_the_window_waits_for_the_check_then_reads_and_saves_the_board(cfg, site, chromium, web):
    stages = []
    threading.Timer(1.0, site.passed.set).start()  # the person passes the check a second in
    out = solve(cfg, site, wait=30, tick=lambda stage, seconds: stages.append(stage))
    assert out.ok, out.said
    assert out.jobs == 4 and out.new == 4 and out.waited >= 0.5  # the engineering roles in the made-up sitemap
    assert "Initech answers: 4 open jobs, 4 new" in out.said
    assert stages[0] == "opening" and "waiting" in stages and stages[-1] == "reading"
    c = checks(cfg)
    assert c["fail_kind"] is None and c["fail_streak"] == 0  # the failure is over, as after a Retry now that works
    assert c["cleared_at"] and not c["clearance_lost"]
    assert jobs_saved(cfg) == 4
    # every read of the board went out with the site's token, from the window that passed the check
    reads = [(u, t) for u, t in site.seen if "sitemap" in u or "JobDetail" in u]
    assert reads and all(t for _, t in reads)
    assert challenge.profile_dir(cfg, ENTRY).is_dir()  # jobwatch's own profile, under its cache folder
    store = Store(cfg.state)
    try:
        assert any("Passed Initech's check in a browser window" in e["text"] for e in store.activity())
    finally:
        store.close()


def test_later_checks_read_the_board_in_the_same_profile_headless(cfg, site, chromium, web, monkeypatch):
    site.passed.set()
    assert solve(cfg, site, wait=30).ok
    site.passed.clear()  # nobody is at the window now: only the kept clearance can get in
    site.seen.clear()
    monkeypatch.setattr(challenge, "read_cleared", functools.partial(challenge.read_cleared, prepare=site.install))
    store = Store(cfg.state)
    try:
        r = watch.fetch_all(cfg, store)
    finally:
        store.close()
    assert ENTRY not in r.errors and r.boards == 2  # Initech's, and Globex's (read as any board)
    assert site.seen and all(t for _, t in site.seen)  # the profile's cookie went with every request
    assert checks(cfg)["cleared_at"]


def test_a_site_that_asks_again_makes_the_board_blocked_with_solve_offered(cfg, site, chromium, web, monkeypatch):
    site.passed.set()
    assert solve(cfg, site, wait=30).ok
    site.passed.clear()
    site.expired = True  # the site no longer takes the clearance
    monkeypatch.setattr(challenge, "SETTLE", 1.0)
    monkeypatch.setattr(challenge, "read_cleared", functools.partial(challenge.read_cleared, prepare=site.install))
    store = Store(cfg.state)
    try:
        r = watch.fetch_all(cfg, store)
        said = [e["text"] for e in store.activity()]
    finally:
        store.close()
    assert failures.challenged(r.kinds[ENTRY], r.errors[ENTRY])
    c = checks(cfg)
    assert not c["cleared_at"] and c["clearance_lost"]
    status = failures.status(ENTRY, "Initech", c)
    assert status["challenge"] and status["clearance_lost"] == c["clearance_lost"]
    assert any("asks again to prove you are human" in t for t in said)
    # the next check doesn't open a browser at all: it reads as any board, and is Blocked as before
    store = Store(cfg.state)
    try:
        monkeypatch.setattr(challenge, "read_cleared", lambda *a, **k: pytest.fail("no clearance: no browser"))
        watch.fetch_all(cfg, store)
    finally:
        store.close()


def test_the_window_gives_up_after_its_time_and_reads_nothing(cfg, site, chromium, web):
    stages = []
    out = solve(cfg, site, wait=1.5, tick=lambda stage, seconds: stages.append(stage))
    assert not out.ok and out.said.startswith("Gave up after 1 min: the window still showed the site's check")
    assert "reading" not in stages
    c = checks(cfg)
    assert c["fail_streak"] == 4 and not c["cleared_at"]  # not a check: nothing is counted against the board
    assert jobs_saved(cfg) == 0
    assert not any("sitemap" in u for u, _ in site.seen)  # nothing was read past the check


def test_the_job_list_challenged_after_the_page_is_passed_is_asked_for_there(cfg, site, chromium, web):
    """A site whose careers page lets the window in but whose job list still asks: the window goes to the list's own
    address and waits there, then reads."""
    asked = []

    def list_asks_first(route):
        if route.request.url.endswith("sitemap_index.xml") and not site.passed.is_set():
            if not asked:  # the person passes it a couple of seconds after the window goes there
                threading.Timer(2.0, site.passed.set).start()
            asked.append(route.request.resource_type)
            return route.fulfill(status=202, content_type="text/html", headers={"x-amzn-waf-action": "challenge"},
                                 body=CHECK_PAGE)
        return site.handle(route)

    def prepare(context):  # the careers page lets the window in (a cookie from an earlier visit); the list doesn't
        context.add_cookies([{"name": "aws-waf-token", "value": "initech-ok", "url": HOST + "/"}])
        context.route("**/*", list_asks_first)

    out = challenge.solve(cfg, "Initech", headless=True, prepare=prepare, wait=30)
    assert out.ok, out.said
    assert asked[0] == "fetch" and "document" in asked  # the read was challenged, then the window went there
    assert out.jobs == 4


# -- a window let in, and the board's lists: read from the search page, or "read nothing" (never a success)

def test_a_portal_whose_lists_answer_empty_is_read_from_its_search_page(cfg, site, chromium, web):
    site.passed.set()
    site.lists_empty = True  # sitemap and feed: HTTP 200 and nothing in them
    out = solve(cfg, site, wait=30)
    assert out.ok, out.said
    assert out.jobs == 3  # the engineer titles, from the search page's two pages of results
    assert jobs_saved(cfg) == 3 and checks(cfg)["cleared_at"]
    pages = [u for u, _ in site.seen if "/careers/SearchJobs/?" in u]
    assert any("jobOffset=3" in u for u in pages)  # the second page, after the first's three results
    assert any(a["url"].endswith("/en_US/careers/sitemap.xml") and a["chars"] == 0 for a in out.asked)


def test_a_solve_that_stops_at_the_page_limit_says_it_read_part_of_the_board(cfg, site, chromium, web):
    site.passed.set()
    site.lists_empty = True
    cfg.path.write_text(cfg.path.read_text().replace("name: Initech}", "name: Initech, max_pages: 1}"))
    out = solve(config.load(cfg.path), site, wait=30)
    assert out.ok and out.jobs == 2  # the engineers of the first page's three results; the second page was never read
    assert out.said.startswith("Initech answers: 2 open jobs, 2 new.")
    assert "Not the whole board: read 3 results (the 1-page limit stopped it); raise this board's max_pages" in out.said
    store = Store(cfg.state)
    try:
        assert any("Not the whole board" in " ".join(e["detail"]) for e in store.activity()
                   if e["text"].startswith("Passed Initech's check"))
    finally:
        store.close()


def test_a_board_that_lists_no_jobs_is_read_nothing_not_success(cfg, site, chromium, web):
    site.passed.set()
    site.lists_empty, site.results = True, []  # past the check, and nothing anywhere
    out = solve(cfg, site, wait=30)
    assert not out.ok and out.jobs == 0
    assert out.said.startswith("Read nothing: Initech's page opened past its check, but its job list named no jobs")
    assert "never read a job from this board, so it can't tell an empty board from a list it couldn't read" in out.said
    assert "/en_US/careers/sitemap.xml: empty (HTTP 200)" in out.said  # what it asked, on its site
    c = checks(cfg)
    assert not c["cleared_at"] and not c["clearance_lost"]  # later checks don't use the window
    store = Store(cfg.state)
    try:
        said = store.activity()
        assert any(e["text"] == "Read nothing from Initech in a browser window" and not e["ok"] for e in said)
        assert not any("Passed Initech's check" in e["text"] for e in said)
    finally:
        store.close()


def test_a_board_that_had_jobs_and_now_lists_none_says_so_and_drops_its_clearance(cfg, site, chromium, web):
    site.passed.set()
    assert solve(cfg, site, wait=30).ok  # 4 jobs read, clearance kept
    site.lists_empty, site.results = True, []
    out = solve(cfg, site, wait=30)
    assert not out.ok and "jobwatch has read 4 jobs from this board before, so the list wasn't read" in out.said
    c = checks(cfg)
    assert not c["cleared_at"] and not c["clearance_lost"]  # dropped, not said to be lost


def test_the_trace_keeps_what_the_window_showed(cfg, site, chromium, web, tmp_path, monkeypatch):
    site.passed.set()
    site.lists_empty, site.results = True, []
    monkeypatch.setattr(challenge, "solve", functools.partial(challenge.solve, headless=True, prepare=site.install))
    trace = tmp_path / "trace.json"
    with pytest.raises(SystemExit) as e:
        cli.main(["-c", str(cfg.path), "solve", "Initech", "--timeout", "30", "--trace", str(trace)])
    assert e.value.code == 1  # read nothing: not a success
    got = json.loads(trace.read_text())
    assert got["board"] == ENTRY and not got["ok"] and got["said"].startswith("Read nothing")
    assert got["jobwatch"] and Path(got["code"]) == Path(cli.__file__).parent  # which install ran it
    assert got["window"]["title"] == "Careers at Initech" and "Find your next job" in got["window"]["text"]
    assert [a["url"].removeprefix(HOST) for a in got["asked"]][:2] == ["/careers/sitemap_index.xml",
                                                                      "/en_US/careers/sitemap.xml"]


def test_the_trace_tells_each_step_of_the_strategies_and_what_a_visitor_sees(cfg, site, chromium, web, tmp_path,
                                                                             monkeypatch):
    site.passed.set()
    site.lists_empty = True  # sitemap and feed empty: the search page lists the roles
    monkeypatch.setattr(challenge, "solve", functools.partial(challenge.solve, headless=True, prepare=site.install))
    trace = tmp_path / "trace.json"
    cli.main(["-c", str(cfg.path), "solve", "Initech", "--timeout", "30", "--trace", str(trace)])
    got = json.loads(trace.read_text())
    steps: dict[str, dict] = {}
    for s in got["steps"]:
        steps.setdefault(s["step"], s)  # the first of each: the look at the list before the read has the same ones
    assert steps["sitemap"]["chars"] == 0 and steps["sitemap postings"]["postings"] == 0
    assert steps["feed"]["chars"] == 0
    page = steps["search page"]  # three results, each linked twice (its title, and Apply)
    assert (page["title"], page["job_links"], page["jobdetail_mentions"], page["new_roles"]) == ("Job Search", 6, 6, 3)
    assert "Senior-Platform-Engineer" in page["markup"] and "Senior Platform Engineer" in page["text"]
    listed = [s for s in got["steps"] if s["step"] == "avature listed"][-1]  # the read's, after the look's
    assert listed["via"] == "search page" and listed["found"] == 5 and listed["with_the_terms"] == 3
    assert any(s["step"] == "the read begins" for s in got["steps"])
    seen = got["looks"][0]  # the window at the board's search page, once settled
    assert seen["url"].startswith(f"{HOST}/careers/SearchJobs/") and seen["job_links"] == 6 and not seen["bot_check"]
    assert seen["job_link_samples"][0][1] == "Senior Platform Engineer"
    form = seen["forms"][0]  # the search form's fields, to see what a portal can be filtered by (never their values)
    assert form["action"] == "/careers/SearchJobs"
    assert [(f["name"], f["tag"]) for f in form["fields"]] == [("search", "input"), ("csrf", "input"),
                                                              ("3_5_3", "select")]
    assert form["fields"][2]["options"] == [["", "Any"], ["1001", "Boulder, CO"], ["1002", "Remote"]]
    assert seen["paging"] == [f"{HOST}/careers/SearchJobs/?jobRecordsPerPage=3&jobOffset=3"]
    assert "secret-typed" not in trace.read_text() and "s3cr3t" not in trace.read_text()
    assert any(a["url"].endswith("/en_US/careers/sitemap.xml") and a["chars"] == 0 for a in got["asked"])
    assert "aws-waf-token" in got["window"]["cookie_names"]
    assert "initech-ok" not in trace.read_text()  # cookie names only, never a value


def test_a_trace_notes_the_bot_check_headers_a_link_answered_with():
    got = {"status": 202, "type": "text/html", "text": "",
           "headers": {"x-amzn-waf-action": "challenge", "cf-mitigated": ""}}
    assert challenge.asked_entry(f"{HOST}/en_US/careers/sitemap.xml", got)["bot_headers"] == {
        "x-amzn-waf-action": "challenge"}
    assert "bot_headers" not in challenge.asked_entry(HOST, {"status": 200, "text": "x", "headers": {}})


def test_no_trace_is_kept_unless_asked_for(cfg, site, chromium, web):
    site.passed.set()
    out = solve(cfg, site, wait=30)
    assert out.ok and out.steps == [] and out.looks == [] and out.window == {}
    assert sources.STEPS is None


def test_a_dropped_clearance_is_not_said_to_be_lost_and_jobs_are_counted_per_board(cfg):
    store = Store(cfg.state)
    try:
        store.set_clearance(ENTRY)
        store.drop_clearance(ENTRY)
        c = store.board_checks()[ENTRY]
        assert not c["cleared_at"] and not c["clearance_lost"]
        assert store.board_job_count("avature", BOARD) == 0
    finally:
        store.close()


def test_read_nothing_tells_a_board_seen_before_from_one_never_read():
    asked = [challenge.asked_entry(f"{HOST}/careers/SearchJobs/feed/", {"status": 200, "type": "text/xml", "text": ""})]
    never = challenge.read_nothing("Initech", f"{HOST}/careers/SearchJobs", 0, asked, f"{HOST}/careers/SearchJobs")
    assert "never read a job from this board" in never and never.endswith(
        "What it asked: /careers/SearchJobs/feed/: empty (HTTP 200).")
    assert "has read 12 jobs from this board before" in challenge.read_nothing("Initech", HOST, 12, [])


def test_what_a_read_asked_is_one_short_line():
    asked = [challenge.asked_entry(f"{HOST}/careers/sitemap_index.xml",
                                   {"status": 200, "type": "text/xml", "text": "<sitemapindex/>"}),
             challenge.asked_entry(f"{HOST}/careers/SearchJobs/feed/", {"status": 200, "type": "text/xml", "text": ""}),
             challenge.asked_entry(f"{HOST}/careers/SearchJobs/", {"status": 200, "type": "text/html",
                                                                  "text": "<html>" + " " * 2000, "url": f"{HOST}/x"}),
             challenge.asked_entry(f"{HOST}/careers/x", {"failed": "timed out"})]
    assert asked[2]["landed"] == f"{HOST}/x" and asked[2]["start"] == "<html>"
    assert challenge.asked_line(asked, f"{HOST}/careers/SearchJobs") == (
        "/careers/sitemap_index.xml: 15 characters (HTTP 200); /careers/SearchJobs/feed/: empty (HTTP 200); "
        "/careers/SearchJobs/: 2,006 characters, a web page (HTTP 200); /careers/x: timed out")
    assert challenge.asked_line(asked * 2).endswith("; …")


def test_an_unknown_board_is_named(cfg):
    with pytest.raises(ValueError, match="no watched board named Umbrella"):
        challenge.solve(cfg, "Umbrella")


# -- without Playwright

def test_a_missing_playwright_says_how_to_install_it(cfg, monkeypatch):
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)  # `import` raises ImportError
    with pytest.raises(challenge.BrowserMissing, match=r"jobwatch\[browser\]"):
        challenge.solve(cfg, "Initech")
    monkeypatch.setattr(challenge.importlib.util, "find_spec", lambda name: None)
    assert "pip install 'jobwatch[browser]'" in challenge.missing()
    with pytest.raises(SystemExit, match=r"jobwatch\[browser\]"):
        cli.main(["-c", str(cfg.path), "solve", "Initech"])


def test_a_cleared_board_without_playwright_now_is_read_as_any_board(cfg, monkeypatch):
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    asked = []
    board = cfg.boards[0]
    assert challenge.read_cleared(cfg, board, lambda get: asked.append(get) or ["read"]) == ["read"]
    assert asked == [None]  # jobwatch's own client


# -- what an answer read in the page means, as sources' own readers say it

@pytest.mark.parametrize("got, raised", [
    ({"status": 202, "text": "<html></html>", "headers": {"x-amzn-waf-action": "challenge"}}, sources.Refused),
    ({"status": 200, "text": CHECK_PAGE.replace("stands in for ", ""), "headers": {}}, sources.Refused),
    ({"status": 403, "text": "", "headers": {}}, sources.Refused),
    ({"status": 404, "text": "", "headers": {}}, sources.NotFound),
    ({"status": 429, "text": "", "headers": {}}, sources.Busy),
    ({"status": 502, "text": "", "headers": {}}, sources.ServerError),
    ({"status": 200, "text": "<title>Under maintenance</title>", "type": "text/html", "headers": {}},
     sources.Unavailable),
    ({"status": 200, "text": "{nope", "type": "application/json", "headers": {}}, sources.Unreadable),
    ({"failed": "timed out"}, sources.Slow),
    ({"failed": "Failed to fetch"}, sources.Unreachable),
])
def test_an_answer_in_the_page_fails_the_way_jobwatchs_own_reads_do(got, raised):
    url = f"{HOST}/careers/sitemap_index.xml"
    with pytest.raises(raised) as e:
        challenge.answer(url, {"url": url, "type": "text/html", **got})
    assert str(e.value).startswith(url)
    if raised is sources.Refused and got["status"] != 403:
        assert failures.challenged("blocked", str(e.value))


def test_an_answer_in_the_page_gives_text_or_json():
    url = f"{HOST}/x"
    assert challenge.answer(url, {"status": 200, "url": url, "type": "application/xml", "text": INDEX,
                                  "headers": {}}) == INDEX
    assert challenge.answer(url, {"status": 200, "url": url, "type": "application/json; charset=utf-8",
                                  "text": '{"jobs": []}', "headers": {}}) == {"jobs": []}


# -- the words, and the page's endpoints

def test_a_board_blocked_by_a_check_says_a_person_can_pass_it():
    c = {"fail_kind": "blocked", "fail_raw": CHALLENGED, "fail_since": "2026-11-28T09:00:00+00:00",
         "fail_streak": 4, "history": [], "clearance_lost": "2026-11-29T09:00:00+00:00"}
    s = failures.status(ENTRY, "Initech", c)
    assert s["challenge"] and s["clearance_lost"] == "2026-11-29T09:00:00+00:00"
    refused = failures.status(ENTRY, "Initech", {**c, "fail_raw": f"{HOST}/x: HTTP 403"})
    assert not refused["challenge"] and refused["clearance_lost"] is None  # refused outright: no window helps


def test_the_page_starts_a_solve_and_hears_how_it_goes(cfg, monkeypatch):
    from jobwatch.web import App, Solver

    went = threading.Event()

    def fake_solve(cfg, name, tick, by):
        tick("waiting", 42.0)
        went.wait(10)
        return challenge.Outcome(ENTRY, True, "Initech answers: 4 open jobs, 4 new.", jobs=4, new=4, seconds=50)

    monkeypatch.setattr(challenge, "missing", lambda: "")
    app = App(cfg.path)
    app.solver = Solver(app, solve=fake_solve)
    started = app.post_board_solve({"entry": ENTRY})
    assert started["stage"] == "opening" and started["line"] == "Opening a browser window…"
    for _ in range(100):  # the thread has ticked
        if app.get_board_solve({"entry": [ENTRY]})["stage"] == "waiting":
            break
        threading.Event().wait(0.02)
    state = app.get_board_solve({"entry": [ENTRY]})
    assert state["line"].startswith("Waiting for you to finish the check in the window… 42 s")
    from jobwatch.web import ApiError
    with pytest.raises(ApiError, match="already open"):
        app.post_board_solve({"entry": ENTRY})
    went.set()
    app.solver.wait(10)
    done = app.get_board_solve({"entry": [ENTRY]})
    assert done["stage"] == "done" and done["ok"] and done["jobs"] == 4
    assert done["said"] == "Initech answers: 4 open jobs, 4 new."
    assert done["status"]["challenge"]  # the fake read nothing: the board is still Blocked, and says so


# -- one posting behind a check (Read posting met it): read_posting, and the page's endpoints

POSTING_URL = f"{HOST}/en_US/careers/JobDetail/Senior-Firmware-Engineer/16180"


def posting_job(cfg) -> str:
    """A job from a VC fund's board with its link alone, to the made-up portal's posting."""
    from jobwatch.models import Job

    job = Job(source="vc", company="fund.example/jobs", id="initech-16180", title="Senior Firmware Engineer",
              url=POSTING_URL, company_name="Initech")
    store = Store(cfg.state)
    try:
        store.keep(job)
        return job.key
    finally:
        store.close()


def description(cfg, key) -> str:
    store = Store(cfg.state)
    try:
        return store.find(key)[0].description
    finally:
        store.close()


def test_a_posting_behind_a_check_is_read_once_the_person_passes_it(cfg, site, chromium, web):
    key = posting_job(cfg)
    stages = []
    threading.Timer(1.0, site.passed.set).start()
    out = challenge.read_posting(cfg, key, wait=30, tick=lambda stage, seconds: stages.append(stage), headless=True,
                                 prepare=site.install)
    assert out.ok, out.said
    assert stages[0] == "opening" and "waiting" in stages and stages[-1] == "reading"
    assert description(cfg, key).strip()
    assert all(t for u, t in site.seen if "JobDetail" in u and u != POSTING_URL)  # read past the check only
    assert challenge.profile_dir(cfg, "posting-careers.initech.example").is_dir()  # one profile per site


def test_a_cancelled_posting_solve_reads_nothing(cfg, site, chromium, web):
    key = posting_job(cfg)
    cancel = threading.Event()
    threading.Timer(1.0, cancel.set).start()
    out = challenge.read_posting(cfg, key, wait=30, cancel=cancel, headless=True, prepare=site.install)
    assert not out.ok and out.said.startswith("Stopped before the check was passed")
    assert description(cfg, key) == ""


def test_the_window_opens_only_a_page_on_the_internet(cfg, monkeypatch):
    key = posting_job(cfg)
    monkeypatch.setattr(challenge, "Browser", lambda *a, **k: pytest.fail("the window was opened"))
    for url in ("http://127.0.0.1:8765/settings", "ftp://files.initech.example/job", "http://192.168.1.1/"):
        out = challenge.read_posting(cfg, key, url=url)
        assert not out.ok and "Didn't open the window" in out.said
    assert description(cfg, key) == ""


def test_the_page_starts_a_posting_solve_cancels_it_and_hears_the_read(cfg, monkeypatch):
    """The solve state machine for one posting: opening, waiting (with the seconds), a Cancel reaching the work, done
    with what Read posting answers; and one window at a time, whatever it is for."""
    from jobwatch.web import ApiError, App

    key = posting_job(cfg)
    went, asked = threading.Event(), {}

    def fake(cfg, key, tick, cancel, url):
        asked["url"] = url
        tick("waiting", 42.0)
        went.wait(10)
        if cancel.is_set():
            return challenge.Outcome(key, False, "Stopped before the check was passed: nothing was read.")
        store = Store(cfg.state)
        try:
            store.set_description(key, "Build firmware in C. " * 20)
        finally:
            store.close()
        return challenge.Outcome(key, True, "Read 400 characters from careers.initech.example", seconds=50)

    monkeypatch.setattr(challenge, "missing", lambda: "")
    monkeypatch.setattr(challenge, "read_posting", fake)
    app = App(cfg.path)
    started = app.post_posting_solve({"key": key})
    assert started["stage"] == "opening" and started["line"] == "Opening a browser window…"
    for _ in range(100):
        if app.get_posting_solve({"key": [key]})["stage"] == "waiting":
            break
        threading.Event().wait(0.02)
    line = app.get_posting_solve({"key": [key]})["line"]
    assert line.startswith("Waiting for you to pass the check in the window… 42 s")
    with pytest.raises(ApiError, match="already open"):
        app.post_board_solve({"entry": ENTRY})
    assert app.post_posting_solve_cancel({"key": key}) == {"cancelled": True}
    went.set()
    app.solver.wait(10)
    done = app.get_posting_solve({"key": [key]})
    assert done["stage"] == "done" and not done["ok"] and done["said"].startswith("Stopped")
    went.clear()
    app.post_posting_solve({"key": key, "url": f"{HOST}/elsewhere"})
    went.set()
    app.solver.wait(10)
    done = app.get_posting_solve({"key": [key]})
    assert asked["url"] == f"{HOST}/elsewhere"
    assert done["ok"] and done["has_text"] and done["key"] == key and "scoring" in done
    assert app.post_posting_solve_cancel({"key": key}) == {"cancelled": False}  # nothing running


def test_the_page_is_told_at_once_when_playwright_is_missing(cfg, monkeypatch):
    from jobwatch.web import ApiError, App

    monkeypatch.setattr(challenge, "missing", lambda: challenge.MISSING)
    with pytest.raises(ApiError, match=r"jobwatch\[browser\]") as e:
        App(cfg.path).post_board_solve({"entry": ENTRY})
    assert e.value.code == "no_browser"
