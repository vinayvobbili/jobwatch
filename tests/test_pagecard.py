"""The pay chip and posted age a job site shows beside a posting (jobwatch/pagecard.py, read-posting.js's topCard):
read from a made-up LinkedIn page, through the extension's reader to the job, where a board's figures still win."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from jobwatch import autofill, pagecard
from jobwatch.config import Config
from jobwatch.models import Job
from jobwatch.store import MANUAL, Store

from .test_read_posting import needs_node, run_js

BODY = "Initech is hiring a Platform Engineer to run the build and release systems its product teams ship with. " * 3
# LinkedIn's job page as drawn in late 2026: the age in the line under the title, the pay a chip of its own below it
PAGE = f"""Skip to main content
Messaging
Initech

Platform Engineer

United States · 2 weeks ago · Over 100 applicants

Promoted by hirer · Actively reviewing applicants

$150K/yr
Remote
Full-time
Easy Apply
Save
Use AI to assess how you fit

About the job
{BODY}
… more
Set alert for similar jobs
"""
LI = "https://www.linkedin.com/jobs/view/4000000009/#jobwatch-read"


@needs_node
def test_the_extension_sends_the_pages_pay_chip_and_age_and_the_job_keeps_them(tmp_path):
    """The bug: the reader took the description alone, so the pay and the age on the page never reached jobwatch."""
    body = run_js(tmp_path, f"""const doc = {{ body: {{ innerText: {json.dumps(PAGE)} }}, querySelector: () => null }};
const read = R.readPage(doc, {json.dumps(LI)});
console.log(JSON.stringify({{ linkedin: read.id, text: read.text, ...R.cardFields(read) }}));""")
    assert (body["pay"], body["posted"]) == ("$150K/yr", "2 weeks ago")
    assert pagecard.top_card(PAGE.split("About the job")[0]) == ("$150K/yr", "2 weeks ago")
    store = Store(tmp_path / "jobs.db")
    job = Job(MANUAL, "initech", "platform-engineer", "Platform Engineer",
              "https://www.linkedin.com/jobs/view/4000000009/", company_name="Initech")
    store.keep(job, came="linkedin-alert")
    said = autofill.posting(Config(tmp_path / "jobwatch.yaml", []), store, body)["said"]
    kept = store.find(job.key)[0]
    assert (kept.pay(), kept.pay_from_card, kept.posted_approx) == ("$150K", True, True)
    assert kept.age_days() == 14 and "posted pay $150K" in said
    # the company's own board, read later, says better: its pay and date replace what the site showed
    posted = datetime.now(UTC) - timedelta(days=30)
    board = Job("greenhouse", "initech", "1", "Platform Engineer", "https://job-boards.greenhouse.io/initech/jobs/1",
                salary_min=140_000, salary_max=180_000, posted=posted)
    store.set_description(job.key, BODY, board)
    kept = store.find(job.key)[0]
    assert (kept.pay(), kept.posted, kept.pay_from_card, kept.posted_approx) == ("$140K–$180K", posted, False, False)
    # and a later look at the site's page changes neither
    assert store.fill_card_facts(job.key, pagecard.card_pay("$150K/yr"), datetime.now(UTC), "the page") == []


@pytest.mark.parametrize("line,pay", [
    ("$150K/yr", (150_000, 150_000, "")),
    ("$140K/yr - $180K/yr", (140_000, 180_000, "")),
    ("$140,000 - $180,000 / year", (140_000, 180_000, "")),
    ("$50/hr - $60/hr", (104_000, 124_800, "hour")),
    ("$150K", None),                           # no year or hour said
    ("$2/yr", None),                           # no salary
    ("We raised $100M last year", None),
])
def test_a_pay_chip_is_read_only_when_the_whole_line_is_the_pay(line, pay):
    assert pagecard.card_pay(line) == pay


@pytest.mark.parametrize("words,days", [
    ("2 weeks ago", 14), ("Reposted 3 days ago", 3), ("30+ days ago", 30), ("Just posted", 0),
    ("Active 3 days ago", None), ("2 connections", None),
])
def test_a_posted_age_counts_back_from_when_it_was_said(words, days):
    now = datetime(2026, 5, 20, tzinfo=UTC)
    assert pagecard.posted_ago(words, now) == (None if days is None else now - timedelta(days=days))


def test_an_alert_cards_single_figure_and_age_are_kept():
    from jobwatch import alerts

    mail = alerts.message("From: Indeed <alert@indeed.com>\nSubject: jobs\nDate: Wed, 20 May 2026 12:00:00 +0000\n"
                          "Content-Type: text/plain\n\nPlatform Engineer\nInitech - Boulder, CO\n$150K/yr\n3 days ago\n"
                          "https://www.indeed.com/rc/clk/dl?jk=0a1b2c3d4e5f6a7b\n")
    job = alerts.email_job(alerts.parse(mail)[0])
    assert (job.pay(), job.posted) == ("$150K", datetime(2026, 5, 17, 12, tzinfo=UTC))
