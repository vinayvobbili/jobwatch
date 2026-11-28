"""Settings > AI & fit scores > What the scorer reads about you, in a real browser (headless Chromium through
Playwright, skipped where it isn't installed): the preview opens as a large reading dialog with the resume and what
is added side by side, Esc closes it and gives focus back; switching to more than the resume asks first, and only
Send this saves the setting (Cancel and Esc leave the watchlist as it was); back to the resume alone saves at once.
Light and dark. The profile and stories are made up (tests/test_scorecontext.py)."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import pytest
import yaml

from jobwatch import config

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)
from .test_scorecontext import write_setup


@pytest.fixture
def ai(page, watchlist):
    """The AI settings, on a watchlist with a resume, a profile with guardrails and stories (scoring.context unset)."""
    write_setup(watchlist.parent)
    raw = yaml.safe_load(watchlist.read_text())
    raw.update({"resume": "cv.md", "stories": "stories.yaml"})
    watchlist.write_text(yaml.safe_dump(raw))
    page.goto(page.url.split("#")[0] + "#settings/ai")
    page.reload()
    page.wait_for_load_state("networkidle")
    sync_api.expect(page.locator("[data-context-preview]")).to_be_visible(timeout=10000)
    return page


def choice(page, label):
    return page.locator(".context-pick .seg-ctl button", has_text=label)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_preview_shows_exactly_what_is_sent_in_a_reading_dialog(ai, theme):
    ai.evaluate("t => applyDisplay({ theme: t, width: 'wide' })", theme)
    sync_api.expect(choice(ai, "Resume only")).to_have_class("on")
    ai.locator("[data-context-preview]").click()
    dialog = ai.locator(".context-dialog")
    sync_api.expect(dialog).to_be_visible()
    sync_api.expect(dialog).to_contain_text("Only your resume is sent: no profile facts, no stories.")
    sync_api.expect(dialog.locator(".ctx-pane")).to_have_count(1)
    sync_api.expect(dialog.locator(".ctx-pane.resume pre")).to_contain_text("Staff Data Engineer at Initech")
    box = dialog.bounding_box()
    size = ai.viewport_size
    assert box["width"] >= 0.8 * min(size["width"], 1240) and box["height"] >= 0.8 * size["height"]
    ai.keyboard.press("Escape")
    sync_api.expect(dialog).to_have_count(0)
    assert ai.evaluate("document.activeElement.dataset.contextPreview") == "1"  # focus back on the button
    assert ai.errors == []


def test_switching_on_asks_first_and_only_send_this_saves(ai, watchlist):
    choice(ai, "+ Facts and story digest").click()
    dialog = ai.locator(".context-dialog")
    sync_api.expect(dialog.locator("h2")).to_have_text("Send this to the fit scorer?")
    sync_api.expect(dialog.locator("[data-context-local]")).to_contain_text("Full stories never leave your Mac")
    added = dialog.locator(".ctx-pane.added pre")
    sync_api.expect(added).to_contain_text("Teach engineers to use AI coding tools")
    sync_api.expect(added).to_contain_text("Streaming report pipelines at Initech")
    for never in ("Priya", "Zephyrdesk", "Kubernetes", "OAuth", "multi-tenant"):
        assert never not in added.inner_text()
    sync_api.expect(dialog.locator(".ctx-left summary")).to_contain_text("never sent")
    dialog.get_by_role("button", name="Cancel").click()
    sync_api.expect(dialog).to_have_count(0)
    sync_api.expect(choice(ai, "Resume only")).to_have_class("on")  # taken back
    assert config.load(watchlist).score_context == "resume"

    choice(ai, "+ Profile facts").click()
    sync_api.expect(dialog.locator("[data-context-confirm]")).to_be_focused()
    ai.keyboard.press("Escape")  # Esc is no
    sync_api.expect(choice(ai, "Resume only")).to_have_class("on")
    assert config.load(watchlist).score_context == "resume"

    choice(ai, "+ Facts and story digest").click()
    dialog.locator("[data-context-confirm]").click()
    sync_api.expect(ai.locator("[data-context-msg]")).to_contain_text("Saved.")
    assert config.load(watchlist).score_context == "resume_facts_stories"
    sync_api.expect(choice(ai, "+ Facts and story digest")).to_have_class("on")

    ai.locator(".snav").get_by_role("button", name="Save settings").click()  # the page's own Save keeps it
    sync_api.expect(ai.locator(".snav [role=status]")).to_have_text("Saved.")
    assert config.load(watchlist).score_context == "resume_facts_stories"

    choice(ai, "Resume only").click()  # less is sent: no question
    sync_api.expect(dialog).to_have_count(0)
    sync_api.expect(ai.locator("[data-context-msg]")).to_contain_text("Saved.")
    assert config.load(watchlist).score_context == "resume"
    assert ai.errors == []
