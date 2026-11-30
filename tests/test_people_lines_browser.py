# ruff: noqa: F811, E501  (the fixtures come from test_browser by name, as test_staffing_browser's do; the page's long test names and lines)
"""The people you know at a company, one person per line, in a real browser (headless Chromium through Playwright).
Details lists them under a small "You know N people here" header: name, role, the note you gave them (muted, quoted,
wrapping under the name), and "Don't use" at the end of each row, all aligned; "more on LinkedIn" is a line of its own
under the list. A card on Today, Queue and the rest shows up to three, one per line and cut at the line's end, with
"+N more" that opens Details; the Company tab's panel lists them the same way, eight and then the rest in place. "Don't
use" takes the row out in place (the dialog is not drawn again, the count follows, Undo puts the row back where it was),
and the keyboard goes from one row's button to the next. Light and dark themes and phone width (390 px). JOBWATCH_SHOTS=<folder> saves pictures.
All people, companies and jobs are made up. Skipped where Playwright or its browser isn't installed."""

import itertools

import pytest

from jobwatch import config, referrals
from jobwatch.store import Store

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)
from .test_loading_screen_browser import snap
from .test_referrals_page import CONNECTIONS, open_referrals

expect = sync_api.expect
PHONE = {"width": 390, "height": 844}

# Three people at Initech and one at Umbrella: a queued job at each.
THREE = """First Name,Last Name,URL,Email Address,Company,Position,Connected On
Ana,Li,https://www.linkedin.com/in/example-ana,,Initech,Staff Engineer,01 Jan 2024
Bo,Chen,https://www.linkedin.com/in/example-bo,,Initech,Recruiter,02 Jan 2024
Cy,Diaz,https://www.linkedin.com/in/example-cy,,Initech,Platform Lead,05 Jan 2024
Dee,Park,https://www.linkedin.com/in/example-dee,,Umbrella,Analyst,04 Jan 2024
"""
QUEUED = (("Initech", [("Release Engineer", None, "queued")]), ("Umbrella", [("Field Engineer", None, "queued")]))
LONG = ("Worked with Alex Rivera on the payments rewrite and offered to introduce me to the whole platform team, "
        "including the hiring manager, whenever I am ready to apply there")
# A note stays with a choice: Bo and Cy are the ones asked first, with a word each; Ana has no note and no star.
NOTES = {"Bo Chen": ("use", LONG), "Cy Diaz": ("use", "Great on referrals")}
ORDER = ["Bo Chen", "Cy Diaz", "Ana Li"]  # those asked first, then the rest


def rate(watchlist, notes):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    for who, (verdict, note) in notes.items():
        referrals.rate(cfg, store, who, verdict or "clear", note)
    store.close()


def open_queue(page, watchlist, connections=THREE, companies=QUEUED, notes=NOTES):
    open_referrals(page, watchlist, connections=connections, companies=companies, globex=False, wait_for_cards=False)
    rate(watchlist, notes)
    page.goto(page.url.split("#")[0] + "#queue")
    page.reload()
    page.wait_for_load_state("networkidle")
    expect(page.locator(".card.job").first).to_be_visible()


def card(page, company):
    return page.locator(".card.job").filter(has=page.locator(".co", has_text=company))


def open_details(page, company="Initech"):
    card(page, company).locator(".btn.act-details").click()
    expect(page.locator("#dialog .know .person").first).to_be_visible()
    page.wait_for_timeout(700)  # the dialog's pop-in is a CSS animation: measure once it has settled
    return page.locator("#dialog .know")


def box(locator):
    return locator.bounding_box()


def names(rows):
    return [r.locator(".pname").inner_text() for r in rows.all()]


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_details_lists_each_person_on_their_own_line_in_order_with_name_role_note_and_dont_use(page, watchlist, scheme):
    page.emulate_media(color_scheme=scheme)
    open_queue(page, watchlist)
    know = open_details(page)
    expect(know.locator(".know-head")).to_have_text("You know 3 people here")
    rows = know.locator(".person")
    expect(rows).to_have_count(3)
    assert names(rows) == ORDER
    bo, cy, ana = rows.all()
    expect(cy.locator(".prole")).to_have_text("(Platform Lead)")
    expect(cy.locator(".pnote")).to_have_text("“Great on referrals”")
    expect(cy.locator(".pstar")).to_have_attribute("title", "You chose to ask this person first")
    expect(ana.locator(".pstar")).to_have_count(0)
    expect(ana.locator(".prole")).to_have_text("(Staff Engineer)")
    expect(ana.locator(".pnote")).to_have_count(0)
    expect(bo.locator(".pnote")).to_have_text(f"“{LONG}”")
    rects = [box(r) for r in rows.all()]
    assert all(a["y"] + a["height"] <= b["y"] + 1 for a, b in itertools.pairwise(rects))  # one under the other
    buttons = [box(r.locator("button.dont")) for r in rows.all()]
    assert len({round(b["x"] + b["width"]) for b in buttons}) == 1  # the controls end at one edge
    assert all(b["x"] > box(r.locator(".ptext"))["x"] for b, r in zip(buttons, rows.all(), strict=True))
    head, list_, more = box(know.locator(".know-head")), box(know.locator(".plist")), box(know.locator(".know-more a"))
    assert head["y"] + head["height"] <= list_["y"] + 1 and list_["y"] + list_["height"] <= more["y"] + 1
    expect(know.locator(".know-more a")).to_have_text("more on LinkedIn ↗")
    snap(page, f"people-details-{scheme}")
    assert page.errors == []


