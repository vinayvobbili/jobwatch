"""Run the extension for real: a fake jobwatch, the demo forms and Chromium with the extension loaded.

Used by the end-to-end test (tests/test_extension_e2e.py). Needs Playwright with Chromium installed.
The demo forms are served under the addresses of the boards they imitate (jobs.lever.co and so on, mapped to
this computer inside the browser only), so the extension's per-system code sees what it would see for real.
"""

from __future__ import annotations

import functools
import json
import re
import shutil
import ssl
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fake_server import TOKEN, State, fake_jobwatch

EXTENSION_DIR = Path(__file__).resolve().parents[1]
DEMO_DIR = EXTENSION_DIR / "demo"

HOSTS = ("job-boards.greenhouse.io", "boards.greenhouse.io", "jobs.lever.co", "jobs.ashbyhq.com",
         "careers.initech.example", "www.linkedin.com", "www.theladders.com",
         "my.greenhouse.io", "initech.wd5.myworkdayjobs.com", "apply.workable.com",
         "apply.talent.example")  # a company's own applicant-profile host: nothing in its address names a job
TLS_HOSTS = ("jobs.ashbyhq.com", "apply.workable.com")
ROUTES = [
    (r"^/jobs/platform-engineer$", "job-posting.html"),  # the videos' job posting (careers.initech.example)
    (r"^/candidate/profile$", "candidate-profile.html"),  # an applicant-profile page on a company's own host
    (r"^/hostile$", "hostile.html"),  # a page that hides questions and fakes a Submit (careers.initech.example)
    (r"^/hostile-frame$", "hostile-frame.html"),  # the see-through frame it holds, from another site
    (r"^/(apply-pages|alerts)$", "paged.html"),  # an application a page load per step, and a job-alerts form
    (r"^/initech/j/\w+/apply/?$", "workable.html"),
    (r"^/.+_JR-123-1/apply/applyManually$", "apply-steps.html"),  # a whole application, step by step
    (r"^/.+/apply/applyManually$", "workday.html"),  # Workday's My Experience step
    (r"^/initech/jobs/\d+$", "greenhouse.html"),
    (r"^/umbrella/jobs/\d+$", "greenhouse-education.html"),  # Education entries whose School list is a search
    (r"^/embed/job_app$", "greenhouse.html"),
    (r"^/openings/file$", "cover-file.html"),
    (r"^/openings/[^/]+$", "cover.html"),
    (r"^/[^/]+/[^/]+/apply$", "lever.html"),
    (r"^/[^/]+/[^/]+/thanks$", "lever-thanks.html"),
    (r"^/initech/5d1a/application$", "suggest.html"),  # the on-form suggestions video and store shots
    (r"^/globex/7c2e/application$", "suggest-next.html"),  # the video's next application
    (r"^/[^/]+/[^/]+/application$", "ashby.html"),
    (r"^/careers$", "greenhouse-embed.html"),
    (r"^/jobs/collections/[^/]+/?$", "linkedin-jobs.html"),
    (r"^/recommended/?$", "ladders-jobs.html"),  # www.theladders.com: page 1 of a list, its Next link goes to page 2
    (r"^/jobs/search-jobs/?$", "ladders-jobs-2.html"),
    (r"^/applications/?$", "mygreenhouse-applications.html"),  # my.greenhouse.io: Applications, loads as it scrolls
    (r"^/dashboard/?$", "mygreenhouse-jobs.html"),  # my.greenhouse.io: "Recommended jobs", Next page swaps in place
    (r"^/messaging/thread/[^/]+/?$", "linkedin-messages.html"),
    (r"^/jobs/view/\d+/?$", "linkedin-job.html"),
]


# Appended to the loaded copy's job-lists.js by `fast_lists`: every pause of PACING (mutated in place, which the
# readers look up on each call) down to a few milliseconds
FAST_PACING = """
;(function () {
  const quick = globalThis.JWList.PACING;
  for (const k of Object.keys(quick)) quick[k] = Array.isArray(quick[k]) ? [5, 10] : 20;
  quick.stepFrac = [0.6, 0.9];
})();
"""


class BrowserUnavailable(RuntimeError):
    """Playwright's Chromium isn't installed (run `playwright install chromium`)."""


@dataclass
class Stack:
    api_url: str
    site_port: int
    tls_port: int
    server: State
    context: object  # playwright BrowserContext
    extension_id: str

    def url(self, host: str, path: str) -> str:
        if host in TLS_HOSTS:
            return f"https://{host}:{self.tls_port}{path}"
        return f"http://{host}:{self.site_port}{path}"

    def extension_page(self, name: str = "options.html"):
        page = self.context.new_page()
        page.goto(f"chrome-extension://{self.extension_id}/{name}")
        return page


