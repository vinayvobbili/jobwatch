"""The position title leads every job card (muscle memory): it starts at the same spot, one fixed step right of the
logo, whatever the card carries, with the company name under it. Badges and chips (Staffing firm, Already queued,
new, Closed, the company page's stage, +N more postings) never come before the title or push it right: they follow
the company, place and age on the meta line. Checked on Today's and the Queue's cards, the company page's card (with
its stage chip), an application's card (Applied, Closed) and an interview's, light and dark, at widths 1280, 900 and
390. Headless Chromium through Playwright; the jobs are made up. Skipped where Playwright or its browser isn't
installed."""
# ruff: noqa: F811  (the fixtures come from test_browser and test_card_header_browser by name)

import pytest

from .test_browser import browser, chip, jobs, sync_api, watchlist  # noqa: F401
from .test_card_header_browser import today  # noqa: F401

WIDTHS = [(1280, "standard"), (900, "standard"), (390, "standard"), (1920, "wide"), (2560, "full")]

# Cards drawn the way the page draws them, from a real job of the list, each with the chips it is named for. The
# company page's card takes its stage as a chip too (jobCard's `stage`, here a made-up one).
DRAW = """async () => {
  const d = await api("/api/digest?part=list"), base = d.jobs[0];
  const fit = { ...base.fit, score: 84, must_haves_met: 4, must_haves_total: 5, gaps: [],
    scored_by: "claude:claude-sonnet-5-5" };
  const mk = (name, over) => ({ ...base, key: "x:" + name, company: "Initech", title: "Solutions Engineer (SE)",
    locations: ["Boulder, CO (Remote)"], age_days: 9, fit, worth: { score: 42, parts: {} }, ...over });
  const text = "Already queued 2026-11-29: same opening as Staff Data Engineer. Don't queue it twice";
  const dupe = { strong: true, label: "Already queued 2026-11-29", text, note: text };
  const variants = {
    "plain": mk("a", {}),
    "staffing firm": mk("b", { staffing: "guessed" }),
    "already queued": mk("c", { duplicate_of: dupe, warnings: [text],
      title: "Senior / Lead Data Engineer, Applied Research and Evaluation Platform" }),
    "closed": mk("d", { closed_state: "closed", closed: new Date().toISOString() }),
    "new and more postings": mk("e", { status: "new", same_title: 3 }),
    "every chip": mk("f", { status: "new", staffing: "marked", duplicate_of: dupe, closed_state: "closed",
      closed: new Date().toISOString(), same_title: 2, warnings: [text],
      title: "Staff Software Engineer, Distributed Systems and Data Platform" }),
  };
  const host = document.querySelector(".card.job").parentElement;
  host.replaceChildren();
  const add = (name, card) => { card.dataset.variant = name; host.append(card); };
  for (const [name, job] of Object.entries(variants)) add(name, todayCard(job, false, 0));
  add("queue: already queued", queueCard(variants["already queued"], 0));
  add("company page: stage", jobCard(variants["staffing firm"], [], 0, null,
    h("span", { class: "chip stage-chip" }, "Queued")));
  const app = { key: "app:1", status: "applied", company: "Umbrella", url: "https://boards.example.com/umbrella/jobs/9",
    title: "Senior Platform Engineer, Observability and Reliability", pay: "$120K-$150K", rounds: [], quiet: false,
    note: "", applied_at: "2026-11-20" };
  const stages = ["applied", "screening", "interviewing", "offer"], ctx = { stages, today: "2026-11-30" };
  add("application: applied", appCard(app, ctx, 0));
  add("application: closed", appCard({ ...app, key: "app:2", closed_new: true, closed: new Date().toISOString(),
    closed_state: "closed", snoozed_until: "2099-12-01" }, ctx, 0));
  add("interview", interviewCard({ key: "app:3", company: "Globex", title: "Data Analyst", status: "interviewing",
    round_label: "Technical", day: "2026-12-01", scheduled: true, start: "2026-12-01T15:00:00Z",
    end: "2026-12-01T16:00:00Z", label: "Technical", next_step: "Technical interview" }, { today: "2026-11-30" }, 0));
  return [...host.children].map(c => c.dataset.variant);
}"""

