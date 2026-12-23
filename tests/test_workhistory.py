"""Work history for a form's Work Experience entries, read from the profile's roles (jobwatch/workhistory.py)."""
# ruff: noqa: E501  (profile and form tables)

import pytest
import yaml

from jobwatch import autofill, config, workhistory
from jobwatch.store import Store


@pytest.mark.parametrize("text, start, end, current", [
    ("Mar 2021 – Present", {"month": "03", "year": "2021"}, None, True),
    ("Jun 2017 – Feb 2021", {"month": "06", "year": "2017"}, {"month": "02", "year": "2021"}, False),
    ("September 2015 - December 2016", {"month": "09", "year": "2015"}, {"month": "12", "year": "2016"}, False),
    ("03/2019 - 08/2020", {"month": "03", "year": "2019"}, {"month": "08", "year": "2020"}, False),
    ("04/2023-Present", {"month": "04", "year": "2023"}, None, True),
    ("2012 – 2016", {"month": "", "year": "2012"}, {"month": "", "year": "2016"}, False),  # no month is made up
    ("2012-2016", {"month": "", "year": "2012"}, {"month": "", "year": "2016"}, False),
    ("May 2020", {"month": "05", "year": "2020"}, {"month": "05", "year": "2020"}, False),
    ("sometime", None, None, False),
    ("13/2020 - 01/2021", None, None, False),
    ("", None, None, False),
])
def test_a_roles_dates_read_as_months(text, start, end, current):
    assert workhistory.parse_dates(text) == (start, end, current)


@pytest.mark.parametrize("org, company, place", [
    ("Northwind Traders, Denver, CO", "Northwind Traders", "Denver, CO"),
    ("Initech, Inc., Boulder, CO", "Initech, Inc.", "Boulder, CO"),
    ("Initech, Inc.", "Initech, Inc.", ""),  # no place: nothing is guessed
    ("Globex (GX)", "Globex (GX)", ""),
    ("Umbrella, Remote", "Umbrella", "Remote"),
])
def test_the_company_and_that_jobs_own_place(org, company, place):
    assert workhistory.split_org(org) == (company, place)


def test_each_role_in_the_profile_newest_first(tmp_path):
    profile = tmp_path / "profile.yaml"
    profile.write_text(yaml.safe_dump({"name": "Jordan Rivera", "roles": [
        {"id": "a", "title": "Platform Engineer", "org": "Initech, Boulder, CO", "dates": "Apr 2022 – Present",
         "bullets": {"deploys": "Ran the  deploy\npipeline for 40 teams", "oncall": "Cut pages by half"}},
        {"id": "b", "title": "SRE", "org": "Globex", "location": "Fort Collins, CO", "dates": "Jan 2018 – Mar 2022"},
        "not a role", {"id": "c"}]}))
    got = workhistory.load(profile)
    assert got == [
        {"title": "Platform Engineer", "company": "Initech", "location": "Boulder, CO",
         "description": "- Ran the deploy pipeline for 40 teams\n- Cut pages by half",
         "start": {"month": "04", "year": "2022"}, "end": None, "current": True},
        {"title": "SRE", "company": "Globex", "location": "Fort Collins, CO", "description": "",  # no bullets: left empty
         "start": {"month": "01", "year": "2018"}, "end": {"month": "03", "year": "2022"}, "current": False}]
    assert workhistory.load(None) == [] and workhistory.load(tmp_path / "none.yaml") == []
    (tmp_path / "bad.yaml").write_text("roles: [")
    assert workhistory.load(tmp_path / "bad.yaml") == []


def test_a_description_is_the_first_bullets_as_written_and_never_cut_mid_bullet():
    many = [f"Bullet {i} " + "word " * 80 for i in range(6)]  # 400 characters each
    got = workhistory.describe(many).split("\n")
    assert len(got) == 2  # a third would pass the 1000-character limit
    assert all(x.startswith("- Bullet") and x.endswith("word") for x in got)  # whole bullets only
    assert len(workhistory.describe([f"Point {i}" for i in range(9)]).split("\n")) == workhistory.DESCRIPTION_BULLETS
    assert workhistory.describe(None) == "" and workhistory.describe({"a": "", "b": None}) == ""
    assert workhistory.describe(["One line"]) == "- One line"


def test_one_bullet_written_twice_goes_once_and_a_tailored_resume_picks_the_bullets(tmp_path):
    bullets = {"long": "Built the fraud alert pipeline that cut review time for the Globex risk team by half",
               "short": "Built the fraud alert pipeline, cutting review time by half",
               "other": "Ran the on-call rotation for eight engineers"}
    assert workhistory.describe(bullets).split("\n") == [f"- {bullets['long']}", f"- {bullets['other']}"]
    (tmp_path / "profile.yaml").write_text(yaml.safe_dump({"roles": [
        {"id": "globex", "title": "SRE", "org": "Globex", "dates": "2019 - 2022", "bullets": bullets}]}), encoding="utf-8")
    (tmp_path / "variants").mkdir()
    (tmp_path / "variants" / "base.yaml").write_text("roles:\n  globex: [long, other]\n", encoding="utf-8")
    (tmp_path / "variants" / "initech.yaml").write_text(
        "extends: base\noutput: jordan_initech\nroles:\n  globex: [other, short, long]\n", encoding="utf-8")
    profile = tmp_path / "profile.yaml"
    for picks in (workhistory.tailored(profile, "jordan_initech", "none"), workhistory.tailored(profile, "", "initech")):
        assert workhistory.load(profile, picks)[0]["description"].split("\n") == [f"- {bullets['other']}", f"- {bullets['short']}"]
    assert workhistory.tailored(profile, "", "none") == {}


def test_the_extension_gets_the_education_beside_the_work_history(watchlist):
    (watchlist.parent / "profile.yaml").write_text(yaml.safe_dump({"education": [
        {"school": "Springfield State University", "degree": "MS in Cybersecurity", "dates": "2019"},
        {"school": "Springfield College", "degree": "Bachelor of Science in Computer Science", "dates": "2013 – 2017"},
        {"school": "Initech Academy", "degree": "Certificate", "field": "Networking"}, "not a school"]}))
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        got = autofill.context(cfg, store, "https://careers.umbrella.example/jobs/42/apply")
    finally:
        store.close()
    assert got["education"] == [
        {"school": "Springfield State University", "degree": "MS in Cybersecurity", "level": "Master's", "field": "Cybersecurity", "year": "2019", "gpa": "", "start_year": "", "end_year": "2019"},
        {"school": "Springfield College", "degree": "Bachelor of Science in Computer Science", "level": "Bachelor's", "field": "Computer Science", "year": "2017", "gpa": "", "start_year": "", "end_year": "2017"},
        {"school": "Initech Academy", "degree": "Certificate", "level": "", "field": "Networking", "year": "", "gpa": "", "start_year": "", "end_year": ""}]  # no level is made up; From is only a written start_year


def test_the_extension_gets_the_work_history_beside_the_watchlist(watchlist):
    (watchlist.parent / "profile.yaml").write_text(yaml.safe_dump({"roles": [
        {"title": "Platform Engineer", "org": "Initech, Boulder, CO", "dates": "Apr 2022 – Present"}]}))
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        got = autofill.context(cfg, store, "https://careers.umbrella.example/jobs/42/apply")
    finally:
        store.close()
    assert got["work_history"][0]["company"] == "Initech" and got["work_history"][0]["current"] is True
