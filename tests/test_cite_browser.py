"""The link behind a green "From you" tag (the extension's logic.js citeHash): "#cite/..." opens that very story on
jobwatch's page, the quoted words marked. Headless Chromium; made-up data. Skipped without Playwright."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

from urllib.parse import quote

import yaml

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401

STORIES = [{"id": name, "title": title, "did": did, "hard": "No one owned it.", "result": "It stayed quiet."}
           for name, title, did in (("queue", "Tamed a queue", "Added backpressure at Initech."),
                                    ("on-call", "Calmed the pager", "I ran the on-call rotation at Globex."))]


def test_a_cite_link_opens_the_story_it_names(watchlist, server, page):
    watchlist.with_name("stories.yaml").write_text(yaml.safe_dump(STORIES))
    watchlist.write_text(watchlist.read_text() + "stories: stories.yaml\n")
    tab = page.context.browser.new_page()  # as the extension opens it: a new tab, loaded on that address
    tab.goto(f"http://127.0.0.1:{server}/#cite/story/on-call/{quote('ran the on-call rotation')}/")
    dialog = tab.get_by_role("dialog", name="What the answer cites")
    sync_api.expect(dialog.locator("h2")).to_have_text("Your story: Calmed the pager")
    sync_api.expect(dialog.locator("mark")).to_have_text("ran the on-call rotation")
    assert "#cite" not in tab.url  # a reload doesn't reopen it
    tab.close()
