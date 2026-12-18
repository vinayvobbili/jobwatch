"""The Applications tab's cards in a real browser: labelled fields (Next event, With, Follow up, ...) instead of a
sentence and a note, the notes kept off the card and read in a large dialog (Esc closes it, focus returns to the Notes
button, the arrows step to the next application with notes), and the follow-up day's label: always words ("Follow up
Dec 3 · tomorrow"), "after the round" when a round comes first, and nothing at all before a round. Skipped where
Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import re
from datetime import date, timedelta

import pytest

from jobwatch import config
from jobwatch.score import resume_id
from jobwatch.store import Store

from .test_app_statuses_browser import open_applications, settle
from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)

expect = sync_api.expect

NOTE = "11/2: Recruiter screen booked.\n11/9: Sent the take-home.\n2026-11-20: Panel went well; waiting on the team."


def day(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


def short(iso: str) -> str:
    """A day as the page words it: with its year once that isn't this year's (late December names January days)."""
    d = date.fromisoformat(iso)
    return f"{d:%b} {d.day}" + (f", {d.year}" if d.year != date.today().year else "")


@pytest.fixture
def cards(watchlist):
    """Four made-up applications: one with a round ahead (with who and how) and a follow-up before it, one with a
    follow-up before its round, one with a follow-up after its round, and one with only a follow-up. List it before
    `page` in a test's arguments. Initech has a fit score of 85; the others have none."""
    cv = watchlist.parent / "cv.md"
    cv.write_text("# Jane Doe")
    config.save(watchlist, {"resume": str(cv)})
    cfg = config.load(watchlist)
    s = Store(cfg.state)
    ahead = s.add("Initech", "Platform Engineer", status="interviewing", applied=day(-20), note=NOTE,
                  follow_up=day(1)).key
    s.save_score(ahead, resume_id(cfg.resume, cfg.prompts, cfg.context_id), {
        "score": 85.0, "must_haves_met": 3, "must_haves_total": 3, "gaps": [], "summary": "Strong.", "flags": []})
    s.add_round(ahead, kind="panel", day=day(2), time="15:00", length=45, who="Dana Lee (SVP Engineering), Sam Ortiz",
                mode="Zoom")
    s.add_round(ahead, kind="recruiter_screen", state="done", day=day(-9), outcome="Liked the platform work")
    job, _ = s.find(ahead)  # a posted band, what a recruiter said, and a known LinkedIn profile for one interviewer
    job.salary_min, job.salary_max = 150000, 190000
    s.update(job)
    s.set_comp(ahead, base="$180K", asked="$190K", bonus="7% target paid twice a year", signon="$15K",
               equity="40K RSUs over 4 years")
    s.add_person("Dana Lee", "Initech", url="https://www.linkedin.com/in/dana-lee")
    before = s.add("Globex", "Data Analyst", status="interviewing", applied=day(-18), follow_up=day(3),
                   note="11/20: Phone screen done.").key
    s.add_round(before, kind="technical", day=day(6), time="10:00", mode="Teams")
    job, _ = s.find(before)  # only a posted band: one Pay line
    job.salary_min, job.salary_max = 160000, 190000
    s.update(job)
    after = s.add("Umbrella", "Support Engineer", status="interviewing", applied=day(-15), follow_up=day(14)).key
    s.add_round(after, kind="technical", day=day(5), time="11:00", mode="Phone",
                who="Casey Whitman (Recruiter) coordinating")
    s.add("Hooli", "Field Engineer", applied=day(-3), follow_up=day(10), note="Applied through a friend.")
    last = s.add("Soylent", "Staff Engineer", status="interviewing", applied=day(-25)).key  # the last round is flagged
    s.add_round(last, kind="recruiter_screen", state="done", day=day(-12), outcome="Moved on")
    s.add_round(last, kind="technical", state="done", day=day(-5), outcome="Strong")
    s.add_round(last, kind="executive", day=day(4), time="13:00", who="Pat Kim", mode="Zoom", final=True)
    s.close()


def card(page, company):
    return page.locator(".card.app", has=page.locator(".meta b", has_text=company)).first


