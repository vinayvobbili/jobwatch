"""The Coaching tab (coaching.py, coachweb.py): the resume checks read pages, bullets and the order of roles from the
person's own resume, a model judges the bullets when one answers (kept until the resume changes) and patterns do when
none does, saying which; the profile checklist keeps its ticks on this computer. The resume and people are made up."""

import json

import pytest

from jobwatch import coaching, coachweb, config
from jobwatch.web import ApiError, App

RESUME = """Dana Rivera
dana.rivera@example.com · (555) 010-2030 · Boulder, CO

Experience
Senior Data Engineer, Initech · 2021 – Present
• Rebuilt the billing pipeline in Python and Airflow, cutting failed runs by 40% and saving
  about 6 hours of manual fixes a week.
• Responsible for the reporting service and its dashboards.
Data Engineer, Globex · 2017 – 2021
• Worked on data quality checks for the warehouse.
• Launched a Kafka event stream that let three teams drop nightly batch jobs.

Education
B.S. Computer Science, State University

Skills
Python, SQL, Airflow, Kafka
"""


def test_bullets_are_rejoined_where_the_pdf_wrapped_them():
    got = coaching.bullets(RESUME)
    assert len(got) == 4
    assert got[0].endswith("saving about 6 hours of manual fixes a week.")
    assert got[1] == "Responsible for the reporting service and its dashboards."


def test_pages_count_the_pdf_page_marks_else_estimate_from_the_words():
    assert coaching.pages("one\fpage two\fpage three\f", "pdftotext") == (3, False)
    assert coaching.pages("word " * 1200, "text") == (3, True)


@pytest.mark.parametrize("bullet, impact", [
    ("Rebuilt the billing pipeline, cutting failed runs by 40%", True),
    ("Launched a Kafka event stream that let three teams drop nightly jobs", True),
    ("Responsible for the reporting service and its dashboards", False),
    ("Worked on data quality checks for the warehouse", False),
])
def test_the_pattern_reading_of_a_bullet(bullet, impact):
    assert coaching.shows_impact(bullet) is impact


def test_the_order_of_roles_from_their_dates():
    assert coaching.role_order(RESUME) == (True, "2021 – Present")
    older_first = RESUME.replace("2021 – Present", "2014 – 2017").replace("2017 – 2021", "2021 – Present")
    assert coaching.role_order(older_first)[0] is False
    assert coaching.role_order("Experience\nAnalyst, Umbrella 2019 – 2022\n") == (None, "")


def test_a_reply_is_read_bullet_by_bullet_and_nonsense_is_refused():
    reply = 'Sure! {"bullets": [{"n": 1, "impact": true}, {"n": 2, "impact": false, "fix": "Say what the dashboards ' \
            'changed."}, {"n": 9, "impact": false}], "recent_first": true, "first_role": "Senior Data Engineer"}'
    got = coaching.parse(reply, 2)
    assert got["impact"] == [True, False] and got["fix"] == ["", "Say what the dashboards changed."]
    assert got["recent_first"] is True and got["first_role"] == "Senior Data Engineer"
    assert coaching.parse("no json here", 2) is None
    assert coaching.parse('{"bullets": []}', 2) is None


@pytest.fixture
def resume_app(watchlist, tmp_path):
    (tmp_path / "resume.txt").write_text(RESUME)
    watchlist.write_text(watchlist.read_text() + "resume: resume.txt\n")
    return App(watchlist)


def test_a_model_reads_the_bullets_once_per_resume_and_says_it_did(resume_app, tmp_path, monkeypatch):
    asked = []

    def ask(cfg, text, items):
        asked.append(items)
        return json.dumps({"bullets": [{"n": n, "impact": n in (1, 4), "fix": "" if n in (1, 4) else "Add the result."}
                                       for n in range(1, len(items) + 1)], "recent_first": True,
                           "first_role": "Senior Data Engineer, Initech"}), "Claude (test)"
    monkeypatch.setattr(coaching, "ask", ask)
    got = coachweb.get_resume(resume_app, {})
    assert got["reader"] == {"kind": "ai", "by": "Claude (test)"} and got["file"] == "resume.txt"
    checks = {c["id"]: c for c in got["checks"]}
    assert checks["length"]["state"] == "pass" and checks["length"]["estimated"]
    assert checks["impact"]["state"] == "fix" and checks["impact"]["vague"] == 2
    assert "2 of 4 bullets" in checks["impact"]["says"]
    assert checks["recent"]["state"] == "pass" and "Initech" in checks["recent"]["says"]
    assert checks["screener"]["state"] == "none"  # nothing scored yet: neither a pass nor a fix
    assert got["total"] == sum(c["state"] != "none" for c in got["checks"])
    assert [b["fix"] for b in got["bullets"]][1] == "Add the result."
    assert "ATS" in got["terms"] and all(c["why"] for c in got["checks"])
    coachweb.get_resume(resume_app, {})
    assert len(asked) == 1  # kept: the same resume isn't read twice
    coachweb.post_resume(resume_app, {})
    assert len(asked) == 2  # Check again asks afresh
    (tmp_path / "resume.txt").write_text(RESUME + "• Mentored two new engineers through their first launches.\n")
    coachweb.get_resume(resume_app, {})
    assert len(asked) == 3  # a changed resume is read again


def test_with_no_model_the_patterns_read_it_and_say_so(resume_app, monkeypatch):
    def no_model(*_):
        raise coaching.NoModel("none set up")
    monkeypatch.setattr(coaching, "ask", no_model)
    got = coachweb.get_resume(resume_app, {})
    assert got["reader"]["kind"] == "pattern"
    assert [b["impact"] for b in got["bullets"]] == [True, False, False, True]
    assert {c["id"]: c["state"] for c in got["checks"]}["recent"] == "pass"


def test_no_resume_is_an_empty_state_not_an_error(watchlist):
    got = coachweb.get_resume(App(watchlist), {})
    assert got["has_resume"] is False and got["checks"] == []


def test_profile_ticks_are_kept_here_and_only_for_items_it_has(watchlist):
    app = App(watchlist)
    first = coachweb.get_profile(app, {})
    assert first["done"] == 0 and first["total"] == len(coachweb.item_ids()) >= 9
    got = coachweb.post_profile(app, {"id": "headline", "done": True})
    assert got["done"] == 1
    assert next(i for g in got["groups"] for i in g["items"] if i["id"] == "headline")["done"]
    assert coachweb.ticks(config.load(watchlist)).keys() == {"headline"}
    assert coachweb.post_profile(app, {"id": "headline", "done": False})["done"] == 0
    with pytest.raises(ApiError, match="no checklist item"):
        coachweb.post_profile(app, {"id": "nonsense", "done": True})


def test_every_check_and_item_has_its_words():
    ids = [c["id"] for c in coaching.advice("resume")["checks"]]
    assert ids == ["length", "impact", "recent", "keywords", "format", "screener"]
    for c in coaching.advice("resume")["checks"]:
        assert c["title"] and c["pass"] and c["fix"] and c["why"].strip(), c["id"]
    for g in coaching.advice("profile")["groups"]:
        assert g["title"] and g["items"], g["id"]
        for i in g["items"]:
            assert i["title"] and i["how"] and i["why"].strip(), i["id"]
    assert len(coachweb.item_ids()) == len(set(coachweb.item_ids()))
