"""A job's other link ("LinkedIn ↗", "Indeed ↗") is a small, plain, muted text link at the end of the meta line
under the title (company · place · age), never a chip before the title. A job pulled straight from a company's
board has no LinkedIn page of its own: the same slot then holds a LinkedIn job search for it (title and company
only), with another tooltip. A real second link always wins over the search. The link is the same on Today and
Queue cards, the Details dialog header and the Applications cards and rows; it wraps without breaking the meta line
at 390 px and does not make a card taller on a wide screen. Headless Chromium through Playwright; the jobs are made
up. JOBWATCH_SHOTS=<folder> also saves pictures. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_card_header_browser's do)

from urllib.parse import parse_qs, urlparse

import pytest

from .test_browser import browser, jobs, sync_api, watchlist  # noqa: F401
from .test_card_header_browser import today  # noqa: F401
from .test_loading_screen_browser import snap

expect = sync_api.expect
BOARD = "https://boards.example.com/initech/jobs/"
LI = "https://www.linkedin.com/jobs/view/4100000001/"
IND = "https://www.indeed.com/viewjob?jk=abc123def456"
TITLE, COMPANY = "C++ & Data/ML Engineer (Senior) #2", "Hooli & Sons, Inc."  # every character a query must escape
NOTE = "2026-11-20: Asked Jane Doe, she said 150K base"

DRAW = """async p => {
  const d = await api("/api/digest?part=list"), base = d.jobs[0];
  const mk = (name, over) => ({ ...base, key: "x:" + name, company: "Initech", title: "Senior Platform Engineer",
    locations: ["Boulder, CO (Remote)"], age_days: 9, fit: null, worth: null, status: "shown", ...over });
  const jobs = {
    linkedin: mk("a", { url: p.board + "1", alert_url: p.li }),
    indeed: mk("b", { url: p.board + "2", alert_url: p.ind }),
    search: mk("c", { url: p.board + "3", alert_url: null, company: p.company, title: p.title, note: p.note,
      pay: "$150K-$180K" }),
    own: mk("d", { url: "https://www.linkedin.com/jobs/view/4100000002/", alert_url: null }),
    plain: mk("e", { url: p.board + "5", alert_url: null }),
    wide: mk("f", { url: p.board + "6", alert_url: p.li, company: "Globex International Holdings Corporation",
      locations: ["Boulder, CO (Remote)", "Denver, CO", "Austin, TX", "New York, NY"] }),
  };
  const host = document.querySelector(".card.job").parentElement;
  host.replaceChildren();
  for (const [name, job] of Object.entries(jobs)) {
    for (const [kind, card] of [["today", todayCard(job, false, 0)], ["queue", queueCard(job, 0)]]) {
      card.dataset.variant = kind + " " + name;
      host.append(card);
    }
  }
  const stages = ["applied", "screening", "interviewing", "offer"], day = new Date().toISOString().slice(0, 10);
  const table = document.createElement("table"), body = document.createElement("tbody");
  const wrap = document.createElement("div");
  // the table scrolls inside itself, as the page's does; the cards are what is measured
  wrap.style.overflowX = "auto"; wrap.style.minWidth = "0"; wrap.style.maxWidth = "100%";
  table.append(body); wrap.append(table); host.append(wrap);
  for (const [name, job] of Object.entries(jobs)) {
    const app = { ...job, key: "app:" + name, status: "applied", applied_at: "2026-11-20", rounds: [], quiet: false,
      snoozed_until: null, closed_new: false, closed: null };
    const card = appCard(app, { stages, today: day }, 0);
    card.dataset.variant = "app " + name;
    host.insertBefore(card, wrap);
    const tr = appRow(app, { stages, today: day });
    tr.dataset.variant = "row " + name;
    body.append(tr);
  }
  return Object.keys(jobs);
}"""
MADE_UP = {"board": BOARD, "li": LI, "ind": IND, "company": COMPANY, "title": TITLE, "note": NOTE}

KINDS = ["today", "queue", "app"]


@pytest.fixture
def drawn(today):
    today.names = today.evaluate(DRAW, MADE_UP)
    return today


def alt(page, kind, name):
    return page.locator(f'[data-variant="{kind} {name}"] a.altlink')


def test_the_link_is_in_the_meta_line_after_the_age_and_not_before_the_title(drawn):
    for kind in KINDS:
        card = drawn.locator(f'[data-variant="{kind} linkedin"]')
        meta = card.locator(".meta").first
        link = meta.locator("a.altlink")
        expect(link).to_have_count(1)
        assert link.inner_text() == "LinkedIn ↗"
        assert link.evaluate("a => a === a.closest('.meta').lastElementChild"), kind  # the end of the line
        assert card.locator(".jc-title a.altlink, .app-head > div > a.altlink").count() == 0, kind
        assert card.locator("a.altlink").count() == 1, kind
        # nothing between the title and the meta line carries the link, and it sits under the title
        title = card.locator("a.title").bounding_box()
        assert link.bounding_box()["y"] > title["y"] + title["height"] - 1, kind
    # Indeed says Indeed
    assert alt(drawn, "today", "indeed").inner_text() == "Indeed ↗"
    assert alt(drawn, "today", "indeed").get_attribute("title") == "Also posted on Indeed"


def test_a_real_second_link_opens_in_a_new_tab_and_says_where_it_is_also_posted(drawn):
    for kind in KINDS:
        link = alt(drawn, kind, "linkedin")
        assert link.get_attribute("href") == LI
        assert link.get_attribute("target") == "_blank"
        assert {"noopener", "noreferrer"} <= set(link.get_attribute("rel").split())
        assert link.get_attribute("title") == "Also posted on LinkedIn"
        assert alt(drawn, kind, "indeed").get_attribute("href") == IND
    # the title stays the company's posting
    title = drawn.locator('[data-variant="today linkedin"] a.title')
    assert title.get_attribute("href") == BOARD + "1"


def test_a_board_job_gets_a_linkedin_job_search_with_only_its_title_and_company(drawn):
    for kind in KINDS:
        link = alt(drawn, kind, "search")
        assert link.inner_text() == "LinkedIn ↗"
        assert link.get_attribute("title") == "Search LinkedIn for this job: hiring team, people you know"
        assert link.get_attribute("target") == "_blank" and "noopener" in link.get_attribute("rel")
        url = urlparse(link.get_attribute("href"))
        assert (url.scheme, url.netloc, url.path) == ("https", "www.linkedin.com", "/jobs/search/")
        assert parse_qs(url.query) == {"keywords": [f"{TITLE} {COMPANY}"]}  # decodes back to the made-up text exactly
        assert "&" not in url.query.split("keywords=")[1] and "#" not in link.get_attribute("href")
        for private in ("Jane", "150K", "Asked", "180K", "$"):  # the note and the pay never travel
            assert private not in link.get_attribute("href"), private
    # a real link wins, and a job whose own link is LinkedIn has no second one
    assert alt(drawn, "today", "linkedin").get_attribute("href") == LI
    assert alt(drawn, "today", "own").count() == 0
    plain = urlparse(alt(drawn, "queue", "plain").get_attribute("href"))
    assert parse_qs(plain.query) == {"keywords": ["Senior Platform Engineer Initech"]}


def test_the_applications_table_row_has_the_same_link(drawn):
    for name, href in (("linkedin", LI), ("indeed", IND)):
        link = drawn.locator(f'[data-variant="row {name}"] a.altlink')
        assert link.get_attribute("href") == href and link.get_attribute("title").startswith("Also posted on")
    search = drawn.locator('[data-variant="row search"] a.altlink')
    assert search.get_attribute("title") == "Search LinkedIn for this job: hiring team, people you know"
    assert drawn.locator('[data-variant="row own"] a.altlink').count() == 0


def test_it_is_plain_muted_text_with_the_accent_only_on_hover_and_focus(drawn):
    link = alt(drawn, "today", "linkedin")
    look = link.evaluate("""a => {
      const s = getComputedStyle(a), p = getComputedStyle(a.closest('.meta').querySelector('.posted'));
      return { color: s.color, age: p.color, bg: s.backgroundColor, border: s.borderTopWidth, shadow: s.boxShadow,
        deco: s.textDecorationLine, size: s.fontSize, agesize: p.fontSize }; }""")
    assert look["color"] == look["age"]  # the same tone as the age text
    assert look["bg"] == "rgba(0, 0, 0, 0)" and look["border"] == "0px" and look["shadow"] == "none"
    assert look["deco"] == "none" and look["size"] == look["agesize"]
    accent = drawn.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()")
    link.hover()
    drawn.wait_for_timeout(300)
    hover = link.evaluate("a => [getComputedStyle(a).color, getComputedStyle(a).textDecorationLine]")
    assert hover[0] != look["color"] and hover[1] == "underline"
    assert accent
    drawn.mouse.move(0, 0)
    # keyboard: Tab reaches it (it is a link) and it shows a focus ring
    drawn.keyboard.press("Shift")  # a keyboard user: :focus-visible follows the last input
    link.focus()
    ring = link.evaluate("a => { const s = getComputedStyle(a); return [s.outlineStyle, s.outlineWidth]; }")
    assert ring[0] != "none" and ring[1] != "0px"
    assert link.evaluate("a => a.tabIndex") >= 0


def test_the_title_still_opens_the_posting_and_does_not_overlap_the_link(drawn):
    for kind in KINDS:
        card = drawn.locator(f'[data-variant="{kind} search"]')
        title = card.locator("a.title")
        title.scroll_into_view_if_needed()
        box = title.bounding_box()
        hit = drawn.evaluate("([x, y]) => document.elementFromPoint(x, y).closest('a')?.className",
                             [box["x"] + min(20, box["width"] / 2), box["y"] + box["height"] / 2])
        assert "altlink" not in (hit or ""), kind
        assert title.get_attribute("href") == BOARD + "3"


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1280, 390])
def test_it_never_overflows_and_costs_a_wide_card_no_height(drawn, scheme, width):
    drawn.emulate_media(color_scheme=scheme)
    drawn.set_viewport_size({"width": width, "height": 1000})
    drawn.wait_for_timeout(700)
    for kind in KINDS:
        for name in drawn.names:
            card = drawn.locator(f'[data-variant="{kind} {name}"]')
            got = card.evaluate("""card => {
              const link = card.querySelector('a.altlink'), meta = card.querySelector('.meta');
              const c = card.getBoundingClientRect(), m = meta.getBoundingClientRect();
              const l = link && link.getBoundingClientRect();
              return { has: !!link, inCard: !l || (l.right <= c.right + .5 && l.left >= c.left - .5),
                inMeta: !l || (l.bottom <= m.bottom + .5 && l.top >= m.top - .5),
                metaFits: meta.scrollWidth <= meta.clientWidth + 1, page: Math.max(0, c.right - innerWidth),
                h: c.height, rowsH: l ? Math.round(l.height) : 0 }; }""")
            where = f"{kind} {name} at {width} in {scheme}"
            assert got["inCard"] and got["inMeta"] and got["metaFits"] and got["page"] <= 0, (where, got)
    if width == 1280:
        # a wide card is no taller for the link than the same card without it
        for kind in ("today", "queue"):
            heights = drawn.evaluate("""sel => { const c = document.querySelector(sel);
              const had = c.getBoundingClientRect().height, a = c.querySelector('a.altlink'); a.hidden = true;
              const without = c.getBoundingClientRect().height; a.hidden = false; return [had, without]; }""",
                                     f'[data-variant="{kind} linkedin"]')
            assert heights[0] <= heights[1] + 0.5, (kind, heights)
    for shot, variant in (("today-search", "today search"), ("queue-wide", "queue wide"), ("app", "app linkedin")):
        drawn.locator(f'[data-variant="{variant}"]').evaluate(
            "c => { c.scrollIntoView({ block: 'start' }); window.scrollBy(0, -90); }")
        snap(drawn, f"altlink-{shot}-{scheme}-{width}")
    drawn.locator('[data-variant="row search"]').evaluate("c => { c.scrollIntoView({ block: 'center' }); }")
    snap(drawn, f"altlink-row-{scheme}-{width}")


def test_the_details_header_has_the_link_in_its_meta_line(drawn):
    # Details asks the server for the job: make that answer a board job whose second link and names the test sets
    drawn.evaluate("""p => { const real = api; window.__over = { url: p.board + "9", alert_url: p.li };
      window.api = async (path, ...rest) => {
        const out = await real(path, ...rest);
        return path.startsWith("/api/job?") ? { ...out, ...window.__over } : out; }; }""", MADE_UP)
    key = drawn.evaluate("api('/api/digest?part=list').then(d => d.jobs[0].key)")
    for scheme in ("light", "dark"):
        drawn.emulate_media(color_scheme=scheme)
        drawn.evaluate("k => openDetails(k)", key)
        link = drawn.locator("#dialog .meta a.altlink")
        expect(link).to_have_count(1)
        assert link.get_attribute("href") == LI and link.get_attribute("title") == "Also posted on LinkedIn"
        assert link.evaluate("a => a === a.closest('.meta').lastElementChild")
        assert drawn.locator("#dialog .row.actions a.altlink").count() == 0  # not repeated by the buttons
        snap(drawn, f"altlink-details-{scheme}")
        drawn.evaluate("closeDetails()")
    # no second link of its own: the search, from the title and company only
    drawn.evaluate("p => Object.assign(window.__over, { alert_url: null, company: p.company, title: p.title })",
                   MADE_UP)
    drawn.evaluate("k => openDetails(k)", key)
    link = drawn.locator("#dialog .meta a.altlink")
    expect(link).to_have_count(1)
    assert link.get_attribute("title") == "Search LinkedIn for this job: hiring team, people you know"
    assert parse_qs(urlparse(link.get_attribute("href")).query) == {"keywords": [f"{TITLE} {COMPANY}"]}
    drawn.set_viewport_size({"width": 390, "height": 900})
    assert drawn.evaluate("() => document.documentElement.scrollWidth - innerWidth") <= 0
    snap(drawn, "altlink-details-390")
