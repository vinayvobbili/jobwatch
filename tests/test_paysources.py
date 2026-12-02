"""One job's pay as labelled sources (paysources.py). Every figure here is made up."""

import json
from pathlib import Path

import pytest

from jobwatch import cli, config, lca, levels, paysources, report
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.web import App

EST = levels.Estimate(company="Initech", family="Software Engineer", level="L5", total=300_000, base=170_000,
                      ask=180_000, where="US-wide", url="https://example.com/levels", why=[])
FILINGS = lca.Estimate(company="Initech", title="Senior Software Engineer", where="Boulder, CO", count=14,
                       median=165_000, p25=150_000, p75=180_000, levels={}, examples=[], why=[])


def job(low=150_000, high=196_000):
    return Job(source="greenhouse", company="initech", id="1", title="Senior Software Engineer", url="u",
               company_name="Initech", locations=["Boulder, CO"], salary_min=low, salary_max=high, currency="USD")


def by_key(items):
    return {s["key"]: s for s in items}


def test_sources_come_in_one_fixed_order_each_with_a_label():
    """The estimates (Levels, LCA, Glassdoor) are for a job with no posted pay."""
    got = paysources.sources(job(None, None), result=EST, levels_on=True, est=FILINGS, lca_cached=True)
    assert [(s["key"], s["label"]) for s in got] == [
        ("posted", "Posted"), ("levels", "Levels"), ("lca", "LCA"), ("recruiter", "Recruiter"),
        ("glassdoor", "Glassdoor"), ("ask", "Ask")]
    s = by_key(got)
    assert not s["posted"]["value"]
    assert s["levels"]["value"] == "$170K base" and s["levels"]["amount"] == 170_000
    assert s["lca"]["value"] == "$165K median (14 filings)"
    assert s["ask"]["value"] == "$180K"
    assert all(s[k]["reason"] is None for k in ("levels", "lca", "ask"))


@pytest.mark.parametrize("low, high", [(150_000, 196_000), (150_000, None), (300_000, 300_000)])
def test_posted_pay_hides_the_estimates_but_keeps_recruiter_and_ask(low, high):
    """Posted pay (a range, a figure, or one end of it) leaves Posted, Recruiter and Ask: no Levels, LCA or
    Glassdoor chip, not even their dashed placeholders, whatever the estimates would have said."""
    comp = {"base": "165-195K", "asked": "210K", "glassdoor": "170-210K"}
    for kw in ({"result": EST, "levels_on": True, "est": FILINGS, "lca_cached": True}, {"levels_on": True},
               {"result": levels.REFUSED, "levels_on": True}, {}):
        got = paysources.sources(job(low, high), comp=comp, **kw)
        assert [s["key"] for s in got] == ["posted", "recruiter", "ask"]
        s = by_key(got)
        assert s["posted"]["value"] and s["recruiter"]["value"] == "base 165-195K"
        assert s["ask"]["value"] == "210K"
        assert list(paysources.as_dict(got)) == ["posted", "recruiter", "ask"]
        assert "LCA" not in paysources.line(got) and "Levels" not in paysources.line(got)
    empty = paysources.sources(job(low, high), result=EST, levels_on=True, est=FILINGS, lca_cached=True)
    assert [(s["key"], s["blank"]) for s in empty] == [("posted", None), ("recruiter", "none"), ("ask", None)]


def test_removing_the_posted_pay_brings_the_estimates_back():
    kept = {"result": EST, "levels_on": True, "est": FILINGS, "lca_cached": True, "comp": {"glassdoor": "170-210K"}}
    posted = job()
    assert [s["key"] for s in paysources.sources(posted, **kept)] == ["posted", "recruiter", "ask"]
    posted.salary_min = posted.salary_max = None  # the posting's pay went away
    got = by_key(paysources.sources(posted, **kept))
    assert list(got) == ["posted", "levels", "lca", "recruiter", "glassdoor", "ask"]
    assert got["lca"]["value"] == "$165K median (14 filings)" and got["glassdoor"]["value"] == "170-210K"


