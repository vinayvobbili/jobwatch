"""Gaps the fit scorer lists that the profile states but the resume doesn't show (profilegaps.py, `profile-gaps`)."""

import json

import pytest
import yaml

from jobwatch import cli, config, profilegaps
from jobwatch.profilegaps import audit, facts, job_view, terms
from jobwatch.score import resume_id
from jobwatch.store import Store

PROFILE = {
    "name": "Jane Doe",
    "skills": {"engineering": "Engineering: Python (advanced), FooQL, Barpy; Zapcon, Linux",
               "quux": "Quux Platform: QuuxDB administration"},
    "roles": [{"id": "initech", "title": "Engineer", "bullets": {
        "pipeline": "Built the Barpy ingest pipeline on QuuxDB for Initech's claims team",
        "mentoring": "Mentor 2 engineers on code quality"}}],
    "education": [{"degree": "BS in Computer Science"}],
}
RESUME = "Jane Doe\nEngineering: Python (advanced), FooQL; Zapcon, Linux\nMentor 2 engineers on code quality\n"


def fit(gaps, requirements=None):
    return {"score": 55.0, "must_haves_met": 1, "must_haves_total": 3, "gaps": list(gaps), "summary": "ok",
            "flags": [], **({"requirements": requirements} if requirements else {})}


# -- reading names out of a gap

def test_a_list_of_names_is_read_with_its_lowercase_tools():
    assert terms("Production Python: FooQL, Barpy, bazkit, zorbx (1000+ test suite experience)") == [
        "Python", "FooQL", "Barpy", "bazkit", "zorbx"]


def test_the_words_around_a_name_come_off():
    assert terms("Strong experience with QuuxDB") == ["QuuxDB"]
    assert terms("Hands-on expertise in Zentro and GlimmerJS, or similar") == ["Zentro", "GlimmerJS"]


def test_an_acronym_pair_keeps_its_slash():
    assert "CI/CD" in terms("Pipelines: CI/CD, ArgoFlux, Helmsly")


def test_a_sentence_with_no_names_gives_none():
    assert terms("Servant leadership mindset: removes blockers, teaches through questions") == []
    assert terms("Highly collaborative; challenges ideas constructively") == []


def test_years_and_everyday_lowercase_words_are_not_names():
    assert terms("8+ years of FooQL") == ["FooQL"]
    # routing and integration are words, not tools, even in a list of names
    assert terms("FooQL, Barpy, routing, integration") == ["FooQL", "Barpy"]


def test_lowercase_words_count_only_in_a_list_of_mostly_names():
    assert terms("backend, frontend, bazkit, zorbx") == []


# -- the profile's facts

def test_every_fact_has_the_id_it_sits_under():
    got = dict(facts(PROFILE))
    assert got["engineering"].startswith("Engineering: Python")
    assert got["pipeline"].startswith("Built the Barpy")
    assert ("degree", "BS in Computer Science") in facts(PROFILE)


# -- the audit

def scored():
    return [("a", fit(["Production Python: FooQL, Barpy (1000+ test suite experience)", "Kubernetes and Zentro"])),
            ("b", fit(["Barpy and QuuxDB", "Zentro, Kubernetes"])),
            ("c", fit(["Barpy", "Must hold an active security clearance with Zentro"])),
            ("d", fit(["Glimmer", "FooQL, QuuxDB"]))]


def test_names_are_sorted_into_the_three_lists_with_job_counts():
    found = {t.name: t for t in audit(scored(), facts(PROFILE), RESUME)}
    assert found["Barpy"].kind == "profile_only" and len(found["Barpy"].jobs) == 3
    assert found["Barpy"].fact_ids == ["engineering", "pipeline"]
    assert found["QuuxDB"].kind == "profile_only" and found["QuuxDB"].fact_ids == ["pipeline", "quux"]
    assert found["FooQL"].kind == "on_resume" and len(found["FooQL"].jobs) == 2
    assert found["Kubernetes"].kind == "neither" and len(found["Kubernetes"].jobs) == 2
    # Zentro: the clearance gap is no resume line's to close, so only a and b count
    assert len(found["Zentro"].jobs) == 2


