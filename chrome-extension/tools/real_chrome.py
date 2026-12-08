"""A real Chrome window with the unpacked extension, its toolbar button and its real side panel.

    python chrome-extension/tools/real_chrome.py check        # headless: the toolbar button opens the panel; it reads

The older videos and store pictures draw a browser frame around a page and open sidepanel.html in a tab. This runs the
real thing: Playwright's Chromium starts as its own process (no "controlled by automated software" bar), with the
extension loaded unpacked (harness.copy_extension: host access to every site, nothing else changed) and the demo
boards mapped to the demo site, and Playwright attaches over the DevTools protocol. The toolbar button is pressed
through Chrome's own Extensions.triggerAction, the path a click takes: background.js's onClicked runs, grants activeTab
and opens the side panel, which is then a page Playwright drives like any other.

The fake jobwatch (fake_server.py) answers the extension, with its made-up person (Jordan Rivera) and jobs.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import harness
from fake_server import TOKEN, State, fake_jobwatch

WINDOW = (1920, 1200)  # the window, in screen points: the video's frame on a display at 1x
PANEL_W = 600  # the side panel's width in points (Chrome remembers a dragged width; here a preference)
ZOOM = 1.0  # Chrome's zoom for every page (the videos zoom the form's tab alone, Window.set_zoom)


class PanelDidNotOpen(RuntimeError):
    """Pressing the toolbar button didn't open the side panel."""


def zoom_level(factor: float) -> float:
    """Chrome's stored zoom level for a zoom factor (each level is 20% more)."""
    return math.log(factor) / math.log(1.2)


def preferences(panel_width: int = PANEL_W, zoom: float = ZOOM) -> dict:
    """What a person would have set: the side panel's width, the zoom, a light browser frame, no offers."""
    return {
        "side_panel": {"side_panel_width": panel_width},
        "partition": {"default_zoom_level": {"x": zoom_level(zoom)}},
        "browser": {"has_seen_welcome_page": True, "theme": {"color_scheme": 1, "color_scheme2": 1}},
        "translate": {"enabled": False},
        "credentials_enable_service": False,
        "autofill": {"profile_enabled": False, "credit_card_enabled": False},
    }


def trusted_cert(folder: Path, hosts=harness.TLS_HOSTS) -> tuple[Path, Path, str]:
    """A certificate for the demo's https hosts, and the hash of its key Chrome is told to trust
    (--ignore-certificate-errors-spki-list): the address bar then shows the page as secure, where accepting any
    certificate shows "Not Secure" over a struck-through https. Returns (certificate, key, hash)."""
    import base64
    from datetime import UTC, datetime, timedelta

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hosts[0])])
    now = datetime.now(UTC)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(hours=1)).not_valid_after(now + timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(h) for h in hosts]), critical=False)
            .sign(key, hashes.SHA256()))
    pem, key_pem = folder / "cert.pem", folder / "key.pem"
    pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_pem.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    spki = cert.public_key().public_bytes(serialization.Encoding.DER,
                                          serialization.PublicFormat.SubjectPublicKeyInfo)
    digest = hashes.Hash(hashes.SHA256())
    digest.update(spki)
    return pem, key_pem, base64.b64encode(digest.finalize()).decode()


def host_args(tls_port: int, pin: str) -> list:
    """The demo boards' addresses sent to the demo site, an https one on its usual port (so the address bar shows
    no port), with its certificate trusted by `pin` (trusted_cert)."""
    rules = ", ".join(f"MAP {h}:443 127.0.0.1:{tls_port}" if h in harness.TLS_HOSTS else f"MAP {h} 127.0.0.1"
                      for h in harness.HOSTS)
    return [f"--host-resolver-rules={rules}", f"--ignore-certificate-errors-spki-list={pin}"]