def test_one_person_reads_in_the_singular(page, watchlist):
    open_queue(page, watchlist)
    know = open_details(page, "Umbrella")
    expect(know.locator(".know-head")).to_have_text("You know 1 person here")
    expect(know.locator(".person")).to_have_count(1)
    expect(know.locator(".know-more a")).to_have_text("more on LinkedIn ↗")
    assert page.errors == []


def test_nobody_known_has_no_header_or_rows_only_the_way_to_find_someone(page, watchlist):
    open_queue(page, watchlist, connections="".join(THREE.splitlines(keepends=True)[:4]), notes={})
    card(page, "Umbrella").locator(".btn.act-details").click()
    know = page.locator("#dialog .know")
    expect(know.locator(".know-more a")).to_have_text("Find someone who can refer you ↗")
    expect(know.locator(".person")).to_have_count(0)
    expect(know.locator(".know-head")).to_have_count(0)
    assert page.errors == []


def test_dont_use_takes_the_row_out_in_place_updates_the_count_and_undo_puts_it_back(page, watchlist):
    open_queue(page, watchlist)
    know = open_details(page)
    page.evaluate("document.querySelector('#dialog h2').dataset.mark = 'same'")
    page.evaluate("window.__renders = 0; const r = render; render = () => { window.__renders++; return r(); }; 0")
    know.locator(".person", has_text="Ana Li").locator("button.dont").click()
    expect(page.locator("#toastText")).to_have_text("Won't suggest Ana Li.")
    expect(know.locator(".person")).to_have_count(2)
    assert names(know.locator(".person")) == ["Bo Chen", "Cy Diaz"]
    expect(know.locator(".know-head")).to_have_text("You know 2 people here")
    assert page.evaluate("document.querySelector('#dialog h2').dataset.mark") == "same"  # the dialog was not drawn again
    page.locator("#toastUndo").click()
    expect(know.locator(".person")).to_have_count(3)
    assert names(know.locator(".person")) == ORDER  # back where it was
    expect(know.locator(".know-head")).to_have_text("You know 3 people here")
    assert page.evaluate("document.querySelector('#dialog h2').dataset.mark") == "same"
    for who in ("Cy Diaz", "Bo Chen", "Ana Li"):
        know.locator(".person", has_text=who).locator("button.dont").click()
    expect(know.locator(".know-head")).to_have_count(0)  # nobody left: the way to find someone takes over
    expect(know.locator(".know-more a")).to_have_text("Find someone who can refer you ↗")
    assert page.evaluate("window.__renders") == 0
    assert page.errors == []


def test_the_keyboard_goes_from_one_dont_use_to_the_next_then_the_search_and_a_removed_row_hands_focus_on(page, watchlist):
    open_queue(page, watchlist)
    know = open_details(page)
    first = know.locator(".person").first.locator("button.dont")
    first.focus()
    for who in ORDER[1:]:
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.closest('.person')?.querySelector('.pname').textContent") == who
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.textContent") == "more on LinkedIn ↗"
    know.locator(".person").nth(1).locator("button.dont").focus()
    page.keyboard.press("Enter")  # Cy is gone: focus lands on Ana's button, the row now in his place
    expect(know.locator(".person")).to_have_count(2)
    assert page.evaluate("document.activeElement.closest('.person')?.querySelector('.pname').textContent") == "Ana Li"
    page.keyboard.press("Enter")  # the last row: focus goes back to the one before it
    expect(know.locator(".person")).to_have_count(1)
    assert page.evaluate("document.activeElement.closest('.person')?.querySelector('.pname').textContent") == "Bo Chen"
    assert page.errors == []


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_a_long_note_wraps_under_the_name_at_phone_width_without_overflow(page, watchlist, scheme):
    page.emulate_media(color_scheme=scheme)
    page.set_viewport_size(PHONE)
    open_queue(page, watchlist)
    know = open_details(page)
    bo = know.locator(".person", has_text="Bo Chen")
    note, button = box(bo.locator(".pnote")), box(bo.locator("button.dont"))
    assert note["height"] > 40  # wrapped onto several lines
    assert note["x"] + note["width"] <= button["x"] + 1 or note["y"] >= box(bo.locator(".pname"))["y"]  # never under the button
    assert page.evaluate("""() => [...document.querySelectorAll('#dialog .know, #dialog .know *')]
        .filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline').length""") == 0
    assert page.evaluate("document.documentElement.scrollWidth") <= PHONE["width"]
    dialog = box(page.locator("#dialog"))
    assert all(box(r)["x"] + box(r)["width"] <= dialog["x"] + dialog["width"] for r in know.locator(".person").all())
    snap(page, f"people-details-phone-{scheme}")
    assert page.errors == []


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_a_card_shows_three_people_on_lines_of_their_own_then_plus_n_more_that_opens_details(page, watchlist, scheme):
    page.emulate_media(color_scheme=scheme)
    open_queue(page, watchlist, connections=CONNECTIONS, notes={"Ana Li": ("", LONG), "Cy Diaz": ("use", "Great on referrals")})
    c = card(page, "Initech")
    rows = c.locator("[data-row=people] .person")
    expect(rows).to_have_count(3)
    assert names(rows) == ["Cy Diaz", "Ana Li", "Bo Chen"]
    expect(c.locator("[data-row=people] .know-head")).to_have_count(0)  # the row's label says who they are
    heights = [box(r)["height"] for r in rows.all()]
    assert max(heights) <= 30  # one line each, the long note cut at the line's end
    assert box(rows.nth(0))["y"] + heights[0] <= box(rows.nth(1))["y"] + 1
    more = c.locator("[data-row=people] .pmore-open")
    expect(more).to_have_text("+2 more")
    c.scroll_into_view_if_needed()
    snap(page, f"people-card-{scheme}")
    more.click()
    expect(page.locator("#dialog .know .person")).to_have_count(5)
    expect(page.locator("#dialog .know .know-head")).to_have_text("You know 5 people here")
    assert page.errors == []