def test_a_name_fewer_jobs_list_is_left_out():
    names = [t.name for t in audit(scored(), facts(PROFILE), RESUME)]
    assert "Glimmer" not in names
    assert "Glimmer" in [t.name for t in audit(scored(), facts(PROFILE), RESUME, min_jobs=1)]


def test_most_jobs_first():
    found = audit(scored(), facts(PROFILE), RESUME)
    assert found[0].name == "Barpy"


def test_the_report_names_each_list():
    text = profilegaps.render(audit(scored(), facts(PROFILE), RESUME), 4)
    assert "In your profile, not on your resume" in text and "- Barpy: 3 jobs; profile: engineering, pipeline" in text
    assert "On your resume, still a gap" in text and "In neither" in text


def test_one_job_shows_each_gap_with_the_scorer_s_reason():
    rows = job_view(fit(["Barpy and QuuxDB"], [{"requirement": "Barpy and QuuxDB", "verdict": "not_met",
                                                  "kind": "must_have", "reasoning": "No Barpy shown."}]),
                    facts(PROFILE), RESUME)
    assert rows[0]["reasoning"] == "No Barpy shown."
    assert [(t["term"], t["on_resume"]) for t in rows[0]["terms"]] == [("Barpy", False), ("QuuxDB", False)]


def test_a_score_without_its_gaps_list_gives_its_missing_requirements():
    assert profilegaps.gap_lines({"gaps": [], "requirements": [
        {"requirement": "FooQL", "verdict": "not_met"}, {"requirement": "Barpy", "verdict": "met"}]}) == ["FooQL"]


# -- the command

@pytest.fixture
def scored_watchlist(web, watchlist):
    cli.main(["-c", str(watchlist), "fetch"])
    cv = watchlist.parent / "cv.md"
    cv.write_text(RESUME)
    (watchlist.parent / "profile.yaml").write_text(yaml.safe_dump(PROFILE))
    config.save(watchlist, {"resume": str(cv)})
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    rid = resume_id(cfg.resume)
    for key, f in scored():
        store.save_score(f"manual:initech:{key}", rid, f)
    store.save_score("lever:globex:aaaa-1111", rid, fit(["Barpy and QuuxDB"]))
    store.close()
    return watchlist


def test_the_command_lists_fix_candidates(scored_watchlist, capsys):
    cli.main(["-c", str(scored_watchlist), "profile-gaps"])
    out = capsys.readouterr().out
    assert "across 5 scored jobs" in out
    assert "- Barpy: 4 jobs; profile: engineering, pipeline; not on resume" in out


def test_the_command_as_json(scored_watchlist, capsys):
    cli.main(["-c", str(scored_watchlist), "profile-gaps", "--format", "json"])
    got = json.loads(capsys.readouterr().out)
    assert got["jobs"] == 5 and {"term": "Kubernetes", "kind": "neither"}.items() <= next(
        t for t in got["terms"] if t["term"] == "Kubernetes").items()


def test_the_command_for_one_job(scored_watchlist, capsys):
    cli.main(["-c", str(scored_watchlist), "profile-gaps", "--job", "aaaa-1111"])
    out = capsys.readouterr().out
    assert "lever:globex:aaaa-1111: 1 gaps" in out and "Barpy: profile: engineering, pipeline; not on resume" in out


def test_another_resume_can_be_checked(scored_watchlist, capsys, tmp_path):
    other = tmp_path / "rebuilt.md"
    other.write_text(RESUME + "Barpy, QuuxDB\n")
    cli.main(["-c", str(scored_watchlist), "profile-gaps", "--resume", str(other)])
    out = capsys.readouterr().out
    assert "- Barpy: 4 jobs; profile: engineering, pipeline; on resume" in out


def test_no_profile_is_an_error(scored_watchlist):
    (scored_watchlist.parent / "profile.yaml").unlink()
    with pytest.raises(SystemExit):
        cli.main(["-c", str(scored_watchlist), "profile-gaps", "--profile", str(scored_watchlist.parent / "none.yaml")])
