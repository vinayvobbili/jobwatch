"""The words a LinkedIn or Indeed page uses to say a posting is closed: one list (jobwatch/closed_phrases.py) that the
extension's reader (chrome-extension/read-posting.js) repeats, the top card it reads them in, and the server that
reads them again in the text it is sent. Every company and page here is made up."""
# ruff: noqa: E501  (page text and JS as the sites and the extension write them)

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from jobwatch import closed_phrases, filltext

from .test_filltext import NOT_FOUND_INDEED, REMOVED_LINKEDIN

SCRIPT = Path(__file__).resolve().parent.parent / "chrome-extension" / "read-posting.js"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
LI = "https://www.linkedin.com/jobs/view/4000000001/#jobwatch-read"
DESCRIPTION = ("We are hiring a Platform Engineer to run the services behind Initech's reports. You will build Rust and "
               "Python tools, own on-call for the data platform, and work with the support team on the hardest cases.")


def node(tmp_path, body: str):
    js = tmp_path / "case.js"
    js.write_text(f"const R = require({json.dumps(str(SCRIPT))});\n{body}", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_the_extension_repeats_the_servers_list_word_for_word(tmp_path):
    assert node(tmp_path, "console.log(JSON.stringify(R.CLOSED_FRAGMENTS));") == list(closed_phrases.FRAGMENTS)


@needs_node
@pytest.mark.parametrize("decorate", ["{}", " {}.", "  {}  ", "·{}", "{}. "])
def test_every_wording_is_a_notice_for_both_readers_when_it_stands_on_a_line(tmp_path, decorate):
    lines = [decorate.format(p) for p in closed_phrases.SAMPLES]
    got = node(tmp_path, f"const lines = {json.dumps(lines)};\n"
                         "console.log(JSON.stringify(lines.map((l) => R.closedNotice('Remote\\n\\n' + l + '\\n\\nShow match details'))));")
    for line, js_notice, sample in zip(lines, got, closed_phrases.SAMPLES, strict=True):
        py_notice = closed_phrases.notice("Remote\n\n" + line + "\n\nShow match details")
        assert js_notice == py_notice == sample.strip(), line


@needs_node
def test_the_same_words_inside_a_sentence_are_a_notice_in_a_top_card_only(tmp_path):
    sentence = "Remote · No longer accepting applications"
    assert closed_phrases.notice(sentence) == "" and closed_phrases.notice_in(sentence) == "No longer accepting applications"
    got = node(tmp_path, f"console.log(JSON.stringify([R.closedNotice({json.dumps(sentence)}), R.closedNoticeIn({json.dumps(sentence)})]));")
    assert got == ["", "No longer accepting applications"]
    prose = "Applications closed in March are reopened each quarter, and the role is not accepting applications from agencies."
    assert closed_phrases.notice(prose) == ""
    assert node(tmp_path, f"console.log(JSON.stringify(R.closedNotice({json.dumps(prose)})));") == ""


@needs_node
def test_the_extension_repeats_the_servers_gone_list_word_for_word(tmp_path):
    assert node(tmp_path, "console.log(JSON.stringify(R.GONE_FRAGMENTS));") == list(closed_phrases.GONE_FRAGMENTS)


@needs_node
def test_both_readers_find_the_line_that_says_a_posting_is_gone_and_nothing_in_a_posting(tmp_path):
    pages = [f"Jobs\n\n{s}\n\nGo to Jobs" for s in closed_phrases.GONE_SAMPLES] + [
        REMOVED_LINKEDIN, NOT_FOUND_INDEED, "About the job\n\n" + DESCRIPTION, "x" * 3100 + "\nWe can't find this page"]
    got = node(tmp_path, f"console.log(JSON.stringify({json.dumps(pages)}.map((p) => R.goneNotice(p))));")
    want = [*closed_phrases.GONE_SAMPLES, "Job id provided may not be valid or the job posting has been removed.",
            "We can’t find this page", "", ""]  # the last: past the head of the page, so not the page's own message
    assert got == [closed_phrases.gone(p) for p in pages] == want


def test_the_text_reader_says_a_removed_posting_is_gone_not_that_it_wants_a_sign_in():
    with pytest.raises(filltext.PageError, match='LinkedIn no longer has the posting: its page says "Job id provided may not be valid or the job posting has been removed"'):
        filltext.posting_from_page("linkedin", REMOVED_LINKEDIN)
    with pytest.raises(filltext.PageError, match="Indeed no longer has the posting: its page says \"We can’t find this page\""):
        filltext.posting_from_page("indeed", NOT_FOUND_INDEED)


def test_the_page_reader_and_the_text_reader_use_the_one_list():
    page = "Initech\n\nPlatform Engineer\n\nRemote · Applications are closed\n\nAbout the job\n\n" + DESCRIPTION + "\n"
    read = filltext.posting_from_page("linkedin", page)
    assert read.closed and read.notice == "Applications are closed"
    assert not filltext.posting_from_page("linkedin", page.replace("Applications are closed", "Easy Apply")).closed


# -- a closed and an open page in a real browser, with the top card's own elements --------------------------------------

sync_api = pytest.importorskip("playwright.sync_api")

OPEN_PAGE = f"""<html><body>
<div class="job-details-jobs-unified-top-card__container--two-pane">
  <h1>Platform Engineer</h1><div class="job-details-jobs-unified-top-card__company-name">Initech</div>
  <div>United States · 1 week ago · 45 people clicked apply</div><button>Easy Apply</button>
</div>
<h2>About the job</h2><div>{DESCRIPTION}</div>
<h2>Set alert for similar jobs</h2>
</body></html>"""
# Initech's page with the notice in the top card's own feedback box, drawn where the page's text puts it after the
# description's heading (the reader's text cut at "About the job" cannot see it: only the card's elements can)
CLOSED_PAGE = OPEN_PAGE.replace(
    "<h2>About the job</h2>",
    "<h2>About the job</h2><div class=\"job-details-jobs-unified-top-card__container--two-pane\">"
    "<div class=\"artdeco-inline-feedback artdeco-inline-feedback--error\"><span> No longer accepting applications. </span></div></div>")
# the words in a sentence of the description are not the notice
PROSE_PAGE = OPEN_PAGE.replace("work with the support team", "note that applications closed in March reopen, so work with the support team")


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(f"no Chromium for Playwright: {e.message.splitlines()[0]}")
        yield b
        b.close()


def read(browser, html: str) -> dict:
    page = browser.new_page()
    try:
        page.set_content(html)
        page.add_script_tag(path=str(SCRIPT))  # outside the extension: only the reader's pure half loads
        return page.evaluate("(url) => JWRead.readPage(document, url)", LI)
    finally:
        page.close()


def test_a_closed_top_card_is_read_with_its_notice(browser):
    got = read(browser, CLOSED_PAGE)
    assert got["closed"] is True and got["closed_text"] == "No longer accepting applications"
    assert "We are hiring a Platform Engineer" in got["text"] and got["id"] == "4000000001"


def test_an_open_page_and_a_description_that_mentions_closing_are_not_closed(browser):
    for html in (OPEN_PAGE, PROSE_PAGE):
        got = read(browser, html)
        assert got["closed"] is False and got["closed_text"] == "" and got["text"]