def chrome_args(profile: Path, ext: Path, *, headless: bool, window: tuple = WINDOW, position=(0, 0),
                hosts: list | None = None) -> list:
    """Chrome's command line: the extension and the demo hosts (host_args, or harness's), a DevTools port, the
    window, and none of the first-run, sign-in and automation banners."""
    args = [
        f"--user-data-dir={profile}",
        *(harness.extension_args(ext, map_hosts=False) + hosts if hosts is not None else harness.extension_args(ext)),
        "--enable-unsafe-extension-debugging",  # lets DevTools press the extension's toolbar button
        "--remote-debugging-port=0",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-search-engine-choice-screen",
        "--hide-crash-restore-bubble",
        "--disable-features=Translate,MediaRouter,OptimizationHints,PasswordManagerOnboarding",
        "--disable-sync",
        "--password-store=basic",
        "--use-mock-keychain",  # never ask for the login keychain
        "--force-color-profile=srgb",
        "--test-type",  # no "unsupported command-line flag" bar
        "--disable-infobars",  # nor the "for automated testing" one
        f"--window-size={window[0]},{window[1]}",
        f"--window-position={position[0]},{position[1]}",
    ]
    if headless:
        args.append("--headless=new")
    if sys.platform == "linux":  # as Playwright launches it: CI runners refuse Chrome's sandbox and it aborts
        args.append("--no-sandbox")
    return args


def devtools_port(profile: Path, process: subprocess.Popen, timeout: float = 30) -> int:
    """The port Chrome chose, from the DevToolsActivePort file it writes into its profile."""
    marker = profile / "DevToolsActivePort"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            # a machine that can't start a real Chrome (no sandbox, no display) can't make these pictures: callers
            # that only check sizes skip, like a missing Chromium
            raise harness.BrowserUnavailable(f"Chrome exited early with code {process.returncode}")
        with contextlib.suppress(FileNotFoundError, ValueError, IndexError):
            return int(marker.read_text().split()[0])
        time.sleep(0.1)
    raise RuntimeError("Chrome never opened its DevTools port")