@contextmanager
def demo_site(cert: tuple[Path, Path] | None = None) -> Iterator[tuple[int, int]]:
    """Serve demo/ with the routes of the boards it imitates. Yields (http port, https port).

    Chromium only reaches ashbyhq.com over https (it is on the HSTS preload list), so that host gets a
    self-signed certificate, which the browser is told to accept. cert: (certificate, key) to serve instead
    (real_chrome.py's, which Chrome trusts by its key, so the address bar shows no warning).
    """
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def translate_path(self, path):
            clean = path.split("?")[0].split("#")[0]
            for pattern, name in ROUTES:
                if re.match(pattern, clean):
                    return str(DEMO_DIR / name)
            return super().translate_path(path)

    class Server(ThreadingHTTPServer):
        request_queue_size = 64  # a browser opens many connections at once; 5 waiting is reset on a busy machine

    handler = functools.partial(Handler, directory=str(DEMO_DIR))
    plain = Server(("127.0.0.1", 0), handler)
    secure = Server(("127.0.0.1", 0), handler)
    with tempfile.TemporaryDirectory() as tmp:
        if cert:
            pem, key = cert
        else:
            pem, key = Path(tmp) / "cert.pem", Path(tmp) / "key.pem"
            try:
                subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj",
                                "/CN=jobs.ashbyhq.com", "-keyout", str(key), "-out", str(pem)],
                               check=True, capture_output=True)
            except (OSError, subprocess.CalledProcessError) as exc:
                raise BrowserUnavailable(f"openssl is needed for the Ashby demo: {exc}") from exc
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(pem, key)
        # each connection shakes hands on its own thread: on the accepting one, a connection the browser opened ahead
        # and left silent would hold up every other
        secure.socket = context.wrap_socket(secure.socket, server_side=True, do_handshake_on_connect=False)
        for server in (plain, secure):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield plain.server_address[1], secure.server_address[1]
        finally:
            plain.shutdown()
            secure.shutdown()


def copy_extension(ext: Path, map_hosts: bool = True, expose_panel: bool = False, fast_lists: bool = False,
                   ext_source: Path | None = None) -> Path:
    """The copy Chromium loads (see browser_with_extension for what differs from what ships). Returns `ext`."""
    shutil.copytree(ext_source or EXTENSION_DIR, ext, ignore=shutil.ignore_patterns("demo", "tools", "__pycache__"))
    if fast_lists:
        with (ext / "job-lists.js").open("a", encoding="utf-8") as f:
            f.write(FAST_PACING)
    manifest = json.loads((ext / "manifest.json").read_text())
    manifest["host_permissions"] = ["<all_urls>"]
    if map_hosts:  # the demo list page is plain http: let the list scripts run on it too
        for script in manifest["content_scripts"]:
            script["matches"] += ["http://www.linkedin.com/*"]
    if expose_panel:  # the videos dock the side panel in an iframe beside the page: let a page frame it
        manifest["web_accessible_resources"] = [{"resources": ["*.html", "*.js", "*.css", "icons/*"],
                                                 "matches": ["<all_urls>"]}]
    (ext / "manifest.json").write_text(json.dumps(manifest))
    return ext


def extension_args(ext: Path, map_hosts: bool = True) -> list[str]:
    """Chromium's flags to load the copy, and to send the boards' addresses to the demo site."""
    args = [f"--disable-extensions-except={ext}", f"--load-extension={ext}"]
    if map_hosts:
        rules = ", ".join(f"MAP {h} 127.0.0.1" for h in HOSTS)
        args += [f"--host-resolver-rules={rules}", "--ignore-certificate-errors"]
    return args


