"""Canned board responses shaped like the real Greenhouse, Lever and Ashby APIs. No network in tests."""

from __future__ import annotations

import http.client
import json
import os
import shlex
import subprocess
import threading
from datetime import UTC, datetime, time, timedelta

import pytest

from jobwatch import models, sources

# The smoke subset: what scripts/check runs before every push (`pytest -m smoke`; CI and `scripts/check --full` run
# everything). Deliberate, not a sample: a file or test (by node id) is here for the reason beside it, and one belongs
# only when it guards a way a push breaks the app for good (an import, a command that no longer starts, a page that no
# longer loads, data that no longer opens or is lost, a deploy or package that no longer works) and is quick (a few
# seconds at most). A single feature's wording or layout is CI's job. Keep the whole subset under two minutes.
SMOKE = {
    "tests/test_smoke.py": "every module imports, every command describes itself, the entry point starts",
    "tests/test_page_smoke.py": "the page loads and its first calls answer (also `jobwatch deploy`'s gate)",
    "tests/test_browser.py::test_every_tab_opens_without_a_script_error": "the page runs in a real browser",
    "tests/test_browser_required.py": "a missing Chromium fails the check instead of skipping the browser test above",
    "tests/test_store.py": "the store opens, saves and finds",
    "tests/test_store_migrations.py": "a state file from an older jobwatch opens: no data lost on upgrade",
    "tests/test_backup.py": "the backup and its restore",
    "tests/test_save_comments.py": "the watchlist is saved without changing what the person wrote",
    "tests/test_yaml_booleans.py": "the watchlist reads the way YAML 1.1 writers mean it",
    "tests/test_cli.py": "the main commands work end to end on canned boards",
    "tests/test_web.py": "the page's API: settings, saves and refusals",
    "tests/test_watch.py": "a check of the boards finds, filters and remembers jobs",
    "tests/test_refresh.py": "the page's scheduled check runs one at a time",
    "tests/test_package.py": "the MCP tools, the command line and the page over a real watchlist",
    "tests/test_mcp_smoke.py": "the MCP server's stdio handshake",
    "tests/test_mcp_tools.py": "every MCP tool describes itself",
    "tests/test_check.py": "the MCP tools run",
    "tests/test_build_mcpb.py::test_the_packed_extension_starts_and_takes_a_first_search":
        "the Claude Desktop extension packs, starts and takes a first search",
    "tests/test_deploy.py": "prod moves only after the gate; rollback; the CI status line",
    "tests/test_check_script.py": "this check itself (the privacy audit stays in every mode)",
    "tests/test_sdist.py": "the package builds and stays small",
    "tests/test_docs.py": "the README and guide links resolve",
    "tests/test_try_demo.py::test_the_copies_match_the_extension":
        "the try-it page's copies of the extension's scripts are current (an extension edit that skips "
        "scripts/try_demo.py build otherwise fails only in CI)",
}


def pytest_collection_modifyitems(items):
    for item in items:
        if any(item.nodeid == key or item.nodeid.startswith((key + "::", key + "[")) for key in SMOKE):
            item.add_marker(pytest.mark.smoke)


NOW = datetime.now(UTC)
TODAY = NOW.astimezone().date()  # the day the tests were collected: a file that names days at import uses held_day too
TOKEN = "test-token"
# The saved alert emails (fixtures/alerts) were sent 10/5-10/23: their jobs' ages are counted from then
ALERT_WEEK = datetime(2026, 10, 24, 12, tzinfo=UTC)


def iso(days_ago: int) -> str:
    return (NOW - timedelta(days=days_ago)).isoformat()


@pytest.fixture
def held_day():
    """The clock for tests whose data names days before they run ("today", "3 days ago" as TODAY): each starts at noon
    of TODAY, so a run that crosses midnight between collecting the tests and running them still sees that day. The
    clock moves on from there. A page in a browser has its own clock: hold it too (page.clock.set_fixed_time).
    `scripts/cross_midnight.py <test files>` runs tests as such a run does."""
    import time_machine  # the dev extra; imported here so only these tests need it

    with time_machine.travel(datetime.combine(TODAY, time(12)).astimezone(), tick=True):
        yield