class PanelPage:
    """The real side panel, driven over its own DevTools socket, with the few calls of Playwright's Page the videos and
    store pictures use (evaluate, wait_for_selector, locator(...).first, click, screenshot, emulate_media). Its buttons
    are pressed with the element's own click(): the panel needs no trusted event, and zoom never moves the target."""

    def __init__(self, ws_url: str, url: str):
        from websockets.sync.client import connect

        self.url = url
        self._ws = connect(ws_url, max_size=None, open_timeout=15)
        self._id = 0

    def send(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        self._ws.send(json.dumps({"id": self._id, "method": method, "params": params or {}}))
        while True:
            message = json.loads(self._ws.recv(timeout=60))
            if message.get("id") == self._id:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error'].get('message')}")
                return message.get("result", {})

    def evaluate(self, script: str, arg=None):
        """A function (called with `arg`) or an expression, run in the panel; its value, awaited."""
        is_function = script.lstrip().startswith(("(", "async", "function")) or "=>" in script.split("\n")[0][:40]
        expression = f"({script})({json.dumps(arg)})" if is_function else script
        result = self.send("Runtime.evaluate", {"expression": expression, "awaitPromise": True,
                                                "returnByValue": True, "userGesture": True})
        if "exceptionDetails" in result:
            raise RuntimeError(f"in the panel: {result['exceptionDetails'].get('text')} "
                               f"{result['exceptionDetails'].get('exception', {}).get('description', '')}")
        return result.get("result", {}).get("value")

    def wait_for_selector(self, selector: str, state: str = "visible", timeout: float = 15000) -> None:
        test = ("(s) => { const e = document.querySelector(s); return !!e && "
                + ("true }" if state == "attached" else "!!(e.offsetWidth || e.offsetHeight) }"))
        deadline = time.monotonic() + timeout / 1000
        while time.monotonic() < deadline:
            if self.evaluate(test, selector):
                return
            time.sleep(0.1)
        raise TimeoutError(f"the side panel never showed {selector}")

    def wait_for_timeout(self, ms: float) -> None:
        time.sleep(ms / 1000)

    def locator(self, selector: str) -> PanelLocator:
        return PanelLocator(self, selector)

    def click(self, selector: str) -> None:
        self.locator(selector).first.click()

    def inner_text(self, selector: str) -> str:
        return self.evaluate("(s) => document.querySelector(s).innerText", selector)

    def emulate_media(self, color_scheme: str = "light") -> None:
        self.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": color_scheme}]})

    def screenshot(self, path: str, scale: float = 1) -> None:
        """The panel as it shows; scale 2 draws it at twice the pixels (for a close-up)."""
        import base64

        params = {"format": "png"}
        if scale != 1:
            w, h = self.evaluate("() => [innerWidth, innerHeight]")
            params["clip"] = {"x": 0, "y": 0, "width": w, "height": h, "scale": scale}
        Path(path).write_bytes(base64.b64decode(self.send("Page.captureScreenshot", params)["data"]))

    def close(self) -> None:
        with contextlib.suppress(Exception):
            self._ws.close()


@dataclass
class PanelLocator:
    page: PanelPage
    selector: str

    @property
    def first(self) -> PanelLocator:
        return self

    def _call(self, body: str, arg=None):
        return self.page.evaluate(f"([s, a]) => {{ const e = document.querySelector(s); if (!e) throw new Error("
                                  f"'no ' + s); return ({body})(e, a); }}", [self.selector, arg])

    def count(self) -> int:
        return self.page.evaluate("(s) => document.querySelectorAll(s).length", self.selector)

    def click(self) -> None:
        self._call("(e) => e.click()")

    def scroll_into_view_if_needed(self) -> None:
        self._call("(e) => e.scrollIntoView({ block: 'nearest' })")

    def bounding_box(self) -> dict:
        return self._call("(e) => { const r = e.getBoundingClientRect();"
                          " return { x: r.left, y: r.top, width: r.width, height: r.height }; }")

    def evaluate(self, script: str, arg=None):
        return self._call(script, arg)


@dataclass
class Window:
    """Chrome, attached: the browser and its context, the extension's id, the fake jobwatch, the demo site."""

    browser: object
    context: object
    extension_id: str
    process: subprocess.Popen
    server: State
    stack: harness.Stack
    port: int  # Chrome's DevTools port
    worker: object  # the extension's service worker: chrome.* calls without opening a tab
    panels: list = field(default_factory=list)

    def tab_call(self, page, script: str, *args):
        """`script` (a function of the tab's id and `args`) in the extension's service worker, for `page`'s tab."""
        return self.worker.evaluate(
            "async ([url, args]) => { const tab = (await chrome.tabs.query({}))"
            f".find((t) => t.url && t.url.split('#')[0] === url); return ({script})(tab.id, ...args); }}",
            [page.url.split("#")[0], list(args)])

    def set_zoom(self, page, factor: float) -> None:
        """Chrome's zoom for `page`'s tab alone (the side panel keeps its own)."""
        self.tab_call(page, "(tab, f) => chrome.tabs.setZoom(tab, f)", factor)

    def url(self, host: str, path: str) -> str:
        if host in harness.TLS_HOSTS:  # on its usual port (host_args): no port in the address bar
            return f"https://{host}{path}"
        return self.stack.url(host, path)

    def _target(self, page) -> str:
        session = self.context.new_cdp_session(page)
        try:
            return session.send("Target.getTargetInfo")["targetInfo"]["targetId"]
        finally:
            session.detach()

    def press_toolbar_button(self, page, timeout: float = 15):
        """Press the extension's toolbar button on `page`'s tab, as a person does; returns the side panel's page."""
        prefix = f"chrome-extension://{self.extension_id}/sidepanel.html"
        session = self.browser.new_browser_cdp_session()
        try:
            # the tab that holds the page: Chrome wraps each page target in a "tab" target, and the action wants that
            tabs = session.send("Target.getTargets", {"filter": [{"type": "tab"}]})["targetInfos"]
            tab = next((t["targetId"] for t in tabs if t["url"] == page.url), self._target(page))
            session.send("Extensions.triggerAction", {"id": self.extension_id, "targetId": tab})
            # Playwright doesn't attach to a side panel (it has no tab), so the panel is driven over its own DevTools
            # socket (PanelPage)
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                for t in session.send("Target.getTargets")["targetInfos"]:
                    if t["type"] == "page" and t["url"].startswith(prefix):
                        panel = PanelPage(f"ws://127.0.0.1:{self.port}/devtools/page/{t['targetId']}", t["url"])
                        panel.wait_for_selector("body")
                        self.panels.append(panel)
                        return panel
                time.sleep(0.1)
            seen = session.send("Target.getTargets")["targetInfos"]
        finally:
            session.detach()
        raise PanelDidNotOpen("the side panel never opened; targets: "
                              + "; ".join(f"{t['type']} {t['url'][:90]}" for t in seen))

    def bounds(self, page) -> dict:
        """The window's place on screen, in points: left, top, width, height."""
        session = self.context.new_cdp_session(page)
        try:
            return session.send("Browser.getWindowForTarget")["bounds"]
        finally:
            session.detach()

    def pin_icon(self) -> bool:
        """Pin the extension's button to the toolbar, as a person does once (chrome://extensions' own call)."""
        page = self.context.new_page()
        try:
            page.goto("chrome://extensions")
            page.wait_for_selector("extensions-item")
            page.evaluate("(id) => chrome.developerPrivate.updateExtensionConfiguration("
                          "{extensionId: id, pinnedToToolbar: true})", self.extension_id)
            return True
        except Exception:  # an older Chromium without the setting: the button stays under the puzzle piece
            return False
        finally:
            page.close()


@contextlib.contextmanager
def open_window(playwright, *, headless: bool, window: tuple = WINDOW, panel_width: int = PANEL_W,
                zoom: float = ZOOM) -> Iterator[Window]:
    """The fake jobwatch, the demo site and a real Chrome window with the extension, paired."""
    if importlib.util.find_spec("websockets") is None:  # the side panel's socket (PanelPage): the video extra
        raise harness.BrowserUnavailable("the real side panel needs websockets: install jobwatch's video extra")
    with contextlib.ExitStack() as scope:
        api_url, server = scope.enter_context(fake_jobwatch())
        tmp = Path(scope.enter_context(tempfile.TemporaryDirectory(prefix="jobwatch-real-chrome-")))
        pem, key, pin = trusted_cert(tmp)
        port, tls_port = scope.enter_context(harness.demo_site(cert=(pem, key)))
        ext = harness.copy_extension(tmp / "jobwatch-extension")
        profile = tmp / "profile"
        (profile / "Default").mkdir(parents=True)
        (profile / "Default" / "Preferences").write_text(json.dumps(preferences(panel_width, zoom)))
        args = chrome_args(profile, ext, headless=headless, window=window, hosts=host_args(tls_port, pin))
        process = subprocess.Popen([playwright.chromium.executable_path, *args, "about:blank"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        scope.callback(stop, process)
        devtools = devtools_port(profile, process)
        browser = playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{devtools}")
        scope.callback(browser.close)
        context = browser.contexts[0]
        worker = extension_worker(context)
        ext_id = worker.url.split("/")[2]
        stack = harness.Stack(api_url=api_url, site_port=port, tls_port=tls_port, server=server, context=context,
                              extension_id=ext_id)
        # paired through the worker: an options tab would flash up in the window
        worker.evaluate("(s) => chrome.storage.local.set({settings: s})", {"serverUrl": api_url, "token": TOKEN})
        win = Window(browser, context, ext_id, process, server, stack, devtools, worker)
        try:
            yield win
        finally:
            for panel in win.panels:
                panel.close()


def extension_worker(context, timeout: float = 30):
    """Our extension's service worker (Chrome's own component extensions run workers too)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for worker in context.service_workers:
            with contextlib.suppress(Exception):  # a worker that went away while asked
                if "jobwatch" in worker.evaluate("() => chrome.runtime.getManifest().name"):
                    return worker
        with contextlib.suppress(Exception):  # none yet: the loop decides
            context.wait_for_event("serviceworker", timeout=1000)
    raise RuntimeError("the extension's service worker never started")


def stop(process: subprocess.Popen) -> None:
    """Close the Chrome this module started, by its PID."""
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()


def check(headless: bool = True) -> dict:
    """Open the demo form, press the toolbar button, read the form with the real side panel; returns what it saw."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p, open_window(p, headless=headless) as win:
        form = win.context.pages[0]
        security = form.context.new_cdp_session(form)
        states = []
        security.on("Security.visibleSecurityStateChanged", lambda e: states.append(e["visibleSecurityState"]))
        security.send("Security.enable")
        form.goto(win.url("jobs.ashbyhq.com", "/initech/5d1a/application"))
        form.wait_for_timeout(500)
        panel = win.press_toolbar_button(form)
        panel.click("#scan")
        panel.wait_for_selector(".row", state="attached", timeout=20000)
        return {"address": form.url, "security": states[-1]["securityState"] if states else "unknown",
                "panel": panel.url.split("/")[-1], "rows": panel.locator(".row").count(),
                "zoom": panel.evaluate("() => window.devicePixelRatio"),
                "panel_width": panel.evaluate("() => window.innerWidth"), "bounds": win.bounds(form)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("what", choices=["check"])
    parser.add_argument("--headed", action="store_true", help="a visible window (only when nobody is using the Mac)")
    args = parser.parse_args(argv)
    print(json.dumps(check(headless=not args.headed)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
