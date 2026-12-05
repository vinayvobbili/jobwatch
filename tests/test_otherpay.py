"""Pay in other currencies read from a posting's text (otherpay.py), and which dollar a "$" range is (otherpay.pay_in):
a posting's pay is what the pay filter compares, so a misread figure hides or shows the wrong jobs. Made-up postings."""

import pytest

from jobwatch import otherpay
from jobwatch.otherpay import pay_in as parse_pay_in
from jobwatch.text import parse_pay


@pytest.mark.parametrize(("text", "found"), [
    ("Salary: €60,000 – €75,000 per year", (60_000, 75_000, "", "EUR")),
    ("£50k-£60k plus bonus", (50_000, 60_000, "", "GBP")),
    ("EUR 60.000 - 75.000 brutto", (60_000, 75_000, "", "EUR")),
    ("Gehalt: 60 000 – 75 000 EUR", (60_000, 75_000, "", "EUR")),
    ("CTC ₹25-30 LPA", (2_500_000, 3_000_000, "", "INR")),
    ("INR 25,00,000 - 30,00,000 per annum", (2_500_000, 3_000_000, "", "INR")),
    ("Compensation CHF 120'000 – 140'000", (120_000, 140_000, "", "CHF")),
    ("€4,500 - €5,500 per month", (54_000, 66_000, "month", "EUR")),
    ("SEK 50 000 – 60 000 / month", (600_000, 720_000, "month", "SEK")),
    ("Base salary of £85,000", (85_000, 85_000, "", "GBP")),
    ("The package is 90.000,00 € gross p.a.", (90_000, 90_000, "", "EUR")),
    ("₹18L - ₹24L", (1_800_000, 2_400_000, "", "INR")),
])
def test_pay_in_other_currencies(text, found):
    assert otherpay.parse(text) == found


@pytest.mark.parametrize("text", [
    "We raised €20 million in our Series B", "a €500 - €1,000 home office budget", "Founded 2015 - 2019 € fund",
    "Revenue of £1.2bn", "We have a €2,000 learning budget",  # one figure, no pay word next to it
    "Python 3.11 - 3.13", "$150,000 - $180,000",  # dollars are text.parse_pay's
])
def test_figures_that_are_not_pay(text):
    assert otherpay.parse(text) is None


def test_the_first_real_range_wins_after_a_budget():
    assert otherpay.parse("A €1,000 - €2,000 budget. Salary: €70,000 - €80,000") == (70_000, 80_000, "", "EUR")


@pytest.mark.parametrize(("text", "found"), [
    ("$150,000 - $180,000", (150_000, 180_000, "", "USD")),
    ("$150,000 - $180,000 USD", (150_000, 180_000, "", "USD")),
    ("$120,000 - $150,000 CAD", (120_000, 150_000, "", "CAD")),
    ("CA$120,000 - CA$150,000", (120_000, 150_000, "", "CAD")),
    ("C$120K - C$150K", (120_000, 150_000, "", "CAD")),
    ("A$140k – A$170k", (140_000, 170_000, "", "AUD")),
    ("AUD $140,000 - $170,000", (140_000, 170_000, "", "AUD")),
    ("S$90,000 - S$120,000", (90_000, 120_000, "", "SGD")),
    ("US$150,000 - US$180,000", (150_000, 180_000, "", "USD")),
    ("$45 - $60 per hour (CAD)", (93_600, 124_800, "hour", "CAD")),
    ("Salary: €60,000 – €75,000", (60_000, 75_000, "", "EUR")),  # no dollars: the other currencies
    # California and computer-aided design, not Canada
    ("Pay in Fresno, CA $150,000 - $180,000", (150_000, 180_000, "", "USD")),
    ("$150,000 - $180,000\nCAD software a plus", (150_000, 180_000, "", "USD")),
    ("$150,000 - $180,000 CAD/CAM tools", (150_000, 180_000, "", "USD")),
    ("$120,000 - $150,000 CAD per year", (120_000, 150_000, "", "CAD")),
])
def test_which_dollar_a_range_is(text, found):
    assert parse_pay_in(text) == found


def test_parse_pay_reads_as_it_always_did():
    assert parse_pay("$120,000 - $150,000 CAD") == (120_000, 150_000, "")
    assert parse_pay("Salary: €60,000 – €75,000") is None