@contextmanager
def browser_with_extension(playwright, headless: bool = True, map_hosts: bool = True, expose_panel: bool = False,
                           fast_lists: bool = False, ext_source: Path | None = None,
                           **context_options) -> Iterator[tuple]:
    """Chromium with the extension loaded. Yields (context, extension_id).

    activeTab is granted by a person clicking the toolbar button, which automation can't do, so the loaded
    copy gets host access instead. Nothing else about it differs from what ships. `map_hosts` sends the
    boards' addresses to the demo site; live_check.py turns it off to reach the real boards. `fast_lists` shortens
    the pauses of Read the jobs on this list in the loaded copy (job-lists.js's PACING: seconds a page, as a person
    skims) so a test of reading a list takes a moment; the shipped file is untouched.
    """
    with tempfile.TemporaryDirectory() as tmp:
        ext = copy_extension(Path(tmp) / "jobwatch-extension", map_hosts=map_hosts, expose_panel=expose_panel,
                             fast_lists=fast_lists, ext_source=ext_source)
        args = extension_args(ext, map_hosts)
        try:
            context = playwright.chromium.launch_persistent_context(
                str(Path(tmp) / "profile"), channel="chromium", headless=headless, args=args, **context_options)
        except Exception as exc:  # playwright raises its own Error for a missing binary
            raise BrowserUnavailable(f"Chromium unavailable: {exc}") from exc
        try:
            deadline = time.time() + 30
            while not context.service_workers and time.time() < deadline:
                try:
                    context.wait_for_event("serviceworker", timeout=1000)
                except Exception:  # not yet; the check above decides
                    pass
            if not context.service_workers:
                raise BrowserUnavailable("the extension's service worker never started")
            yield context, context.service_workers[0].url.split("/")[2]
        finally:
            context.close()


@contextmanager
def demo_stack(playwright, headless: bool = True, token: str = TOKEN, **browser_options) -> Iterator[Stack]:
    """Everything at once, with the extension already paired to the fake jobwatch. `browser_options` go to
    browser_with_extension (expose_panel, and the context's viewport, scale or video options)."""
    with fake_jobwatch() as (api_url, server), demo_site() as (port, tls_port), \
            browser_with_extension(playwright, headless, **browser_options) as (context, ext_id):
        stack = Stack(api_url=api_url, site_port=port, tls_port=tls_port, server=server, context=context,
                      extension_id=ext_id)
        pair(stack, api_url, token)
        yield stack


def pair(stack: Stack, api_url: str, token: str) -> None:
    page = stack.extension_page()
    page.evaluate("(s) => chrome.storage.local.set({settings: s})", {"serverUrl": api_url, "token": token})
    page.close()


# --- driving it as the side panel does ------------------------------------------------------------


def tab_id_for(ext_page, url: str) -> int:
    return ext_page.evaluate(
        "async (url) => (await chrome.tabs.query({})).find((t) => t.url && t.url.startsWith(url)).id", url)


def shadow_text(page) -> str:
    """All the text a page shows, closed shadow roots included (the extension's tags and banner live in those, where
    the page's own scripts and Playwright's selectors can't reach): read through the DevTools protocol."""
    cdp = page.context.new_cdp_session(page)
    try:
        root = cdp.send("DOM.getDocument", {"depth": -1, "pierce": True})["root"]
    finally:
        cdp.detach()
    out, stack = [], [root]
    while stack:
        node = stack.pop()
        if node.get("nodeType") == 3:
            out.append(node.get("nodeValue", ""))
        stack.extend(reversed([*node.get("children", []), *node.get("shadowRoots", [])]))
    return " ".join(out)


def open_panel(ext_page, tab_id: int) -> dict:
    """The first message the side panel's "Fill this application" button sends."""
    return ext_page.evaluate("(tabId) => chrome.runtime.sendMessage({type: 'open', tabId})", tab_id)


def side_panel(stack: Stack, form_url: str):
    """The side panel page, pointed at the tab showing `form_url`.

    Automation can't click the toolbar button, which is what docks the panel beside a tab, so the panel's page is
    opened in an ordinary tab with `?tab=<id>` (the same code, pinned to one tab instead of following the active one).
    """
    page = stack.extension_page("sidepanel.html")
    tab = tab_id_for(page, form_url)
    page.goto(f"chrome-extension://{stack.extension_id}/sidepanel.html?tab={tab}")
    return page


def press_fill_this_application(panel, timeout: float = 20000):
    """Press Fill this application and wait until it has read the form and put the sure answers in."""
    panel.click("#scan")
    panel.wait_for_selector(".row", state="attached", timeout=timeout)  # every row may sit in a collapsed group
    panel.wait_for_function("() => !document.querySelector('#fill.busy, #filling')", timeout=timeout)


def press_fill(panel, timeout: float = 20000) -> bool:
    """Press Fill when the panel offers it (answers chosen after Fill this application, a form step read again by
    itself, or an older extension that read first and filled on a second press), and wait for its toast."""
    if not panel.locator("#fill").count():
        return False
    panel.evaluate("() => document.getElementById('toast')?.remove()")
    panel.locator("#fill").click()
    panel.wait_for_selector("#toast", timeout=timeout)
    return True


def wait_until(test, timeout: float = 10, what: str = "condition"):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = test()
        if value:
            return value
        time.sleep(0.1)
    raise AssertionError(f"timed out waiting for {what}")
