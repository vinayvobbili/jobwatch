"""SmartRecruiters: the pay a posting's page shows in its details list ("Compensation: USD 100000 - USD 150000 -
yearly"), outside the description, is read when a job is fetched and by `repay-smartrecruiters` for stored jobs. Every
company and figure here is made up."""

import pytest

from jobwatch import cli, config, sources
from jobwatch.models import Job
from jobwatch.store import Store

from .test_smartrecruiters import FDE, JOB, POSTING

LINE = ('<li class="job-detail" itemprop="employmentType">Full-time</li><li class="job-detail"> Compensation: '
        '{cur} <span class="job-detail salary-value" data-value="{lo}">{lo}</span> - {cur} <span class="job-detail '
        'salary-value" data-value="{hi}">{hi}</span> - {per}</li>')
PLAIN = POSTING.replace("we offer a base pay of $201,300 - $352,300, plus", "we offer")


def page(cur="USD", lo=100000, hi=150000, per="yearly"):
    return PLAIN.replace('<li class="job-detail">Work Persona', LINE.format(cur=cur, lo=lo, hi=hi, per=per)
                         + '<li class="job-detail">Work Persona')


def read(html):
    return sources._sr_read(Job("smartrecruiters", "Initech", FDE, "", f"{JOB}{FDE}"), lambda url: html)


def test_a_pay_line_outside_the_description_is_the_postings_pay():
    j = read(page())
    assert (j.salary_min, j.salary_max, j.currency, j.pay_per) == (100_000, 150_000, "USD", "")


def test_another_currency_and_a_rate_are_kept_as_the_year_they_come_to():
    j = read(page("EUR", 50, 60, "hourly"))
    assert (j.salary_min, j.salary_max, j.currency, j.pay_per) == (104_000, 124_800, "EUR", "hour")


def test_a_page_without_a_pay_line_has_no_pay():
    assert read(PLAIN).salary_min is None


@pytest.fixture
def store(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies:\n  - {source: smartrecruiters, board: Initech, name: Initech}\nstate: state.db\n"
                    "cache: cache\n")
    s = Store(config.load(path).state)
    yield path, s
    s.close()


def test_stored_jobs_without_a_pay_read_it_from_their_page(store, monkeypatch, capsys):
    path, s = store
    job = Job("smartrecruiters", "Initech", FDE, "Platform Engineer", f"{JOB}{FDE}", description="Build things.")
    s.sync("smartrecruiters", "Initech", [job])
    monkeypatch.setattr(sources, "get_text", lambda url, timeout=30: page())
    cli.main(["-c", str(path), "repay-smartrecruiters"])
    assert "1 now have one" in capsys.readouterr().out
    assert s.find(job.key)[0].pay() == "$100K–$150K"