def test_other_employers_filings_say_they_are_not_this_employers_pay():
    market = lca.Estimate(**{**FILINGS.__dict__, "where": f"CO, {lca.MARKET}", "count": 40})
    s = by_key(paysources.sources(job(None, None), est=market, lca_cached=True))["lca"]
    assert s["value"] == "$165K median (40 filings, all employers in CO; none by this employer)"
    assert s["short"] == "$165K, all employers"  # not the cryptic "mkt": the chip says whose filings it is
    assert s["tip"].startswith(lca.MARKET_NOTE) and s["detail"].endswith(lca.MARKET_NOTE)
    assert s["tip"].startswith("No H-1B filings found for this employer. This is what other employers pay for this "
                               "title (a market figure, not this company's).")
    assert s["market"] is True  # the page's pay filter doesn't take it as this job's pay
    own = by_key(paysources.sources(job(None, None), est=FILINGS, lca_cached=True))["lca"]
    assert "market" not in own and own["short"] == "$165K med"
    assert "this employer's own filings: 14 certified filings for Initech" in own["tip"]
    assert lca.MARKET_NOTE not in own["tip"] and "all employers" not in own["short"]


def test_levels_without_a_base_shows_the_total():
    total_only = levels.Estimate(**{**EST.__dict__, "base": None, "ask": None})
    s = by_key(paysources.sources(job(None, None), result=total_only, levels_on=True))
    assert s["levels"]["value"] == "$300K total"
    assert (s["ask"]["value"], s["ask"]["reason"]) == (None, "Levels.fyi gives no base for this level")


@pytest.mark.parametrize("result, on, blank, reason", [
    (levels.REFUSED, True, "TBD", "refused today, asks again tomorrow"),
    (levels.PENDING, True, "TBD", "looking it up on Levels.fyi, a few pages at a time"),
    (paysources.LATER, True, "TBD", "not looked up in this list yet; open the job to look it up"),
    (None, True, "none", "no data for this title"),
    (None, False, "off", "turn on with pay.levels: true in the watchlist"),
])
def test_an_empty_levels_says_why(result, on, blank, reason):
    s = by_key(paysources.sources(job(None, None), result=result, levels_on=on))["levels"]
    assert (s["value"], s["blank"]) == (None, blank) and s["reason"].startswith(reason)


def test_every_empty_source_has_a_reason():
    got = paysources.sources(job(None, None), levels_on=True)
    s = by_key(got)
    assert s["posted"]["reason"] == "the posting lists no pay"
    assert "jobwatch lca update" in s["lca"]["reason"]
    assert "jobwatch comp" in s["recruiter"]["reason"]
    assert "never fetches Glassdoor" in s["glassdoor"]["reason"]
    assert s["ask"]["reason"] == "no Levels.fyi figure to work from"
    assert all(x["value"] or x["reason"] for x in got)
    cached = by_key(paysources.sources(job(None, None), lca_cached=True))["lca"]
    assert cached["reason"].startswith("fewer than 3 matching H-1B filings")


def test_recruiter_and_glassdoor_are_only_what_was_entered():
    comp = {"base": "165-195K", "bonus": "10% target", "equity": "", "offered": "180K", "asked": "210K",
            "glassdoor": "170-210K"}
    s = by_key(paysources.sources(job(None, None), comp=comp))
    # the bonus percent is of the offer, which replaces the base
    assert s["recruiter"]["value"] == "base 165-195K, bonus 10% target = about $18K a year, offered 180K"
    assert s["glassdoor"]["value"] == "170-210K"


def test_the_json_has_a_key_per_source_and_the_line_reads_in_one_go():
    items = paysources.sources(job(None, None), result=levels.REFUSED, levels_on=True, est=FILINGS, lca_cached=True)
    assert list(paysources.as_dict(items)) == ["posted", "levels", "lca", "recruiter", "glassdoor", "ask"]
    assert paysources.as_dict(items)["levels"] == {
        "label": "Levels", "value": None, "reason": "refused today, asks again tomorrow", "blank": "TBD"}
    text = paysources.line(items)
    assert " ".join(text.split()).startswith("Pay: Posted none · Levels TBD (refused today, asks again "
                                             "tomorrow) · LCA $165K median (14 filings)")
    assert "· Recruiter none · Glassdoor none ·" in " ".join(text.split())  # hints stay on the page's hover
    assert all(len(row) <= 100 for row in text.splitlines()) and text.splitlines()[1].startswith("     ")


def test_glassdoor_is_kept_next_to_the_recruiters_figures(web, watchlist, capsys):
    cli.main(["-c", str(watchlist), "fetch"])
    cli.main(["-c", str(watchlist), "comp", "101", "--glassdoor", "170-210K", "--base", "165-195K"])
    assert "base 165-195K; glassdoor 170-210K" in capsys.readouterr().out
    store = Store(config.load(watchlist).state)
    key = store.find("101")[0].key
    store.set_comp(key, glassdoor="")  # an empty one clears it, the rest stays
    assert store.comp(key)["glassdoor"] is None and store.comp(key)["base"] == "165-195K"
    with pytest.raises(ValueError, match="unknown compensation field"):
        store.set_comp(key, indeed="1")
    store.close()