@pytest.fixture
def alert_week(monkeypatch):
    """A job's age as of the week the saved alert emails were sent, so their jobs don't age past max_age_days
    as the calendar moves on."""
    class Then(datetime):
        @classmethod
        def now(cls, tz=None):
            return ALERT_WEEK.astimezone(tz) if tz else ALERT_WEEK.replace(tzinfo=None)
    monkeypatch.setattr(models, "datetime", Then)


GREENHOUSE = {
    "jobs": [
        {
            "id": 101, "title": "Senior Software Engineer, Platform", "company_name": "Acme",
            "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/101",
            "location": {"name": "Austin, TX | Remote-Friendly, United States"},
            "offices": [{"name": "Austin", "location": "Austin, Texas, United States"}],
            "metadata": [{"name": "Location Type", "value": "Remote"}],
            "departments": [{"name": "Engineering"}],
            "first_published": iso(3),
            # Greenhouse sends its HTML entity-escaped.
            "content": "&lt;p&gt;Build &lt;strong&gt;Python&lt;/strong&gt; services.&lt;/p&gt;&lt;ul&gt;"
                       "&lt;li&gt;Distributed systems&lt;/li&gt;&lt;/ul&gt;&lt;p&gt;Annual Salary: $180,000 "
                       "&amp;mdash; $240,000 USD&lt;/p&gt;",
        },
        {
            "id": 102, "title": "Account Executive", "company_name": "Acme",
            "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/102",
            "location": {"name": "London, UK"}, "offices": [], "metadata": [], "departments": [{"name": "Sales"}],
            "first_published": iso(1), "content": "&lt;p&gt;Sell things.&lt;/p&gt;",
        },
    ],
    "meta": {"total": 2},
}

LEVER = [
    {
        "id": "aaaa-1111", "text": "Machine Learning Engineer",
        "hostedUrl": "https://jobs.lever.co/globex/aaaa-1111",
        "categories": {"department": "AI", "location": "Remote (United States)",
                       "allLocations": ["Remote (United States)"]},
        "workplaceType": "remote", "createdAt": int((NOW - timedelta(days=10)).timestamp() * 1000),
        "descriptionPlain": "Train machine learning models in Python.",
        "lists": [{"text": "You will:", "content": "<li>Ship LLM features</li>"}],
        "additionalPlain": "Benefits.",
        "salaryRange": {"currency": "USD", "interval": "per-year-salary", "min": 150000, "max": 210000},
    },
    {
        "id": "bbbb-2222", "text": "Data Engineer (Contract)",
        "hostedUrl": "https://jobs.lever.co/globex/bbbb-2222",
        "categories": {"department": "Data", "location": "Toronto, ON", "allLocations": ["Toronto, ON"]},
        "workplaceType": "onsite", "createdAt": int((NOW - timedelta(days=90)).timestamp() * 1000),
        "descriptionPlain": "Pipelines.", "lists": [],
        "salaryRange": {"currency": "USD", "interval": "per-hour-wage", "min": 60, "max": 80},
    },
]

ASHBY = {
    "jobs": [
        {
            "id": "c1", "title": "Staff Data Engineer", "department": "Research", "location": "Denver, CO",
            "secondaryLocations": [{"location": "Remote"}], "isListed": True, "isRemote": True,
            "workplaceType": "Hybrid", "publishedAt": iso(0),
            "jobUrl": "https://jobs.ashbyhq.com/initech/c1",
            "address": {"postalAddress": {"addressCountry": "United States"}},
            "descriptionPlain": "Agents, RAG and evaluation. Python.",
            "compensation": {"compensationTiers": [{"components": [
                {"compensationType": "Salary", "interval": "1 YEAR", "currencyCode": "USD",
                 "minValue": 230000, "maxValue": 300000},
                {"compensationType": "EquityCashValue", "interval": "1 YEAR", "minValue": None}]}]},
        },
        {
            "id": "c2", "title": "Unlisted Role", "isListed": False, "location": "Remote",
            "jobUrl": "https://jobs.ashbyhq.com/initech/c2", "descriptionPlain": "",
        },
    ],
}

