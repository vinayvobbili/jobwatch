"""Applications, Rejected, "Rejected without an interview" with Table selected used to draw cards: a furthest stage
under Rejected ignored the Cards/Table switch. The table shows there too, with each application's fit score, resume
score and keyword pass as sortable columns, a dash that says why for a missing one, and a keyword check on a press.
The applications are made up (scripts/demo/seed.py's rejections). Skipped where Playwright or its browser isn't
installed. With JOBWATCH_SHOTS=<folder> the table is saved there."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import importlib.util
from pathlib import Path

import pytest

from jobwatch import appscores, config
from jobwatch.store import Store

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)
from .test_loading_screen_browser import snap

expect = sync_api.expect
spec = importlib.util.spec_from_file_location("demo_seed", Path(__file__).parents[1] / "scripts/demo/seed.py")
seed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed)


@pytest.fixture
def rejected(watchlist):
    cv = watchlist.parent / "cv.txt"
    cv.write_text(seed.RESUME)
    config.save(watchlist, {"resume": str(cv)})
    cfg = config.load(watchlist)
    s = Store(cfg.state)
    seed.rejections(cfg, s)
    s.close()
    return watchlist


def column(page, name):
    heads = [t.strip(" ↑↓").lower() for t in page.locator("table.apps thead th").all_text_contents()]
    return page.locator(f"table.apps tbody tr td:nth-child({heads.index(name.lower()) + 1})")


def test_rejected_without_an_interview_takes_the_table_with_its_scores(rejected, page):
    page.set_viewport_size({"width": 2000, "height": 1100})
    page.evaluate("() => { remember('apps.view', 'table'); remember('apps.place', 'closed/rejected/none'); }")
    page.goto(page.url.split("#")[0] + "#applied/closed/rejected/none")
    page.reload()
    rows = page.locator("table.apps tbody tr")
    expect(rows).to_have_count(len(seed.REJECTIONS), timeout=15000)
    expect(page.locator(".card.app")).to_have_count(0)
    # the latest rejection first until a column is picked
    expect(page.locator("table.apps th[aria-sort=descending]")).to_contain_text("Rejected")
    expect(page.locator(".app-sum")).to_contain_text("Median resume score 61 · 2 lack it")
    expect(page.locator(".app-sum")).to_contain_text("Median keywords found 60% · 4 lack it")
    # best resume score first; the ones with none stay last either way round, each saying why
    sort = page.locator("table.apps th button.sort", has_text="Resume")
    sort.click()
    first = column(page, "Resume").all_inner_texts()
    assert first[:4] == ["74", "66", "56", "41"] and all(t.startswith("–") for t in first[4:])
    sort.click()
    assert column(page, "Resume").all_inner_texts()[:4] == ["41", "56", "66", "74"]
    soylent = page.locator("table.apps tbody tr", has_text="Soylent")  # keeps no resume; Vandelay's is kept, not scored
    expect(soylent.locator("td:nth-child(5) .tn.none")).to_have_attribute("title", appscores_why())
    snap(page, "rejected-table")
    # the head row stays under the nav while the page scrolls
    page.set_viewport_size({"width": 2000, "height": 500})
    page.evaluate("""() => { document.body.style.paddingBottom = '2000px';
      const top = document.querySelector('.apps-wrap').getBoundingClientRect().top + scrollY + 60;
      scrollTo({ top, behavior: 'instant' }); }""")
    # (waited for: the list is still rising into place right after a redraw)
    page.wait_for_function("""() => Math.abs(document.querySelector('.apps-wrap th').getBoundingClientRect().top
      - document.querySelector('header').getBoundingClientRect().bottom) <= 1""", timeout=5000)
    page.evaluate("() => scrollTo({ top: 0, behavior: 'instant' })")
    # the keyword pass is worked out only when asked, and the summary counts it
    page.get_by_role("button", name="Check keywords for 3").click()
    expect(page.locator(".app-sum")).to_contain_text("· 1 lack it", timeout=15000)
    checked = page.locator("table.apps tbody tr", has_text="Vandelay").locator("button.tn[data-atsb]")
    expect(checked).to_contain_text(" of ")
    assert not page.errors


def appscores_why():
    return "Not scored: no resume built for this job is kept, and the resume score reads one."


def test_coverage_counts_what_the_rejected_ones_have(rejected):
    cfg = config.load(rejected)
    s = Store(cfg.state)
    rows = [r for r in s.applications() if r[1]["status"] == "rejected"]
    said = "\n".join(appscores.coverage(cfg, s, rows))
    s.close()
    assert "Resume score: 4 have one, median 61; 2 lack one" in said
    assert "Keyword pass: 2 have one, median 60%; 4 lack one (3 can be worked out now)" in said
    assert "Days to rejection: recorded for 6" in said
