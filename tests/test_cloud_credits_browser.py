"""A score the local model made while the cloud models were out has a Check now beside it: the check runs at once, says
per model how it went, and offers the rescore. Fake models; skipped where Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import os

from jobwatch import config, watch
from jobwatch.score import resume_id
from jobwatch.store import Store

from .test_browser import browser, jobs, page, sync_api, watchlist  # noqa: F401 (fixtures)
from .test_cloud_credits import AGY_OUT, NO_CREDIT, state
from .test_llm_order import CREDIT, ORDER, Fakes, ask


def test_check_now_beside_a_local_score_brings_the_cloud_back_and_offers_the_rescore(jobs, page, watchlist,
                                                                                     monkeypatch):
    cv = watchlist.parent / "cv.md"
    cv.write_text("# Jane Doe")
    watchlist.write_text(watchlist.read_text() + CREDIT + ORDER)
    config.save(watchlist, {"resume": str(cv)})
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    store.save_score("greenhouse:acme:101", resume_id(cfg.resume), {
        "score": 74.0, "must_haves_met": 2, "must_haves_total": 3, "gaps": [], "summary": "Good.", "flags": [],
        "scored_by": "local:made-up-model"})
    store.close()
    Fakes(monkeypatch, claude=NO_CREDIT, agy=AGY_OUT)
    ask(cfg)
    assert state(cfg)["value"] is False
    monkeypatch.setattr(watch, "score_jobs", lambda *a, **k: ({}, {}))
    expect, shots = sync_api.expect, os.environ.get("CLOUD_SHOTS")  # CLOUD_SHOTS: a folder, to look while building

    def look(name):
        for scheme in ("light", "dark") if shots else ():
            page.emulate_media(color_scheme=scheme, reduced_motion="reduce")
            page.screenshot(path=f"{shots}/{name}-{scheme}.png")

    base = page.url.split("#")[0]
    page.goto(base + "#settings/ai")
    page.reload()
    out = page.locator(".cloud-panel", has_text="Cloud credits are out")
    expect(out.first).to_be_visible(timeout=10000)
    out.first.scroll_into_view_if_needed()
    look("settings")
    page.goto(base + "#today")
    page.reload()
    page.wait_for_load_state("networkidle")
    page.locator(".chat-fab").click()
    expect(page.locator(".chat-pop .cloud-panel")).to_contain_text("Next daily check")
    look("pip")
    page.reload()
    page.wait_for_load_state("networkidle")
    look("today")

    Fakes(monkeypatch)  # credit bought
    page.locator(".cloud-go").first.click()
    dialog = page.get_by_role("dialog", name="Cloud models")
    expect(dialog).to_contain_text("back: it answered", timeout=15000)
    look("dialog")
    dialog.get_by_role("button", name="Rescore").click()
    expect(dialog).to_contain_text("to be made again")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    assert state(cfg)["value"] is True and page.errors == []
