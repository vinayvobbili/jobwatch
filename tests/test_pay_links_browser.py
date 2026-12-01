"""The pay chips are links to where their figures can be checked, in a real browser: on a Today card and in the Details
dialog the Posted chip is the posting's own link; a job with posted pay shows only Posted, Recruiter and Ask (posted
pay hides the estimates: Levels, LCA, Glassdoor); one without shows the Levels chip (the Levels.fyi page jobwatch
stored and read) and the Glassdoor chip (a Glassdoor search); Recruiter is a plain chip (from your notes); no chip is
ever an empty or "#" link,
a click on a chip's link stays out of the card, and drawing the links sends nothing to any outside site. The pages are
made up (tests/fixtures/levels) and no outside site is reached. Skipped where Playwright or its browser isn't
installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import pytest

from jobwatch import config
from jobwatch.store import Store

from .conftest import set_posted_pay
from .test_browser import browser, jobs, page, sync_api, watchlist  # noqa: F401 (fixtures)
from .test_levels import SE
from .test_levels import page as levels_page

ACME = "greenhouse:acme:101"
POSTING = "https://job-boards.greenhouse.io/acme/jobs/101"
LEVELS_PAGE = SE.format("acme")  # the page behind the Levels chip; the store keeps what it read at this address + .md


@pytest.fixture
def paid(jobs, watchlist):
    """Acme's job with Levels.fyi lookups on and its two pages already stored (so nothing is fetched), and a Glassdoor
    figure and a recruiter's base typed in."""
    watchlist.write_text(watchlist.read_text() + "pay: {levels: true, years: 20}\n")
    store = Store(config.load(watchlist).state)
    store.save_pay_page(LEVELS_PAGE + ".md", levels_page("acme-software-engineer"))
    store.save_pay_page(LEVELS_PAGE + "/levels/a3.md", levels_page("acme-software-engineer-a3"))
    store.set_comp(ACME, glassdoor="170-210K", base="165-195K")
    store.close()


@pytest.fixture
def quiet(page):
    """Any request the page makes to a site other than the jobwatch server is recorded and refused."""
    page.outside = []

    def refuse(route):
        page.outside.append(route.request.url)
        route.abort()
    page.route(lambda url: not url.startswith("http://127.0.0.1"), refuse)
    return page


def show(page, tab="today"):
    page.goto(page.url.split("#")[0] + "#" + tab)
    page.reload()
    page.wait_for_load_state("networkidle")


@pytest.fixture
def estimated(paid, watchlist):
    """The same job with no posted pay (the posting's pay went away): the estimates, Levels and Glassdoor, show."""
    set_posted_pay(watchlist, ACME)


def acme_card(page, chip="levels"):
    card = page.locator(".card.job", has=page.locator("b.co", has_text="Acme")).first
    sync_api.expect(card).to_be_visible()
    sync_api.expect(card.locator(f".psrcs a.psrc[data-src={chip}]")).to_be_visible(timeout=15000)
    return card


def check_posted_only(chips):
    """A job with posted pay: the Posted link, the recruiter's chip and nothing else; the estimates (Levels, LCA,
    Glassdoor) are not there, not even as dashed placeholders."""
    by = {a.get_attribute("data-src"): a for a in chips.locator("a.psrc").all()}
    assert set(by) == {"posted"}
    a = by["posted"]
    assert a.get_attribute("href") == POSTING and a.locator("svg.ico").count() == 1
    assert a.get_attribute("title") == "Open the posting to verify: the posting's own range"
    assert a.get_attribute("target") == "_blank" and a.get_attribute("rel") == "noopener noreferrer"
    sync_api.expect(chips.locator(".psrc-recruiter")).to_have_count(1)
    for gone in ("levels", "lca", "glassdoor", "none", "est"):
        assert chips.locator(f".psrc-{gone}").count() == 0, gone
    assert chips.locator(".psrc").count() == 3  # Posted, Recruiter, Ask
    assert chips.locator('a[href=""], a[href="#"], a:not([href])').count() == 0


