"""The extension's page script (chrome-extension/page.js) on made-up forms shaped like the real boards' markup: one test
per bug the 12/7 form audit found, at the level it broke (what a row reads, what Fill lands and says).

Each form is served at its board's address (page.route), so the board's adapter is the one that runs. Skipped
without Playwright's Chromium.
"""

# ruff: noqa: E501  (form markup)
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.ext_files import scripts

sync_api = pytest.importorskip("playwright.sync_api")

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
SCRIPTS = scripts("logic.js", "workday.js", "fill-check.js", "page.js")


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(str(e))
        yield b
        b.close()


@pytest.fixture
def form(browser):
    """open(url, html): the form at that address with the page script in it."""
    pages = []

    def open_(url: str, html: str, runtime: bool = False):
        page = browser.new_page()
        pages.append(page)
        page.route(url, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=f"<!doctype html><html><body>{html}</body></html>"))
        page.goto(url)
        if runtime:  # the extension, reachable: what page.js tells it is kept in window.__told
            page.add_script_tag(content="window.__told = []; globalThis.chrome = { runtime: { id: 'x', sendMessage: (m) => { window.__told.push(m); return Promise.resolve(); } } };")
        for s in SCRIPTS:
            page.add_script_tag(content=s)
        return page

    yield open_
    for p in pages:
        p.close()


def scan(page) -> dict:
    return {f["question"]: f for f in page.evaluate("async () => (await JWPage.scan()).fields")}


def fill(page, field: dict, value: str) -> dict:
    return page.evaluate("async ([id, kind, value]) => (await JWPage.fill([{ id, kind, value }]))[0]", [field["id"], field["kind"], value])


LEVER_LOCATION = """<form><ul><li class="application-question"><label><div class="application-label">Current location <span class="required">✱</span></div>
<div class="application-field"><input class="location-input" id="location-input" type="text" name="location" required>
<input id="selected-location" type="hidden" name="selectedLocation">
<div class="dropdown-container"><div class="dropdown-results"></div></div></div></label></li></ul></form>
<script>
const box = document.getElementById('location-input'), results = document.querySelector('.dropdown-results');
const PLACES = ['Boulder County, Colorado, United States', 'Boulder, Colorado, United States'];
box.addEventListener('input', () => setTimeout(() => {
  results.innerHTML = '';
  for (const p of PLACES.filter((x) => box.value && x.toLowerCase().startsWith(box.value.slice(0, 3).toLowerCase()))) {
    const d = document.createElement('div'); d.className = 'dropdown-location'; d.textContent = p;
    d.addEventListener('click', () => { box.value = p; document.getElementById('selected-location').value = p; results.innerHTML = ''; });
    results.appendChild(d);
  }
}, 50));
box.addEventListener('blur', () => setTimeout(() => { if (!document.getElementById('selected-location').value) box.value = ''; }, 20));
</script>"""


ICIMS_CLOSED = """<form role="search" action="/search"><input type="text" name="q" aria-label="Search the site"></form>
<h1>Error: The requested job could not be found.</h1>
<form id="searchForm" name="searchForm" action="https://careers-initech.icims.com/jobs/search?in_iframe=1">
<label for="k">Start your job search here</label><input type="text" id="k" name="searchKeyword">
<label for="c">Category</label><select id="c" name="searchCategory"><option>(All)</option></select></form>
<label for="iCIMS_SortSelect">Sort By</label><select id="iCIMS_SortSelect"><option>Sort By...</option></select>"""


def test_a_job_search_page_has_no_application_questions(form):
    assert scan(form("https://careers-initech.icims.com/jobs/search?notFound=1", ICIMS_CLOSED)) == {}


PAYLOCITY = """<h2 id="LayoutLogoName">Globex Group</h2><span class="job-apply-title">Coordinator - Globex North</span>
<div class="form-group form-required"><label>First Name<span><em> (required)</em></span></label><input type="text" id="info.firstName"></div>
<label for="country"><span>Country</span><div aria-haspopup="listbox"><div class="input-select-input-single-value">United States</div>
<input aria-autocomplete="list" id="country" type="text"></div></label>
<div><div><div class="section-heading">Work History 1</div></div>
<div class="form-group"><label>Start Date</label><input type="text" id="start"></div></div>"""