RESPONSES = {
    "https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true": GREENHOUSE,
    "https://api.lever.co/v0/postings/globex?mode=json": LEVER,
    "https://api.ashbyhq.com/posting-api/job-board/initech?includeCompensation=true": ASHBY,
}


def set_posted_pay(watchlist, key: str, low: int | None = None, high: int | None = None) -> None:
    """Give the fetched job `key` a posted pay of low-high, or none (the posting's pay went away): the jobs the
    boards above serve either list a pay or not, and a test of the estimates needs the other kind."""
    from jobwatch import config
    from jobwatch.store import Store

    store = Store(config.load(watchlist).state)
    try:
        job, _ = store.find(key)
        job.salary_min, job.salary_max, job.pay_per = low, high, ""
        with store.db:
            store.db.execute("UPDATE jobs SET data=? WHERE key=?", (json.dumps(job.to_dict()), job.key))
    finally:
        store.close()


class FakeWeb:
    """Stands in for sources.get_json: serves RESPONSES, 404s everything else, records calls."""

    def __init__(self, responses=None):
        self.responses = dict(RESPONSES if responses is None else responses)
        self.calls: list[str] = []

    def __call__(self, url, timeout=30, body=None):
        self.calls.append(url)
        if url not in self.responses:
            raise sources.NotFound(url)
        value = self.responses[url]
        if callable(value):  # answers a POST: value(body)
            value = value(body)
        if isinstance(value, Exception):
            raise value
        return value


@pytest.fixture(autouse=True)
def no_network(request, monkeypatch):
    """A test that reaches the real internet fails, rather than quietly depending on live boards.
    The exception: tests marked `network`, which only run when asked for."""
    if request.node.get_closest_marker("network"):
        return

    def refuse(*args, **kwargs):
        raise AssertionError("tests must not use the network; use the `web` fixture")

    monkeypatch.setattr(sources.urllib.request, "urlopen", refuse)
    monkeypatch.setattr(sources, "_urlopen", refuse)  # what every board, page and logo read goes through
    # Workable's turns last the whole process: each test gets its own, without the wait between guesses
    monkeypatch.setattr(sources, "WORKABLE_TURNS", sources._Turns(gap=0, pause=60, most=30))


@pytest.fixture(autouse=True)
def logo_thread_ends_with_its_test(no_network):
    """The page looks for a company's logo in a thread of its own (web.Logos). A test that asks for a logo and ends
    first leaves that thread running: its last line (uilog.say, "logo lookup stopped") then lands in whichever test
    runs next on the worker, and test_scan's stderr check failed in CI on it. It ends here, in the test that started
    it. (`no_network` is asked for so this one is torn down first.)"""
    yield
    for t in threading.enumerate():
        if t.name == "jobwatch-logos":
            join_started(t, 30)


def join_started(t: threading.Thread, timeout: float) -> None:
    """Join a thread that may not have started yet. threading.enumerate() lists a thread while another thread is still
    inside its start(), and join() raises "cannot join thread before it is started" in that moment: in CI the server
    thread had just started the logo lookup when the test ended (test_the_toast_lasts_eight_seconds, 12/17). start()
    returns within milliseconds, so wait for it, then join."""
    pause = threading.Event()
    for _ in range(int(timeout * 100)):
        try:
            t.join(timeout)
            return
        except RuntimeError:  # still inside start()
            pause.wait(0.01)
    t.join(timeout)