def check_links(chips, editable=False):
    by = {a.get_attribute("data-src"): a for a in chips.locator("a.psrc").all()}
    assert set(by) == {"levels", "glassdoor"}  # the posting lists no pay: no Posted link, its dashed chip says so
    for src, a in by.items():
        assert a.get_attribute("target") == "_blank" and a.get_attribute("rel") == "noopener noreferrer", src
        assert a.get_attribute("title").startswith("Open "), src
        assert a.locator("svg.ico").count() == 1, src  # the external-link icon
    sync_api.expect(chips.locator(".psrc-none", has_text="Posted")).to_have_count(1)
    assert by["levels"].get_attribute("href") == LEVELS_PAGE  # the page it was read from, not a site-wide link
    assert by["levels"].get_attribute("title").startswith("Open Levels.fyi to verify: A3 median $160K base")
    assert by["glassdoor"].get_attribute("href").startswith(
        "https://www.glassdoor.com/Search/results.htm?keyword=Acme%20Senior%20Software%20Engineer")
    assert "Glassdoor salary search" in by["glassdoor"].get_attribute("title")
    # from your notes: a plain chip with the words on hover, never a link (in the Details dialog a button that opens the
    # Pay details form: tests/test_pay_details_dialog_browser.py)
    recruiter = chips.locator(".psrc-recruiter")
    sync_api.expect(recruiter).to_have_count(1)
    assert recruiter.evaluate("e => e.tagName") == ("BUTTON" if editable else "SPAN")
    assert recruiter.get_attribute("title").startswith("From your notes")
    assert chips.locator('a[href=""], a[href="#"], a:not([href])').count() == 0  # never an empty or "#" link


def test_a_job_with_posted_pay_shows_only_posted_recruiter_and_ask_on_its_card_and_in_details(paid, quiet):
    """Acme's job lists its pay: no Levels, LCA or Glassdoor chip (or dashed placeholder) on the card or in the
    Details dialog, and no working for them under the chips; the Posted link is the one figure."""
    show(quiet)
    card = acme_card(quiet, "posted")
    check_posted_only(card.locator(".psrcs"))
    card.get_by_role("button", name="Details", exact=True).click()
    dialog = quiet.locator("#dialog")
    sync_api.expect(dialog.locator(".psrcs a.psrc[data-src=posted]")).to_be_visible(timeout=15000)
    check_posted_only(dialog.locator(".psrcs"))
    quiet.wait_for_timeout(500)  # the Levels lookup has had its moment: still nothing under the chips
    assert dialog.locator("[data-paywhy] summary").count() == 0
    sync_api.expect(dialog.locator(".paysrcs")).to_have_count(0)  # no working view, so no sources line either
    assert quiet.errors == []


def test_the_chips_on_a_today_card_are_links_to_their_sources(estimated, quiet):
    show(quiet)
    check_links(acme_card(quiet).locator(".psrcs"))
    assert quiet.errors == []


def test_the_details_dialog_has_the_same_links_and_a_sources_line(estimated, quiet):
    show(quiet)
    acme_card(quiet).get_by_role("button", name="Details", exact=True).click()
    dialog = quiet.locator("#dialog")
    sync_api.expect(dialog.locator(".psrcs a.psrc[data-src=levels]")).to_be_visible(timeout=15000)
    check_links(dialog.locator(".psrcs"), editable=True)
    sources = dialog.locator(".paysrcs")
    sync_api.expect(sources).to_contain_text("Sources:")
    assert sources.locator("a").first.get_attribute("href") == LEVELS_PAGE
    assert quiet.errors == []


def test_a_click_on_a_chip_link_stays_out_of_the_card_and_nothing_goes_out_when_links_are_drawn(paid, quiet):
    show(quiet)
    card = acme_card(quiet, "posted")
    for a in card.locator("a.psrc").all():  # stop the new tab: the test never visits an outside site
        a.evaluate("e => e.addEventListener('click', ev => ev.preventDefault())")
    card.locator("a.psrc[data-src=posted]").click()
    assert quiet.locator("#overlay").evaluate("e => getComputedStyle(e).display") == "none"  # no Details dialog
    assert quiet.outside == []  # drawing the links, and clicking one here, reached no outside site
    assert quiet.errors == []


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_a_linked_chip_underlines_on_hover_in_both_themes(estimated, quiet, theme, tmp_path):
    """The chip keeps its look and shows it is a link on hover; set JOBWATCH_SHOTS=<folder> to also save a picture of
    the chips in each theme there."""
    import os
    show(quiet)
    quiet.evaluate("t => document.documentElement.dataset.theme = t", theme)
    chips = acme_card(quiet).locator(".psrcs")
    link, plain = chips.locator("a.psrc[data-src=levels]"), chips.locator(".psrc-recruiter")
    assert link.evaluate("e => getComputedStyle(e).textDecorationLine") == "none"
    assert link.evaluate("e => getComputedStyle(e).cursor") == "pointer"
    assert plain.evaluate("e => getComputedStyle(e).cursor") != "pointer"
    link.hover()
    assert link.evaluate("e => getComputedStyle(e).textDecorationLine") == "underline"
    if shots := os.environ.get("JOBWATCH_SHOTS"):
        os.makedirs(shots, exist_ok=True)
        quiet.locator(".card.job", has=quiet.locator("b.co", has_text="Acme")).first.screenshot(
            path=os.path.join(shots, f"pay-links-{theme}.png"))