def test_dont_use_on_a_card_lets_the_next_person_take_the_place_and_undo_restores_it(page, watchlist):
    open_queue(page, watchlist, connections=CONNECTIONS, notes={"Cy Diaz": ("use", "")})
    rows = card(page, "Initech").locator("[data-row=people] .person")
    assert names(rows) == ["Cy Diaz", "Ana Li", "Bo Chen"]
    rows.first.locator("button.dont").click()
    expect(card(page, "Initech").locator(".pmore-open")).to_have_text("+1 more")
    assert names(rows) == ["Ana Li", "Bo Chen", "Di Evans"]
    page.locator("#toastUndo").click()
    expect(card(page, "Initech").locator(".pmore-open")).to_have_text("+2 more")
    assert names(rows) == ["Cy Diaz", "Ana Li", "Bo Chen"]
    assert page.errors == []


def test_a_card_with_one_or_two_people_has_no_more_link_and_keeps_its_height_sensible(page, watchlist):
    open_queue(page, watchlist)
    c = card(page, "Initech")
    expect(c.locator(".pmore-open")).to_have_count(0)
    expect(c.locator("[data-row=people] .person")).to_have_count(3)
    other = card(page, "Umbrella")
    one, three = box(other)["height"], box(c)["height"]
    assert three - one <= 2 * 26 + 8  # two more rows of one line each, no more
    assert page.errors == []


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_company_tab_lists_the_people_in_the_same_rows(page, watchlist, scheme):
    page.emulate_media(color_scheme=scheme)
    open_queue(page, watchlist, connections=CONNECTIONS, notes={"Cy Diaz": ("use", "Great on referrals")})
    page.goto(page.url.split("#")[0] + "#company/Initech")
    page.reload()
    page.wait_for_load_state("networkidle")
    panel = page.locator(".panel", has=page.locator("h4", has_text="People you know"))
    rows = panel.locator(".person")
    expect(rows).to_have_count(5)
    assert names(rows) == ["Cy Diaz", "Ana Li", "Bo Chen", "Di Evans", "Ed Fox"]
    expect(panel.locator(".pmore-open")).to_have_count(0)
    snap(page, f"people-company-{scheme}")
    rows.nth(1).locator("button.dont").click()
    expect(rows).to_have_count(4)
    assert page.errors == []


def test_the_company_tab_shows_eight_then_the_rest_in_place(page, watchlist):
    many = THREE.splitlines(keepends=True)[:1] + [
        f"Pat{i:02d},Lee{i:02d},https://www.linkedin.com/in/example-{i},,Initech,Engineer,01 Jan 2024\n" for i in range(10)]
    open_queue(page, watchlist, connections="".join(many), notes={})
    page.goto(page.url.split("#")[0] + "#company/Initech")
    page.reload()
    page.wait_for_load_state("networkidle")
    panel = page.locator(".panel", has=page.locator("h4", has_text="People you know"))
    expect(panel.locator(".person")).to_have_count(8)
    expect(panel.locator(".pmore-open")).to_have_text("+2 more")
    panel.locator(".pmore-open").click()
    expect(panel.locator(".person")).to_have_count(10)
    expect(panel.locator(".pmore-open")).to_have_count(0)
    expect(page.locator("#dialog .know")).to_have_count(0)  # no dialog: the rest came in place
    assert page.errors == []


def test_the_comparison_table_puts_each_person_on_a_line(page, watchlist):
    open_queue(page, watchlist)
    cell = page.evaluate("""() => { const c = COMP_ROWS.find(r => r[0] === 'You know')[1](
      { contacts: [{ name: 'Ana Li', position: 'Staff Engineer' }, { name: 'Bo Chen', position: '' }] });
      return [...c.querySelectorAll('div')].map(d => d.textContent) }""")
    assert cell == ["Ana Li (Staff Engineer)", "Bo Chen"]
    assert page.errors == []