def test_a_card_has_labelled_fields_and_no_note_text(cards, page):
    open_applications(page)
    c = card(page, "Initech")
    expect(c.locator("[data-field=event] .ev-label")).to_have_text("Next event")
    expect(c.locator("[data-field=event] .ev-what")).to_contain_text("Panel")
    expect(c.locator("[data-field=event] .ev-day")).to_contain_text("3:00–3:45 PM")
    expect(c.locator("[data-field=event] .ev-how")).to_have_text("Zoom")
    expect(c.locator("[data-field=with] .fl-label")).to_have_text("With")
    expect(c.locator("[data-field=with] .cpl")).to_have_count(2)
    expect(c.locator("[data-field=last] .fl-label")).to_have_text("Previous round")
    expect(c.locator("[data-field=last] .fl-val")).to_contain_text("Liked the platform work")
    # the notes are not on the card at all
    expect(c).not_to_contain_text("Recruiter screen booked")
    expect(c).not_to_contain_text("Sent the take-home")
    expect(c.locator(".note")).to_have_count(0)
    expect(c.locator(".notes-btn .nb")).to_have_text("3")
    assert page.errors == []


@pytest.mark.parametrize("width", [800, 1080, 1280, 1920])  # one column, the narrowest two, and wider
def test_the_previous_round_label_stays_on_one_line_inside_the_card(cards, page, width):
    page.set_viewport_size({"width": width, "height": 900})
    open_applications(page)
    c = card(page, "Initech")
    label = c.locator("[data-field=last] .fl-label")
    expect(label).to_have_text("Previous round")
    assert label.evaluate("""el => { const r = document.createRange(); r.selectNodeContents(el);
        return new Set([...r.getClientRects()].map(x => Math.round(x.top))).size; }""") == 1
    assert label.evaluate("el => el.scrollWidth <= el.clientWidth")
    assert c.evaluate("el => el.scrollWidth <= el.clientWidth")
    assert page.errors == []


def test_the_people_are_a_line_each_linked_to_their_linkedin(cards, page):
    open_applications(page)
    people = card(page, "Initech").locator("[data-field=with] .cpl")
    dana, sam = people.nth(0), people.nth(1)
    link = dana.locator("a.cpl-name")  # a known profile (added by hand with its link): straight to it
    expect(link).to_have_text("Dana Lee")
    expect(link).to_have_attribute("href", "https://www.linkedin.com/in/dana-lee")
    expect(link).to_have_attribute("data-link", "profile")
    expect(link).to_have_attribute("target", "_blank")
    expect(link).to_have_attribute("rel", re.compile("noopener"))
    expect(link).to_have_attribute("title", "Open Dana Lee's LinkedIn profile in a new tab")
    expect(link.locator("svg.ico")).to_have_count(1)  # the small LinkedIn mark
    expect(dana.locator(".cpl-role")).to_have_text("SVP Engineering")
    search = sam.locator("a.cpl-name")  # nobody saved for them: a people search for the name and the company
    expect(search).to_have_attribute("href", "https://www.linkedin.com/search/results/people/?keywords=Sam%20Ortiz%20Initech")
    expect(search).to_have_attribute("data-link", "search")
    expect(search).to_have_attribute("title", re.compile("^Search LinkedIn for Sam Ortiz"))
    assert dana.bounding_box()["y"] + 10 < sam.bounding_box()["y"]  # one name to a line
    tagged = card(page, "Umbrella").locator("[data-field=with] .cpl")
    expect(tagged).to_have_count(1)
    expect(tagged.locator("a.cpl-name")).to_have_text("Casey Whitman")
    expect(tagged.locator(".cpl-role")).to_have_text("Recruiter")
    expect(tagged.locator(".cpl-tag")).to_have_text("coordinating")
    assert page.errors == []


