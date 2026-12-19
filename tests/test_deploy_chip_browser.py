"""In a real browser: the prod page's header has "N new updates" when changes on origin/main have passed their tests,
a button in the bar opening a window with their notes and a Deploy; with nothing verified waiting, or on the dev page,
there is none.
What isn't verified, with "Update anyway", is in Settings. The dev page says DEV in its tab title and in an amber strip
that stays in view.
Skipped where Playwright or its browser isn't installed."""

# ruff: noqa: F811  (the `browser` argument is the fixture imported from test_browser)
from __future__ import annotations

import os
import struct
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pytest

from jobwatch import cichecks, deploy, devmode, extension_folder
from jobwatch.web import serve

from .conftest import TOKEN
from .test_browser import browser, sync_api  # noqa: F401 (fixtures)

CHANGES = ["Show pay on the card", "Add the Globex board", "Calmer spinners"]


@pytest.fixture
def open_page(browser, watchlist, web, popped, monkeypatch):
    """open_page(role, behind, chrome=…): the page served with that role, prod `behind` commits (`chrome`: those of
    them that change the extension, as (short id, title)); the Playwright page."""
    made = []
    monkeypatch.setattr("jobwatch.web.App._fetch_quietly", lambda self, tree: None)

    def start(role, behind=(), checks=None, chrome=()):
        monkeypatch.setattr(deploy, "status", lambda tree, target=deploy.REF, fetch=True: deploy.Status(
            tree, "a" * 40, "Start the watcher", target, "b" * 40, list(behind), chrome=list(chrome)))
        # never GitHub: by default a checkout with no CI, where everything waiting can be deployed
        monkeypatch.setattr(deploy, "ci_checks",
                            lambda tree, base, target: checks or cichecks.Checks("none", reason="no CI here"))
        if "fetch_every" not in watchlist.read_text():
            watchlist.write_text(watchlist.read_text() + "fetch_every: off\n")
        srv = serve(watchlist, port=0, open_browser=False, token=TOKEN, role=role, background=role != "dev",
                    note="Dev copy · data from Nov 3 · scoring, scheduled checks, mail and outbound calls are off")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        page = browser.new_page()
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        made.append((srv, page))
        pending, log = {}, []  # a page that never goes quiet says what it was waiting on
        page.on("request", lambda r: (pending.__setitem__(r, r.url), log.append(f"asked {r.url}")))
        page.on("requestfinished", lambda r: (pending.pop(r, None), log.append(f"got {r.url}")))
        page.on("requestfailed", lambda r: (pending.pop(r, None), log.append(f"failed {r.url} {r.failure}")))
        page.goto(f"http://127.0.0.1:{srv.server_address[1]}/#today")
        try:
            page.wait_for_load_state("networkidle")
        except sync_api.TimeoutError:
            raise AssertionError(f"never idle; waiting on {list(pending.values())}; log {log[-40:]}") from None
        return page
    yield start
    for srv, page in made:
        page.close()
        srv.app.refresher.stop(10)
        srv.shutdown()
        srv.server_close()


def test_the_prod_page_offers_the_waiting_updates_and_later_closes(open_page):
    page = open_page("prod", CHANGES)
    chip = page.locator("#deployChip")
    what = chip.locator(".deploy-what")
    sync_api.expect(what).to_have_text("3 new updates")
    what.click()
    dialog = page.get_by_role("dialog", name="New updates")
    sync_api.expect(dialog).to_be_visible()
    sync_api.expect(dialog.locator(".deploy-list li .deploy-title")).to_have_text(CHANGES)
    sync_api.expect(dialog.get_by_role("button", name="Deploy")).to_be_focused()
    dialog.get_by_role("button", name="Later").click()
    sync_api.expect(dialog).to_have_count(0)
    sync_api.expect(what).to_be_focused()
    what.click()
    page.keyboard.press("Escape")
    sync_api.expect(page.get_by_role("dialog", name="New updates")).to_have_count(0)
    assert page.errors == []


def some_untested() -> cichecks.Checks:
    """The newest failed, the one under it is still going, the oldest passed."""
    changes = [cichecks.Change("f" * 40, CHANGES[2], cichecks.FAILED, seconds=840),
               cichecks.Change("e" * 40, CHANGES[1], cichecks.TESTING, since=datetime.now(UTC).isoformat()),
               cichecks.Change("d" * 40, CHANGES[0], cichecks.PASSED, seconds=960)]
    return cichecks.Checks("ci", changes, usual=960, covered=1, pick=changes[2])