def test_a_job_added_by_hand_has_a_plain_posted_chip_with_no_link(watchlist, quiet):
    store = Store(config.load(watchlist).state)
    store.add("Initech", "Field Engineer", status="queued", description="Annual Salary: $150,000 - $190,000")
    store.close()
    show(quiet, "queue")
    chips = quiet.locator(".card.job", has=quiet.locator("b.co", has_text="Initech")).first.locator(".psrcs")
    sync_api.expect(chips.locator(".psrc-posted")).to_have_count(1, timeout=15000)
    assert chips.locator(".psrc-posted").evaluate("e => e.tagName") == "SPAN"
    assert chips.locator("a").count() == 0  # nothing known to link to: no link, not even an empty one
    assert quiet.outside == [] and quiet.errors == []


@pytest.fixture
def filed(jobs, watchlist, tmp_path):
    """A made-up H-1B cache next to the state file (Acme Corp's senior software engineer filings in Austin, from a
    FY2026 Q2 file), built through lca.update() with the DOL's page and download faked."""
    pytest.importorskip("openpyxl")
    from .test_lca import update_from, workbook
    update_from(tmp_path / "lca.db", workbook(tmp_path / "source.xlsx"), pause=0.0)


@pytest.fixture
def filed_unposted(filed, watchlist):
    """The H-1B cache, and Acme's job with no posted pay: the LCA chip is an estimate, and shows."""
    set_posted_pay(watchlist, ACME)


def test_no_lca_chip_for_posted_pay_and_it_returns_when_the_posted_pay_goes(filed, quiet, watchlist):
    """Acme's job lists its pay, so the H-1B filings the cache holds for it show nowhere: not on the card, not in
    Details, no working. With the posted pay removed (and the page reloaded) the LCA chip and its working are back."""
    show(quiet)
    card = acme_card(quiet, "posted")
    quiet.wait_for_timeout(500)
    assert card.locator(".psrc-lca").count() == 0
    card.get_by_role("button", name="Details", exact=True).click()
    dialog = quiet.locator("#dialog")
    sync_api.expect(dialog.locator(".psrcs a.psrc[data-src=posted]")).to_be_visible(timeout=15000)
    quiet.wait_for_timeout(500)
    assert dialog.locator(".psrc-lca").count() == 0 and dialog.locator("[data-paywhy] summary").count() == 0
    assert "H-1B" not in dialog.locator(".psrcs").inner_text() and "LCA" not in dialog.locator(".psrcs").inner_text()
    quiet.keyboard.press("Escape")
    set_posted_pay(watchlist, ACME)
    show(quiet)
    card = acme_card_with(quiet, "lca")
    sync_api.expect(card.locator(".psrc-none", has_text="Posted")).to_have_count(1)
    card.get_by_role("button", name="Details", exact=True).click()
    sync_api.expect(quiet.locator("#dialog [data-paywhy] summary")).to_have_count(1, timeout=15000)
    assert quiet.errors == []


def test_the_lca_chip_opens_the_filings_page_and_says_it_is_third_party_with_the_dol_file_in_the_working(
        filed_unposted, quiet):
    from jobwatch import lca

    from .test_lca import FY26
    show(quiet)
    card = acme_card_with(quiet, "lca")
    chip = card.locator(".psrcs a.psrc[data-src=lca]")
    want = lca.search_url("Acme Corp", "Senior Software Engineer")
    assert chip.get_attribute("href") == want and want.startswith("https://h1bdata.info/index.php?em=Acme+Corp&job=")
    tip = chip.get_attribute("title")
    assert tip.startswith("Open h1bdata.info, a third-party site that republishes the DOL's data (not the DOL)")
    assert "the figure itself comes from U.S. DOL LCA disclosure data FY2026 Q2" in tip
    assert "too large for a browser to open" in tip and ".xlsx" not in tip
    assert "I-200-00004" in tip  # each example by case number, to find in the file
    assert chip.get_attribute("target") == "_blank" and chip.get_attribute("rel") == "noopener noreferrer"
    card.get_by_role("button", name="Details", exact=True).click()
    dialog = quiet.locator("#dialog")
    sync_api.expect(dialog.locator(".psrcs a.psrc[data-src=lca]")).to_be_visible(timeout=15000)
    dialog.locator("[data-paywhy] summary").click()
    cases = dialog.locator("[data-paywhy] [data-case]")
    sync_api.expect(cases).to_have_count(3)
    assert cases.first.get_attribute("data-case") == "I-200-00004"
    assert "Acme Corp · Senior Software Engineer · Austin TX · $166,400" in cases.first.inner_text()
    hrefs = [a.get_attribute("href") for a in dialog.locator("[data-paywhy] a").all()]
    assert want in hrefs and "https://h1bdata.info/details.php?id=I-200-00004" in hrefs
    # the DOL's file is only a labelled download (100 MB+ of Excel: no browser opens it), never a source link
    download = dialog.locator("[data-paywhy] a[download]")
    assert [a.get_attribute("href") for a in download.all()] == [FY26]
    assert "FY2026 Q2 ↓ (Excel, 100 MB+)" in download.first.inner_text()
    assert "Download the DOL file" in dialog.locator("[data-paywhy]").inner_text()
    assert chip.get_attribute("href") != FY26 and not chip.get_attribute("href").endswith(".xlsx")
    assert dialog.locator("[data-paywhy] button.casecopy").count() == 3
    assert quiet.outside == [] and quiet.errors == []  # drawing every link, third-party ones too, sent nothing


