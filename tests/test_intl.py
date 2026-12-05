"""Job hunting outside the US: the pay floor in its own currency (a posting in another one is converted at an
approximate rate, and never hidden when it can't be), and remote_country naming any country or region. A US
watchlist keeps every rule it had. Made-up data."""

import importlib.util
from pathlib import Path

import pytest

from jobwatch import homecountry, money
from jobwatch.filters import Filters, office_nearby, pay_below, rejection
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.text import pay_label


def job(*places, remote=None, low=None, high=None, currency="", per="", country=None, title="Platform Engineer"):
    j = Job(source="greenhouse", company="globex", id="1", title=title, url="https://example.com/1",
            locations=list(places), remote=remote, country=country)
    if low is not None:
        j.salary_min, j.salary_max, j.currency, j.pay_per = low, high or low, currency, per
    return j


# -- money


@pytest.mark.parametrize(("low", "high", "currency", "label"), [
    (150_000, 196_000, "", "$150K–$196K"), (150_000, 196_000, "USD", "$150K–$196K"),
    (150_000, 196_000, "CAD", "$150K–$196K CAD"), (0, 415_000, "CAD", "up to $415K CAD"),
    (80_000, 95_000, "EUR", "€80K–€95K"), (65_000, 65_000, "GBP", "£65K"),
    (2_500_000, 3_000_000, "INR", "₹25L–₹30L"), (12_000_000, 15_000_000, "INR", "₹1.2Cr–₹1.5Cr"),
    (8_500_000, 9_000_000, "JPY", "¥8.5M–¥9M"), (120_000, 140_000, "CHF", "CHF 120K–140K"),
    (150_200, 150_400, "USD", "$150K–$150K"),  # as it always read
])
def test_pay_labels_use_the_currency_s_own_sign(low, high, currency, label):
    assert pay_label(low, high, "", currency) == label


def test_a_rate_keeps_its_period_and_a_dollar_s_code_only_on_the_year():
    assert pay_label(83_200, 166_400, "hour", "USD") == "$40–$80/hr, about $83K–$166K a year"
    assert pay_label(83_200, 166_400, "hour", "CAD") == "$40–$80/hr, about $83K–$166K CAD a year"
    assert pay_label(83_200, 166_400, "hour", "EUR") == "€40–€80/hr, about €83K–€166K a year"


def test_convert_through_the_bundled_rates_or_your_own():
    day, rates = money.bundled()
    assert day and rates["EUR"] == 1.0 and "USD" in rates and "INR" in rates
    value, own = money.convert(100_000, "EUR", "USD")
    assert not own and value == pytest.approx(100_000 * rates["USD"])
    assert money.convert(100_000, "EUR", "CAD", {"EUR": 1.6}) == (160_000, True)
    assert money.convert(100_000, "KES", "USD") is None  # no bundled rate
    assert money.convert(1, "usd", "USD") == (1, True)


