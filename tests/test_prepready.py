"""Which queued jobs are ready to review and apply (prepready.py): a tailored resume, an ATS check of that resume that
passes the bar, and a place in Apply next's order. No cover letter is needed: the extension drafts one when a form asks
(coverlive.py). Made-up data."""

import pytest

from jobwatch import prepready

READY = {"tailored": True, "ats_done": True, "gate_ok": True, "rank": 1, "closed": False, "status": "queued"}


def test_a_finished_packet_in_the_order_is_ready_with_no_cover_letter():
    assert prepready.blocked(**READY) == ""


@pytest.mark.parametrize("change, why", [
    ({"tailored": False}, "no tailored resume"),  # a general resume never counts
    ({"ats_done": False}, "no ATS check of this resume"),
    ({"gate_ok": False}, "under the ready bar"),
    ({"rank": None}, "not now"),  # an application limit, one in flight at the company in 30 days, on hold, a duplicate
    ({"closed": True}, "the posting is closed"),
    ({"status": "skipped"}, "already acted on"),
    ({"status": "applied"}, "already acted on"),
])
def test_each_thing_that_blocks_keeps_a_job_out(change, why):
    assert prepready.blocked(**{**READY, **change}) == why


def test_an_older_or_general_resume_ats_check_is_not_done():
    assert prepready._ats_done({"score": 80})
    assert not prepready._ats_done({"score": 80, "older": True})
    assert not prepready._ats_done({"score": 80, "tailored": False})
    assert not prepready._ats_done(None)


def test_prepared_at_is_the_runs_finish_else_the_newest_document():
    state = {"resume": {"made": "2026-12-20T22:00:00-05:00"}, "cover": {"made": "2026-12-20T22:40:00-05:00"}}
    ran = {"state": "ready", "finished": "2026-12-20T23:12:00-05:00"}
    assert prepready._at(state, ran) == "2026-12-20T23:12:00-05:00"
    assert prepready._at(state, None) == "2026-12-20T22:40:00-05:00"
    assert prepready._at({}, None) == ""