def test_show_prints_the_pay_sources_on_one_line(web, watchlist, capsys):
    cli.main(["-c", str(watchlist), "fetch"])
    cli.main(["-c", str(watchlist), "comp", "102", "--glassdoor", "170-210K", "--base", "165-195K"])
    capsys.readouterr()
    cli.main(["-c", str(watchlist), "show", "102"])  # Acme's Account Executive: its posting lists no pay
    out = capsys.readouterr().out
    assert sum(row.startswith("Pay:") for row in out.splitlines()) == 1  # not also the posting's own header
    line = " ".join(out[out.index("Pay: "):].split("\n\n")[0].split())
    assert "Recruiter base 165-195K" in line and "Glassdoor 170-210K" in line
    assert "Levels off (turn on with pay.levels: true in the watchlist) · LCA" in line
    assert "Recruiter base 165-195K" in line and line.endswith("Ask off (needs pay.levels on)")


def test_show_prints_only_posted_recruiter_and_ask_for_a_job_with_posted_pay(web, watchlist, capsys):
    cli.main(["-c", str(watchlist), "fetch"])
    cli.main(["-c", str(watchlist), "comp", "101", "--glassdoor", "170-210K", "--base", "165-195K"])
    capsys.readouterr()
    cli.main(["-c", str(watchlist), "show", "101"])  # Acme's Senior Software Engineer lists its pay
    out = capsys.readouterr().out
    line = " ".join(out[out.index("Pay: "):].split("\n\n")[0].split())
    assert line.startswith("Pay: Posted $180K–") and "·" in line
    assert line.endswith(" · Recruiter base 165-195K · Ask off (needs pay.levels on)")
    assert "H-1B" not in out.split("Pay: ")[1] and "Levels" not in line and "Glassdoor" not in line


def test_the_posted_source_carries_the_posted_top_so_the_page_needs_no_other_field():
    posted = by_key(paysources.sources(job(120_000, 190_000)))["posted"]
    assert (posted["value"], posted["amount"]) == ("$120K–$190K", 190_000)
    assert by_key(paysources.sources(job(120_000, None)))["posted"]["amount"] == 120_000
    assert by_key(paysources.sources(job(None, None)))["posted"]["amount"] is None


def test_what_you_asked_a_recruiter_for_is_the_ask_chip():
    comp = {"base": "210K", "bonus": "20% target", "equity": "40K (vesting not yet asked)", "asked": "240K"}
    s = by_key(paysources.sources(job(), comp=comp, result=EST, levels_on=True))
    assert s["recruiter"]["value"] == ("base 210K, bonus 20% target = about $42K a year, equity 40K (vesting not yet "
                                       "asked) = not valued (vesting unclear)")
    assert s["ask"]["value"] == "240K"  # not Levels.fyi's $180K suggestion
    assert "You asked for 240K" in s["ask"]["detail"]
    s = by_key(paysources.sources(job(), comp={"base": "210K"}, result=EST, levels_on=True))
    assert s["ask"]["value"] == "$180K"  # nothing asked: the suggestion stays


def test_the_job_dialog_has_the_posted_top_and_what_a_recruiter_said(watchlist, web, capsys):
    cli.main(["-c", str(watchlist), "fetch"])
    cli.main(["-c", str(watchlist), "comp", "aaaa-1111", "--base", "210K", "--asked", "240K"])
    capsys.readouterr()
    got = App(watchlist).get_job({"key": ["lever:globex:aaaa-1111"]})  # the Details dialog's payload
    assert got["salary_max"] == 210_000 and got["pay_per"] is None
    s = by_key(got["pay_sources"])
    assert s["posted"]["amount"] == 210_000
    assert s["recruiter"]["value"] == "base 210K" and s["ask"]["value"] == "240K"


# -- links: each source points to where its figure can be checked (or nowhere), see paysources.py

def linked_job(posted=False, **kw):
    """A job with no posted pay (the estimates show) unless `posted`."""
    return Job(source="greenhouse", company="initech", id="1", title="Senior Software Engineer",
               url=kw.pop("url", "https://boards.example.com/initech/jobs/1"), company_name="Initech",
               locations=["Boulder, CO"], salary_min=150_000 if posted else None,
               salary_max=196_000 if posted else None, currency="USD")