def test_pay_spans_the_card_one_fact_a_line_by_the_year(cards, page):
    open_applications(page)
    c = card(page, "Initech")
    pay = c.locator("[data-field=pay]")
    fields, box = c.locator(".cfields").bounding_box(), pay.bounding_box()
    assert abs(box["width"] - fields["width"]) < 1 and abs(box["x"] - fields["x"]) < 1  # both columns of the card
    assert pay.locator(".cpay-line").evaluate_all("els => els.map(e => e.dataset.line)") == [
        "published", "told", "asked", "base", "bonus", "equity", "signon", "total"]
    for key, text in [("published", "$150K–$190K"), ("told", "$180K"), ("asked", "$190K"), ("base", "$180K"),
                      ("bonus", "$12.6K (7% target)"), ("equity", "$10K"), ("signon", "$15K"), ("total", "$202.6K")]:
        expect(pay.locator(f"[data-line={key}] .cpay-val")).to_have_text(text)
    expect(pay.locator("[data-line=equity] .cpay-chip")).to_have_text("Equity a year")
    ys = [pay.locator(f"[data-line={k}] .cpay-val").bounding_box()["y"] for k in
          ("published", "told", "asked", "base", "bonus", "equity", "signon", "total")]
    assert ys == sorted(set(ys))  # each fact on a line of its own, top to bottom
    assert int(pay.locator("[data-line=total] .cpay-val").evaluate("el => getComputedStyle(el).fontWeight")) >= 700
    assert int(pay.locator("[data-line=base] .cpay-val").evaluate("el => getComputedStyle(el).fontWeight")) < 700
    expect(pay).not_to_contain_text("4 years")  # by the year, never the vesting's total
    expect(pay).not_to_contain_text("not given")
    assert page.errors == []


def test_a_pay_with_one_fact_is_one_line_and_none_is_no_field(cards, page):
    open_applications(page)
    expect(card(page, "Globex").locator("[data-field=pay] .cpay-line")).to_have_count(1)
    expect(card(page, "Globex").locator("[data-field=pay] .cpay-val")).to_have_text("$160K–$190K")
    expect(card(page, "Umbrella").locator("[data-field=pay]")).to_have_count(0)
    assert page.errors == []


def test_the_follow_up_day_is_labelled_and_hidden_before_a_round(cards, page):
    open_applications(page)
    near = card(page, "Initech")  # its follow-up day is before its round: hidden
    expect(near.locator("[data-field=follow]")).to_have_count(0)
    expect(near.locator(".when-chip")).to_have_count(0)
    expect(card(page, "Globex").locator("[data-field=follow]")).to_have_count(0)
    after = card(page, "Umbrella")
    expect(after.locator("[data-field=follow] .fl-label")).to_have_text("Follow up")
    expect(after.locator("[data-field=follow] .fl-val")).to_have_text(f"{short(day(14))} · after the round")
    plain = card(page, "Hooli")
    expect(plain.locator("[data-field=follow] .fl-val")).to_have_text(f"{short(day(10))} · in 10 days")
    assert page.errors == []


def test_a_flagged_final_round_is_known_in_the_chip_the_dots_and_the_event(cards, page):
    open_applications(page)
    final = card(page, "Soylent")
    chip = final.locator("[data-field=progress] .rchip")
    expect(chip).to_have_attribute("data-bubble", "2 done · next: round 3, final")  # the total is known: none after it
    expect(chip.locator(".rd")).to_have_count(3)  # no trailing dashed dot
    expect(chip.locator(".rd.later")).to_have_count(0)
    expect(chip.locator(".rd.flag[data-final] svg")).to_have_count(1)
    assert chip.locator(".rd").last.get_attribute("class").startswith("rd flag")  # the flag is the last dot
    expect(final.locator("[data-field=event] .ev-final")).to_have_text("Final round")
    # the same card without the flag: the dashed dot, no badge
    plain = card(page, "Initech").locator("[data-field=progress] .rchip")
    expect(plain).to_have_attribute("data-bubble", "1 done · next: round 2")
    expect(plain.locator(".rd.later")).to_have_count(1)
    expect(plain.locator(".rd.flag")).to_have_count(0)
    expect(card(page, "Initech").locator(".ev-final")).to_have_count(0)
    assert page.errors == []


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_done_next_and_not_scheduled_dots_look_different(cards, page, scheme):
    page.evaluate(f"document.documentElement.dataset.theme = {scheme!r}")
    open_applications(page)
    chip = card(page, "Initech").locator("[data-field=progress] .rchip")
    look = "el => { const s = getComputedStyle(el); return [s.backgroundColor, s.borderTopColor, s.borderTopStyle]; }"
    done, upnext, later = (chip.locator(f".rd.{c}").evaluate(look) for c in ("done", "upnext", "later"))
    assert done[1] != upnext[1] and later[1] not in (done[1], upnext[1])  # three colours
    assert done[0] == done[1] and later[2] == "dashed"  # done is filled, not scheduled is a dashed outline
    expect(chip.locator(".rd.done svg")).to_have_count(1)  # the check
    expect(chip.locator(".rd.done")).to_have_attribute("aria-label", re.compile(r"^Round 1: .+ · done$"))
    expect(chip.locator(".rd.upnext")).to_have_attribute("data-more", re.compile(r"^Round 2: Panel.+ · next$"))
    flag = card(page, "Soylent").locator("[data-field=progress] .rd.flag")
    assert flag.evaluate(look)[1] == upnext[1]  # the final round not held yet wears the next round's colour, not done's
    pulse = "el => getComputedStyle(el).animationName"
    assert chip.locator(".rd.upnext").evaluate(pulse) == "rdpulse"
    page.emulate_media(reduced_motion="reduce")
    assert chip.locator(".rd.upnext").evaluate(pulse) == "none"
    assert page.errors == []