def test_paylocity_names_required_marks_dropdowns_and_entry_headings_are_read(form):
    page = form("https://recruiting.paylocity.com/Recruiting/Jobs/Apply/1", PAYLOCITY)
    assert page.evaluate("() => { const i = JWPage.info(); return [i.company, i.title]; }") == ["Globex Group", "Coordinator - Globex North"]
    rows = scan(page)
    assert rows["First Name"]["required"]
    assert rows["Country"]["kind"] == "combobox" and rows["Country"]["current"] == "United States"
    assert rows["Start Date"]["sections"] == ["Work History 1"]


PAYLOCITY_STATE = """<style>#menu { position: absolute; background: #fff; width: 200px } #rows { height: 100px; overflow: auto }
#rows > div { position: relative } #rows .row { position: absolute; height: 20px; left: 0; right: 0 }</style>
<label for="state"><span>State</span><div aria-haspopup="listbox" aria-owns="menu" id="wrap"><div class="input-select-input-single-value">Select a state</div>
<input aria-autocomplete="list" id="state" type="text"></div></label>
<script>
// a windowed list, as Paylocity draws it: role=listitem rows, only those in view are in the page
const CODES = ['AL', 'AK', 'AR', 'AS', 'AZ', 'CA', 'CO', 'CT', 'DC', 'DE', 'FL', 'GA', 'GU', 'HI', 'IA', 'ID', 'IL', 'IN', 'KS', 'KY', 'TX', 'UT', 'VA', 'WA'];
const wrap = document.getElementById('wrap');
function draw(rows) {
  const first = Math.floor(rows.scrollTop / 20);
  rows.firstChild.replaceChildren(...CODES.slice(first, first + 6).map((c, i) => {
    const d = document.createElement('div'); d.className = 'row'; d.setAttribute('role', 'listitem'); d.textContent = c; d.style.top = `${(first + i) * 20}px`;
    d.addEventListener('click', () => { wrap.firstElementChild.textContent = c; document.getElementById('menu').remove(); });
    return d;
  }));
}
wrap.addEventListener('mousedown', () => {
  if (document.getElementById('menu')) return;
  const menu = document.createElement('div'); menu.id = 'menu'; menu.setAttribute('role', 'list');
  menu.innerHTML = `<div id="rows" class="menu-list"><div style="height: ${CODES.length * 20}px"></div></div>`;
  document.body.appendChild(menu);
  const rows = document.getElementById('rows'); rows.addEventListener('scroll', () => draw(rows)); draw(rows);
});
document.addEventListener('mousedown', (e) => { const m = document.getElementById('menu'); if (m && !m.contains(e.target) && !wrap.contains(e.target)) m.remove(); });
</script>"""


def test_paylocity_state_list_that_draws_only_the_rows_in_view_is_read_and_filled(form):
    page = form("https://recruiting.paylocity.com/Recruiting/Jobs/Apply/2", PAYLOCITY_STATE)
    row = scan(page)["State"]
    assert row["options"][:2] == ["AL", "AK"] and row["options"][-1] == "WA" and len(row["options"]) == 24
    assert fill(page, row, "Texas") == {"id": row["id"], "ok": True, "picked": "TX"}
    assert fill(page, row, "CO") == {"id": row["id"], "ok": True, "picked": "CO"}


# Workday's "prompt": a search box that shrinks to nothing once a choice sits beside it as a pill
WORKDAY_PHONE_CODE = """<div data-automation-id="formField-countryPhoneCode"><label for="phoneNumber--countryPhoneCode"><span>Country Phone Code<abbr>*</abbr></span></label>
<div data-automation-id="multiSelectContainer" style="width:300px"><div><input placeholder="Search" aria-required="true" id="phoneNumber--countryPhoneCode" style="width:0;padding:0;border:0;opacity:0">
<div>1 item selected, United States of America (+1)</div></div><ul role="listbox" aria-label="items selected"><li><div role="option" data-automation-id="selectedItem">United States of America (+1)</div></li></ul></div></div>"""


