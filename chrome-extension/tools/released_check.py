"""Check this checkout's extension against the jobwatch people have: the one released on PyPI.

    .venv/bin/python chrome-extension/tools/released_check.py [--version 0.15.1] [--out DIR]

The extension often ships before the next jobwatch does. This installs the released jobwatch (the newest on PyPI, or
--version) in a throwaway environment with its own HOME and a made-up watchlist, starts its page, loads the extension
into Chromium, pairs the two and fills the demo Greenhouse form. It fails on any error of the extension (console or
uncaught), on a side panel that shows none of the person's details, and on a "Your details" link that opens nothing on
the released page. Your own jobwatch and its data are never touched. Nothing is submitted. Needs uv, Playwright with
Chromium and a network for the install.
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import harness
from fake_server import TOKEN

WATCHLIST = """\
applicant:
  first_name: Jordan
  last_name: Rivera
  email: jordan@example.com
  phone: "+1 555 0100"
  city: Boulder
  state: CO
  country: US
  work_authorized: "yes"
  needs_sponsorship: "no"
"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def isolated_env(home: Path) -> dict[str, str]:
    """Only what a program needs to run, with its own HOME: no keys, no settings, none of your data."""
    return {"PATH": os.environ.get("PATH", ""), "HOME": str(home), "TMPDIR": tempfile.gettempdir()}


def install(root: Path, version: str) -> Path:
    uv = shutil.which("uv")
    if not uv:
        raise SystemExit("uv is needed to install the released jobwatch")
    subprocess.run([uv, "venv", "-q", "-p", sys.executable, str(root / "venv")], check=True)
    python = root / "venv" / "bin" / "python"
    wanted = f"jobwatch=={version}" if version else "jobwatch"
    subprocess.run([uv, "pip", "install", "-q", "--no-cache", "--python", str(python), wanted], check=True)
    return root / "venv" / "bin" / "jobwatch"


def wait_for_page(url: str, server: subprocess.Popen, seconds: float = 30) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if server.poll() is not None:
            raise SystemExit(f"the released jobwatch stopped (exit {server.returncode})")
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except OSError:
            time.sleep(0.2)
    raise SystemExit(f"nothing answered at {url}")


def watch(page, where: str, errors: list[str]) -> None:
    def said(m):
        url = (m.location or {}).get("url", "")
        if m.type == "error" and not url.endswith("/favicon.ico"):  # the demo site has none
            errors.append(f"{where}: {m.text} {url}")

    page.on("console", said)
    page.on("pageerror", lambda e: errors.append(f"{where}: {e}"))


def drive(playwright, api: str, token: str, out: Path | None) -> list[str]:
    """Fill the demo form as a person would, then follow the one link a tag can offer. Returns what went wrong."""
    wrong: list[str] = []
    with harness.demo_site() as (port, tls_port), harness.browser_with_extension(playwright) as (context, ext_id):
        stack = harness.Stack(api_url=api, site_port=port, tls_port=tls_port, server=None, context=context,
                              extension_id=ext_id)
        for worker in context.service_workers:
            worker.on("console", lambda m: wrong.append(f"service worker: {m.text}") if m.type == "error" else None)
        harness.pair(stack, api, token)
        url = stack.url("job-boards.greenhouse.io", "/initech/jobs/4001")
        form = context.new_page()
        watch(form, "form", wrong)
        form.goto(url)
        panel = harness.side_panel(stack, url)
        watch(panel, "side panel", wrong)
        harness.press_fill_this_application(panel)
        text = panel.inner_text("body")
        print("side panel:", " | ".join(panel.inner_text("#summary").split("\n")))
        everything = panel.evaluate("() => document.body.textContent")  # folded rows too
        if "Your details" not in everything or form.input_value("#first_name") != "Jordan":
            wrong.append("the form was not filled from the released jobwatch's details")
        if "undefined" in text or "[object" in text:
            wrong.append("the side panel shows a raw value (undefined or [object ...])")
        if out:
            out.mkdir(parents=True, exist_ok=True)
            panel.screenshot(path=str(out / "released-panel.png"), full_page=True)
            form.screenshot(path=str(out / "released-form.png"), full_page=True)
        # the link a tag offers on this jobwatch (it sends no sources for drafts): opened as the extension opens it
        with context.expect_page() as opened:
            panel.evaluate("() => chrome.runtime.sendMessage({type: 'openSource', cite: {kind: 'details'}})")
        page = opened.value
        try:
            page.locator("#set-applicant").wait_for(state="visible", timeout=15000)
            print("Your details link: opens", page.url.split("/", 3)[3])
        except Exception:  # playwright's own timeout
            wrong.append("the Your details link opens nothing on the released page")
        if out:
            page.screenshot(path=str(out / "released-details.png"))
    return wrong


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", default="", help="the released jobwatch to check against (default: the newest)")
    ap.add_argument("--out", type=Path, help="a folder for screenshots")
    args = ap.parse_args()
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        home = root / "home"
        home.mkdir()
        jobwatch = install(root, args.version)
        config = home / "jobwatch.yaml"
        config.write_text(WATCHLIST)
        env = isolated_env(home)
        version = subprocess.run([str(jobwatch), "--version"], env=env, capture_output=True, text=True).stdout.strip()
        print("released:", version or args.version or "newest")
        port = free_port()
        # jobwatch keeps a token it finds beside its history, so the made-up one is what pairs
        token_file = home / ".local" / "share" / "jobwatch" / "extension-token"
        token_file.parent.mkdir(parents=True)
        token_file.write_text(TOKEN + "\n")
        log = (root / "ui.log").open("w")
        server = subprocess.Popen([str(jobwatch), "-c", str(config), "ui", "--port", str(port), "--no-browser"],
                                  cwd=home, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            api = f"http://127.0.0.1:{port}"
            wait_for_page(api, server)
            with sync_playwright() as playwright:
                wrong = drive(playwright, api, TOKEN, args.out)
        finally:
            server.terminate()
            server.wait(timeout=10)
            log.close()
            if "Traceback" in (root / "ui.log").read_text():
                print((root / "ui.log").read_text()[-2000:])
    for line in wrong:
        print("WRONG:", line)
    print("ok" if not wrong else f"{len(wrong)} problem(s)")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
