"""Reading postings by itself, on jobwatch's page: the status chip on Today with Pause, Resume and Off (it asks the
extension through the page bridge; here a stand-in answers), the Settings card (off at first, the limits in plain words and
the account-risk note), and the words the page and the extension use for the same status. Every job and company is made
up. The browser tests are skipped where Playwright or its Chromium isn't installed."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from jobwatch import config

from .test_page_js import page_function
from .test_read_posting_page import alert_jobs, browser, sync_api  # noqa: F401  (fixtures)

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

# The extension's page bridge and service worker, as a stand-in: it marks the page, says what the extension can do, and
# answers 'jobwatch:auto-read' with the status in window.autoStatus (a command changes it the way the extension would)
BRIDGE = """
const mark = () => { document.documentElement.dataset.jobwatchBridge = '1'; document.documentElement.dataset.jobwatchCaps = 'readInBackground autoRead'; };
if (document.documentElement) mark(); else document.addEventListener('readystatechange', mark, { once: true });
window.autoCommands = [];
window.autoStatus = %s;
const NEXT = { pause: { state: 'paused', buttons: ['resume', 'off'] }, resume: { state: 'waiting', buttons: ['pause', 'off'] }, off: { state: 'off', buttons: ['on'] }, on: { state: 'waiting', buttons: ['pause', 'off'] } };
window.addEventListener('message', (e) => {
  if (e.source !== window || !e.data || e.data.type !== 'jobwatch:auto-read') return;
  window.autoCommands.push(e.data.command);
  if (NEXT[e.data.command]) window.autoStatus = { ...window.autoStatus, ...NEXT[e.data.command] };
  window.postMessage({ type: 'jobwatch:auto-read-status', status: window.autoStatus }, location.origin);
});
"""
WAITING = '{ state: "waiting", done: 3, planned: 12, nextAt: Date.now() + 119000, reason: "", buttons: ["pause", "off"] }'
STOPPED = ('{ state: "stopped", done: 4, planned: 12, nextAt: 0, buttons: ["resume", "off"], '
           'reason: "Auto-read paused: LinkedIn asked for a sign-in. Resumes tomorrow, or press Resume after you check LinkedIn." }')
DISABLED = '{ state: "disabled", done: 0, planned: 0, nextAt: 0, reason: "", buttons: [] }'


def open_today(browser, server, status: str | None):
    page = browser.new_page(viewport={"width": 1100, "height": 700})
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    if status:
        page.add_init_script(BRIDGE % status)
    page.goto(f"http://127.0.0.1:{server}/#today")
    page.wait_for_load_state("networkidle")
    return page


def test_today_shows_how_far_reading_has_got_and_when_the_next_read_is(browser, server, alert_jobs):
    page = open_today(browser, server, WAITING)
    try:
        chip = page.locator("#autoread")
        sync_api.expect(chip).to_be_visible()
        sync_api.expect(chip).to_contain_text("Reading postings: 3 of 12 today · next in 2m")
        assert chip.get_attribute("data-state") == "waiting"
        assert [b.inner_text() for b in chip.locator("button").all()] == ["Pause", "Off"]
        assert page.errors == []
    finally:
        page.close()


# Draws the chip for each (done, planned, seconds to the next read) and gives back, for each, the chip's box, its buttons'
# and the next thing in the row's left edge, and the line as read; the status goes straight to the page as the bridge sends it.
STEADY = """async (cases) => {
  const out = [];
  for (const [done, planned, secs] of cases) {
    const status = { state: 'waiting', done, planned, nextAt: Date.now() + secs * 1000 - 300, reason: '', buttons: ['pause', 'off'] };
    window.postMessage({ type: 'jobwatch:auto-read-status', status }, location.origin);
    await new Promise(r => setTimeout(r, 60));
    const chip = document.getElementById('autoread'), box = chip.getBoundingClientRect();
    let next = chip.nextElementSibling;
    while (next && !next.getClientRects().length) next = next.nextElementSibling;
    out.push({ line: chip.querySelector('[role=status]').innerText, left: box.left, width: box.width, height: box.height,
      buttons: [...chip.querySelectorAll('button')].map(b => b.getBoundingClientRect().left),
      next: next ? next.getBoundingClientRect().left : null });
  }
  return out;
}"""


def test_the_chip_and_what_sits_beside_it_hold_still_while_the_countdown_and_count_change(browser, server, alert_jobs):
    page = open_today(browser, server, WAITING)
    try:
        sync_api.expect(page.locator("#autoread")).to_contain_text("next in")
        cases = [[3, 12, 4], [9, 50, 9], [17, 50, 10], [17, 50, 59], [17, 50, 7], [17, 50, 120], [17, 50, 600], [10, 50, 1]]
        drawn = page.evaluate(STEADY, cases)
        lines = [d["line"] for d in drawn]
        assert lines[:3] == ["Reading postings: 3 of 12 today · next in 4s", "Reading postings: 9 of 50 today · next in 9s",
                             "Reading postings: 17 of 50 today · next in 10s"]  # the words read as ever
        assert lines[5:7] == ["Reading postings: 17 of 50 today · next in 2m", "Reading postings: 17 of 50 today · next in 10m"]
        first = drawn[0]
        assert first["next"] is not None  # something sits to its right in the row
        for d in drawn[1:]:
            for k in ("left", "width", "height", "next"):
                assert d[k] == pytest.approx(first[k], abs=0.5), (d["line"], k)
            assert d["buttons"] == pytest.approx(first["buttons"], abs=0.5), d["line"]
        assert page.errors == []
    finally:
        page.close()


def test_pause_resume_and_off_go_to_the_extension_and_the_chip_follows_its_answer(browser, server, alert_jobs):
    page = open_today(browser, server, WAITING)
    try:
        chip = page.locator("#autoread")
        chip.locator("button", has_text="Pause").click()
        sync_api.expect(chip).to_contain_text("Reading postings is paused. Press Resume to continue.")
        assert [b.inner_text() for b in chip.locator("button").all()] == ["Resume", "Off"]
        chip.locator("button", has_text="Resume").click()
        sync_api.expect(chip).to_contain_text("Reading postings: 3 of 12 today")
        chip.locator("button", has_text="Off").click()
        sync_api.expect(chip).to_contain_text("Auto-read is off in this browser.")
        assert [b.inner_text() for b in chip.locator("button").all()] == ["Turn on"]
        assert page.evaluate("() => window.autoCommands").count("status") >= 1
        assert [c for c in page.evaluate("() => window.autoCommands") if c != "status"] == ["pause", "resume", "off"]
        assert page.errors == []
    finally:
        page.close()


def test_a_stop_for_the_day_is_said_in_amber_with_why_and_the_way_back(browser, server, alert_jobs):
    page = open_today(browser, server, STOPPED)
    try:
        chip = page.locator("#autoread")
        sync_api.expect(chip).to_contain_text("Auto-read paused: LinkedIn asked for a sign-in. Resumes tomorrow, or press Resume after you check LinkedIn.")
        assert chip.get_attribute("data-state") == "stopped"
        assert [b.inner_text() for b in chip.locator("button").all()] == ["Resume", "Off"]  # an older extension: no pages, no kept tab
        assert not chip.locator(".ar-pages").is_visible()
    finally:
        page.close()


def test_no_chip_without_the_extension_or_when_jobwatchs_setting_is_off(browser, server, alert_jobs):
    for status in (None, DISABLED):
        page = open_today(browser, server, status)
        try:
            page.wait_for_timeout(300)
            assert page.locator("#autoread").count() == 1 and not page.locator("#autoread").is_visible()
        finally:
            page.close()


def test_settings_offers_it_off_with_the_limits_in_plain_words_and_the_risk_note(browser, server, alert_jobs):
    page = browser.new_page(viewport={"width": 1100, "height": 900})
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    try:
        page.goto(f"http://127.0.0.1:{server}/#settings/apply")
        card = page.locator("#set-autoread")
        sync_api.expect(card).to_be_visible()
        assert not card.locator("input[type=checkbox]").is_checked()  # off at first: a new user opts in
        text = card.inner_text()
        assert "LinkedIn may restrict accounts that look automated. These limits keep reading slow and small; you can turn it off anytime." in text
        assert "a random 2 to 3 minutes apart" in text and "At most 25 pages a day for each site, reads and re-checks together" in text
        assert "never more than 50 a day in all" in text
        assert "at the first sign of trouble" in text and "Pages a day for each site" in text
        # the longer story, what a re-check does, is a click away: Settings keeps a card's long lead in "How it works"
        card.get_by_role("button", name="How it works").click()
        about = page.locator(".set-about-dialog")
        sync_api.expect(about).to_contain_text("re-checks the LinkedIn and Indeed jobs you already have, for a posting taken down")
        sync_api.expect(about).to_contain_text("never saves the posting again or changes its score")
        page.keyboard.press("Escape")
        sync_api.expect(about).to_have_count(0)
        card.locator("input[type=number]").first.fill("10")
        sync_api.expect(card.locator("#autoread-words")).to_contain_text("At most 10 pages a day for each site")
        assert page.errors == []
    finally:
        page.close()


COUNTING = ('{ state: "waiting", done: 7, planned: 12, nextAt: Date.now() + 119000, reason: "", buttons: ["pause", "off"], '
            'reads: 5, rechecks: 2, cap: 50 }')


def open_settings(browser, server, status: str | None):
    page = browser.new_page(viewport={"width": 1100, "height": 900})
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    if status:
        page.add_init_script(BRIDGE % status)
    page.goto(f"http://127.0.0.1:{server}/#settings/apply")
    page.wait_for_load_state("networkidle")
    return page


def test_the_settings_card_counts_the_days_pages_as_reads_and_re_checks(browser, server, alert_jobs):
    page = open_settings(browser, server, COUNTING)
    try:
        count = page.locator("#autoread-count")
        sync_api.expect(count).to_be_visible()
        sync_api.expect(count).to_have_text("Reading postings: 7 of 50 today (5 reads, 2 re-checks)")
        page.evaluate("() => { window.autoStatus = { ...window.autoStatus, done: 1, reads: 0, rechecks: 1 }; "
                      "window.postMessage({ type: 'jobwatch:auto-read', command: 'on' }, location.origin); }")
        sync_api.expect(count).to_have_text("Reading postings: 1 of 50 today (0 reads, 1 re-check)")
        assert page.errors == []
    finally:
        page.close()


def test_the_settings_card_shows_no_count_without_the_extension_or_with_jobwatchs_setting_off(browser, server, alert_jobs):
    for status in (None, DISABLED):
        page = open_settings(browser, server, status)
        try:
            page.wait_for_timeout(300)
            assert page.locator("#autoread-count").count() == 1 and not page.locator("#autoread-count").is_visible()
        finally:
            page.close()


@needs_node
def test_the_bridge_passes_the_days_count_to_the_page_and_nothing_else(tmp_path):
    js = tmp_path / "bridge.js"
    js.write_text(f"""const B = require({json.dumps(str(EXT / 'page-bridge.js'))});
