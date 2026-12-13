"""Today as a plain table, in a real browser: Cards/Table is remembered, the page script loads with it, a title opens
the same details a card does, a column sorts and can be hidden, S skips the row in focus with Undo, and CSV downloads
what's listed. Skipped where Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import csv
import io
import json
from pathlib import Path

from jobwatch import config

from .conftest import TOKEN, request
from .test_browser import browser, jobs, page, sync_api  # noqa: F401 (fixtures; the watchlist is conftest's)
from .test_loading_screen_browser import snap

expect = sync_api.expect


def skipped(port):
    status, body = request(port, "GET", "/api/jobs?status=skipped", headers={"X-Jobwatch-Token": TOKEN})
    assert status == 200
    return json.loads(body)


def test_today_as_a_table(jobs, page, server, watchlist):
    page.set_viewport_size({"width": 1600, "height": 1000})
    # the table is drawn before the choice is saved: a reload must wait for the save
    with page.expect_response(lambda r: r.url.endswith("/api/settings") and r.request.method == "POST"):
        page.locator(".list-switch button", has_text="Table").click()
    rows = page.locator("table.jobs-sheet tbody tr")
    expect(rows.first).to_be_visible()
    expect(page.locator(".card.job")).to_have_count(0)
    page.reload()  # the choice is the watchlist's, so the page opens on the table
    expect(rows.first).to_be_visible(timeout=15000)
    assert config.load(watchlist).list_view == "table"
    count = rows.count()
    assert count >= 2
    snap(page, "table-today")

    companies = page.locator("table.jobs-sheet tbody .sh-company")
    page.locator('[data-sort="company"]').click()
    ascending = companies.all_inner_texts()
    assert ascending == sorted(ascending, key=str.lower)
    page.locator('[data-sort="company"]').click()
    expect(companies.first).to_have_text(ascending[-1])
    descending = companies.all_inner_texts()
    assert descending == sorted(descending, key=str.lower, reverse=True)

    page.locator(".sh-cols summary").click()
    page.locator('.sh-cols input[data-col="location"]').uncheck()
    expect(page.locator("table.jobs-sheet td[data-col=location]")).to_have_count(0)
    page.keyboard.press("Escape")

    first = rows.first.locator(".sh-open")
    title = first.inner_text()
    first.click()
    expect(page.locator("#dialog")).to_contain_text(title)
    page.keyboard.press("Escape")
    expect(first).to_be_focused()

    with page.expect_download() as got:
        page.locator(".sh-csv").click()
    listed = list(csv.DictReader(io.StringIO(Path(got.value.path()).read_text(encoding="utf-8-sig"))))
    assert [r["Company"] for r in listed] == descending
    assert "Location" not in listed[0] and listed[0]["Posting link"].startswith("https://")

    first.focus()
    page.keyboard.press("s")  # skip the row in focus
    expect(rows).to_have_count(count - 1)
    expect(rows.first.locator(".sh-open")).to_be_focused()
    page.locator("#toastUndo").click()
    expect(rows).to_have_count(count)
    assert not skipped(server)
    assert page.errors == []