def test_workday_country_phone_code_with_its_choice_made_gets_a_row(form):
    page = form("https://initech.wd5.myworkdayjobs.com/careers/job/1/apply/applyManually", WORKDAY_PHONE_CODE)
    row = scan(page)["Country Phone Code"]
    assert row["required"] and row["filled"] and row["current"] == "United States of America (+1)"


def test_lever_location_is_picked_from_its_list_and_a_box_the_page_empties_is_not_called_filled(form):
    page = form("https://jobs.lever.co/initech/1/apply", LEVER_LOCATION)
    rows = scan(page)
    assert "Current location" in rows, list(rows)
    row = rows["Current location"]
    assert row["required"]
    assert fill(page, row, "Boulder, CO") == {"id": row["id"], "ok": True, "picked": "Boulder, Colorado, United States"}
    assert page.input_value("#selected-location") == "Boulder, Colorado, United States"
    # nothing on the list: the page empties the box on leaving, and the row says so
    page.evaluate("() => { document.getElementById('selected-location').value = ''; document.getElementById('location-input').value = ''; }")
    got = fill(page, scan(page)["Current location"], "Atlantis, XX")
    assert not got["ok"] and "pick it yourself" in got["error"]
    assert page.input_value("#location-input") == ""


GREENHOUSE_FILES = """<form>
<div class="field-wrapper"><div role="group" aria-labelledby="upload-label-resume" aria-required="true" class="file-upload">
<div id="upload-label-resume" class="label upload-label">Resume/CV<span class="required">*</span></div>
<button type="button">Attach</button><label class="visually-hidden" for="resume">Attach</label><input id="resume" type="file"></div></div>
<div class="field-wrapper"><div role="group" aria-labelledby="upload-label-cover_letter" aria-required="false" class="file-upload">
<div id="upload-label-cover_letter" class="label upload-label">Cover Letter</div>
<button type="button">Attach</button><label class="visually-hidden" for="cover_letter">Attach</label><input id="cover_letter" type="file"></div></div>
</form>"""

RIPPLING_FILE = """<form><div data-testid="field"><div><span id="field-4-label">Résumé</span><span>*</span></div>
<div><div id="file-input-6" style="position:absolute;width:1px;height:1px;overflow:hidden">Total 0 file selected</div>
<label aria-labelledby="file-input-6 field-4-label"><input type="file"><button type="button"><span>Drop or select (.doc / .docx / .pdf)</span></button></label></div></div>
<div data-testid="field"><span>Email</span><input type="email" name="email"></div></form>"""

BREEZY = """<div class="header"><a class="brand" href="/"><h1>Globex Careers</h1></a></div>
<div class="hero"><div class="banner"><h1>Platform Engineer</h1></div></div>
<form><div class="section-header"><div class="file-input-container"><input id="main-attachment" name="cResume" type="file"></div></div>
<input name="cName" placeholder="Full name"></form>"""


def test_upload_rows_read_their_field_heading_and_required_mark_not_the_button_or_status(form):
    page = form("https://job-boards.greenhouse.io/initech/jobs/1", GREENHOUSE_FILES)
    rows = scan(page)
    assert rows["Resume/CV"]["required"] and not rows["Cover Letter"]["required"]
    page = form("https://ats.rippling.com/globex/jobs/1/apply", RIPPLING_FILE)
    rows = scan(page)
    assert "Résumé" in rows, list(rows)
    assert rows["Résumé"]["required"]
    page = form("https://globex.breezy.hr/p/1-platform-engineer/apply", BREEZY)
    assert "Resume" in scan(page)
    assert page.evaluate("() => JWPage.info()") == {"system": "breezy", "title": "Platform Engineer", "company": "Globex Careers"}


