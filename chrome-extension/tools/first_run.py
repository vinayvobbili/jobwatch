"""Walk the extension as a first-time user meets it, against a real jobwatch with an empty home folder.

    python chrome-extension/tools/first_run.py --out DIR

Starts `jobwatch ui` in a fresh account (no watchlist, no keys, no agy or local model on PATH) and Chromium with the
extension, on the demo Greenhouse form. For each step a new person goes through (not paired, paired with no watchlist,
details but no resume, a draft with no model, the drafting question not answered) it prints what the panel says and
saves a screenshot. Nothing real is read: the applicant is Jordan Rivera. It never presses Submit. Needs Playwright
with Chromium.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

import harness

APPLICANT = """applicant:
  first_name: Jordan
  last_name: Rivera
  email: jordan@example.com
"""
FORM = ("job-boards.greenhouse.io", "/initech/jobs/4001")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fresh_env(home: Path, base: dict[str, str] | None = None) -> dict[str, str]:
    """A new account's environment: an empty home, system tools only on PATH, and none of the caller's keys."""
    base = dict(os.environ) if base is None else base
    keep = {k: v for k, v in base.items() if k in ("LANG", "TMPDIR")}
    return {**keep, "HOME": str(home), "PATH": "/usr/bin:/bin", "LOCAL_LLM_URL": "http://127.0.0.1:9/v1",  # no model
            "JOBWATCH_CONFIG": str(home / ".config" / "jobwatch" / "config.yaml")}


@contextlib.contextmanager
def real_jobwatch(home: Path):
    """`jobwatch ui` in `home`. Yields (url, token)."""
    port = free_port()
    env = fresh_env(home)
    with (home / "ui.log").open("w", encoding="utf-8") as log:
        proc = subprocess.Popen([sys.executable, "-m", "jobwatch", "ui", "--port", str(port), "--no-browser"],
                                env=env, cwd=home, stdout=log, stderr=log)
        try:
            url = f"http://127.0.0.1:{port}"

            def token() -> str:
                if proc.poll() is not None:
                    raise RuntimeError(f"jobwatch ui stopped: {(home / 'ui.log').read_text(encoding='utf-8')[-2000:]}")
                try:
                    page = urllib.request.urlopen(url + "/", timeout=5).read().decode()
                    found = re.search(r'const TOKEN = "([\w-]+)"', page)
                    if not found:
                        raise RuntimeError("the page's token was not found")
                    req = urllib.request.Request(url + "/api/extension", headers={"X-Jobwatch-Token": found[1]})
                    return json.load(urllib.request.urlopen(req, timeout=5))["token"]
                except OSError:
                    return ""

            yield url, harness.wait_until(token, 30, "jobwatch ui")
        finally:
            proc.terminate()
            proc.wait(timeout=10)


def said(panel) -> str:
    """What the panel shows, one thing a line."""
    return "\n".join(f"    {line.strip()}" for line in panel.inner_text("body").splitlines() if line.strip())


def walk(out: Path, playwright, headless: bool = True) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, harness.demo_site() as (port, tls_port), \
            harness.browser_with_extension(playwright, headless) as (context, ext_id):
        home = Path(tmp)
        stack = harness.Stack(api_url="", site_port=port, tls_port=tls_port, server=None, context=context,
                              extension_id=ext_id)
        url = stack.url(*FORM)
        form = context.new_page()
        form.goto(url)

        def step(name: str, scan: bool = False):
            form.reload()
            panel = harness.side_panel(stack, url)
            panel.set_viewport_size({"width": 380, "height": 900})
            panel.wait_for_function("() => !/^Checking/.test(document.getElementById('pair').textContent)")
            if scan and panel.locator("#scan").is_visible():
                panel.click("#scan")
                with contextlib.suppress(Exception):  # no rows: what the panel says instead is the finding
                    panel.wait_for_selector(".row", state="attached", timeout=15000)
            panel.wait_for_timeout(1200)
            print(f"\n== {name}\n{said(panel)}", flush=True)
            panel.screenshot(path=str(out / f"{name}.png"), full_page=True)
            return panel

        step("1-not-paired").close()
        config = home / ".config" / "jobwatch" / "config.yaml"
        with real_jobwatch(home) as (api, token):
            harness.pair(stack, api, token)
            step("2-paired-no-watchlist", scan=True).close()
            config.parent.mkdir(parents=True, exist_ok=True)
            config.write_text(APPLICANT, encoding="utf-8")

            def after_drafting(name: str, panel):
                asked = panel.locator("#suggest-always")
                if asked.count():
                    asked.click()
                with contextlib.suppress(Exception):  # still drafting after this long: print it as it stands
                    panel.wait_for_function("() => !document.querySelector('#suggest-progress, .row button.busy')",
                                            timeout=90000)
                panel.evaluate("() => document.querySelectorAll('details.tier').forEach((d) => { d.open = true; })")
                print(f"\n== {name}\n{said(panel)}", flush=True)
                panel.screenshot(path=str(out / f"{name}.png"), full_page=True)
                panel.close()

            after_drafting("3b-no-resume-after-drafting", step("3-no-resume-drafting-not-chosen", scan=True))
            (config.parent / "resume.txt").write_text("Jordan Rivera. Ran Kubernetes clusters at Globex.\n",
                                                      encoding="utf-8")
            config.write_text(APPLICANT + "resume: resume.txt\n", encoding="utf-8")
            after_drafting("4-resume-but-no-model", step("4-resume-just-added", scan=True))
        step("5-jobwatch-stopped", scan=True).close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="screenshots go here")
    parser.add_argument("--headed", action="store_true", help="show the browser")
    args = parser.parse_args(argv)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        walk(args.out, pw, headless=not args.headed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