# Where a card's title sits: its left edge from the logo's right edge, the title's top and the company line's top,
# and every chip or badge that comes before the title in the header (document order) or sits left of it.
MEASURE = """card => {
  const title = card.querySelector(".jc-title .title, .app-head .title"), logo = card.querySelector(".mono");
  const head = card.querySelector(".jc-id, .app-head");
  const before = [...head.querySelectorAll(".badge, .chip, .stagebadge")]
    .filter(el => title.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_PRECEDING).map(el => el.className);
  const left = [...head.querySelectorAll(".badge, .chip, .stagebadge")]
    .filter(el => el.getBoundingClientRect().left < title.getBoundingClientRect().left
      && el.getBoundingClientRect().top < title.getBoundingClientRect().bottom).map(el => el.className);
  const t = title.getBoundingClientRect(), l = logo.getBoundingClientRect(), c = card.getBoundingClientRect();
  const co = head.querySelector(".co, .meta b");
  return { dx: Math.round((t.left - l.right) * 2) / 2, top: Math.round(t.top - c.top), before, left,
    clipped: title.scrollWidth > title.clientWidth + 1 && getComputedStyle(title).textOverflow !== "ellipsis",
    coBelow: !!co && co.getBoundingClientRect().top >= t.bottom - 2,
    pageScroll: Math.max(0, ...[...card.querySelectorAll("*")].map(el => el.getBoundingClientRect().right))
      - window.innerWidth };
}"""


@pytest.fixture
def cards(today):
    today.variants = today.evaluate(DRAW)
    return today


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width,setting", WIDTHS)
def test_the_title_starts_at_the_same_spot_and_no_chip_comes_before_it(cards, scheme, width, setting, tmp_path):
    cards.emulate_media(color_scheme=scheme)
    cards.evaluate("s => document.documentElement.dataset.width = s", setting)
    cards.set_viewport_size({"width": width, "height": 6000})  # tall: no card is scrolled under the sticky top bar
    cards.wait_for_timeout(700)  # the cards' rise-in
    got = {name: cards.locator(f'[data-variant="{name}"]').evaluate(MEASURE) for name in cards.variants}
    assert len(got) == 11
    for name, m in got.items():
        where = f"{name} at {width} in {scheme}"
        assert m["before"] == [], f"{where}: a chip comes before the title in the DOM: {m['before']}"
        assert m["left"] == [], f"{where}: a chip sits left of the title on its line: {m['left']}"
        assert m["coBelow"], f"{where}: the company name is not under the title"
        assert m["pageScroll"] <= 0, f"{where}: the card runs past the window"
    # the title is one fixed step right of the logo on every card, and its top is the same on every job card
    assert {m["dx"] for m in got.values()} == {got["plain"]["dx"]}, {n: m["dx"] for n, m in got.items()}
    jobs_ = [m["top"] for n, m in got.items() if not n.startswith(("application", "interview"))]
    assert len(set(jobs_)) == 1, jobs_
    for name in ("every chip", "already queued", "staffing firm", "company page: stage"):
        shot = tmp_path / f"{name.replace(' ', '-').replace(':', '')}-{scheme}-{width}.png"
        cards.locator(f'[data-variant="{name}"]').screenshot(path=str(shot))
    assert cards.errors == []


def test_each_chip_follows_the_company_on_the_meta_line(cards):
    cards.set_viewport_size({"width": 1280, "height": 1000})
    expect = {
        "staffing firm": ".badge.staffing",
        "already queued": ".badge.dupe",
        "closed": ".badge.closed",
        "new and more postings": ".badge.new",
        "company page: stage": ".stage-chip",
    }
    for name, sel in expect.items():
        card = cards.locator(f'[data-variant="{name}"]')
        chip_ = card.locator(f".jc-meta {sel}")
        assert chip_.count() == 1, name
        assert card.locator(f".jc-title {sel}").count() == 0, name
        co, mark = card.locator(".jc-meta .co").bounding_box(), chip_.bounding_box()
        assert (mark["y"] > co["y"] + 2) or (mark["x"] > co["x"] + co["width"]), f"{name}: chip not after the company"
    assert cards.locator('[data-variant="new and more postings"] .jc-meta .chip').inner_text() == "+3"
    card = cards.locator('[data-variant="application: closed"]')
    assert card.locator(".app-head .meta .badge.closed-new").count() == 1
    assert card.locator(".app-head .meta .badge.snooze").count() == 1


def test_a_long_title_ends_in_an_ellipsis_beside_the_ring(cards):
    cards.set_viewport_size({"width": 800, "height": 1000})  # above the phone layout, which lets a title take two lines
    for name in ("already queued", "every chip"):
        card = cards.locator(f'[data-variant="{name}"]')
        title = card.locator(".jc-title a.title")
        assert title.evaluate("el => getComputedStyle(el).textOverflow") == "ellipsis"
        assert title.evaluate("el => el.scrollWidth > el.clientWidth")  # the long title is cut, not wrapped
        assert title.bounding_box()["x"] + title.bounding_box()["width"] <= card.locator(".fitring").bounding_box()["x"]


def test_the_comparison_head_puts_the_staffing_tag_after_the_title(cards):
    got = cards.evaluate("""() => {
      const o = { kind: "job", company: "Initech", title: "Solutions Engineer (SE)", staffing: "guessed",
        key: "k" };
      const el = h("div", {}, compHead(o, false)), sub = el.querySelector(".co-sub");
      return [...sub.children].map(c => c.className);
    }""")
    assert got == ["co-title", "badge staffing"]