ASHBY = """<form><div class="ashby-application-form-autofill-pane"><div class="ashby-application-form-autofill-input-root"><input type="file"></div></div>
<div class="ashby-application-form-field-entry"><label class="ashby-application-form-question-title" for="phone">Phone</label>
<input id="phone" type="tel">
<div><p>Check Yes or No to agree to text message updates from Umbrella about your application.</p></div>
<ul><li><p>SMS</p><div><label><input type="radio" name="smsConsent" value="given">Yes - I consent</label><label><input type="radio" name="smsConsent" value="notGiven">No - I do not consent</label></div></li>
<li><p>WhatsApp</p><div><label><input type="radio" name="waConsent" value="given">Yes - I consent</label><label><input type="radio" name="waConsent" value="notGiven">No - I do not consent</label></div></li></ul></div>
<div class="ashby-application-form-field-entry"><label class="ashby-application-form-question-title" for="r">Resume</label><input id="r" type="file" required></div></form>"""


def test_ashby_names_consent_groups_by_their_own_words_and_shows_no_row_for_its_autofill_box(form):
    page = form("https://jobs.ashbyhq.com/umbrella/1/application", ASHBY)
    rows = scan(page)
    assert [f["kind"] for f in rows.values()].count("file") == 1 and rows["Resume"]["required"]
    groups = [q for q, f in rows.items() if f["kind"] == "radio"]
    assert groups == ["SMS: Check Yes or No to agree to text message updates from Umbrella about your application.",
                      "WhatsApp: Check Yes or No to agree to text message updates from Umbrella about your application."]


WORKABLE_RADIOS = """<form><span id="q_label"><strong>Are you willing to relocate?</strong></span>
<fieldset role="radiogroup" aria-labelledby="q_label">
<div role="radio" aria-checked="false" tabindex="0"><label><input aria-hidden="true" tabindex="-1" type="radio" name="CA_1" value="true"><span>YES</span></label></div>
<div role="radio" aria-checked="false" tabindex="-1"><label><input aria-hidden="true" tabindex="-1" type="radio" name="CA_1" value="false"><span>NO</span></label></div>
</fieldset></form>
<script>
// like Workable: the choice lives in the drawn box's aria-checked, the hidden input's own checked lags behind (the
// page puts its old value back), and a press on the drawn box itself does nothing
for (const box of document.querySelectorAll('[role=radio]')) {
  const input = box.querySelector('input');
  input.addEventListener('change', () => {
    for (const b of document.querySelectorAll('[role=radio]')) b.setAttribute('aria-checked', String(b === box));
    setTimeout(() => { input.checked = false; }, 0);
  });
}
</script>"""


def test_workable_drawn_yes_no_is_chosen_through_its_label_and_read_from_its_drawn_box(form):
    page = form("https://apply.workable.com/initech/j/1/apply", WORKABLE_RADIOS)
    row = scan(page)["Are you willing to relocate?"]
    assert fill(page, row, "Yes")["ok"]
    assert page.evaluate("() => document.querySelector('[role=radio]').getAttribute('aria-checked')") == "true"


RIPPLING_DROPDOWNS = """<form>
<div data-testid="field"><span id="g-label">Gender</span><div><input id="g" role="combobox" aria-labelledby="g-label" aria-expanded="false" placeholder="Search"></div><div class="shown"></div></div>
<div data-testid="field"><span id="v-label">Veteran Status</span><div><input id="v" role="combobox" aria-labelledby="v-label" aria-expanded="false" placeholder="Search"></div><div class="shown"></div></div>
</form>
<script>
// like Rippling: each dropdown draws its own menu at the end of the page, opening one leaves another's open, and
// Escape closes none (a press outside every field does)
const OPTIONS = { g: ['Male', 'Female', 'Choose not to disclose'], v: ['I am a protected veteran', 'I am not a protected veteran', 'Choose not to disclose'] };
const menus = {};
const close = (id) => { if (menus[id]) { menus[id].remove(); delete menus[id]; document.getElementById(id).setAttribute('aria-expanded', 'false'); } };
for (const input of document.querySelectorAll('[role=combobox]')) {
  input.parentElement.addEventListener('mousedown', () => {
    if (menus[input.id]) return;
    const menu = document.createElement('div'); menu.setAttribute('role', 'listbox');
    for (const o of OPTIONS[input.id]) {
      const d = document.createElement('div'); d.setAttribute('role', 'option'); d.textContent = o;
      d.addEventListener('click', () => { input.parentElement.nextElementSibling.textContent = o; close(input.id); });
      menu.appendChild(d);
    }
    document.body.appendChild(menu); menus[input.id] = menu; input.setAttribute('aria-expanded', 'true');
  });
}
document.addEventListener('mousedown', (e) => {
  if (e.target.closest('[data-testid=field], [role=listbox]')) return;
  Object.keys(menus).forEach(close);
});
</script>"""