def test_the_rates_refresh_reads_the_ecb_file(tmp_path):
    spec = importlib.util.spec_from_file_location("fx_rates", Path(__file__).parents[1] / "scripts" / "fx_rates.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    xml = tmp_path / "rates.xml"
    xml.write_text('<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" '
                   'xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube><Cube time="2030-01-02">'
                   '<Cube currency="USD" rate="1.25"/><Cube currency="INR" rate="100"/></Cube></Cube>'
                   '</gesmes:Envelope>')
    out = tmp_path / "fx_rates.yaml"
    assert script.main(["--from", str(xml), "--out", str(out)]) == 0
    text = out.read_text()
    assert "date: '2030-01-02'" in text and "  USD: 1.25\n" in text and "  EUR: 1.0\n" in text


def test_a_country_s_pay_currency():
    assert money.country_currency("canada") == "CAD" and money.country_currency("germany") == "EUR"
    assert money.country_currency("US") == "USD" and money.country_currency("any") == "USD"


# -- the pay floor


def test_same_currency_compares_as_before():
    f = Filters(min_salary=150_000)
    assert pay_below(job(low=120_000, high=140_000), f) == "pay $120K–$140K"
    assert pay_below(job(low=120_000, high=160_000), f) is None
    assert pay_below(job(low=120_000, high=140_000, currency="USD"), f) == "pay $120K–$140K"
    assert rejection(job("Remote - US", low=0, high=140_000), Filters(min_salary=150_000, locations=["remote"])) == \
        ("pay", "pay up to $140K")


def test_another_currency_is_converted_and_says_about():
    f = Filters(min_salary=150_000)
    why = pay_below(job(low=60_000, high=70_000, currency="EUR"), f)
    assert why.startswith("pay €60K–€70K, about $") and "K–$" in why


def test_a_bundled_rate_leaves_room_for_drift():
    """€135K is a little under $150K at the bundled rate (about 1.08): within FX_MARGIN, so it shows."""
    rate = money.bundled()[1]["USD"]
    near = int(150_000 / rate * 0.95)  # 5% under the floor once converted
    assert pay_below(job(low=near, high=near, currency="EUR"), Filters(min_salary=150_000)) is None
    far = int(150_000 / rate * 0.8)
    assert pay_below(job(low=far, high=far, currency="EUR"), Filters(min_salary=150_000))


def test_your_own_rate_is_taken_as_given():
    f = Filters(min_salary=150_000, fx_rates={"EUR": 1.0})
    assert pay_below(job(low=140_000, high=145_000, currency="EUR"), f) == "pay €140K–€145K, about $140K–$145K"


def test_no_rate_never_hides():
    assert pay_below(job(low=1_000_000, high=1_200_000, currency="KES"), Filters(min_salary=150_000)) is None


def test_rupees_against_a_dollar_floor_are_no_longer_read_as_dollars():
    """₹30L was compared as 3,000,000 dollars: above any floor."""
    assert pay_below(job(low=2_500_000, high=3_000_000, currency="INR"), Filters(min_salary=150_000))


def test_the_floor_is_in_the_country_s_currency():
    f = Filters(min_salary=150_000, remote_country="Canada")
    assert f.pay_currency == "CAD"
    assert pay_below(job(low=140_000, high=160_000, currency="CAD"), f) is None
    # a posting with no currency is in dollars, as jobwatch always read it: about $160K USD is above C$150K
    assert pay_below(job(low=140_000, high=160_000), f) is None
    assert pay_below(job(low=70_000, high=80_000), f)  # about C$115K: more than the margin under
    assert Filters(min_salary=1, remote_country="IN").pay_currency == "INR"
    assert Filters(min_salary=1, remote_country="Germany", currency="gbp").pay_currency == "GBP"


@pytest.mark.parametrize(("setting", "value"), [
    ("currency", "euros"), ("fx_rates", {"EUR": 0}), ("fx_rates", {"EURO": 1.1}), ("fx_rates", ["EUR"]),
    ("remote_country", "Atlantis"),
])
def test_bad_settings_are_refused_by_name(setting, value):
    with pytest.raises(ValueError, match=setting):
        Filters.from_dict({setting: value})


# -- remote_country


@pytest.mark.parametrize(("value", "parsed"), [
    ("US", "US"), ("usa", "US"), ("United States", "US"), ("", "US"), ("any", "any"), ("Anywhere", "any"),
    ("Canada", "canada"), ("CA", "canada"), ("UK", "united kingdom"), ("GB", "united kingdom"),
    ("India", "india"), ("IN", "india"), ("DE", "germany"), ("EU", "european union"), ("Europe", "european union"),
    ("NO", "norway"),
])
def test_remote_country_by_name_or_code(value, parsed):
    assert homecountry.parse(value) == parsed


@pytest.mark.parametrize(("place", "country", "found"), [
    ("Remote - Canada", "canada", "here"), ("Toronto, ON", "canada", "here"), ("Vancouver, British Columbia",
                                                                                "canada", "here"),
    ("Remote - US", "canada", "elsewhere"), ("Austin, TX", "canada", "elsewhere"), ("Toronto", "canada", "unknown"),
    ("Remote - North America", "canada", "here"), ("Remote - Americas", "brazil", "here"),
    ("Remote - EMEA", "germany", "here"), ("Remote - EMEA", "india", "elsewhere"),
    ("Remote, Europe", "germany", "here"),
    ("Remote - APAC", "india", "here"), ("Bengaluru, IN", "india", "here"), ("Remote - Worldwide", "india", "here"),
    ("London, United Kingdom", "united kingdom", "here"), ("London, England", "united kingdom", "here"),
    ("Berlin, Germany", "european union", "here"), ("Remote - UK", "european union", "elsewhere"),
])
def test_where_a_place_is(place, country, found):
    assert homecountry.where(place, country) == found


def remote_rule(country):
    return Filters(locations=["remote"], remote_country=country)


@pytest.mark.parametrize(("j", "shown"), [
    (job("Remote - Canada"), True), (job("Remote - US"), False), (job("Remote (US or Canada)"), True),
    (job("Remote"), True),  # nothing to go by: never hidden on a guess
    (job("Remote", "Toronto, ON"), True), (job("Remote", "Austin, TX"), False),
    (job("Toronto, Ontario, Canada", remote=True), True), (job("New York, NY", remote=True), False),
    (job("Toronto, ON"), False),  # on-site, and not one of the places
    (job("Remote", country="Canada"), True), (job("Remote", country="United States"), False),
])
def test_remote_in_canada(j, shown):
    assert (rejection(j, remote_rule("Canada")) is None) is shown


def test_remote_in_a_region():
    assert rejection(job("Remote - EMEA"), remote_rule("DE")) is None
    assert rejection(job("Remote - EMEA"), remote_rule("India")) == ("place", "location")
    assert rejection(job("Remote - APAC"), remote_rule("India")) is None
    assert rejection(job("Remote, Germany"), remote_rule("EU")) is None


def test_a_us_watchlist_reads_remote_as_before():
    us = remote_rule("US")
    assert rejection(job("Remote - Canada"), us) == ("place", "location")
    assert rejection(job("Remote - US"), us) is None and rejection(job("Remote"), us) is None
    assert rejection(job("Remote - EMEA"), remote_rule("any")) is None


def test_a_nearby_office_counts_in_your_own_country():
    f = Filters(locations=["Toronto"], remote_country="Canada", nearby_offices=["Globex"])
    assert office_nearby(job("Montreal, QC, Canada"), f) == "Globex"
    assert office_nearby(job("Austin, TX"), f) is None
    assert rejection(job("Austin, TX"), f) == ("place", "location")


# -- the compare command


def test_the_compare_command_counts_changes_by_currency(tmp_path):
    spec = importlib.util.spec_from_file_location("intl_compare", Path(__file__).parents[1] / "scripts" /
                                                  "intl_compare.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    watchlist = tmp_path / "jobwatch.yaml"
    watchlist.write_text("companies: [greenhouse:globex]\nfilters:\n  min_salary: 150000\nstate: state.db\n")
    rupees = job(low=2_500_000, high=3_000_000, currency="INR")
    dollars = job(low=120_000, high=140_000)
    dollars.id = "2"
    Store(tmp_path / "state.db").sync("greenhouse", "globex", [rupees, dollars])
    (tmp_path / "copy").mkdir()
    assert script.verdicts(str(watchlist), script.snapshot(str(watchlist), tmp_path / "copy")).keys() == \
        {"greenhouse:globex:1", "greenhouse:globex:2"}  # both sides read one copy
    new = script.verdicts(str(watchlist))
    assert new["greenhouse:globex:1"]["stored"][0] == "pay" and new["greenhouse:globex:2"]["stored"][0] == "pay"
    old = {k: dict(v) for k, v in new.items()}
    old["greenhouse:globex:1"]["stored"] = None  # as the code before read it: ₹ as dollars, above the floor
    c = script.compare(old, new)["stored"]
    assert c["jobs"] == 2 and c["same"] == 1 and c["now hidden, INR"] == 1
    assert "now hidden, USD" not in c
    assert "greenhouse" not in script.report(script.compare(old, new), "HEAD")  # counts only
