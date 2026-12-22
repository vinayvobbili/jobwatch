"""A company's limit on applications (applylimit.py): the count and the day the next one opens, and `jobwatch limit`
setting it so the queue leaves that company's jobs under Not now. Made-up companies (conftest's boards)."""

from datetime import date, timedelta

import pytest

from jobwatch import applylimit, cli

from .test_applynext_surfaces import queued  # noqa: F401  (the fixture: three queued jobs, Globex's among them)


def test_every_application_in_the_window_counts_and_the_oldest_leaving_opens_the_next():
    limit = applylimit.Limit("Initech", 2, 60, "set")
    # two inside the window (a rejection counts as much as a pending one), one long gone, one with no day
    sent = ["2026-11-04", "2026-12-01", "2026-08-01", ""]
    s = applylimit.standing(limit, sent, date(2026, 12, 21))
    assert s.used == ("2026-11-04", "2026-12-01") and s.full and s.left == 0
    assert s.opens == "2027-01-03"  # Nov 4 + 60 days
    assert s.chip == "2 of 2 used, opens Jan 3"
    assert "Nov 4, Dec 1" in s.why and s.why.endswith("opens Jan 3")
    # on the day it opens, Nov 4 has left the window: one slot is free
    later = applylimit.standing(limit, sent, date(2027, 1, 3))
    assert later.used == ("2026-12-01",) and not later.full and later.opens is None
    assert later.chip == "1 of 2 used, 1 left"
    # more sent than allowed (the same day twice counts twice): the next opens when enough have left
    over = applylimit.standing(applylimit.Limit("Globex", 1, 30, "set"), ["2026-12-01", "2026-12-10", "2026-12-10"],
                               date(2026, 12, 21))
    assert len(over.used) == 3 and over.opens == "2027-01-09"


def test_the_command_sets_lists_and_clears_and_the_queue_waits_until_it_opens(queued, tmp_path, capsys):  # noqa: F811
    c = ["-c", str(queued)]
    cli.main([*c, "mark", "applied", "bbbb-2222"])  # Globex's other role, applied today
    capsys.readouterr()
    cli.main([*c, "limit", "set", "Globex", "1", "60"])
    opens = date.today() + timedelta(days=60)
    said = capsys.readouterr().out
    assert said.startswith("Globex: 1 application per 60 days; 1 of 1 used, opens ") and opens.strftime("%b") in said
    out = tmp_path / "queue.md"
    cli.main([*c, "queue", "-o", str(out)])
    not_now = out.read_text().split("## Not now")[1]
    assert "Application limit: Globex takes 1 application per 60 days and you sent 1" in not_now
    cli.main([*c, "limit", "list"])
    assert "Globex: 1 application per 60 days" in capsys.readouterr().out
    cli.main([*c, "limit", "clear", "globex"])
    assert "limit cleared" in capsys.readouterr().out
    cli.main([*c, "limit", "list"])
    assert "No company has a limit" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="at least 1 application"):
        cli.main([*c, "limit", "set", "Globex", "0", "60"])