def test_the_progress_pill_shows_dots_and_says_the_words_in_one_bubble(cards, page):
    open_applications(page)
    initech = card(page, "Initech")
    chip = initech.locator("[data-field=progress] .rchip")
    words = "1 done · next: round 2"
    expect(chip).to_have_text("")  # no words in the pill
    expect(chip).to_have_attribute("aria-label", f"Interview rounds: {words}")
    expect(initech.get_by_role("button", name=f"Interview rounds: {words}")).to_have_count(1)
    assert chip.evaluate("e => getComputedStyle(e).cursor") == "pointer"
    assert chip.locator("[title]").count() == 0 and chip.get_attribute("title") is None  # no native tooltip beside it
    bubble = page.locator(".bubble")
    chip.hover(position={"x": 4, "y": 15})  # the pill's edge: the sentence and what a click does
    expect(bubble).to_have_text(f"{words}Click for the details and timeline")
    chip.locator(".rd.done").hover()  # a dot: the same bubble, its own line under the sentence
    expect(bubble).to_have_count(1)
    expect(bubble.locator("b")).to_have_text(words)
    expect(bubble.locator(".bubble-more")).to_have_text(re.compile(r"^Round 1: .+ · done$"))
    page.mouse.move(2, 2)
    expect(bubble).to_have_count(0)
    initech.locator(".notes-btn").focus()  # the keyboard: Tab or Shift+Tab onto the pill shows it
    for _ in range(40):
        page.keyboard.press("Shift+Tab")
        if chip.evaluate("e => e === document.activeElement"):
            break
    expect(bubble.locator("b")).to_have_text(words)
    box, pill = bubble.bounding_box(), chip.bounding_box()
    assert box["x"] >= 0 and (box["y"] + box["height"] <= pill["y"] or box["y"] >= pill["y"] + pill["height"])
    page.keyboard.press("Escape")
    expect(bubble).to_have_count(0)
    page.keyboard.press("Enter")  # and the pill is a button: it opens the details
    expect(page.locator("#dialog .rounds")).to_be_visible()
    expect(bubble).to_have_count(0)
    assert page.errors == []


def test_the_fit_is_the_shared_ring_never_a_pill(cards, page):
    open_applications(page)
    scored = card(page, "Initech")
    expect(scored.locator(".app-head .fitbox.scored .ring.hi span[role=img]")).to_have_text("85")
    expect(scored.locator(".app-head .fitbox")).to_have_attribute("title", re.compile(r"^Excellent fit: 85/100"))
    expect(scored.locator(".rescore-btn")).to_have_count(1)  # score again, as on a job card
    empty = card(page, "Globex")
    expect(empty.locator(".app-head .fitbox:not(.scored) .ring span")).to_have_text("–")
    expect(empty.locator(".app-head .fitbox")).to_have_attribute("title", "Not scored yet")
    expect(page.locator(".app-fit")).to_have_count(0)  # no "Fit 85" pill anywhere on a card
    expect(scored).not_to_contain_text("Fit 85")
    # the ring sits at the card's top right, where a job card's does
    ring, box = scored.locator(".fitbox .ring").bounding_box(), scored.bounding_box()
    assert ring["y"] - box["y"] < 60 and box["x"] + box["width"] - (ring["x"] + ring["width"]) < 60
    assert ring["width"] == 48
    assert page.errors == []


