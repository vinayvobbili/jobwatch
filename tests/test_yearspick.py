# ruff: noqa: E501  (form questions)
"""Questions of years with choices of years (jobwatch/yearspick.py), on made-up resumes: which choice holds the count,
and the fallback that counts from the resume's dated roles when no model can run."""
from datetime import date

import pytest

from jobwatch import yearspick

YEARS = [str(n) for n in range(10)] + ["10+"]
TODAY = date(2026, 6, 15)
RESUME = """Jordan Rivera

Platform Engineer, Initech, Boulder, CO
Mar 2021 – Present
- Built retrieval pipelines in Python with LangGraph and FlowKit for support agents.
- Ran Kubernetes clusters.

Software Engineer, Globex, Denver, CO
2016 – 2019
- Wrote Java services and Python batch jobs.

Developer, Umbrella Corp
2019 - 2021
- Maintained an on-prem Java billing system.
"""


@pytest.mark.parametrize("options, years, want", [
    (YEARS, 4, "4"), (YEARS, 12, "10+"), (YEARS, 0, "0"),
    (["Less than 1", "1-2 years", "3-5 years", "6+ years"], 0, "Less than 1"),
    (["Less than 1", "1-2 years", "3-5 years", "6+ years"], 5, "3-5 years"),
    (["Less than 1", "1-2 years", "3-5 years", "6+ years"], 9, "6+ years"),
    (["Under 2 years", "2 to 4 years", "5 or more years"], 2, "2 to 4 years"),
    (["Yes", "No"], 3, ""),
])
def test_the_choice_holding_the_years_is_the_one_that_is_picked(options, years, want):
    assert yearspick.option_for(years, options) == want


def test_a_question_of_years_has_choices_of_years_and_a_yes_no_never_is_one():
    assert yearspick.asks_years("Years of professional experience with Python?", YEARS)
    assert not yearspick.asks_years("Have you used Python for years?", ["Yes", "No"])
    assert not yearspick.asks_years("Which cloud do you use?", ["AWS", "GCP"])


def test_without_a_model_the_years_are_counted_from_the_roles_that_name_the_technology_and_tagged_derived():
    q = "Years of professional experience with agentic orchestration frameworks such as LangGraph, FlowKit, n8n, MCP, or LLM APIs?"
    got = yearspick.pick(q, YEARS, RESUME, TODAY)
    assert got["answer"] == "5" and got["derived"] is True  # Mar 2021 to Jun 2026: 5 years 4 months, whole years only
    assert got["fact"].startswith("- Built retrieval pipelines") and got["counted"] == "Mar 2021 – Present"


def test_overlapping_roles_are_merged_and_a_gap_is_never_counted():
    got = yearspick.pick("Years of professional experience in software development using Python or Java?", YEARS, RESUME, TODAY)
    assert got["answer"] == "10+"  # Jan 2016 to Jun 2026 with the three roles overlapping or touching: 10 years 5 months
    gap = "Dev, Initech\n2010 – 2012\n- Wrote Java services.\nDev, Globex\n2018 – 2020\n- Wrote Java batch jobs.\n"
    assert yearspick.pick("Years of professional experience with Java?", YEARS, gap, TODAY)["answer"] == "4"  # 2 + 2, not 10


def test_a_technology_no_role_shows_gets_no_answer_and_says_why():
    got = yearspick.pick("Years of professional experience with Rust or Zig?", YEARS, RESUME, TODAY)
    assert got["answer"] == "" and "No role on your resume names Rust, Zig" in got["reason"]


def test_a_question_naming_no_technology_is_left_to_the_person():
    got = yearspick.pick("Years of professional experience leading discovery calls with clients?", YEARS, RESUME, TODAY)
    assert got["answer"] == "" and got["reason"]


def test_a_question_that_is_not_of_years_is_none():
    assert yearspick.pick("Have you used Python?", ["Yes", "No"], RESUME, TODAY) is None


def test_a_model_count_stands_only_on_a_dated_line_copied_from_the_resume():
    text = '{"picks": [{"option": 6, "fact": "Built retrieval pipelines", "counted": "Mar 2021 – Present"}]}'
    assert yearspick.counted_from_dates(text, RESUME, YEARS, "5")
    for bad in ('"counted": "Mar 2019 – Present"', '"counted": ""', '"counted": "Platform Engineer"'):
        assert not yearspick.counted_from_dates(text.replace('"counted": "Mar 2021 – Present"', bad), RESUME, YEARS, "5")