def test_each_dropdown_reads_and_fills_its_own_menu_when_another_was_left_open(form):
    page = form("https://ats.rippling.com/globex/jobs/1/apply", RIPPLING_DROPDOWNS)
    rows = scan(page)
    assert rows["Veteran Status"]["options"] == ["I am a protected veteran", "I am not a protected veteran", "Choose not to disclose"]
    assert fill(page, rows["Veteran Status"], "Choose not to disclose")["ok"]
    assert page.evaluate("() => document.querySelectorAll('.shown')[1].textContent") == "Choose not to disclose"


TWO_ESSAYS = """<form><label for="why">Why Umbrella?</label><textarea id="why"></textarea>
<label for="story">Tell us about a hard problem you solved.</label><textarea id="story"></textarea>
<button type="submit">Submit</button></form><script>window.__submits = 0; document.forms[0].addEventListener('submit', (e) => { e.preventDefault(); window.__submits++; });</script>"""


def suggest(page, field: dict, value: str) -> dict:
    return page.evaluate("async ([id, kind, value]) => (await JWPage.fill([{ id, kind, value, suggest: { fact: 'ran the on-call rotation', essay: true } }]))[0]",
                         [field["id"], field["kind"], value])


def test_a_suggestion_never_goes_over_what_the_person_typed_and_its_mark_goes_once_they_edit(form):
    page = form("https://jobs.ashbyhq.com/umbrella/1/application", TWO_ESSAYS, runtime=True)
    rows = scan(page)
    page.fill("#why", "My own words.")  # typed after the form was read
    kept = suggest(page, rows["Why Umbrella?"], "A drafted answer.")
    assert not kept["ok"] and kept["kept"] and page.input_value("#why") == "My own words."
    assert suggest(page, rows["Tell us about a hard problem you solved."], "A drafted story.")["ok"]
    assert page.input_value("#story") == "A drafted story." and len(page.evaluate(TAGS)) == 1
    assert page.evaluate("() => JWPage.suggested()") == [rows["Tell us about a hard problem you solved."]["id"]]
    assert page.locator("#story").evaluate("(el) => el.style.outlineStyle") == "dashed"
    page.locator("#story").press("End")
    page.keyboard.type(" Edited.")  # the person's own edit: the mark goes, the text stays theirs
    assert len(page.evaluate(TAGS)) == 0 and page.locator("#story").evaluate("(el) => el.style.outlineStyle") in ("", "none")
    assert page.input_value("#story") == "A drafted story. Edited." and page.evaluate("window.__submits") == 0
    assert {"type": "suggestion", "id": rows["Tell us about a hard problem you solved."]["id"], "how": "edited"} in page.evaluate("window.__told")


PACKED = """<form style="max-width:420px;margin:0"><style>fieldset,textarea{margin:0;display:block;width:400px}</style>
<label for="why">Why Globex?</label><textarea id="why"></textarea>
<fieldset><legend>Which have you run? Select all that apply.</legend><label><input type="checkbox" name="ops" value="Pipelines">Pipelines</label><label><input type="checkbox" name="ops" value="On-call">On-call</label></fieldset>
<fieldset><legend>Which way of working suits you best?</legend><label><input type="radio" name="way" value="Remote">Remote</label><label><input type="radio" name="way" value="Hybrid">Hybrid</label></fieldset></form>"""

