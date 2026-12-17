"""The extension's page script on a hiring platform's apply form whose dropdowns are Material UI autocompletes: the
question is a plain paragraph above an empty <label>, the list is a portal at the end of the page whose role is the
invalid "list-box", the choices are li[role=option], and the form scrolls inside <main> while the page itself does not
(so the questions below the first screen were read as out of sight). Made-up company (Initech). Skipped without
Playwright's Chromium.
"""

# ruff: noqa: E501  (form markup)
from __future__ import annotations

from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
SCRIPTS = [(EXT / n).read_text(encoding="utf-8") for n in ("logic.js", "workday.js", "fill-check.js", "page.js")]
URL = "https://talent.initech.example/jobs/1/apply"

YEARS = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10+"]

STYLE = "<style>html{overflow:hidden}body{margin:0}main{height:100vh;overflow:auto}.gap{height:1400px}</style>"

WIDGET = """<script>
function mui(id, options) {  // opens on a press on its own input or on ArrowDown, draws its list at the end of the page
  const input = document.getElementById(id);
  const close = () => { const u = document.getElementById(id + '-listbox'); if (u) u.parentElement.remove(); input.setAttribute('aria-expanded', 'false'); };
  const open = () => {
    if (input.getAttribute('aria-expanded') === 'true') return;
    input.setAttribute('aria-expanded', 'true');
    const pop = document.createElement('div'); pop.style.cssText = 'position:absolute;top:0;left:0;z-index:9';
    const ul = document.createElement('ul'); ul.setAttribute('role', 'list-box'); ul.id = id + '-listbox';
    options.forEach((o, i) => {
      const li = document.createElement('li'); li.setAttribute('role', 'option'); li.id = id + '-option-' + i; li.setAttribute('aria-label', o);
      li.innerHTML = '<div>' + o + '</div>';
      li.addEventListener('click', () => { input.value = o; close(); });
      ul.appendChild(li);
    });
    pop.appendChild(ul); document.body.appendChild(pop);
  };
  input.addEventListener('mousedown', open);
  input.addEventListener('keydown', (e) => { if (e.key === 'Escape') close(); if (e.key === 'ArrowDown') open(); });
  input.parentElement.querySelector('button').addEventListener('click', () => (input.getAttribute('aria-expanded') === 'true' ? close() : open()));
}
</script>"""


def _field(n: int, question: str, options: list[str]) -> str:
    opts = ",".join(f'"{o}"' for o in options)
    return f"""<div class="q"><div class="wrap"><p>{question}*</p><div><div><div><label></label>
<div class="input-root"><input id="_r_{n}_" name="q{n}" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="_r_{n}_-listbox" autocomplete="off" placeholder="Search" type="text" value="">
<div><div><button tabindex="-1" type="button" aria-label="Open" title="Open">v</button></div></div></div><p><span></span></p></div></div></div></div></div>
<script>mui("_r_{n}_", [{opts}]);</script>"""


MUI = (STYLE + WIDGET + '<main><form><div class="q"><div><p>Full name*</p><input name="name" type="text"></div></div><div class="gap"></div>'
       + _field(1, "Years of professional experience with agentic orchestration frameworks such as LangGraph?", YEARS)
       + _field(2, "Have you owned a project end-to-end without a Product Manager guiding you?", ["Yes", "No"])
       + "</form></main>")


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
def page(browser):
    p = browser.new_page()
    p.route(URL, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=f"<!doctype html><html><body>{MUI}</body></html>"))
    p.goto(URL)
    for s in SCRIPTS:
        p.add_script_tag(content=s)
    yield p
    p.close()


def scan(page) -> dict:
    return {f["question"]: f for f in page.evaluate("async () => (await JWPage.scan()).fields")}


def test_material_ui_autocompletes_below_the_fold_of_a_scrolling_main_are_read_with_their_choices_and_filled(page):
    rows = scan(page)
    years = next(f for q, f in rows.items() if q.startswith("Years of professional experience with agentic"))
    yes_no = next(f for q, f in rows.items() if q.startswith("Have you owned a project"))
    assert years["kind"] == "combobox" and years["options"] == YEARS
    assert yes_no["options"] == ["Yes", "No"]
    done = page.evaluate("async ([a, b]) => await JWPage.fill([{ id: a, kind: 'combobox', value: '4' }, { id: b, kind: 'combobox', value: 'Yes' }])", [years["id"], yes_no["id"]])
    assert [d["ok"] for d in done] == [True, True]
    assert page.input_value("#_r_1_") == "4" and page.input_value("#_r_2_") == "Yes"