def test_a_card_with_only_free_text_says_next_step(watchlist, page):
    s = Store(config.load(watchlist).state)
    s.add("Soylent", "Analyst", status="interviewing", applied=day(-10), next_step="Ask Pat about the team size")
    s.close()
    open_applications(page)
    c = card(page, "Soylent")
    expect(c.locator("[data-field=step] .ev-label")).to_have_text("Next step")
    expect(c.locator("[data-field=step] .ev-what")).to_have_text("Ask Pat about the team size")
    expect(c.locator("[data-field=event]")).to_have_count(0)


def test_notes_open_in_a_large_dialog_that_esc_closes_and_arrows_step_through_the_entries(cards, page):
    open_applications(page)
    button = card(page, "Initech").locator(".notes-btn")
    key = button.evaluate("b => b.closest('.card').dataset.key")
    button.focus()
    button.click()
    dialog = page.locator(".dialog.ref-dialog")
    expect(dialog).to_be_visible()
    settle(page)
    box, view = dialog.bounding_box(), page.viewport_size
    assert box["height"] >= 0.8 * view["height"] and box["width"] >= min(0.8 * view["width"], 1200)
    expect(dialog.locator(".rk-count")).to_have_text("1 of 3")
    expect(dialog.locator(".nd-view")).to_contain_text("Panel went well")  # the newest, in full on the right
    page.keyboard.press("ArrowRight")
    expect(dialog.locator(".rk-count")).to_have_text("2 of 3")
    expect(dialog.locator(".nd-view")).to_contain_text("Sent the take-home")
    page.keyboard.press("ArrowLeft")
    expect(dialog.locator(".rk-count")).to_have_text("1 of 3")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(page.locator(f".card.app[data-key='{key}'] .notes-btn")).to_be_focused()
    assert page.errors == []


def test_the_dialog_lists_every_entry_newest_first(cards, page):
    open_applications(page)
    card(page, "Initech").locator(".notes-btn").click()
    dialog = page.locator(".dialog.ref-dialog")
    expect(dialog.locator(".nd-list li")).to_have_count(3)
    texts = dialog.locator(".nd-list .nd-snip").all_inner_texts()
    assert texts[0].startswith("Panel went well")
    assert texts[1].startswith("Sent the take-home")
    assert texts[2].startswith("Recruiter screen booked")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)


def test_the_edit_forms_notes_timeline_adds_edits_deletes_with_undo_and_searches(cards, page):
    open_applications(page)
    card(page, "Initech").get_by_role("button", name="Edit", exact=True).click()
    field = page.locator(".notes-field")
    rows = field.locator(".nt")
    expect(rows).to_have_count(3)
    for text in ("Dana Reyes sent the agenda", "Asked about on-call"):  # Enter adds a note, dated today
        field.get_by_label("Add a note").fill(text)
        field.get_by_label("Add a note").press("Enter")
    expect(rows).to_have_count(5)
    expect(rows.first).to_contain_text("Asked about on-call")
    expect(rows.first.locator(".nt-when")).to_contain_text("today")
    expect(rows.first.locator(".nt-src")).to_have_text("You")
    rows.first.get_by_role("button", name="Edit").click()  # edit its words
    field.get_by_label("The note's words").fill("Asked about on-call and the team size")
    field.get_by_role("button", name="Save").click()
    expect(rows.first).to_contain_text("and the team size")
    rows.first.get_by_role("button", name="Delete").click()  # delete, then Undo brings it back in place
    expect(rows).to_have_count(4)
    page.locator("#toastUndo").click()
    expect(rows).to_have_count(5)
    expect(rows.first).to_contain_text("and the team size")
    field.get_by_label("Search the notes").fill("agenda")
    expect(rows).to_have_count(1)
    expect(rows.first).to_contain_text("Dana Reyes sent the agenda")
    assert page.errors == []