def test_the_posted_chip_links_to_the_posting():
    s = by_key(paysources.sources(linked_job(posted=True)))
    assert s["posted"]["href"] == "https://boards.example.com/initech/jobs/1"
    assert s["posted"]["tip"] == "Open the posting to verify: the posting's own range"


def test_each_source_links_to_where_its_figure_can_be_checked():
    comp = {"base": "165-195K", "asked": "210K", "glassdoor": "170-210K"}
    s = by_key(paysources.sources(linked_job(), comp=comp, result=EST, levels_on=True, est=FILINGS, lca_cached=True))
    assert s["levels"]["href"] == "https://example.com/levels"  # the page the estimate was read from
    assert s["levels"]["tip"].startswith("Open Levels.fyi to verify: L5 median $170K base for Software Engineer")
    assert "href" not in s["lca"]  # no search and no file known: a plain chip, never the DOL's page of every file
    assert s["lca"]["tip"] == ("this employer's own filings: 14 certified filings for Initech (Boulder, CO); base pay "
                               "only, not total compensation; from U.S. DOL LCA disclosure data: no single page "
                               "shows it")
    assert s["glassdoor"]["href"] == ("https://www.glassdoor.com/Search/results.htm"
                                      "?keyword=Initech%20Senior%20Software%20Engineer%20salary")
    assert "Glassdoor salary search for Initech, Senior Software Engineer" in s["glassdoor"]["tip"]
    assert "170-210K" in s["glassdoor"]["tip"]


def test_what_comes_from_your_notes_is_never_a_link():
    comp = {"base": "165-195K", "offered": "180K", "asked": "210K"}
    s = by_key(paysources.sources(linked_job(), comp=comp, result=EST, levels_on=True))
    for key in ("recruiter", "ask"):
        assert "href" not in s[key]
    assert s["recruiter"]["tip"] == "From your notes: base 165-195K, offered 180K"
    assert s["ask"]["tip"].startswith("From your notes: you asked for 210K")
    suggested = by_key(paysources.sources(linked_job(), result=EST, levels_on=True))["ask"]
    assert "href" not in suggested  # Levels.fyi's suggestion is jobwatch's arithmetic, not a page to open


def test_the_recruiter_chip_follows_a_bonus_equity_and_sign_on_with_what_they_come_to_by_the_year():
    comp = {"base": "150K", "bonus": "10% target", "equity": "$80K RSUs over 4 years", "signon": "12K"}
    chip = by_key(paysources.sources(linked_job(), comp=comp, result=EST, levels_on=True))["recruiter"]
    assert chip["value"] == ("base 150K, bonus 10% target = about $15K a year, equity $80K RSUs over 4 years "
                             "= about $20K a year, sign-on 12K (one-time)")
    assert chip["tip"].endswith("; total a year $185K (base + bonus + equity)")  # the sign-on is not in it
    comp = {"base": "180K", "equity": "4000 RSU"}
    chip = by_key(paysources.sources(linked_job(), comp=comp, result=EST, levels_on=True))["recruiter"]
    assert chip["value"] == "base 180K, equity 4000 RSU = not valued (no share price)"
    assert "total a year" not in chip["tip"]


def test_the_lca_tip_names_the_filing_count_and_years_and_says_when_it_is_other_employers():
    years = lca.Estimate(**{**FILINGS.__dict__, "count": 1, "years": (2025, 2026)})
    tip = by_key(paysources.sources(linked_job(), est=years, lca_cached=True))["lca"]["tip"]
    assert "this employer's own filings: 1 certified filing, starting 2025–2026 for Initech" in tip
    one_year = lca.Estimate(**{**FILINGS.__dict__, "years": (2025, 2025)})
    assert "14 certified filings, starting 2025 for" in by_key(
        paysources.sources(linked_job(), est=one_year, lca_cached=True))["lca"]["tip"]
    market = lca.Estimate(**{**FILINGS.__dict__, "where": f"CO, {lca.MARKET}", "count": 40})
    s = by_key(paysources.sources(linked_job(), est=market, lca_cached=True))["lca"]
    assert s["tip"].startswith(lca.MARKET_NOTE) and "40 certified filings by other employers in CO" in s["tip"]
    assert "href" not in s and s["tip"].endswith("no single page shows it")  # no one employer to search, no file known


FILE26 = "https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2026_Q4.xlsx"
FILE25 = "https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2025_Q4.xlsx"
CASES = [{"case": f"I-200-26044-63914{n}", "employer": "Initech Inc", "title": "Senior Software Engineer",
          "city": "Boulder", "state": "CO", "wage": 160_000 + n, "level": "II", "year": 2026, "file": "FY2026 Q4",
          "case_url": f"https://h1bdata.info/details.php?id=I-200-26044-63914{n}"} for n in range(3)]


