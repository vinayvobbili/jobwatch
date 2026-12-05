"""The list of return-to-work programs (data/returnships.yaml) and `jobwatch returnships --check`: what a page read
again says about its program, and --mark dating the ones that passed. Pages here are made up; nothing reaches the
network."""

from datetime import date

import pytest

from jobwatch import returnprograms, sources
from jobwatch.returnprograms import CHANGED, GONE, OK, UNCHECKED, Program, check_one, load, mark

LIST = """\
# a comment that stays
programs:
  - company: Globex
    program: Relaunch Fellowship
    url: https://globex.example/relaunch
    who: A career break of two years or more
    length: 12 weeks
    where: Boulder, CO
    verified: 2026-01-05
  - company: Initech
    program: Return to Work
    url: https://initech.example/rtw
    verified: 2026-01-05
"""


def test_the_shipped_list_is_complete():
    """Every program has a company, a name, an https link and the day it was last read."""
    programs = load()
    assert programs
    for p in programs:
        assert p.company and p.program and p.url.startswith("https://") and p.who
        assert date.fromisoformat(p.verified)
    assert len({p.url for p in programs}) == len(programs)


def test_a_program_without_a_link_is_refused(tmp_path):
    f = tmp_path / "list.yaml"
    f.write_text("programs:\n  - {company: Globex, program: Relaunch}\n")
    with pytest.raises(ValueError, match="https url"):
        load(f)


GLOBEX = Program("Globex", "Relaunch Fellowship", "https://globex.example/relaunch")


def reader(answer):
    def read(url):
        if isinstance(answer, Exception):
            raise answer
        return answer
    return read


@pytest.mark.parametrize("answer, result", [
    ("<h1>Relaunch Fellowship</h1><p>A returnship for people back after a career break.</p>", OK),
    ("<h1>Careers</h1><p>Join our Welcome Back program.</p>", OK),
    ("<h1>Careers at Globex</h1><p>Explore internships and graduate roles.</p>", CHANGED),
    ("<script>var returnship = 1;</script><p>Explore our open roles.</p>", CHANGED),  # only in a script: not said
    (sources.NotFound("https://globex.example/relaunch: HTTP 404"), GONE),
    (sources.Unavailable("https://globex.example/relaunch: redirected to the site's home page"), GONE),
    (sources.Refused("https://globex.example/relaunch: HTTP 403"), UNCHECKED),
    (sources.Slow("https://globex.example/relaunch: timed out"), UNCHECKED),
])
def test_check_one(answer, result):
    assert check_one(GLOBEX, reader(answer)).result == result


def test_a_radware_check_page_is_a_bot_challenge():
    page = ("<html><head><title>Radware Page</title></head>"
            "<body>Verifying your browser before proceeding...</body></html>")
    assert sources.challenge_page(page)


def test_mark_dates_only_the_ones_that_passed(tmp_path):
    f = tmp_path / "list.yaml"
    f.write_text(LIST)
    globex, initech = load(f)
    results = [returnprograms.Checked(globex, OK), returnprograms.Checked(initech, UNCHECKED, "HTTP 403")]
    assert mark(results, f, today=date(2026, 12, 4)) == 1
    text = f.read_text()
    assert text.startswith("# a comment that stays")
    assert [p.verified for p in load(f)] == ["2026-12-04", "2026-01-05"]
    assert mark(results, f, today=date(2026, 12, 4)) == 0  # already today's
