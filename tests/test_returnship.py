"""Return-to-work programs (returnships): the detector behind the "Returnship" badge, on made-up postings, the
look-alikes it must leave alone, and the title rule a returner's filters relax for them."""

import pytest

from jobwatch import config
from jobwatch.filters import Filters, board_reads, rejection
from jobwatch.models import Job
from jobwatch.returnship import evidence, is_returnship

EEO = ("\n\nAbout Globex: we build payment software. Globex is an equal opportunity employer: we consider every "
       "qualified applicant without regard to race, religion, sex, disability or veteran status. " * 3)


def job(title: str, text: str = "") -> Job:
    return Job(source="greenhouse", company="globex", id="1", title=title, url="https://example.com/1",
               company_name="Globex", description=text)


@pytest.mark.parametrize("title, text", [
    ("Software Engineer Returnship", ""),
    ("Software Engineer - Return-ship 2027", ""),
    ("ReEntry Program - Associate, Technology", ""),
    ("Re-Entry Program: Vice President, Risk", ""),
    ("Career Returners Programme - Data Analyst", ""),
    ("Return to Work Program, Technology", ""),
    ("Relaunch Fellowship - Product Manager", ""),
    ("Career Re-Entry Associate", ""),
    # the title says nothing, the text says what the role is
    ("Associate, Software Engineering (2027 Cohort)",
     "This 16-week paid program is for experienced professionals who have taken a career break of two years or more."),
    ("Data Analyst", "Join our returnship for engineers coming back to work." + EEO),
    ("Product Manager", "Hired in partnership with Path Forward, this role is for caregivers returning to paid work."),
    ("Analyst", "Our program supports people re-entering the workforce after time spent caring for family."),
])
def test_return_to_work_programs(title, text):
    assert evidence(title, text + EEO)
    assert is_returnship(job(title, text))


@pytest.mark.parametrize("title, text", [
    # the same words, meaning something else
    ("Financial Analyst", "Model the return on investment of each marketing program."),
    ("Returns Processing Associate", "Process customer returns at our Boulder warehouse."),
    ("Returns Specialist", "Handle return merchandise authorizations."),
    ("Tax Preparer", "Prepare individual tax returns during the season."),
    ("Return to Work Coordinator",
     "Manage our return-to-work program for injured employees under workers' compensation."),
    ("Disability Case Manager", "Run the return to work program and leave of absence cases."),
    ("Reentry Program Coordinator", "Support justice-involved adults through our reentry program after prison."),
    ("Reentry Case Manager", "Help formerly incarcerated clients find housing and work."),
    ("Reentry Systems Engineer", "Design heat shield and atmospheric reentry trajectories for our spacecraft."),
    # an ordinary job: careers breaks welcome, but no program
    ("Senior Software Engineer", "Build payment APIs in Go. We review every application on its merits."),
    ("Backend Engineer", "Ship features weekly. Benefits include a learning budget and a 401(k)."),
    ("Project Manager", "Lead the program. Return calls from clients within a day."),
])
def test_look_alikes_are_not_programs(title, text):
    assert evidence(title, text + EEO) is None


def test_a_program_named_only_in_the_boilerplate_is_not_this_job():
    """A regular job whose "About us" at the end mentions the company's returnship isn't one itself."""
    text = "Build payment APIs in Go and Python. " * 60 + "We also run a returnship for people returning to work."
    assert evidence("Senior Software Engineer", text) is None


def test_a_returner_sees_programs_whatever_their_title():
    f = Filters.from_dict({"titles": ["engineer"], "exclude_titles": ["intern"]})
    program = job("2027 Return to Work Internship", "A paid program for people who took a career break.")
    assert rejection(program, f) == ("title", "title")
    f.returning = True
    assert rejection(program, f) is None
    assert rejection(job("Accountant"), f) == ("title", "title")  # only the programs


def test_returning_is_goals_returning(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies: []\nfilters: {titles: [engineer]}\ngoals: {returning: true}\n")
    cfg = config.load(path)
    assert cfg.goals.returning is True and cfg.filters.returning is True
    path.write_text("companies: []\ngoals: {returning: maybe}\n")
    with pytest.raises(config.ConfigError, match="returning"):
        config.load(path)
    with pytest.raises(ValueError, match="goals"):
        Filters.from_dict({"returning": True})


def test_a_returner_searches_big_boards_for_programs_too():
    class Board:
        source, max_pages, search_words, words_only = "workday", None, [], False
    f = Filters.from_dict({"titles": ["engineer"]})
    assert board_reads(Board, f)["search"] == ["engineer"]
    f.returning = True
    assert board_reads(Board, f)["search"] == ["engineer", "returnship", "return to work", "reentry"]