@pytest.fixture(autouse=True)
def no_real_browser_window(monkeypatch):
    """jobwatch's own browser (challenge.Browser) never opens a window in a test, and never reaches a real site: it is
    headless, and every request it makes that a test didn't route to a made-up site is aborted."""
    from jobwatch import challenge

    real = challenge.Browser.__init__

    def guarded(self, profile, headless=False, prepare=None):
        def offline(context):
            context.route("**/*", lambda route: route.abort())
            if prepare:  # a test's own routes, added last, are matched first
                prepare(context)
        real(self, profile, headless=True, prepare=offline)

    monkeypatch.setattr(challenge.Browser, "__init__", guarded)


@pytest.fixture(autouse=True)
def no_model_reads_the_next_step(monkeypatch):
    """Adding a round asks a model whether the next step is only a waiting line (nextstep.ask): in a test none answers,
    unless the test gives it a fake reply, so the local model on this computer is never called."""
    from jobwatch import nextstep

    def none(cfg, step):
        raise nextstep.NoModel("no model in tests")

    monkeypatch.setattr(nextstep, "ask", none)


@pytest.fixture(autouse=True)
def no_model_reads_the_interviewers(monkeypatch):
    """Showing rounds asks a model what each interviewer does (interviewer.ask), and may search the web for them
    (interviewersearch.ask): in a test neither answers unless the test gives a fake reply."""
    from jobwatch import interviewer, interviewersearch

    def none(*args):
        raise interviewer.NoModel("no model in tests")

    def no_search(*args):
        raise interviewersearch.Unavailable("no web search in tests")

    monkeypatch.setattr(interviewer, "ask", none)
    monkeypatch.setattr(interviewersearch, "ask", no_search)


@pytest.fixture(autouse=True)
def no_real_state(tmp_path, monkeypatch):
    """A watchlist without `state:` uses the default database: in tests, never the real one in $HOME."""
    from jobwatch import config

    monkeypatch.setattr(config, "DEFAULT_STATE", tmp_path / "default-state" / "state.db")
    monkeypatch.setattr(config, "DEFAULT_CACHE", tmp_path / "default-cache")
    monkeypatch.setattr(config, "DEFAULT_PATHS", (tmp_path / "jobwatch.yaml", tmp_path / "home-config.yaml"))
    monkeypatch.delenv("JOBWATCH_CONFIG", raising=False)
    # nor this computer's prod page, beside which a plain page gets a strip saying it isn't the live one
    monkeypatch.setenv("JOBWATCH_PROD", str(tmp_path / "no-prod"))


@pytest.fixture(autouse=True)
def startup_at_once(monkeypatch):
    """serve() holds the startup work (scoring, the first board check) until a page has had its first answers; a test
    that serves has no page waiting, so it starts as serve() returns, as the tests that stop the schedule expect.
    A test of the wait itself sets web.STARTUP_WAIT."""
    monkeypatch.setattr("jobwatch.web.STARTUP_WAIT", 0)


@pytest.fixture(autouse=True)
def no_real_profile(tmp_path, monkeypatch):
    """The profile (degrees.profile_file) is next to the test's watchlist: never resume-kit's own folder in $HOME,
    whose degrees would change which gaps a test sees."""
    monkeypatch.setenv("RESUME_KIT_CONTENT", str(tmp_path / "no-resume-kit-content"))


@pytest.fixture(autouse=True)
def no_hook_git_env(monkeypatch):
    """Git runs a pre-push hook with GIT_DIR and friends set; in a worktree GIT_DIR is absolute, so `git` in a
    test's temporary folder would read this repository instead of finding none. Tests never inherit them."""
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_PREFIX",
                 "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        monkeypatch.delenv(name, raising=False)


NOTIFIERS = {"osascript", "terminal-notifier"}   # what shows a macOS notification (also what drives Reminders)