TAGS = "() => JWPage.tags()"  # the roots are closed: only page.js's own hook sees the tags (here, loaded into the page)
BOXES = "() => ['#why', 'fieldset:nth-of-type(1)', 'fieldset:nth-of-type(2)'].map((s) => { const r = document.querySelector(s).getBoundingClientRect(); return { top: r.top, bottom: r.bottom, left: r.left, right: r.right }; })"


def test_each_tag_sits_by_its_own_field_when_fields_are_packed_tight_and_a_suggested_radio_can_be_undone(form):
    page = form("https://jobs.ashbyhq.com/globex/1/application", PACKED, runtime=True)
    page.set_viewport_size({"width": 1000, "height": 700})
    rows = scan(page)
    for q, value in (("Why Globex?", "A drafted answer."), ("Which have you run? Select all that apply.", "On-call"), ("Which way of working suits you best?", "Remote")):
        assert suggest(page, rows[q], value)["ok"]
    tags, boxes = page.evaluate(TAGS), page.evaluate(BOXES)
    for i, (tag, box) in enumerate(zip(tags, boxes, strict=True)):
        # level with its own field, beside it: inside that field's rows, clear of every field (and its label or choices)
        assert box["top"] <= tag["top"] and tag["bottom"] <= box["bottom"] and tag["left"] >= box["right"] and tag["style"] == "none", (i, tag, box)
    # no room beside: on the field's border, never over the drafted text
    page.set_viewport_size({"width": 430, "height": 700})
    page.wait_for_timeout(100)
    tags, why = page.evaluate(TAGS), page.evaluate(BOXES)[0]
    for tag in tags:
        apart = tag["right"] <= why["left"] + 3 or tag["left"] >= why["right"] - 3 or tag["bottom"] <= why["top"] + 3 or tag["top"] >= why["bottom"] - 3
        assert apart, (tag, why)
    # a suggested radio has Undo too: the choice jobwatch made is cleared
    assert page.evaluate("() => JWPage.pressTag('Undo', 2)")
    assert page.evaluate("() => [...document.querySelectorAll('input[name=way]')].some((n) => n.checked)") is False
    assert {"type": "suggestion", "id": rows["Which way of working suits you best?"]["id"], "how": "undone"} in page.evaluate("window.__told")


HELP_TEXT = """<form><div class="q"><label for="build">What would you build first?</label>
<p class="help">Write this yourself. Generic or copy-pasted answers won't be read.</p><textarea id="build"></textarea></div>
<div class="q"><label for="bug">Tell us about a hard bug.</label><textarea id="bug"></textarea></div></form>"""


def test_a_questions_help_text_is_read_with_it_and_only_with_it(form):
    page = form("https://jobs.ashbyhq.com/umbrella/2/application", HELP_TEXT)
    rows = scan(page)
    assert "Generic or copy-pasted answers" in rows["What would you build first?"]["help"]
    assert "Generic" not in rows["Tell us about a hard bug."]["help"]


# Lever's self-identification: the group sits in an outer <label>, which the browser counts as the first radio's too
WRAPPED_RADIOS = """<form><div class="application-question"><label><div class="application-label">Race</div>
<div class="application-field"><ul>
<li><label><input type="radio" name="eeo[race]" value="h"><span>Hispanic or Latino</span></label></li>
<li><label><input type="radio" name="eeo[race]" value="a"><span>Asian</span></label></li>
<li><label><input type="radio" name="eeo[race]" value="d"><span>Decline to self-identify</span></label></li>
</ul></div></label></div></form>"""


def test_declining_in_a_group_wrapped_in_one_label_ticks_decline_not_the_first_choice(form):
    page = form("https://jobs.lever.co/globex/3/apply", WRAPPED_RADIOS)
    row = scan(page)["Race"]
    assert row["options"] == ["Hispanic or Latino", "Asian", "Decline to self-identify"]
    assert fill(page, row, "Decline to answer")["ok"]
    assert page.evaluate("() => [...document.querySelectorAll('input:checked')].map((n) => n.value)") == ["d"]
    sys.path.insert(0, str(EXT / "tools"))
    import prod_check

    assert page.evaluate(prod_check.FORM_STATE) == ["eeo[race] = ticked d"]  # what prod_check.py --values prints