def test_the_pill_installs_only_what_passed_and_settings_keeps_the_rest(open_page):
    page = open_page("prod", CHANGES, some_untested())
    asked = []
    page.route("**/api/deploy", lambda route: (asked.append(route.request.post_data_json),
                                               route.fulfill(status=400, json={"error": "stopped by the test"}))
               if route.request.method == "POST" else route.continue_())
    chip = page.locator("#deployChip")
    sync_api.expect(chip.locator(".deploy-what")).to_have_text("1 new update")
    chip.get_by_role("button").click()  # only opens the window: nothing starts until its Deploy
    dialog = page.get_by_role("dialog", name="New updates")
    sync_api.expect(dialog.locator(".deploy-list li .deploy-title")).to_have_text(CHANGES[:1])
    page.wait_for_timeout(300)
    assert asked == []
    dialog.get_by_role("button", name="Deploy").click()
    sync_api.expect(dialog.get_by_text("stopped by the test")).to_be_visible()
    sync_api.expect(dialog.get_by_role("button", name="Update anyway")).to_have_count(0)
    shots(page, "deploy-failed")
    page.keyboard.press("Escape")
    page.evaluate("location.hash = '#settings/ui'")
    card = page.locator("#set-updates")
    card.locator("summary").click()
    sync_api.expect(card.locator(".deploy-list li .deploy-title")).to_have_text([CHANGES[2], CHANGES[1]])
    card.get_by_role("button", name="Update anyway").scroll_into_view_if_needed()
    shots(page, "deploy-settings")
    card.get_by_role("button", name="Update anyway").click()
    sync_api.expect(card.get_by_text("stopped by the test")).to_be_visible()
    assert asked == [{"commit": "d" * 40}, {"commit": "f" * 40, "untested": True}]
    assert page.errors == []


def none_passed() -> cichecks.Checks:
    return cichecks.Checks("ci", [cichecks.Change("f" * 40, CHANGES[2], cichecks.FAILED),
                                  cichecks.Change("e" * 40, CHANGES[1], cichecks.TESTING)])


@pytest.mark.parametrize("behind, checks", [([], None), (CHANGES[1:], none_passed())])
def test_no_pill_when_nothing_verified_is_waiting(open_page, behind, checks):
    page = open_page("prod", behind, checks)
    with page.expect_response("**/api/deploy"):
        page.evaluate("checkDeploy()")
    page.wait_for_timeout(300)
    sync_api.expect(page.locator("#deployChip")).to_have_count(0)
    assert page.errors == []


def shots(page, name):
    """With JOBWATCH_SHOTS=<folder>, the views these tests reach are saved there, light and dark, for a look."""
    if not (folder := os.environ.get("JOBWATCH_SHOTS")):
        return
    page.wait_for_timeout(400)  # a dialog's rise
    for theme in ("light", "dark"):
        page.emulate_media(color_scheme=theme)
        page.evaluate("t => document.documentElement.dataset.theme = t", theme)
        page.screenshot(path=str(Path(folder) / f"{name}-{theme}.png"))


def test_an_extension_folder_left_behind_is_said_in_the_bar(open_page, monkeypatch):
    words = "Extension folder NOT updated: /code/jobwatch is on branch topic, so it was left alone."
    monkeypatch.setattr(extension_folder, "sync", lambda tree, commit, move=True: extension_folder.Note(
        Path("/code/jobwatch/chrome-extension"), stale=True, line=words))
    page = open_page("prod")
    page.locator("#extensionChip button").click()
    sync_api.expect(page.get_by_role("dialog", name="Extension not updated")).to_contain_text(words)
    shots(page, "extension-behind")
    page.keyboard.press("Escape")
    sync_api.expect(page.get_by_role("dialog")).to_have_count(0)
    assert page.errors == []


def test_an_extension_update_says_to_reload_before_and_after(open_page, monkeypatch, tmp_path):
    monkeypatch.setenv(deploy.STATE_ENV, str(tmp_path / "state" / "deploys.json"))
    monkeypatch.setattr(extension_folder, "sync", lambda tree, commit, move=True: None)
    # in the server's answer, not set in the page: the page asks again as the window opens (and every few seconds
    # while it's open), and each answer replaces what the page holds
    page = open_page("prod", CHANGES, chrome=[("abc1234", "Calmer spinners")])
    page.locator("#deployChip .deploy-what").click()
    dialog = page.get_by_role("dialog", name="New updates")
    sync_api.expect(dialog.get_by_role("note")).to_contain_text("Reload the extension after this update")
    sync_api.expect(dialog.locator("li", has_text="Calmer spinners").locator(".dp-ext")).to_have_count(1)
    sync_api.expect(dialog.locator(".dp-ext")).to_have_count(1)
    shots(page, "extension-dialog")
    page.keyboard.press("Escape")
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / extension_folder.MARK).touch()  # what a deploy that brought new extension code leaves
    page.reload()
    page.locator("#extensionChip button").click()
    reminder = page.get_by_role("dialog", name="Reload the extension")
    shots(page, "extension-reload")
    reminder.get_by_role("button", name="I reloaded it").click()
    sync_api.expect(page.locator("#extensionChip")).to_have_count(0)
    assert not (tmp_path / "state" / extension_folder.MARK).exists()
    assert page.errors == []


