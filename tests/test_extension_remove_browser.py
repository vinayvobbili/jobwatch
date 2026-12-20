"""A resume taken off a drop-zone upload: the side panel reads what the box holds now, and it can be attached again.
The box is made up on the demo form; it can lose the file's name while its input still holds the file, or keep the old
name after its input is emptied, as real application forms can."""

from __future__ import annotations

import pytest

from tests.test_extension_e2e import ext, harness, open_form, panels, pw, stack, start_panel, state  # noqa: F401 (fixtures)

# the drop zone, redrawn as the page's own: it shows a file's name when its input gets one, with its own remove button
BOX = """(nameClass) => {
  const zone = document.querySelector('.drop-zone');
  zone.innerHTML = '<input type="file" id="_systemfield_resume" name="_systemfield_resume">';
  const name = document.createElement('span');
  name.id = 'shown';
  name.className = nameClass;
  name.textContent = 'Drop a file here';
  const x = document.createElement('button');
  x.type = 'button';
  x.id = 'own-remove';
  x.textContent = 'x';
  x.hidden = true;
  x.setAttribute('aria-label', 'Remove file');
  x.addEventListener('click', () => { name.textContent = 'Drop a file here'; x.hidden = true; });
  zone.querySelector('input').addEventListener('change', (e) => {
    const file = e.target.files[0];
    if (file) { name.textContent = file.name; x.hidden = false; window.__state.resume = file.name; }
  });
  zone.append(name, x);
}"""

SHOWN = "() => document.getElementById('shown').textContent"
HELD = "() => document.querySelector('.drop-zone input').files.length"


@pytest.fixture
def box(stack, ext, panels):  # noqa: F811
    """box(name_class) -> (page, panel, the resume card), the resume just attached by Fill."""
    pages = []

    def make(name_class="_label_"):
        url = stack.url("jobs.ashbyhq.com", "/initech/9f3b/application")
        page = open_form(stack, ext, url)
        pages.append(page)
        page.evaluate(BOX, name_class)
        panel = start_panel(stack, panels, url)
        harness.wait_until(lambda: page.evaluate(SHOWN) == "resume.pdf", 15, "the resume, attached")
        return page, panel, panel.locator("#resume-card")

    yield make
    for page in pages:
        page.close()


def reread(panel):
    panel.evaluate("() => { document.getElementById('resume-card').dataset.old = '1'; }")
    panel.locator("#rescan").click()
    panel.wait_for_selector("#resume-card:not([data-old])")


def remove_from_panel(page, panel, card):
    panel.locator("#resume-remove").click()
    harness.wait_until(lambda: "removed from the form" in card.inner_text(), 10, "the card to say so")
    assert "attached already" not in card.inner_text() and not panel.locator("#resume-use").count()
    assert page.evaluate(HELD) == 0


def attach_again(page, panel, card):
    panel.locator("#resume-undo").click()
    harness.wait_until(lambda: page.evaluate(HELD) == 1, 15, "attached again")
    harness.wait_until(lambda: panel.locator("#resume-remove").count() == 1, 10, "the card to say it is in")
    assert page.evaluate(SHOWN) == "resume.pdf" and "attached already" not in card.inner_text()


def test_removed_from_the_panel_after_a_reread_it_attaches_again(box):
    page, panel, card = box()
    reread(panel)
    assert "attached already" in card.inner_text()
    panel.locator("#resume-use").click()  # "Attach ours instead"
    harness.press_fill(panel)
    harness.wait_until(lambda: panel.locator("#resume-remove").count() == 1, 10, "the card to say it is in")
    assert "attached already" not in card.inner_text()
    remove_from_panel(page, panel, card)
    attach_again(page, panel, card)


def test_a_page_that_keeps_the_old_name_after_the_remove_still_takes_the_file(box):
    """The name stays in an element that reads as an uploaded-file row, and the press comes at once."""
    page, panel, card = box("file-name")
    remove_from_panel(page, panel, card)
    attach_again(page, panel, card)


@pytest.mark.parametrize("read_first", [False, True])
def test_removed_with_the_pages_own_button_the_panel_reads_the_box_as_empty(box, read_first):
    """The person's click on the page's own remove: the box is empty though its input still holds the file."""
    page, panel, card = box()
    if read_first:
        reread(panel)
        assert "attached already" in card.inner_text()
    page.click("#own-remove")
    harness.wait_until(lambda: "removed from the form" in card.inner_text(), 10, "the card to notice")
    assert "attached already" not in card.inner_text() and not panel.locator("#resume-remove").count()
    assert state(page)["resume"] == "resume.pdf"  # nothing went back in by itself
    reread(panel)  # a fresh read agrees: empty, so ours goes in on Fill
    assert "attached already" not in card.inner_text()
    panel.locator("#fill").click()
    harness.wait_until(lambda: page.evaluate(SHOWN) == "resume.pdf", 15, "the resume, back in the box")