def filed(**kw):
    both = [{"fy": 2026, "quarter": 4, "label": "FY2026 Q4", "url": FILE26},
            {"fy": 2025, "quarter": 4, "label": "FY2025 Q4", "url": FILE25}]
    return lca.Estimate(**{**FILINGS.__dict__, "examples": CASES, "url": FILE26, "files": both[:1], **kw})


SEARCH = lca.search_url("Initech", "Senior Software Engineer")


def test_an_employers_lca_chip_opens_h1bdata_info_and_says_the_figure_is_the_dols_and_where_its_file_is():
    s = by_key(paysources.sources(linked_job(), est=filed(search_url=SEARCH), lca_cached=True))["lca"]
    assert s["href"] == SEARCH and s["site"] == "h1bdata.info"
    assert s["href"].startswith("https://h1bdata.info/index.php?em=Initech&job=Senior+Software+Engineer&")
    assert s["href"].endswith("&year=All+Years") and ".xlsx" not in s["href"]
    assert s["tip"] == ("Open h1bdata.info, a third-party site that republishes the DOL's data (not the DOL) to "
                        "verify: this employer's own filings: 14 certified filings for Initech (Boulder, CO); "
                        "base pay only, not total "
                        "compensation; examples by case number: I-200-26044-639140, I-200-26044-639141, "
                        "I-200-26044-639142; the figure itself comes from U.S. DOL LCA disclosure data FY2026 Q4, "
                        "and the site may lag its newest filings; the DOL's own file (FY2026 Q4, Excel, 100 MB+) "
                        "is too large for a browser to open: download it from How the pay was worked out")
    assert "also" not in s  # no h1bgrader page pasted: nothing guessed


def test_a_market_chip_opens_the_titles_search_in_the_jobs_city_and_says_what_the_page_lists():
    market = {"where": f"CO, {lca.MARKET}", "count": 40}
    city = lca.title_search_url("Senior Software Engineer", "Boulder")
    s = by_key(paysources.sources(linked_job(), lca_cached=True,
                                  est=filed(search_url=city, search_city="Boulder", **market)))["lca"]
    assert s["href"] == city and s["market"] and s["site"] == "h1bdata.info"
    assert "city=Boulder" in s["href"] and "em=&" in s["href"] and ".xlsx" not in s["href"]
    assert ("40 certified filings by other employers in CO; base pay only, not total "
            "compensation; the page lists every employer's filings for this title in Boulder; the figure covers CO;"
            ) in s["tip"]
    anywhere = by_key(paysources.sources(linked_job(), lca_cached=True,
                                         est=filed(search_url=lca.title_search_url("Senior Software Engineer"),
                                                   **market)))["lca"]
    assert "city=&" in anywhere["href"]
    assert "every employer's filings for this title in any state; the figure covers CO" in anywhere["tip"]


def test_the_dol_file_is_named_in_words_in_the_tip_but_never_the_chips_link():
    two = by_key(paysources.sources(linked_job(), lca_cached=True, est=filed(search_url=SEARCH, files=[
        {"fy": 2026, "quarter": 4, "label": "FY2026 Q4", "url": FILE26},
        {"fy": 2025, "quarter": 4, "label": "FY2025 Q4", "url": FILE25}])))["lca"]
    assert two["href"] == SEARCH
    assert "U.S. DOL LCA disclosure data FY2026 Q4, FY2025 Q4" in two["tip"]
    assert "(FY2026 Q4, FY2025 Q4, Excel, 100 MB+) is too large for a browser to open" in two["tip"]
    assert ".xlsx" not in two["tip"] and "dol.gov" not in two["tip"]  # words only: no address in the hover
    with_file_only = by_key(paysources.sources(linked_job(), est=filed(), lca_cached=True))["lca"]
    assert "href" not in with_file_only  # a file and no search: a plain chip, never the file


