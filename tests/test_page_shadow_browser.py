"""A form inside a web component (an open shadow root) is read and filled like any other, and a frame from another site
that the page script couldn't reach is named, so the panel can offer to allow that site (chrome-extension/page.js,
page-see.js). Made-up form; skipped without Playwright's Chromium."""

# ruff: noqa: E501  (form markup)
from __future__ import annotations

import pytest

from tests.ext_files import scripts

sync_api = pytest.importorskip("playwright.sync_api")

SCRIPTS = scripts("logic.js", "workday.js", "fill-check.js", "page.js")
URL = "https://careers.initech.example/apply"
FRAME = "https://forms.globex.example/embed"

FORM = """<h1>Apply: Platform Engineer</h1>
<initech-form></initech-form>
<iframe src="https://forms.globex.example/embed" width="600" height="400"></iframe>
<script>
customElements.define('initech-form', class extends HTMLElement {
  connectedCallback() {
    const root = this.attachShadow({ mode: 'open' });
    root.innerHTML = `<form><label for="first">First name</label> <input id="first">
      <span id="why-label">Why do you want this role?</span> <textarea aria-labelledby="why-label"></textarea>
      <inner-part></inner-part><button type="submit">Submit application</button></form>`;
  }
});
customElements.define('inner-part', class extends HTMLElement {
  connectedCallback() {
    this.attachShadow({ mode: 'open' }).innerHTML = '<label>Email <input type="email" id="mail"></label>';
  }
});
</script>"""


def test_a_form_in_open_shadow_roots_is_read_and_filled_and_an_unreached_frame_is_named():
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(str(e))
        page = browser.new_page()
        page.route(URL, lambda r: r.fulfill(status=200, content_type="text/html", body=f"<!doctype html><html><body>{FORM}</body></html>"))
        page.route(FRAME, lambda r: r.fulfill(status=200, content_type="text/html", body="<label>Phone <input></label>"))
        page.goto(URL)
        for s in SCRIPTS:
            page.add_script_tag(content=s)
        got = page.evaluate("async () => await JWPage.scan()")
        fields = {f["question"]: f for f in got["fields"]}
        assert list(fields) == ["First name", "Why do you want this role?", "Email"]
        assert got["blocked"] == ["https://forms.globex.example"]
        res = page.evaluate("async (rows) => await JWPage.fill(rows)", [
            {"id": fields["First name"]["id"], "kind": "text", "value": "Jordan"},
            {"id": fields["Email"]["id"], "kind": "text", "value": "jordan@example.com"}])
        assert all(r["ok"] for r in res), res
        assert page.evaluate("() => { const r = document.querySelector('initech-form').shadowRoot; return [r.getElementById('first').value, r.querySelector('inner-part').shadowRoot.getElementById('mail').value]; }") == ["Jordan", "jordan@example.com"]
        browser.close()
