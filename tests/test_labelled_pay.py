"""A labelled pay figure: "Salary" on a line of its own and a bare number under it (a recruiting site's job-information
block), read as the yearly pay, and never a zip code, a date, an id or a phone number sitting beside it."""

import pytest

from jobwatch.text import parse_pay, parse_salary

# A made-up job-information block in the layout of a recruiting site's posting page: label line, value line.
BLOCK = """Initech Staffing | Full time

Solutions Engineer (Embedded)

Boulder, United States | Posted on 11/23/2026

Job Information
Date Opened
11/23/2026
Job Type
Full time
Industry
IT Services
Work Experience
5+ years
Salary
{pay}
City
Boulder
State/Province
Colorado
Country
United States
Zip/Postal Code
80301
About Us
We place engineers with fast-growing companies.
"""


def page(pay: str) -> str:
    return BLOCK.format(pay=pay)


@pytest.mark.parametrize("pay, expected", [
    ("150000", (150_000, 150_000)),
    ("150,000", (150_000, 150_000)),
    ("150000 - 180000", (150_000, 180_000)),
    ("150,000 – 180,000", (150_000, 180_000)),
    ("150000 to 180000", (150_000, 180_000)),
    ("20000", (20_000, 20_000)),
    ("10000000", (10_000_000, 10_000_000)),
])
def test_a_bare_figure_under_the_salary_label_is_the_yearly_pay(pay, expected):
    assert parse_pay(page(pay)) == (*expected, "")
    assert parse_salary(page(pay)) == expected


@pytest.mark.parametrize("label", ["Salary", "Salary range", "Salary Range:", "Compensation", "Base pay",
                                   "Base Salary", "Annual salary", "Salary (USD)", "Pay range"])
def test_the_labels_that_name_pay(label):
    assert parse_salary(f"Job Information\nJob Type\nFull time\n{label}\n175000\nCity\nBoulder\n") == (175_000, 175_000)


def test_a_figure_on_the_label_s_own_line_after_a_colon():
    assert parse_salary("Role: Engineer\nSalary: 160000\nCity: Boulder") == (160_000, 160_000)
    assert parse_salary("Salary range: 140,000 - 170,000") == (140_000, 170_000)


def test_blank_lines_between_the_label_and_its_figure_are_skipped():
    assert parse_salary("Salary\n\n  \n185000\n\nCity") == (185_000, 185_000)


@pytest.mark.parametrize("pay", ["85", "95.50", "999", "5000", "19999"])
def test_a_figure_too_small_for_a_year_is_not_read_as_one(pay):
    # under 1,000 looks like an hourly wage, and thousands a month: neither is a yearly salary
    assert parse_pay(page(pay)) is None


@pytest.mark.parametrize("pay", ["10000001", "250000000", "12345678901"])
def test_a_figure_too_big_to_be_pay_is_not_read(pay):
    assert parse_pay(page(pay)) is None


@pytest.mark.parametrize("pay", ["180000 - 150000", "80301-1234", "150000 - 160000 - 170000", "12000 - 190000"])
def test_a_pair_that_is_not_a_range_is_not_read(pay):
    assert parse_pay(page(pay)) is None


def test_the_zip_code_next_to_an_empty_salary_is_not_pay():
    # Salary left blank: the next line is the next label, and the zip line has a label of its own
    empty = "Job Information\nWork Experience\n5+ years\nSalary\nCity\nBoulder\nZip/Postal Code\n80301\n"
    assert parse_pay(empty) is None
    assert parse_pay("Salary\nZip/Postal Code\n80301\n") is None
    assert parse_pay("Salary\n\nZip/Postal Code\n\n80301\n") is None
    # and above the salary: a zip code is never picked up from the line before it
    assert parse_pay("Zip/Postal Code\n80301\nSalary\nCity\nBoulder") is None


@pytest.mark.parametrize("text", [
    "Zip/Postal Code\n80301",
    "Postal Code: 27603",
    "Requisition ID\n123456",
    "Req #: 2026110045",
    "Phone\n5550142",
    "Phone: 555-0142",
    "Date Opened\n11/23/2026",
    "Posted\n20261123",
    "Salary\n12345678901",  # an id where the figure goes: over the ceiling
])
def test_other_numbers_are_not_pay(text):
    assert parse_pay(text) is None


def test_a_figure_with_a_label_in_the_sentence_is_left_to_the_other_readers():
    assert parse_pay("Your salary will be reviewed in 2026 and 150000 people applied") is None


def test_an_explicit_range_in_the_text_still_wins():
    text = "Salary\n150000\nThe range for this role is $170,000 - $190,000 a year."
    assert parse_pay(text) == (170_000, 190_000, "")


def test_a_labelled_figure_beats_an_hourly_wage_in_the_prose():
    assert parse_pay("Salary\n150000\nContract work is $70/hr.") == (150_000, 150_000, "")


def test_a_posting_outside_the_us_does_not_read_a_bare_figure_as_dollars():
    abroad = page("400000").replace("United States", "Israel").replace("Colorado", "Tel Aviv District")
    assert parse_pay(abroad) is None
    assert parse_pay(page("400000").replace("United States", "Canada")) is None
    # no country stated: the figure is read, as a US posting's
    assert parse_pay("Salary\n150000\nCity\nBoulder") == (150_000, 150_000, "")


def test_a_figure_with_a_currency_sign_or_code_is_left_to_the_dollar_readers():
    assert parse_pay("Salary\n€90000") is None
    assert parse_pay("Salary\n90000 EUR") is None
    assert parse_pay("Salary\n$150,000 - $180,000") == (150_000, 180_000, "")
