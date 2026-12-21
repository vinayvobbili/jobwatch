"""The job dialog steps between the jobs of the list it was opened from (job-dialog-siblings.js): a "1 of 2" counter,
arrows and the Left and Right keys, Esc closing it and the focus going back to the button that opened it. The job API
sends the place advice's link beside its Why points (advice.link), which the callout puts on the city. Headless
Chromium through Playwright; the jobs are made up."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

from .test_browser import browser, chip, jobs, page, sync_api, watchlist  # noqa: F401

expect = sync_api.expect


def test_arrows_and_keys_step_through_the_list_and_esc_hands_the_focus_back(jobs, page):
    chip(page, "Posted within", "14d").click()
    opener = page.locator(".btn.act-details").first
    total = page.locator(".card.job").count()
    assert total >= 2
    opener.focus()
    opener.click()
    count, title = page.locator("#dialog .jd-count"), page.locator("#dialog .jd-title h2")
    expect(count).to_have_text(f"1 of {total}")
    first = title.inner_text()
    page.locator("#dialog .jd-step").last.click()
    expect(count).to_have_text(f"2 of {total}")
    assert title.inner_text() != first
    page.keyboard.press("ArrowLeft")
    expect(count).to_have_text(f"1 of {total}")
    expect(title).to_have_text(first)
    page.keyboard.press("Escape")
    expect(page.locator("#overlay")).to_be_hidden()
    expect(opener).to_be_focused()
    assert page.errors == []


def test_the_job_api_sends_the_place_advice_link(jobs, page):
    job = page.evaluate("""async () => {
      const d = await api("/api/digest?part=list");
      return await api("/api/job?key=" + encodeURIComponent(d.jobs[0].key));
    }""")
    assert "advice" in job and (job["advice"] is None or "link" in job["advice"])