def test_without_a_search_the_lca_chip_is_plain_and_says_in_words_where_the_figure_comes_from():
    s = by_key(paysources.sources(linked_job(), est=filed(url=None, files=[]), lca_cached=True))["lca"]
    assert "href" not in s  # the DOL's page of every year's files shows no figure: never the chip's link
    assert s["tip"] == ("this employer's own filings: 14 certified filings for Initech (Boulder, CO); base pay only, "
                        "not total compensation; from U.S. DOL LCA disclosure data: no single page shows it")
    assert not s["tip"].startswith("Open")
    # even an address left over from an older cache (the DOL's performance page) is no link
    stale = by_key(paysources.sources(linked_job(), est=filed(url=lca.PAGE, files=[]), lca_cached=True))["lca"]
    assert "href" not in stale and "url" not in stale
    legacy = [{"fy": 2026, "quarter": 4, "label": "FY2026 Q4", "url": lca.PAGE}]
    old = by_key(paysources.sources(linked_job(), est=filed(url=lca.PAGE, files=legacy), lca_cached=True))["lca"]
    assert "href" not in old and "performance" not in old["tip"]
    odd = by_key(paysources.sources(linked_job(), est=filed(search_url="javascript:alert(1)"), lca_cached=True))["lca"]
    assert "href" not in odd  # a search address that is no web address is never the link, and the file isn't either


GRADER = "https://h1bgrader.com/h1b-sponsors/initech-4l0y3do1kx/lca/2026"


def test_an_employers_chip_also_offers_the_pasted_h1bgrader_page_for_the_fiscal_year_the_figure_uses():
    rows = [{"fy": 2025, "wage": 1}, {"fy": 2026, "wage": 2}]
    s = by_key(paysources.sources(linked_job(), est=filed(search_url=SEARCH, rows=rows), lca_cached=True,
                                  lca_page=lca.grader_page(GRADER)))["lca"]
    assert s["href"] == SEARCH  # the chip is still the h1bdata.info search
    assert s["also"] == [{"site": "h1bgrader.com", "href": GRADER,
                          "label": "h1bgrader.com, this employer's FY2026 filings"}]
    assert s["tip"].endswith("; also: h1bgrader.com, this employer's FY2026 filings (another third-party site that "
                             "republishes the DOL's data, not the DOL)")
    older = by_key(paysources.sources(linked_job(), est=filed(search_url=SEARCH, rows=rows[:1]), lca_cached=True,
                                      lca_page=GRADER))["lca"]
    assert older["also"][0]["href"].endswith("/h1b-sponsors/initech-4l0y3do1kx/lca/2025")  # the year is swapped in
    # nothing pasted, or a pasted address that is no h1bgrader page, or other employers' filings: nothing offered
    for page, est in ((None, filed(search_url=SEARCH, rows=rows)), ("https://evil.example/h1b-sponsors/x/lca/2026",
                                                                   filed(search_url=SEARCH, rows=rows)),
                      (GRADER, filed(search_url=SEARCH, rows=rows, where=f"CO, {lca.MARKET}"))):
        got = by_key(paysources.sources(linked_job(), est=est, lca_cached=True, lca_page=page))["lca"]
        assert "also" not in got and "h1bgrader" not in got["tip"]


def test_the_lca_page_is_kept_per_company_validated_and_cleared_like_the_rest_of_its_health(watchlist, capsys):
    cfg = config.load(watchlist)
    cli.main(["-c", str(watchlist), "health", "Initech", "--lca-page",
              "https://www.h1bgrader.com/h1b-sponsors/Initech-4l0y3do1kx/lca/2024?tab=x#top"])
    assert "LCA page https://h1bgrader.com/h1b-sponsors/initech-4l0y3do1kx" in capsys.readouterr().out
    store = Store(cfg.state)
    assert store.health("initech, inc.")["lca_page"] == "https://h1bgrader.com/h1b-sponsors/initech-4l0y3do1kx"
    assert store.health("Initech")["as_of"] is None  # a page address is no health fact: it makes no "as of today"
    got = by_key(paysources.gather(cfg, store, linked_job(), None, filed(search_url=SEARCH,
                                                                          rows=[{"fy": 2026, "wage": 1}])))["lca"]
    assert got["also"][0]["href"] == GRADER and got["href"] == SEARCH
    for bad in ("https://evil.example/h1b-sponsors/initech-4l0y3do1kx/lca/2026",
                "http://h1bgrader.com/h1b-sponsors/initech-4l0y3do1kx",
                "https://h1bgrader.com.evil.example/h1b-sponsors/initech-4l0y3do1kx",
                "https://h1bgrader.com/h1b-sponsors/", "https://h1bgrader.com/other/initech-4l0y3do1kx",
                "https://h1bgrader.com/h1b-sponsors/ini tech", "initech-4l0y3do1kx", "javascript:alert(1)"):
        with pytest.raises(ValueError, match="an LCA page address looks like"):
            store.set_health("Initech", lca_page=bad)
    assert store.health("Initech")["lca_page"] == "https://h1bgrader.com/h1b-sponsors/initech-4l0y3do1kx"
    store.set_health("Initech", lca_page="")  # an empty one clears it
    assert store.health("Initech") is None
    nothing = by_key(paysources.gather(cfg, store, linked_job(), None, filed(search_url=SEARCH,
                                                                             rows=[{"fy": 2026, "wage": 1}])))["lca"]
    assert "also" not in nothing and "h1bgrader" not in nothing["tip"]
    store.close()