console.log(JSON.stringify([B.statusMessage({{ ok: true, paired: true, state: 'waiting', done: 7, planned: 9, nextAt: 5, reason: '', buttons: ['pause', 'x'],
  reads: 5, rechecks: 2, cap: 50, token: 'secret' }}).status, B.statusMessage({{ paired: false }}).status]));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    status, none = json.loads(r.stdout)
    assert status == {"state": "waiting", "done": 7, "planned": 9, "nextAt": 5, "reads": 5, "rechecks": 2, "cap": 50,
                      "reason": "", "buttons": ["pause"], "pages": [], "kept": None} and none is None


@needs_node
def test_the_bridge_passes_a_stops_pages_with_job_site_links_only_and_whether_its_tab_is_open(tmp_path):
    js = tmp_path / "bridge.js"
    js.write_text(f"""const B = require({json.dumps(str(EXT / 'page-bridge.js'))});
const page = (url) => ({{ site: 'linkedin', url, title: 'Platform Engineer', company: 'Initech', reason: 'the page went somewhere else', tabId: 7 }});
console.log(JSON.stringify(B.statusMessage({{ ok: true, paired: true, state: 'stopped', buttons: ['resume', 'off'],
  pages: [page('https://www.linkedin.com/jobs/view/4000000001/'), page('javascript:alert(1)'), page('http://www.indeed.com/viewjob?jk=1'),
    page('https://www.indeed.com.example/viewjob'), 'nonsense', null],
  kept: {{ site: 'linkedin', name: 'LinkedIn', open: true, tabId: 7 }} }}).status));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    status = json.loads(r.stdout)
    assert [p["url"] for p in status["pages"]] == ["https://www.linkedin.com/jobs/view/4000000001/", "", "", ""]
    assert status["pages"][0] == {"url": "https://www.linkedin.com/jobs/view/4000000001/", "title": "Platform Engineer",
                                  "company": "Initech", "reason": "the page went somewhere else"}
    assert status["kept"] == {"name": "LinkedIn", "open": True}


STOPPED_PAGES = ('{ state: "stopped", done: 4, planned: 12, nextAt: 0, buttons: ["resume", "off"], '
                 'reason: "Auto-read paused: 2 pages in a row had no posting text. Resumes tomorrow, or press Resume after you check LinkedIn.", '
                 'pages: [{ url: "https://www.linkedin.com/jobs/view/4000000001/", title: "Platform Engineer", company: "Initech", '
                 'reason: "the page didn\'t show a posting in time." }, { url: "https://www.linkedin.com/jobs/view/4000000002/", '
                 'title: "Data Engineer", company: "Globex", reason: "the page went somewhere else" }], kept: { name: "LinkedIn", open: true } }')


def test_a_stop_lists_the_pages_behind_it_and_open_the_tab_asks_the_extension(browser, server, alert_jobs):
    page = open_today(browser, server, STOPPED_PAGES)
    try:
        chip = page.locator("#autoread")
        sync_api.expect(chip).to_contain_text("2 pages in a row had no posting text")
        links = chip.locator(".ar-pages a")
        sync_api.expect(links).to_have_count(2)
        assert [a.get_attribute("href") for a in links.all()] == ["https://www.linkedin.com/jobs/view/4000000001/",
                                                                  "https://www.linkedin.com/jobs/view/4000000002/"]
        assert links.first.get_attribute("target") == "_blank" and links.first.get_attribute("rel") == "noopener"
        items = [li.inner_text() for li in chip.locator(".ar-pages li").all()]
        assert items == ["↗Platform Engineer · Initech — the page didn't show a posting in time",
                         "↗Data Engineer · Globex — the page went somewhere else"]
        assert [b.inner_text() for b in chip.locator("button").all()] == ["Open the tab", "Resume", "Off"]
        chip.locator("button", has_text="Open the tab").click()
        page.wait_for_function("() => window.autoCommands.includes('open-tab')")
        page.wait_for_timeout(1200)  # the chip is redrawn every second: the links stay the same elements
        assert links.count() == 2 and page.errors == []
    finally:
        page.close()


def test_no_open_the_tab_when_the_kept_tab_is_gone_and_no_list_when_reading(browser, server, alert_jobs):
    page = open_today(browser, server, STOPPED_PAGES.replace("open: true", "open: false"))
    try:
        chip = page.locator("#autoread")
        sync_api.expect(chip.locator(".ar-pages a")).to_have_count(2)  # the pages are still one click away
        assert [b.inner_text() for b in chip.locator("button").all()] == ["Resume", "Off"]
        chip.locator("button", has_text="Resume").click()
        sync_api.expect(chip).to_contain_text("Reading postings: 4 of 12 today")
        assert not chip.locator(".ar-pages").is_visible() and chip.locator(".ar-pages a").count() == 0
    finally:
        page.close()


@needs_node
def test_the_count_line_follows_the_numbers_and_says_nothing_it_does_not_know(tmp_path):
    js = tmp_path / "count.js"
    js.write_text(f"""{page_function('autoReadCount')}
console.log(JSON.stringify([autoReadCount({{ state: 'waiting', done: 7, cap: 50, reads: 5, rechecks: 2 }}),
  autoReadCount({{ state: 'capped', done: 50, cap: 50, reads: 49, rechecks: 1 }}), autoReadCount({{ state: 'disabled', done: 0, cap: 50 }}),
  autoReadCount({{ state: 'waiting', done: 2, reads: 2, rechecks: 0 }}), autoReadCount(null)]));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == ["Reading postings: 7 of 50 today (5 reads, 2 re-checks)",
                                    "Reading postings: 50 of 50 today (49 reads, 1 re-check)", "", "", ""]  # no cap yet: no count


def test_saving_the_card_writes_the_setting_and_a_ceiling_is_refused(server, watchlist, alert_jobs):
    from .conftest import TOKEN, request
    status, _ = request(server, "POST", "/api/settings", {"autoread": {"enabled": True, "per_day": 10}}, headers={"X-Jobwatch-Token": TOKEN})
    assert status == 200
    saved = yaml.safe_load(watchlist.read_text())["autoread"]
    assert saved == {"enabled": True, "per_day": 10} and config.load(watchlist).autoread.enabled is True
    status, data = request(server, "POST", "/api/settings", {"autoread": {"enabled": True, "per_day": 80}}, headers={"X-Jobwatch-Token": TOKEN})
    assert status == 400 and "per_day must be a whole number from 1 to 50" in json.loads(data)["error"]
    status, data = request(server, "GET", "/api/settings", headers={"X-Jobwatch-Token": TOKEN})
    assert json.loads(data)["autoread"] == {"enabled": True, "per_day": 10} and json.loads(data)["defaults"]["autoread"]["per_day"] == 25


# --- the page and the extension say the same thing -------------------------------------------------------------------


@needs_node
def test_the_page_and_the_extension_word_the_status_alike(tmp_path):
    cases = [
        {"state": "waiting", "done": 3, "planned": 12, "nextAt": 120000, "reason": ""},
        {"state": "waiting", "done": 3, "planned": 12, "nextAt": 45000, "reason": ""},
        {"state": "waiting", "done": 3, "planned": 3, "nextAt": 130000, "reason": ""},
        {"state": "empty", "done": 3, "planned": 3, "nextAt": 0, "reason": ""},
        {"state": "reading", "done": 3, "planned": 7, "nextAt": 0, "reason": ""},
        {"state": "capped", "done": 50, "planned": 50, "nextAt": 0, "reason": ""},
        {"state": "deferred", "done": 1, "planned": 4, "nextAt": 0, "reason": ""},
        {"state": "paused", "done": 1, "planned": 4, "nextAt": 0, "reason": ""},
        {"state": "off", "done": 1, "planned": 4, "nextAt": 0, "reason": ""},
        {"state": "disabled", "done": 0, "planned": 0, "nextAt": 0, "reason": ""},
        {"state": "stopped", "done": 1, "planned": 4, "nextAt": 0, "reason": "Auto-read paused: x."},
    ]
    js = tmp_path / "words.js"
    js.write_text(f"""const A = require({json.dumps(str(EXT / 'auto-read.js'))});
{page_function('autoReadCountdown')}
{page_function('autoReadLine')}
console.log(JSON.stringify({json.dumps(cases)}.map((c) => [A.statusLine(c, 0), autoReadLine(c, 0)])));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    pairs = json.loads(r.stdout)
    assert len(pairs) == len(cases) and all(ext == page for ext, page in pairs), pairs
    assert pairs[0][1] == "Reading postings: 3 of 12 today · next in 2m"


@needs_node
def test_the_settings_words_follow_the_numbers(tmp_path):
    js = tmp_path / "limits.js"
    js.write_text(f"""{page_function('autoreadWords')}
console.log(JSON.stringify([autoreadWords(25, 120, 180), autoreadWords(5, 90, 600)]));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    default, slow = json.loads(r.stdout)
    assert default.startswith("One job at a time, a random 2 to 3 minutes apart. At most 25 pages a day for each site, "
                              "reads and re-checks together")
    assert slow.startswith("One job at a time, a random 1.5 to 10 minutes apart. At most 5 pages a day for each site")