@pytest.fixture(autouse=True)
def no_real_notifications(monkeypatch):
    """A test never pops a real macOS notification (it did, from a scheduled check's morning digest). The guard sits
    at the lowest level, `subprocess.Popen` (run, check_output and the rest go through it), so a new caller can't
    leak: starting osascript or terminal-notifier raises, and the test fails at its end even when the caller
    swallowed the error (a background thread does). A test that checks a notification fakes the sender (`popped`)
    or `subprocess.run`, which never reaches Popen. Yields the attempts: a test that provokes one clears it."""
    attempts: list[list[str]] = []
    real = subprocess.Popen

    class Guarded(real):
        def __init__(self, args, *a, **kw):
            argv = shlex.split(args) if isinstance(args, str) else [str(x) for x in args]
            if argv and os.path.basename(argv[0]) in NOTIFIERS:
                attempts.append(argv)
                raise AssertionError(f"tests must not show a real notification or drive macOS ({argv[0]}): fake the "
                                     "sender (the `popped` fixture) or subprocess.run")
            super().__init__(args, *a, **kw)

    monkeypatch.setattr(subprocess, "Popen", Guarded)
    yield attempts
    assert not attempts, f"a test tried to start {attempts[0][0]} for real: fake the sender (the `popped` fixture)"


@pytest.fixture(autouse=True)
def no_high_fit_notices(monkeypatch):
    """A job a test scores high is lined up for a high-fit notice (instant.py): it is kept here, never shown. A test
    of the notice passes its own `show`."""
    from jobwatch import instant
    shown: list[tuple] = []
    monkeypatch.setattr(instant, "_show", lambda *a: shown.append(a))
    return shown


@pytest.fixture(autouse=True)
def no_copy_marks_leak(tmp_path_factory, monkeypatch):
    """A test that opens a marked copy makes its process silent (copymark.register): forget it at both ends. The
    real page's launchd job isn't read either, so no test sees this Mac's live state file (tests/test_copymark.py
    points copymark._plist at one of its own). Dev mode is a process-wide env var (store.PROD_STATE_ENV, which
    devmode.serve_dev sets with os.environ, not monkeypatch): a test that left it set made every later test on that
    xdist worker "dev", and morning.run showed nothing. It is cleared at both ends too; a test that wants dev mode
    sets it with monkeypatch.setenv."""
    from jobwatch import copymark
    from jobwatch.store import PROD_STATE_ENV

    copymark.reset()
    os.environ.pop(PROD_STATE_ENV, None)
    monkeypatch.setattr(copymark, "_plist", lambda: tmp_path_factory.getbasetemp() / "no-such-ui.plist")
    yield
    copymark.reset()
    os.environ.pop(PROD_STATE_ENV, None)


@pytest.fixture
def popped(monkeypatch):
    """`morning.notify` faked, wherever it is called from: what it was asked to show."""
    from jobwatch import morning

    calls = []
    monkeypatch.setattr(morning, "notify", lambda title, body, url="": calls.append((title, body, url)))
    return calls


@pytest.fixture(autouse=True)
def no_real_claude_for_followups(monkeypatch):
    """Follow-up drafts ask Claude first: a test never reaches the real API or reads the real keychain."""
    from jobwatch import chat, followup

    def unavailable(cfg):
        raise chat.ChatUnavailable("no Anthropic API key in tests")
    monkeypatch.setattr(followup, "_claude_client", unavailable)
    # Nor the real agy: a test that turns reply.followup_agy on fakes the process (tests/test_agy_drafts.py).
    from jobwatch import agytext

    monkeypatch.setattr(agytext, "find_agy", lambda: None)