def test_h1bgrader_urls_are_built_from_the_pasted_page_and_never_guessed():
    page = lca.grader_page(GRADER)
    assert page == "https://h1bgrader.com/h1b-sponsors/initech-4l0y3do1kx"
    assert lca.grader_page(page + "/") == page and lca.grader_page(page + "/lca/2019") == page
    assert lca.grader_url(page, 2024) == "https://h1bgrader.com/h1b-sponsors/initech-4l0y3do1kx/lca/2024"
    assert lca.grader_url(GRADER, 2025) == "https://h1bgrader.com/h1b-sponsors/initech-4l0y3do1kx/lca/2025"
    assert lca.grader_url(page) == page  # no year known: the employer's page
    assert lca.grader_url(None, 2026) is None and lca.grader_url("", 2026) is None
    assert lca.grader_url("https://evil.example/h1b-sponsors/x-1/lca/2026", 2026) is None


@pytest.mark.parametrize("url", ["", "u", "#", "javascript:alert(1)", "/relative/path", "https://", "manual:1"])
def test_a_job_with_no_usable_address_has_a_posted_chip_with_no_link(url):
    posted = by_key(paysources.sources(linked_job(posted=True, url=url)))["posted"]
    assert posted["value"] == "$150K–$196K" and "href" not in posted
    assert posted["tip"] == "the posting's own range"


def test_an_empty_source_has_no_link_and_no_tip():
    s = by_key(paysources.sources(linked_job(), comp={"glassdoor": "170K"}, levels_on=True, result=levels.REFUSED))
    assert "href" not in s["levels"] and "tip" not in s["levels"]
    assert "href" not in s["lca"] and "tip" not in s["recruiter"]
    blank = by_key(paysources.sources(linked_job(url="https://x.example/1"), levels_on=True))
    assert "href" not in blank["glassdoor"]  # nothing typed in: nothing to check
    nopay = by_key(paysources.sources(Job(source="a", company="b", id="1", title="t", url="https://x.example/1")))
    assert "href" not in nopay["posted"]  # the posting lists no pay: no figure to verify


def test_a_rate_links_to_the_posting_and_says_it_is_a_rate():
    rate = Job(source="a", company="initech", id="1", title="Consultant", url="https://x.example/1", salary_min=40,
               salary_max=80, pay_per="hour", currency="USD")
    posted = by_key(paysources.sources(rate))["posted"]
    assert posted["href"] == "https://x.example/1" and "rate" in posted["tip"]


@pytest.mark.parametrize("company, title, want", [
    ("Initech", "Senior Engineer", "Initech%20Senior%20Engineer%20salary"),
    ("Globex & Sons", "C++ Dev / Ops", "Globex%20%26%20Sons%20C%2B%2B%20Dev%20%2F%20Ops%20salary"),
    ("  Umbrella   Corp ", "", "Umbrella%20Corp%20salary"),
    ("Initech", None, "Initech%20salary"),
    ("Café Ünïcode", "Ingénieur", "Caf%C3%A9%20%C3%9Cn%C3%AFcode%20Ing%C3%A9nieur%20salary"),
])
def test_the_glassdoor_search_is_built_from_the_company_and_title_and_url_encoded(company, title, want):
    assert paysources.glassdoor_url(company, title) == f"{paysources.GLASSDOOR_SEARCH}?keyword={want}"


@pytest.mark.parametrize("company", ["", "   ", None])
def test_no_company_means_no_glassdoor_link(company):
    assert paysources.glassdoor_url(company, "Engineer") is None


def test_only_full_web_addresses_count_as_links():
    assert paysources.web_url(" https://a.example/x?y=1 ") == "https://a.example/x?y=1"
    assert paysources.web_url("http://a.example") == "http://a.example"
    for bad in (None, "", "ftp://a.example", "//a.example", "a.example/x", "mailto:a@b.example", "javascript:1"):
        assert paysources.web_url(bad) is None


PERFORMANCE = "foreign-labor/performance"  # the DOL page that lists every year's files for every employer