def acme_card_with(page, key):
    card = page.locator(".card.job", has=page.locator("b.co", has_text="Acme")).first
    sync_api.expect(card).to_be_visible()
    sync_api.expect(card.locator(f".psrcs a.psrc[data-src={key}]")).to_be_visible(timeout=15000)
    return card


def test_a_cache_from_before_files_were_kept_links_nowhere_to_the_dols_page_of_every_file(
        filed_unposted, quiet, tmp_path):
    """The DOL's performance page lists every year's files for every employer and shows no figure: with no file
    address known, the working says where the figure comes from in words, and no link on the page goes to it."""
    from .test_lca import forget_files
    forget_files(tmp_path / "lca.db")
    show(quiet)
    card = acme_card_with(quiet, "lca")
    card.get_by_role("button", name="Details", exact=True).click()
    dialog = quiet.locator("#dialog")
    sync_api.expect(dialog.locator(".psrcs a.psrc[data-src=lca]")).to_be_visible(timeout=15000)
    dialog.locator("[data-paywhy] summary").click()
    working = dialog.locator("[data-paywhy]").inner_text()
    assert "Source: U.S. DOL LCA disclosure data" in working and "no single page shows it" in working
    assert "Source file" not in working and "Download the DOL file" not in working
    hrefs = quiet.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
    assert hrefs and not [h for h in hrefs if "foreign-labor/performance" in h]
    assert quiet.outside == [] and quiet.errors == []


@pytest.fixture
def market_filed(jobs, watchlist, tmp_path):
    """Acme's job with no posted pay and a home state, and a cache where only other employers (Umbrella, Globex)
    filed for its title there: the LCA figure is the market's, not Acme's."""
    pytest.importorskip("openpyxl")
    import yaml

    from .test_lca import filing, update_from, workbook
    rows = [filing(n, "Umbrella Corp" if n % 2 else "Globex Systems", "Senior Software Engineer", "Austin", "TX",
                   150_000 + 5_000 * n) for n in range(1, 6)]
    update_from(tmp_path / "lca.db", workbook(tmp_path / "source.xlsx", rows=rows), pause=0.0)
    cfg = yaml.safe_load(watchlist.read_text())
    cfg["filters"]["home_state"] = "TX"
    watchlist.write_text(yaml.safe_dump(cfg))
    set_posted_pay(watchlist, ACME)


def test_a_market_lca_chip_says_all_employers_and_its_hover_says_none_were_acmes(market_filed, quiet):
    """No filings by the employer: the chip reads "LCA $…, all employers" (not "mkt"), its hover says so in plain
    words, and Details says the same in the working."""
    from jobwatch import lca
    show(quiet)
    card = acme_card_with(quiet, "lca")
    chip = card.locator(".psrcs a.psrc[data-src=lca]")
    assert chip.inner_text().strip().startswith("LCA") and ", all employers" in chip.inner_text()
    assert "mkt" not in chip.inner_text()
    assert chip.get_attribute("title").startswith(lca.MARKET_NOTE)
    card.get_by_role("button", name="Details", exact=True).click()
    dialog = quiet.locator("#dialog")
    sync_api.expect(dialog.locator(".psrcs a.psrc[data-src=lca]")).to_be_visible(timeout=15000)
    assert ", all employers" in dialog.locator(".psrcs a.psrc[data-src=lca]").inner_text()
    dialog.locator("[data-paywhy] summary").click()
    working = dialog.locator("[data-paywhy]").inner_text()
    assert lca.MARKET_NOTE in working and "none by this employer" in working
    assert quiet.outside == [] and quiet.errors == []
