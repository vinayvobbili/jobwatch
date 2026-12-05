# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
"""The filters form in a real browser for someone outside the US: the remote country is one of the listed countries,
a save keeps it (it used to be read back as the US), a code written in the file stays as written, and the pay floor
is said in its own currency. Made-up data."""

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401  (fixtures)


def test_a_country_and_its_currency_survive_the_filters_form(page):
    got = page.evaluate("""() => {
      settings = {...settings, countries: ["Canada", "Germany"], pay_currency: "CAD"};
      const inp = filterInputs({remote_country: "canada", locations: ["remote"], min_salary: 120000});
      return {saved: filterValues(inp).remote_country, code: countrySelect("DE").value, us: countrySelect("USA").value,
              any: countrySelect("any").value, words: placeWords({locations: ["remote"], remote_country: "Canada"}),
              pay: payWords({min_salary: 120000})};
    }""")
    assert got == {"saved": "Canada", "code": "DE", "us": "US", "any": "any", "words": ["Remote (Canada)"],
                   "pay": "≥ 120K CAD"}
    assert page.errors == []