def every_lca_state():
    """An estimate in each state a chip can be in: own filings or other employers', with a search, a file, both or
    neither, and a cache built before files were kept (whose address was the DOL's performance page)."""
    market = {"where": f"CO, {lca.MARKET}", "count": 40}
    page = [{"fy": 2026, "quarter": 4, "label": "FY2026 Q4", "url": lca.PAGE}]
    title = "Senior Software Engineer"
    here = {"search_url": lca.title_search_url(title, "Boulder"), "search_city": "Boulder"}
    anywhere = {"search_url": lca.title_search_url(title)}
    return {"search+file": filed(search_url=SEARCH), "file only": filed(),
            "search only": filed(url=None, files=[], search_url=SEARCH), "nothing": filed(url=None, files=[]),
            "market in a city+file": filed(**market, **here), "market anywhere+file": filed(**market, **anywhere),
            "market in a city, no file": filed(url=None, files=[], **market, **here),
            "market, nothing": filed(url=None, files=[], **market),
            "old cache": filed(url=lca.PAGE, files=[]), "old cache, page as a file": filed(url=lca.PAGE, files=page),
            "old cache, search": filed(url=lca.PAGE, files=page, search_url=SEARCH)}


def test_no_lca_chip_in_any_state_links_to_the_dols_page_of_every_file_or_to_any_file():
    for name, est in every_lca_state().items():
        for page in (None, GRADER):
            chip = by_key(paysources.sources(linked_job(), est=est, lca_cached=True, lca_page=page))["lca"]
            assert PERFORMANCE not in (chip.get("href") or ""), name
            assert "url" not in chip, name  # the file's address is not on the chip at all
            for text in (chip["tip"], chip["detail"], chip["value"]):
                assert PERFORMANCE not in text, name
                assert ".xlsx" not in text and "dol.gov" not in text, name  # the file is named, never addressed
            href = chip.get("href") or ""
            assert ".xlsx" not in href and "dol.gov" not in href and "/agencies/" not in href, name
            if "href" not in chip:  # a plain chip says in words where the figure comes from
                assert "U.S. DOL LCA disclosure data" in chip["tip"] and "no single page shows it" in chip["tip"], name
                assert not chip["tip"].startswith("Open"), name
            else:  # a chip with a link opens h1bdata.info's search for the employer, or the title's for a market
                assert href.startswith("https://h1bdata.info/index.php?"), name
                assert ("em=&" in href) == bool(chip.get("market")), name
                tip = chip["tip"].removeprefix(lca.MARKET_NOTE + " ")  # a market chip's tip says what it is first
                assert bool(chip.get("market")) == (tip != chip["tip"]), name
                assert tip.startswith("Open h1bdata.info, a third-party site that republishes the DOL's"), name
            for also in chip.get("also", []):  # h1bgrader: the pasted page of an employer's own filings only
                assert also["href"].startswith("https://h1bgrader.com/h1b-sponsors/") and not chip.get("market"), name


def test_the_estimate_a_chip_is_built_from_never_carries_the_performance_page_either():
    for name, est in every_lca_state().items():
        if "old cache" in name:
            continue  # built by hand to stand for an older cache's leftovers; the paysources guard handles those
        assert PERFORMANCE not in json.dumps(est.to_dict()), name
        assert PERFORMANCE not in "\n".join(report.lca_lines(est)), name


def test_the_report_names_h1bdata_info_for_browsing_and_the_dol_file_only_as_a_labelled_download():
    lines = report.lca_lines(filed(search_url=SEARCH))
    assert lines[-2] == ("  Data: U.S. DOL LCA disclosures; browse the filings on h1bdata.info, a third-party site "
                         f"that republishes it (not the DOL): {SEARCH}")
    assert lines[-1] == ("  Download the DOL file (FY2026 Q4, Excel, 100 MB+; too large for a browser to open): "
                         f"{FILE26}")
    assert FILE26 not in lines[-2]


def test_the_performance_page_is_named_only_where_the_dols_files_are_read():
    """Only lca.py (the update that reads that page) may name the page: not another module, not the page's own
    script. paysources.py is the one other file that mentions lca.PAGE, to refuse it as a link."""
    root = Path(__file__).resolve().parent.parent / "jobwatch"
    named = sorted(p.name for p in [*root.rglob("*.py"), *root.rglob("*.html"), *root.rglob("*.js")]
                   if PERFORMANCE in p.read_text(encoding="utf-8"))
    assert named == ["lca.py"], named
    uses = [p.name for p in root.glob("*.py") if p.name != "lca.py" and "lca.PAGE" in p.read_text(encoding="utf-8")]
    assert uses == ["paysources.py"]
