"""Watching a company's board from a link, in a real browser (headless Chromium through Playwright): when a company's
board isn't found from its name, a box asks for a link in place of the button (never a toast, never command line
advice), finding by link shows the board in words with job titles to check it by, Watch this board adds it and Undo
takes it off, a wrong link's error stays in the box, and a job added from a link offers its company's board right
there. Companies are made up; the boards are canned. Skipped where Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import re

from jobwatch import config
from jobwatch.store import Store

from .test_browser import browser, jobs, page, sync_api, watchlist  # noqa: F401 (fixtures)
from .test_suggest import umbrella_board

expect = sync_api.expect
LOOKUP_MS = 30_000  # a lookup under a name tries many boards; a loaded machine is slow
UMBRELLA_JOB = "https://job-boards.greenhouse.io/umbrella/jobs/501"
OWN_SITE_JOB = "https://careers.globex-example.test/us/en/job/R-1042/field-engineer"


def seed(watchlist, company, title="Field Engineer"):
    store = Store(config.load(watchlist).state)
    store.add(company, title)
    store.close()


def boards(watchlist):
    return [b.entry for b in config.load(watchlist).boards]


def open_company(page, name):
    page.goto(page.url.split("#")[0] + "#company/" + name)
    page.reload()
    page.wait_for_load_state("networkidle")


def toast_hidden(page):
    return page.locator("#toast").evaluate("e => getComputedStyle(e).display") == "none"


def ask_for_a_link(page, watchlist, web, company="Wayne Enterprises"):
    """The company's page, its Watch its board pressed, the name finding nothing: the link box is open."""
    umbrella_board(web)
    seed(watchlist, company)
    open_company(page, company)
    box = page.locator(".board-watch")
    box.get_by_role("button", name="Watch its board").click()
    expect(box.get_by_text(f"I couldn't find {company}'s job board from its name.")).to_be_visible(timeout=LOOKUP_MS)
    return box


def test_a_name_with_no_board_asks_for_a_link_in_place_not_in_a_toast(jobs, page, watchlist, web):
    box = ask_for_a_link(page, watchlist, web)
    expect(box).to_contain_text("Many companies' boards can only be found from a link: paste a link to the company's "
                                "careers page or to any one of its jobs.")
    expect(box.get_by_label("Link to Wayne Enterprises's careers page or to one of its jobs")).to_be_visible()
    expect(box.get_by_role("button", name="Find board")).to_be_visible()
    expect(box.get_by_role("button", name="Cancel")).to_be_visible()
    expect(box).to_contain_text("Why:")  # the reason, in plain words
    assert toast_hidden(page)
    assert "`" not in box.inner_text() and "jobwatch find" not in box.inner_text()
    assert page.errors == ["400 " + page.url.split("#")[0] + "api/suggestions/add"]  # the answer that started this
    box.get_by_role("button", name="Cancel").click()
    expect(box.get_by_role("button", name="Watch its board")).to_be_visible()  # back where it was


def test_a_board_watched_under_another_spelling_says_so_and_adds_nothing(jobs, page, watchlist, web):
    """The button of a page drawn before the board was watched (its company's page now says it's watched, so the
    button is put up on its own here: a redraw can't take it away mid-test)."""
    config.add_board(watchlist, "lever:tug", "The Umbrella Garden")
    page.reload()
    page.wait_for_load_state("networkidle")
    page.evaluate("document.querySelector('main').prepend(boardWatch('Umbrella Garden / TUG'))")
    box = page.locator("main > .board-watch")
    before = watchlist.read_text()
    box.get_by_role("button", name="Watch its board").click()
    expect(box).to_contain_text("Already watched, as The Umbrella Garden. Nothing was added.")
    assert watchlist.read_text() == before and toast_hidden(page)  # no Undo: nothing to take off


