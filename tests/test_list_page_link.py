"""A link to a page that lists several postings is said to be a list, never added as the first posting on it.
Every company, job and address is made up."""

import json

import pytest

from jobwatch import sources

LINK = "https://globex.example/jobs/4711/openings"


def page(*titles: str) -> str:
    data = [{"@type": "JobPosting", "title": t, "description": "Build things in Python. " * 20,
             "hiringOrganization": {"name": "Globex"}} for t in titles]
    return f'<html><head><script type="application/ld+json">{json.dumps(data)}</script></head></html>'


def reader(text: str):
    return lambda url, timeout=30: "" if url.endswith("/robots.txt") else text


def test_a_list_of_postings_is_said_to_be_a_list():
    with pytest.raises(sources.ListPage, match="list of several postings"):
        sources.posting(LINK, reader(page("Staff Engineer", "Data Analyst")))


def test_one_posting_is_read_even_when_its_markup_is_given_twice():
    job = sources.posting(LINK, reader(page("Staff Engineer", "Staff Engineer")))
    assert job.title == "Staff Engineer"
