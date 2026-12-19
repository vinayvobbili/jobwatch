"""The keyword pass's "Added, confirmed before" block in a real browser: a keyword you confirmed is on the tailored
resume with no click, listed collapsed with its evidence and an Undo. Faked as in
test_browser_prepare.py (resume-kit, the PDF reader); skipped where Playwright's browser isn't installed."""

import pytest

from jobwatch import ats, tailor

from .conftest import TOKEN, request
from .test_browser_prepare import (  # noqa: F401  (fixtures)
    ats_badge,
    ats_dialog,
    browser,
    page,
    queued,
    reload_card,
    seed,
    steps,
    sync_api,
)

BASE = "Jordan Rivera\njordan@example.com  3035550142\n\nExperience\nPlatform Engineer, Globex\n- Built Python code\n"
FACTS = "roles:\n  - title: Data Engineer\n    org: Globex\n    bullets:\n" \
        "      b_rag: Built RAG pipelines over support tickets\n"


@pytest.fixture
def printed(steps, monkeypatch):  # noqa: F811
    """The terms resume-kit was told to print, and the PDF reader showing them."""
    terms: list[str] = []
    inner = tailor.subprocess.run

    def run(argv, **kw):
        if argv[1] == "add-term":
            if "--remove" in argv:
                terms.remove(argv[3])
            else:
                terms.append(argv[3])
        return inner(argv, **kw)
    monkeypatch.setattr(tailor.subprocess, "run", run)
    monkeypatch.setattr(ats, "read_file", lambda path: (BASE + "\nSkills\n" + ", ".join(terms), "pdftotext"))
    return terms


def test_a_keyword_added_from_your_facts_is_listed_collapsed_and_undone(page, queued, watchlist, printed):  # noqa: F811
    (watchlist.parent / "profile.yaml").write_text(FACTS)
    (watchlist.parent / "terms.yaml").write_text("terms:\n  RAG:\n    said: Built RAG pipelines over support tickets\n")
    watchlist.write_text(watchlist.read_text() + "\nats:\n  auto_add: facts\n")
    ok = {"X-Jobwatch-Token": TOKEN}
    assert request(queued, "POST", "/api/tailor", {"key": "ashby:initech:c1"}, headers=ok)[0] == 200
    assert printed == ["RAG"]
    seed(watchlist, resume=False, letters=0)
    card = reload_card(page)
    sync_api.expect(ats_badge(card)).to_be_visible(timeout=15000)
    dialog = ats_dialog(page, card)
    block = dialog.locator("details.ats-auto")
    assert "Added, confirmed before (1)" in block.locator("summary").inner_text()
    assert block.get_attribute("open") is None  # collapsed: nothing to click
    block.locator("summary").click()
    assert "Built RAG pipelines" in block.inner_text()
    block.get_by_role("button", name="Undo").click()
    sync_api.expect(dialog.locator("details.ats-auto")).to_have_count(0)
    assert printed == []
    assert page.errors == []
