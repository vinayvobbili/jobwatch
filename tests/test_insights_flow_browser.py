"""Insights' flow card (insights-flow.js) on made-up applications (scripts/demo/seed.py's Insights months): every step
and branch is drawn, hovering one says its count and share, clicking it lists the applications behind it, and with
reduced motion the dots stand still. Skipped where Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import importlib.util
from pathlib import Path

import pytest

from jobwatch import config, insights, insightsflow
from jobwatch.store import Store

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)

expect = sync_api.expect
spec = importlib.util.spec_from_file_location("demo_seed", Path(__file__).parents[1] / "scripts/demo/seed.py")
seed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed)


@pytest.fixture
def applied(watchlist):
    cv = watchlist.parent / "cv.txt"
    cv.write_text(seed.RESUME)
    config.save(watchlist, {"resume": str(cv)})
    cfg = config.load(watchlist)
    s = Store(cfg.state)
    seed.insights_demo(cfg, s, n=30)
    flow = insightsflow.flow(insights.rows(cfg, s))
    s.close()
    return flow


def test_the_flow_draws_each_branch_says_its_share_and_opens_the_ones_behind_it(applied, page):
    page.emulate_media(reduced_motion="reduce")
    page.set_viewport_size({"width": 1600, "height": 1000})
    page.goto(page.url.split("#")[0] + "#insights")
    nodes = page.locator(".ins-top .ins-flow .sk-node")
    expect(nodes).to_have_count(len(applied["nodes"]), timeout=15000)
    expect(page.locator(".ins-top .ins-flow .sk-link")).to_have_count(len(applied["links"]))
    screen = next(n for n in applied["nodes"] if n["id"] == "screen")
    node = page.locator(".ins-top .sk-node[aria-label^='Reached a person:']")
    node.hover()
    expect(page.locator(".ins-top .ins-flow-tip")).to_contain_text(f"Reached a person: {screen['n']} · ")
    expect(page.locator(".ins-top .ins-flow-tip")).to_contain_text("% of Applied")
    # it names the applications behind the step (the newest few, company and role), and stays inside the card
    tip = page.locator(".ins-top .ins-flow-tip")
    expect(tip.locator(".ins-tip-list li")).to_have_count(min(screen["n"], insightsflow.NAMES))
    expect(tip.locator(".ins-tip-co").first).not_to_be_empty()
    inside = tip.evaluate("t => { const a = t.getBoundingClientRect(), b = t.parentElement.getBoundingClientRect();"
                          " return a.left >= b.left && a.right <= b.right && a.top >= b.top - 1 &&"
                          " a.bottom <= b.bottom + 1; }")
    assert inside
    # reduced motion: the dots are there, and stay where they are
    dots = page.locator(".ins-top .ins-flow .sk-dot")
    assert dots.count() > 0
    before = dots.evaluate_all("ds => ds.map(d => d.getAttribute('cx'))")
    page.wait_for_timeout(300)
    assert dots.evaluate_all("ds => ds.map(d => d.getAttribute('cx'))") == before
    node.click()
    expect(page.locator(".ins-shade .rk-title")).to_contain_text(f"{screen['n']} application")
    page.keyboard.press("Escape")
    # "Where jobs went": every job on file as a flow; a stage names its newest jobs; the zoom starts at the scored ones
    jobs = page.locator(".ins-jobs")
    expect(jobs.locator(".sk-node").first).to_be_visible(timeout=15000)
    jobs.locator(".sk-node[aria-label^='Applied:']").hover()
    expect(jobs.locator(".ins-flow-tip .ins-tip-list li").first).to_be_visible()
    full = jobs.locator(".sk-node").count()
    jobs.get_by_role("button", name="Zoom into scored and later").click()
    expect(jobs.locator(".sk-node[aria-label^='Scored:']")).to_have_count(1)
    assert jobs.locator(".sk-node").count() < full
    jobs.locator(".sk-node[aria-label^='Applied:']").click()
    expect(page.locator(".ins-shade .rk-title")).to_contain_text("Applied")
    assert page.errors == []