@pytest.fixture(autouse=True)
def no_model_reads_ats_keywords(monkeypatch):
    """The ATS check asks a model for a posting's keywords: in tests none answers, so the patterns read them, unless
    a test fakes atsai.ask itself (tests/test_atsai.py)."""
    from jobwatch import atsai

    def unavailable(cfg, posting):
        raise atsai.NoModel("no model in tests")
    monkeypatch.setattr(atsai, "ask", unavailable)
    # Nor one judging the facts for missing keywords in other words (tests/test_atsjudge.py fakes it).
    from jobwatch import atsjudge

    def no_judge(cfg, terms, facts):
        raise atsai.NoModel("no model in tests")
    monkeypatch.setattr(atsjudge, "ask", no_judge)
    # Nor one reading a gap line that trips a guardrail (tests/test_gapjudge.py fakes it).
    from jobwatch import gapjudge

    def no_gaps(cfg, content):
        raise atsai.NoModel("no model in tests")
    monkeypatch.setattr(gapjudge, "ask", no_gaps)
    # Nor one reading an application email's status (tests/test_mailstatus.py fakes it).
    from jobwatch import mailstatus

    def no_mail_read(cfg, mail):
        raise atsai.NoModel("no model in tests")
    monkeypatch.setattr(mailstatus, "ask", no_mail_read)


@pytest.fixture(autouse=True)
def no_model_reads_the_resume(monkeypatch):
    """Coaching's resume check asks a model to judge the bullets: in tests none answers, so the patterns read them,
    unless a test fakes coaching.ask itself (tests/test_coaching.py)."""
    from jobwatch import coaching

    def unavailable(cfg, resume, items):
        raise coaching.NoModel("no model in tests")
    monkeypatch.setattr(coaching, "ask", unavailable)


@pytest.fixture(autouse=True)
def scoring_addon(monkeypatch):
    """Tests fake the scorer, so the add-on counts as installed whether or not shortlist-ai is here (CI hasn't it).
    A test of the plain install says otherwise (tests/test_score_addon.py)."""
    monkeypatch.setattr("jobwatch.score.installed", lambda: True)


@pytest.fixture
def web(monkeypatch):
    fake = FakeWeb()
    monkeypatch.setattr(sources, "get_json", fake)
    # Boards read as web pages or XML (SmartRecruiters, Avature) aren't in RESPONSES: looking for a board finds
    # none there.
    monkeypatch.setattr(sources, "get_text", FakeWeb({}))
    return fake


@pytest.fixture
def watchlist(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(
        "companies:\n  - greenhouse:acme\n  - lever:globex\n  - {source: ashby, board: initech, name: Initech}\n"
        "filters:\n  locations: [remote, Denver]\n  exclude_titles: [contract]\n  max_age_days: 30\n"
        "keywords:\n  Python: 2\n  LLM: 3\n  RAG: 3\n"
        "state: state.db\ncache: cache\n"
    )
    return path


@pytest.fixture
def server(request, watchlist, web, popped):
    """`jobwatch ui` on a free port, serving the test watchlist; yields the port. serve() starts the schedule, whose
    first check would run on the fake boards at a moment the test doesn't control (and make a test's own check
    find nothing new), so it's off unless the test is marked `scheduled`."""
    from jobwatch.web import serve

    if not request.node.get_closest_marker("scheduled"):
        watchlist.write_text(watchlist.read_text() + "fetch_every: off\n")

    srv = serve(watchlist, port=0, open_browser=False, token=TOKEN)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.app.refresher.stop(10)  # its first check (on the fake boards) ends before they go away
    for t in srv.app.lookups:  # so does a look for a job on its company's board
        t.join(10)
    srv.shutdown()
    srv.server_close()


def request(port, method, path, body=None, headers=None, host=None, raw=None, with_headers=False):
    """(status, body), or (status, body, headers). `raw` sends bytes as they are instead of JSON."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)  # a loaded Mac can take over 10s
    h = {"Host": host or f"127.0.0.1:{port}", **(headers or {})}
    conn.request(method, path, body=raw if raw is not None else json.dumps(body) if body is not None else None,
                 headers=h)
    r = conn.getresponse()
    data = r.read()
    conn.close()
    return (r.status, data, dict(r.getheaders())) if with_headers else (r.status, data)
