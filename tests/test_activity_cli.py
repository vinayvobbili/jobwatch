"""`jobwatch activity`: --match (regex, repeatable), --limit after matching, --width, --count, with --kind, --since."""

import pytest

from jobwatch import cli, config
from jobwatch.store import Store


@pytest.fixture
def log(watchlist):
    """A state with a few invented entries, oldest first, and the function that runs the command on it."""
    store = Store(config.load(watchlist).state)
    store.log("mail", "Read Initech: Security Engineer from linkedin.com (automatic)", by="schedule")
    store.log("mail", "Read Globex: Data Engineer from indeed.com (auto-read)", detail=["Pay: 150K"])
    store.log("boards", "Checked 3 boards: 2 new jobs for you", detail=["New: Umbrella: Platform Engineer"])
    store.log("score", "Scored 70/100 Initech: Staff Data Engineer (automatic)")
    store.log("score", "Scored 41/100 Globex: Intern", ok=False)
    store.log("mail", "Read Umbrella: Analyst from linkedin.com (by hand)")
    store.db.execute("UPDATE activity SET at='2020-01-01T09:00:00+00:00' WHERE text LIKE '%Intern%'")
    store.db.commit()
    store.close()

    def run(capsys, *args):
        cli.main(["-c", str(watchlist), "activity", *args])
        return capsys.readouterr().out.splitlines()
    return run


def test_match_is_a_case_insensitive_regex_on_the_text(log, capsys):
    out = log(capsys, "--match", "AUTOMATIC|auto-read")
    assert len(out) == 3
    assert "Initech: Security Engineer" in out[0] and "Globex: Data Engineer" in out[1] and "Staff Data" in out[2]


def test_several_matches_mean_any_of_them(log, capsys):
    out = log(capsys, "--match", "by hand", "--match", "Intern")
    assert len(out) == 2 and "Intern" in out[0] and "by hand" in out[1]  # oldest first: the 2020 one leads
    assert len(log(capsys, "--match", "by hand", "--match", "Security")) == 2


def test_match_reads_the_detail_lines_only_with_details(log, capsys):
    assert log(capsys, "--match", "Platform Engineer") == ["No activity matching."]
    out = log(capsys, "--match", "Platform Engineer", "--details")
    assert len(out) == 2 and "Checked 3 boards" in out[0] and "New: Umbrella: Platform Engineer" in out[1]
    out = log(capsys, "--match", "150K", "--details")
    assert "Read Globex" in out[0] and "Pay: 150K" in out[1]


def test_limit_takes_the_newest_matches_and_the_output_stays_oldest_first(log, capsys):
    out = log(capsys, "--match", "Read ", "--limit", "2")
    assert len(out) == 2 and "Globex: Data Engineer" in out[0] and "Umbrella: Analyst" in out[1]
    # the limit applies after matching: the newest entries overall don't match, and the match still comes back
    out = log(capsys, "--match", "automatic", "--limit", "1")
    assert len(out) == 1 and "Staff Data Engineer" in out[0]
    assert len(log(capsys, "--limit", "2")) == 2  # without --match, as before


def test_width_cuts_every_line_with_an_ellipsis(log, capsys):
    out = log(capsys, "--match", "Security", "--width", "30")
    assert len(out) == 1 and len(out[0]) == 30 and out[0].endswith("…")
    out = log(capsys, "--match", "Platform", "--details", "--width", "40")
    assert len(out) == 2 and all(len(line) <= 40 for line in out) and out[1].endswith("…")
    full = log(capsys, "--match", "Security")
    assert log(capsys, "--match", "Security", "--width", "0") == full and full[0].endswith("(schedule)")
    assert log(capsys, "--match", "Security", "--width", "500") == full  # short lines are left as they are


def test_count_prints_how_many_match(log, capsys):
    assert log(capsys, "--count") == ["6"]
    assert log(capsys, "--count", "--match", "automatic|auto-read") == ["3"]
    assert log(capsys, "--count", "--match", "nothing like this") == ["0"]
    assert log(capsys, "--count", "--match", "Read", "--limit", "1") == ["3"]  # every match, not the newest N


def test_an_invalid_regex_is_a_plain_error(log, capsys):
    with pytest.raises(SystemExit, match=r"jobwatch: --match: not a valid regex \(.*unterminated"):
        log(capsys, "--match", "Initech (")


def test_match_combines_with_kind_and_since(log, capsys):
    out = log(capsys, "--match", "automatic", "--kind", "score")
    assert len(out) == 1 and "Staff Data Engineer" in out[0]
    assert len(log(capsys, "--match", "Data Engineer", "--kind", "mail")) == 1
    assert len(log(capsys, "--match", "Globex")) == 2
    out = log(capsys, "--match", "Globex", "--since", "today")  # the Intern entry is from 2020
    assert len(out) == 1 and "Data Engineer" in out[0]
    assert log(capsys, "--count", "--since", "today", "--match", "Globex") == ["1"]
    assert log(capsys, "--match", "Intern", "--since", "today") == ["No activity since today matching."]
