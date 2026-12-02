"""A job card's header is balanced: the logo on the far left, the score ring (with the model that scored it under it)
on the far right in a column that never shrinks, and the title, chips and meta between them. Chips are whole pills:
they wrap onto another line instead of running under the ring, and no chip's text is cut. Must-haves and Worth it sit
with the meta, not beside the ring. Checked on every card variant with many chips (Already queued, Closed, Possible
duplicate, stale, unscored, the queue's note box, an application), light and dark, at widths
1280, 900, 600 and 390. Headless Chromium through Playwright; the jobs are made up. Skipped where Playwright or its
browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_staying_card's do)

import pytest

from jobwatch import config

from .test_browser import FILTERS, browser, chip, jobs, sync_api, watchlist  # noqa: F401
from .test_staying_card import SCORED, store_score

WIDTHS = [1280, 900, 600, 390]

# Cards drawn the way the page draws them, from a real job of the list: the many-chip ones are what the user saw
# (Already queued beside a ring), the rest each add the chip they are named for. The duplicate's warning is in the Note
# row in plain words (`note`), its full line (with the other job's key and id) in `text`.
DRAW = """async () => {
  const d = await api("/api/digest?part=list"), base = d.jobs[0];
  const fit = { ...base.fit, score: 84, must_haves_met: 4, must_haves_total: 5, gaps: [],
    scored_by: "claude:claude-sonnet-5-5" };
  const mk = (name, over) => ({ ...base, key: "x:" + name, company: "Initech", title: "Senior Platform Engineer",
    locations: ["Boulder, CO (Remote)"], age_days: 9, fit, worth: { score: 42, parts: {} }, ...over });
  const text = "Already queued 2026-11-25: same opening as Staff Data Engineer " +
    "(initech:ashby:a1b2c3d4-e5f6-47a8-9b0c-1d2e3f4a5b6c; " +
    "same posting id a1b2c3d4-e5f6-47a8-9b0c-1d2e3f4a5b6c). Don't queue it twice";
  const dupe = { strong: true, label: "Already queued 2026-11-25", text,
    note: "Already queued 2026-11-25: same opening as Staff Data Engineer. Don't queue it twice." };
  const pay = "pay is below your minimum";
  const variants = {
    "already queued": mk("a", { duplicate_of: dupe, warnings: [text, pay], note: "2026-11-20: Asked a friend there." }),
    "every chip": mk("b", { status: "new", duplicate_of: dupe, warnings: [text], closed_state: "closed",
      closed: new Date().toISOString(), same_title: 3,
      title: "Staff Software Engineer, Distributed Systems and Data Platform" }),
    "possible duplicate": mk("c", { duplicate_of: { strong: false, text: "Looks like one you saw.",
      note: "Possible duplicate of your 2026-11-02 application: same title as Staff Data Engineer. " +
        "Check it's a different opening." },
      warnings: ["Looks like one you saw."] }),
    "stale": mk("d", { fit: { ...fit, stale: true, stale_why: "older_resume" } }),
    "long meta": mk("e", { company: "Globex International Holdings Corporation",
      locations: ["Boulder, CO (Remote)", "Denver, CO", "Austin, TX", "New York, NY"], duplicate_of: dupe }),
    "local model": mk("f", { fit: { ...fit, scored_by: "local:mlx-community/Qwen3.5-9B-MLX-4bit" },
      duplicate_of: dupe }),
    "unscored": mk("g", { fit: null, worth: null, duplicate_of: dupe }),
    "queue note": mk("h", { fit: null, worth: null }),
    "second link": mk("i", { url: "https://boards.example.com/initech/jobs/1", duplicate_of: dupe,
      alert_url: "https://www.linkedin.com/jobs/view/4100000001/" }),
    "linkedin only": mk("j", { url: "https://www.linkedin.com/jobs/view/4100000002/" }),
  };
  const host = document.querySelector(".card.job").parentElement;
  host.replaceChildren();
  for (const [name, job] of Object.entries(variants)) {
    const card = name === "unscored" ? todayCard(job, true, 0) : name === "queue note" ? queueCard(job, 0)
      : todayCard(job, false, 0);
    card.dataset.variant = name;
    host.append(card);
  }
  const app = { key: "app:1", status: "applied", company: "Umbrella", url: "https://boards.example.com/umbrella/jobs/9",
    title: "Senior Platform Engineer, Observability and Reliability", pay: "$120K-$150K", closed_new: true,
    closed: new Date().toISOString(), snoozed_until: "2099-12-01", applied_at: "2026-11-20", rounds: [],
    quiet: false, note: "" };
  const stages = ["applied", "screening", "interviewing", "offer"];
  const appEl = appCard(app, { stages, today: new Date().toISOString().slice(0, 10) }, 0);
  appEl.dataset.variant = "application";
  host.append(appEl);
  return Object.keys(variants).concat("application");
}"""

# What a header's parts measure: boxes of everything in it, whether any pill's text is cut, whether anything sits right
# of (or over) the ring's column. A box is [left, top, right, bottom].
MEASURE = """card => {
  const box = el => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const say = el => el.className + " " + el.textContent.slice(0, 30);
  const ring = card.querySelector(".fitring, .fitbox:not(.scored)");
  const out = { clipped: [], over: [], right: [] };
  const parts = [...card.querySelectorAll(".mono, .jc-id *, .app-head *, .fitstats, .fitstats *, .fit-note")]
    .filter(el => el.getClientRects().length);
  const rb = ring && box(ring), disc = ring && ring.querySelector(".ring, .score-corner, .btn");
  const pills = ".badge, .chip, .fitchip, .fitstats small, .when-chip, .sent-chip";
  for (const el of parts) {
    const b = box(el);
    if (rb && !ring.contains(el) && b[0] < rb[2] - 0.5 && b[2] > rb[0] + 0.5 && b[1] < rb[3] - 0.5
        && b[3] > rb[1] + 0.5) out.over.push(say(el));
    // (an application's stage select wraps onto a row of its own under the ring on a phone: not beside it)
    if (rb && b[2] > rb[0] + 0.5 && b[1] < rb[3] - 0.5 && !ring.contains(el)) out.right.push(say(el));
    const pill = el.matches(pills);
    if (pill && el.scrollWidth > el.clientWidth + 1) out.clipped.push(say(el));
  }
  if (ring) for (const el of ring.querySelectorAll(".scorer, small"))
    if (el.scrollWidth > el.clientWidth + 1) out.clipped.push(say(el));
  out.ring = rb; out.disc = disc && box(disc); out.card = box(card);
  // the card itself fits the window (the top bar's tabs between 761 and ~1100 wide are not the cards' business)
  out.pageScroll = Math.max(0, ...[...card.querySelectorAll("*")].map(el => el.getBoundingClientRect().right))
    - window.innerWidth;
  return out;
}"""


@pytest.fixture
def today(browser, server, jobs, watchlist):
    cv = watchlist.parent / "cv.md"
    cv.write_text("# Jane Doe")
    config.save(watchlist, {"resume": str(cv), "scoring": {"auto": False}, "filters": {**FILTERS, "min_fit": 0}})
    store_score(watchlist, SCORED, 86)
    page = browser.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#today")
    page.wait_for_load_state("networkidle")
    chip(page, "Posted within", "14d").click()
    sync_api.expect(page.locator(".card.job").first).to_be_visible()
    page.variants = page.evaluate(DRAW)
    yield page
    page.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", WIDTHS)
def test_no_chip_runs_under_the_ring_or_is_cut_and_the_ring_is_right_most(today, scheme, width, tmp_path):
    today.emulate_media(color_scheme=scheme)
    today.set_viewport_size({"width": width, "height": 1000})
    today.wait_for_timeout(700)  # the cards' rise-in
    for name in today.variants:
        card = today.locator(f'[data-variant="{name}"]')
        got = card.evaluate(MEASURE)
        where = f"{name} at {width} in {scheme}"
        assert got["over"] == [], f"{where}: under the ring: {got['over']}"
        assert got["right"] == [], f"{where}: right of the ring's left edge: {got['right']}"
        assert got["clipped"] == [], f"{where}: text cut: {got['clipped']}"
        if got["ring"]:  # the ring's column is the right-most thing in the card's header, at the card's right edge
            assert got["card"][2] - got["ring"][2] < 40, f"{where}: ring column not at the right edge"
            if got["disc"]:
                assert got["ring"][0] <= got["disc"][0] and got["disc"][2] <= got["ring"][2] + 0.5
        assert got["pageScroll"] <= 0, f"{where}: the card runs past the window"
    for name in ("every chip", "local model"):  # for a look by eye: pytest --basetemp=<dir> keeps them
        shot = tmp_path / f"{name.replace(' ', '-')}-{scheme}-{width}.png"
        today.locator(f'[data-variant="{name}"]').screenshot(path=str(shot))
    assert today.errors == []


def test_the_title_says_where_it_opens_and_the_other_link_is_kept(today):
    """The title opens the company's board posting when jobwatch knows it, LinkedIn only when it doesn't; a job with
    both keeps the other as a small second link whose tooltip names the site."""
    both = today.locator('[data-variant="second link"]')
    title = both.locator(".jc-title a.title")
    assert title.get_attribute("href") == "https://boards.example.com/initech/jobs/1"
    assert "Opens the posting on the company's board" in title.get_attribute("title")
    alt = both.locator(".jc-meta a.altlink")  # in the meta line, not before the title (tests/test_alt_link_browser.py)
    assert alt.inner_text().startswith("LinkedIn")
    assert alt.get_attribute("href") == "https://www.linkedin.com/jobs/view/4100000001/"
    assert alt.get_attribute("title") == "Also posted on LinkedIn"
    assert both.locator(".jc-title a.altlink").count() == 0
    only = today.locator('[data-variant="linkedin only"]')
    assert "Opens the LinkedIn posting" in only.locator(".jc-title a.title").get_attribute("title")
    assert only.locator("a.altlink").count() == 0


def test_must_haves_and_worth_it_sit_with_the_meta_not_beside_the_ring(today):
    today.set_viewport_size({"width": 1280, "height": 1000})
    for name in ("already queued", "every chip"):
        card = today.locator(f'[data-variant="{name}"]')
        stats, ring = card.locator(".fitstats").bounding_box(), card.locator(".fitring").bounding_box()
        meta = card.locator(".jc-meta").bounding_box()
        assert stats["x"] + stats["width"] <= ring["x"] + 1  # left of the ring's column
        assert stats["y"] >= meta["y"] + meta["height"] - 1  # under the meta line
        assert card.locator(".fitstats small").first.inner_text().startswith("must-haves")
        assert card.locator(".fitstats small.worth").count() == 1
        assert card.locator(".fitring .scorer").inner_text() == "Sonnet 5.5 · API"


def test_the_chips_wrap_on_the_meta_line_and_the_title_keeps_its_line(today):
    today.set_viewport_size({"width": 390, "height": 1000})
    card = today.locator('[data-variant="every chip"]')
    assert card.locator(".jc-title > :not(.title)").count() == 0  # nothing but the title (test_title_leads_browser.py)
    chips = card.locator(".jc-meta > .badge, .jc-meta > .chip")
    tops = {round(chips.nth(i).bounding_box()["y"]) for i in range(chips.count())}
    assert len(tops) > 1  # more than one row of pills
    title = card.locator(".jc-title a.title").bounding_box()
    assert title["width"] >= 100


# The duplicate warning's colour against the card: both as [r, g, b] from the computed style, then WCAG's contrast.
CONTRAST = """card => {
  const rgb = s => s.match(/[\\d.]+/g).slice(0, 3).map(Number);
  const lin = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  const lum = c => { const [r, g, b] = c.map(lin);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const probe = document.createElement("div");
  probe.style.background = "var(--panel-solid)";
  card.append(probe);
  const bg = rgb(getComputedStyle(probe).backgroundColor);
  probe.remove();
  const fg = rgb(getComputedStyle(card.querySelector(".dupe-note")).color);
  const [hi, lo] = [lum(fg), lum(bg)].sort((a, b) => b - a);
  return (hi + 0.05) / (lo + 0.05);
}"""


def test_the_duplicate_warning_is_the_first_line_of_the_note_row_in_plain_words(today):
    card = today.locator('[data-variant="already queued"]')
    note = card.locator('[data-row="note"]')
    first = note.locator(".kv > :first-child")
    assert first.get_attribute("class") == "dupe-note"
    assert first.inner_text() == "Already queued 2026-11-25: same opening as Staff Data Engineer. Don't queue it twice."
    assert "initech:ashby" not in note.inner_text() and "posting id" not in note.inner_text()
    assert "same posting id" in first.get_attribute("title")  # the whole line, key and id, is in the tooltip
    assert note.locator(".kv > .note").inner_text() == "2026-11-20: Asked a friend there."  # dated lines come after
    assert card.locator(".badge.dupe").inner_text() == "Already queued 2026-11-25"  # the orange pill stays
    check = card.locator('[data-row="check"]')  # other warnings stay in Check; the duplicate's is not repeated there
    assert check.inner_text().endswith("pay is below your minimum")
    assert "Already queued" not in check.inner_text()


def test_a_card_with_only_the_duplicate_warning_has_no_check_row_and_no_board_pill(today):
    for name in ("every chip", "possible duplicate", "unscored"):
        card = today.locator(f'[data-variant="{name}"]')
        # (a closed job keeps its "Scored while closed" line in Check: that is not the duplicate's)
        assert name == "every chip" or card.locator('[data-row="check"]').count() == 0, name
        assert "Already queued" not in " ".join(card.locator('[data-row="check"]').all_inner_texts()), name
        assert card.locator('[data-row="note"] .dupe-note').count() == 1, name
        assert card.locator(".boardchip").count() == 0 and "On the company's board" not in card.inner_text(), name


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_duplicate_note_is_readable_in_both_themes(today, scheme):
    today.emulate_media(color_scheme=scheme)
    today.wait_for_timeout(300)
    got = today.locator('[data-variant="already queued"]').evaluate(CONTRAST)
    assert got >= 4.5, f"{scheme}: the duplicate note's contrast is {got:.2f}"