def test_a_link_finds_the_board_with_titles_and_watch_adds_it_and_undo_removes_it(jobs, page, watchlist, web):
    box = ask_for_a_link(page, watchlist, web)
    box.get_by_label(re.compile("^Link to Wayne Enterprises")).fill(UMBRELLA_JOB)
    box.get_by_role("button", name="Find board").click()
    expect(box.get_by_text("Greenhouse board, 1 open role")).to_be_visible()
    expect(box.get_by_text("Field Engineer")).to_be_visible()  # a job title, to check it's the right company
    expect(box.get_by_text("Comments and layout in the file are kept")).to_be_visible()
    assert "greenhouse:umbrella" not in boards(watchlist)  # nothing is added until it's pressed
    box.get_by_role("button", name="Watch this board").click()
    expect(page.locator("#toast")).to_contain_text("Watching Wayne Enterprises")
    assert "greenhouse:umbrella" in boards(watchlist)
    page.locator("#toastUndo").click()
    expect(page.get_by_role("button", name="Watch its board")).to_be_visible()  # the page is as it was
    page.wait_for_load_state("networkidle")
    assert "greenhouse:umbrella" not in boards(watchlist)
    assert [e for e in page.errors if not e.startswith("400 ")] == []


def test_not_this_one_asks_for_another_link(jobs, page, watchlist, web):
    box = ask_for_a_link(page, watchlist, web)
    box.get_by_label(re.compile("^Link to Wayne Enterprises")).fill(UMBRELLA_JOB)
    box.get_by_role("button", name="Find board").click()
    box.get_by_role("button", name="Not this one").click()
    expect(box.get_by_text("Okay. Paste a different link")).to_be_visible()
    expect(box.get_by_role("button", name="Find board")).to_be_visible()
    assert boards(watchlist) == ["greenhouse:acme", "lever:globex"]


def test_a_link_with_no_board_says_so_in_the_box_and_stays(jobs, page, watchlist, web):
    box = ask_for_a_link(page, watchlist, web)
    box.get_by_role("button", name="Find board").click()  # nothing pasted
    expect(box.get_by_text("Paste a link first.")).to_be_visible()
    box.get_by_label(re.compile("^Link to Wayne Enterprises")).fill("https://example.test/careers")
    box.get_by_role("button", name="Find board").click()
    error = box.locator(".bw-err:visible")
    expect(error).to_be_visible()
    expect(error).not_to_be_empty()
    page.wait_for_timeout(1500)  # a toast would be gone by now; the message stays
    expect(error).to_be_visible()
    assert toast_hidden(page) and boards(watchlist) == ["greenhouse:acme", "lever:globex"]


def test_a_job_added_from_a_board_link_offers_its_board_inline_in_one_click(jobs, page, watchlist, web):
    umbrella_board(web)
    page.goto(page.url.split("#")[0] + "#queue")
    page.reload()
    page.get_by_role("button", name="Add a job").click()
    page.get_by_placeholder("https://…").fill(UMBRELLA_JOB)
    page.get_by_role("button", name="Add to the queue").click()
    offer = page.locator(".board-watch")
    expect(offer.get_by_role("button", name="Watch Umbrella's board")).to_be_visible()
    expect(page.get_by_text("Umbrella's board isn't on your watchlist")).to_be_visible()
    assert "greenhouse:umbrella" not in boards(watchlist)  # offered, never automatic
    offer.get_by_role("button", name="Watch Umbrella's board").click()
    expect(page.locator("#toast")).to_contain_text("Watching Umbrella")
    assert "greenhouse:umbrella" in boards(watchlist)
    page.get_by_role("button", name="Done").click()


def test_a_job_added_from_a_company_site_link_finds_the_board_from_that_link(jobs, page, watchlist, web):
    page.goto(page.url.split("#")[0] + "#queue")
    page.reload()
    page.get_by_role("button", name="Add a job").click()
    page.get_by_placeholder("https://…").fill(OWN_SITE_JOB)
    page.get_by_placeholder("Company").fill("Globex Careers")
    page.get_by_placeholder("Job title").fill("Field Engineer")
    page.get_by_role("button", name="Add to the queue").click()
    offer = page.locator(".board-watch")
    expect(offer.get_by_role("button", name="Watch Globex Careers's board")).to_be_visible()
    offer.get_by_role("button", name="Watch Globex Careers's board").click()
    # The link is looked at at once, with the seconds shown; here it names no board, and the box says so in place
    box = offer.get_by_label("Link to Globex Careers's careers page or to one of its jobs")
    expect(box).to_be_visible()
    expect(box).to_have_value(OWN_SITE_JOB)
    expect(offer.locator(".bw-err:visible")).to_be_visible()
    assert toast_hidden(page) or "Watching" not in page.locator("#toast").inner_text()