NOTES = ["globex-board: Cards show the pay range: no more digging through the posting",
         "Fix the Initech board that listed closed jobs",
         "Add a filter for remote roles",
         "Calmer spinners: each one counts its seconds",
         "Docs: the guide explains snoozing"]


def test_the_window_installs_says_so_and_reloads(open_page):
    page = open_page("prod", NOTES)
    sync_api.expect(page.locator("#deployChip")).to_be_visible()  # once the tests' results are in
    shots(page, "deploy-chip")
    page.locator("#deployChip .deploy-what").click()
    dialog = page.get_by_role("dialog", name="New updates")
    sync_api.expect(dialog.locator(".deploy-title")).to_have_count(len(NOTES))
    shots(page, "deploy-dialog")
    if os.environ.get("JOBWATCH_SHOTS"):  # the other widths, and the window with nothing to install
        for width in ("wide", "full", "standard"):
            page.set_viewport_size({"width": 1920, "height": 1080})
            # kept in the page's settings too: a change of colour scheme applies them again
            page.evaluate("w => { settings.display = {...settings.display, width: w}; applyDisplay(settings.display) }",
                          width)
            if width != "standard":
                shots(page, f"deploy-dialog-{width}")
        page.set_viewport_size({"width": 1280, "height": 720})
        page.evaluate("window.kept = deployInfo; deployInfo = {...kept, behind: 0, tests: {mode: 'ci', ready: 0, "
                      "changes: []}}; deployRepaint()")
        shots(page, "deploy-nothing")
        page.evaluate("deployInfo = window.kept; deployRepaint()")
    state = {"running": True}
    # a saved copy: a stub that asked the server could still be asking when the page reloads or closes
    real = page.evaluate("deployInfo")

    def deploying(route):  # no deploy really starts: the page is told one is running, then that it went in
        if route.request.method == "POST":
            return route.fulfill(json={"started": True, "running": True})
        route.fulfill(json={**real, "running": state["running"], "exit": None if state["running"] else 0})

    page.route("**/api/deploy*", deploying)
    page.evaluate("window.before = true")
    dialog.get_by_role("button", name="Deploy").click()
    sync_api.expect(dialog.get_by_role("progressbar")).to_be_visible()
    shots(page, "deploy-busy")
    state["running"] = False
    sync_api.expect(dialog.get_by_text(f"{len(NOTES)} new updates installed")).to_be_visible()
    shots(page, "deploy-done")
    page.wait_for_function("window.before === undefined")  # reloaded
    page.unroute_all(behavior="ignoreErrors")
    assert page.errors == []


def test_a_dev_screenshot_shows_its_top_band_alone(open_page, tmp_path):
    page = open_page("dev")
    port = page.url.split(":")[2].split("/")[0]
    with ThreadPoolExecutor(1) as pool:  # a Playwright of its own, outside this thread's (the `browser` fixture's)
        made = pool.submit(devmode.screenshot, f"http://jobwatch-dev.localhost:{port}/", tmp_path / "dev.png").result()
    assert [p.name for p in made] == ["dev.png", "dev-dark.png"]
    for p in made:
        png = p.read_bytes()
        assert png[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", png[16:24]) == (1280, devmode.SHOT_BAND)


def test_the_dev_page_says_dev_and_offers_no_deploy(open_page):
    page = open_page("dev", CHANGES)
    assert page.title() == "jobwatch (dev)"
    strip = page.locator(".devstrip")
    sync_api.expect(strip).to_contain_text("DEV")
    sync_api.expect(strip).to_contain_text("outbound calls are off")
    page.mouse.wheel(0, 2000)
    page.wait_for_timeout(200)
    assert strip.bounding_box()["y"] == 0  # stays in view
    sync_api.expect(page.locator("#deployChip")).to_have_count(0)
    assert page.errors == []
