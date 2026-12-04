"""An application card of a job that is over (rejected, withdrawn) shows its history and nothing of a live
application: no next-step line, follow-up chip or bell, and its rounds chip says "1 round done" with no "none
scheduled" and no dashed later-round dot. A live one, and one closed by the company, keep them all. Headless
Chromium through Playwright; the jobs are made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import re

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)

# Cards drawn the way the page draws them, from the data the Applications tab gets: the same application, live and
# in each ended status, with the leftovers an older jobwatch kept still on the ended ones.
DRAW = """() => {
  const today = new Date().toISOString().slice(0, 10), host = document.createElement("div");
  host.id = "ended-cards"; document.body.prepend(host);
  const rounds = (over, chip) => ({ chip, dots: ["done"], over, items: [{ state: "done" }] });
  const mk = (status, over) => ({ key: "app:" + status, status, company: "Initech", title: "Field Engineer",
    applied_at: "2026-11-01", status_at: new Date().toISOString(), next_step: "Wait for the recruiter's feedback",
    follow_up: "2099-01-05", note: "", quiet: false, rounds: rounds(status === "rejected" || status === "withdrawn",
      status === "interviewing" || status === "closed" ? "1 round done · none scheduled" : "1 round done"),
    // the card's fields as the server builds them (cardfields.py): an ended application has no step and no follow-up
    card: status === "rejected" || status === "withdrawn"
      ? { event: null, step: "", with: [], prep: null, last: null, follow: null, pay: [] }
      : { event: null, step: "Wait for the recruiter's feedback", with: [], prep: null, last: null,
          follow: { kind: "plain", day: "2099-01-05" }, pay: [] }, ...over });
  const d = { stages: ["applied", "screening", "interviewing", "offer", "rejected", "withdrawn", "closed"], today,
    reminders: true, reach_stages: [] };
  for (const s of ["interviewing", "rejected", "withdrawn", "closed"]) {
    const card = appCard(mk(s), d, 0);
    card.dataset.status = s;
    host.append(card);
  }
}"""


def test_an_ended_card_has_no_next_step_follow_up_bell_or_none_scheduled(page):
    page.evaluate(DRAW)
    host = page.locator("#ended-cards")
    live = host.locator('[data-status="interviewing"]')
    sync_api.expect(live.locator("[data-field=step]")).to_have_count(1)  # the live card keeps them
    sync_api.expect(live.locator("[data-field=follow]")).to_have_count(1)
    sync_api.expect(live.locator(".bell-wrap")).to_have_count(1)
    sync_api.expect(live.locator(".rchip")).to_have_attribute("data-bubble", re.compile("none scheduled"))
    sync_api.expect(live.locator(".rd.later")).to_have_count(1)
    shut = host.locator('[data-status="closed"]')  # closed by company is not over: its next step still shows
    sync_api.expect(shut.locator("[data-field=step]")).to_have_count(1)
    for status in ("rejected", "withdrawn"):
        card = host.locator(f'[data-status="{status}"]')
        sync_api.expect(card.locator("[data-field=step]")).to_have_count(0)
        sync_api.expect(card.locator("[data-field=follow]")).to_have_count(0)
        sync_api.expect(card.locator(".bell-wrap")).to_have_count(0)
        sync_api.expect(card.locator(".rchip")).to_have_attribute("data-bubble", "1 round done")
        sync_api.expect(card.locator(".rd.later")).to_have_count(0)
        assert "none scheduled" not in card.inner_text() and "Wait for the recruiter" not in card.inner_text()
    assert page.errors == []
