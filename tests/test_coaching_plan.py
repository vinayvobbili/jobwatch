"""Coaching's planner parts: the Roles section (rolefit.py, rolegroups.py) groups the stored fit scores by kind of role
with no model asked for a number, and names the kinds with a model once per title (patterns with none); the Skills
section's practice projects (practice.py) are written by a model once and kept, plain without one, and a done tick is
kept without touching the resume. Jobs, companies and people are made up."""

import json

import pytest

from jobwatch import coachweb, config, practice, promptbook, rolefit, rolegroups
from jobwatch.coaching import NoModel
from jobwatch.models import Job
from jobwatch.score import resume_id
from jobwatch.store import Store
from jobwatch.web import ApiError, App


def _row(title, score, gaps=(), pay=None, currency="USD"):
    low, high = pay or (None, None)
    return {"key": f"k:{title}:{score}", "title": title, "company": "Initech", "score": score, "gaps": list(gaps),
            "salary_min": low, "salary_max": high, "currency": currency}


def test_kinds_average_their_scores_and_take_the_middle_of_the_posted_pay():
    rows = [_row("Data Engineer", 80, ["Kafka"], (120_000, 160_000)),
            _row("Senior Data Engineer", 70, ["Kafka", "Degree"], (130_000, 170_000)),
            _row("Data Engineer II", 90, [], (0, 150_000)),  # only the top given: counted as both ends
            _row("Product Manager", 55, ["Roadmaps"]),
            _row("Product Manager", 45, [])]
    kinds = {"data engineer": "Data engineering", "senior data engineer": "Data engineering",
             "data engineer ii": "Data engineering", "product manager": "Product management"}
    got = rolefit.build(rows, kinds)
    assert [k["name"] for k in got] == ["Data engineering", "Product management"]  # the second has fewer than FEW
    data = got[0]
    assert (data["jobs"], data["average"], data["best"], data["strong"]) == (3, 80, 90, 2)
    assert data["pay"] == {"low": 130_000, "high": 160_000, "currency": "USD", "jobs": 3, "span": "$130K–$160K"}
    assert data["gaps"][0] == {"name": "Kafka", "jobs": 2}
    assert [e["score"] for e in data["examples"]] == [90, 80, 70]
    assert got[1]["pay"] is None and got[1]["titles"] == 1


def test_a_gap_is_counted_under_its_skill_or_blocker_name():
    skills = rolefit.learn.catalog()
    assert rolefit.gap_name("Hands-on Kubernetes in production", skills) == "Kubernetes"
    assert rolefit.gap_name("Active TS/SCI clearance", skills) == "Security clearance"
    assert rolefit.gap_name("Experience selling to hospitals", skills) == "Experience selling to hospitals"


def test_titles_are_named_by_a_model_once_and_by_patterns_with_none(watchlist, monkeypatch):
    cfg = config.load(watchlist)
    asked = []

    def ask(cfg, titles, known):
        asked.append((titles, known))
        return json.dumps({"kinds": [{"name": "Security engineering", "titles": list(range(1, len(titles) + 1))}]}), \
            "Claude (test)"
    monkeypatch.setattr(rolegroups, "ask", ask)
    got, reader = rolegroups.kinds(cfg, ["Detection Engineer", "detection  engineer", "SOC Analyst"])
    assert got == {"detection engineer": "Security engineering", "soc analyst": "Security engineering"}
    assert reader == {"kind": "ai", "by": "Claude (test)"}
    assert asked[0][0] == ["detection engineer", "soc analyst"]  # the most common first, each once
    rolegroups.kinds(cfg, ["Detection Engineer", "Threat Hunter"])
    assert asked[1] == (["threat hunter"], ["Security engineering"])  # only the new title, with the kinds named
    rolegroups.kinds(cfg, ["Detection Engineer", "Threat Hunter"])
    assert len(asked) == 2  # nothing new: nothing asked

    def no_model(*_):
        raise NoModel("none set up")
    monkeypatch.setattr(rolegroups, "ask", no_model)
    got, reader = rolegroups.kinds(cfg, ["Threat Hunter", "Pastry Chef"], fresh=True)
    assert got == {"threat hunter": "Cyber & security", "pastry chef": "Other"} and reader["kind"] == "pattern"


def test_a_reply_naming_kinds_is_read_and_nonsense_is_left_out():
    reply = 'Here: {"kinds": [{"name": "Data work", "titles": [1, 3, 9]}, {"name": "", "titles": [2]}, "x"]}'
    assert rolegroups.parse(reply, 3) == {0: "Data work", 2: "Data work"}
    assert rolegroups.parse("no json", 3) == {}


def test_the_roles_section_reads_the_stored_scores(watchlist, tmp_path, monkeypatch):
    (tmp_path / "cv.md").write_text("Python, SQL")
    watchlist.write_text(watchlist.read_text() + "resume: cv.md\n")
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    jobs = [Job("greenhouse", "acme", str(n), title, f"https://example.com/{n}", salary_min=pay, salary_max=pay)
            for n, (title, pay) in enumerate([("Data Engineer", 150_000), ("Data Engineer", 170_000),
                                              ("Pastry Chef", None)])]
    store.sync("greenhouse", "acme", jobs)
    rid = resume_id(cfg.resume, cfg.prompts)
    for job, score in zip(jobs, (82, 74, 30), strict=True):
        store.save_score(job.key, rid, {"score": score, "gaps": ["Kafka · Go"], "summary": ""})
    store.close()
    monkeypatch.setattr(rolegroups, "ask", lambda *_: (_ for _ in ()).throw(NoModel("none")))
    got = coachweb.get_roles(App(watchlist), {})
    assert got["jobs"] == 3 and got["reader"]["kind"] == "pattern" and got["strong_at"] == 75
    software = got["kinds"][0]
    assert (software["name"], software["jobs"], software["average"]) == ("Software engineering", 2, 78)
    assert software["pay"]["span"] == "$160K" and [g["name"] for g in software["gaps"]] == ["Kafka and streaming", "Go"]
    assert got["kinds"][1]["name"] == "Other"


def test_a_project_is_written_once_by_a_model_and_kept(watchlist, monkeypatch):
    cfg = config.load(watchlist)
    asked = []

    def ask(cfg, names):
        asked.append(names)
        return json.dumps({"projects": [{"n": n, "title": f"Ship a tiny {g} demo", "steps": ["Plan", "Build", "Show"],
                                         "evidence": "A public repo", "time": "a weekend"}
                                        for n, g in enumerate(names, 1)]}), "Claude (test)"
    monkeypatch.setattr(practice, "ask", ask)
    gaps = [{"id": "kubernetes", "name": "Kubernetes"}, {"id": "gap:go", "name": "Go"}, {"id": "BAD ID", "name": "x"}]
    got = practice.projects(cfg, gaps)["projects"]
    assert set(got) == {"kubernetes", "gap:go"} and got["kubernetes"]["kind"] == "ai"
    assert got["kubernetes"]["title"] == "Ship a tiny Kubernetes demo" and got["kubernetes"]["done"] == ""
    practice.projects(cfg, gaps)
    assert asked == [["Kubernetes", "Go"]]  # kept: not asked again
    practice.projects(cfg, gaps, fresh="gap:go")
    assert asked[-1] == ["Go"]  # a new idea for one gap asks for that one only


def test_with_no_model_a_plain_project_is_shown_and_not_kept(watchlist, monkeypatch):
    cfg = config.load(watchlist)

    def no_model(*_):
        raise NoModel("none set up")
    monkeypatch.setattr(practice, "ask", no_model)
    got = practice.projects(cfg, [{"id": "rag", "name": "RAG"}])["projects"]["rag"]
    assert got["kind"] == "plain" and "RAG" in got["title"] and len(got["steps"]) >= 3
    assert practice.kept(cfg)["projects"] == {}


def test_a_done_tick_is_kept_and_never_touches_the_resume(watchlist, tmp_path):
    resume = tmp_path / "cv.md"
    resume.write_text("Python, SQL")
    watchlist.write_text(watchlist.read_text() + "resume: cv.md\n")
    app = App(watchlist)
    assert coachweb.post_practice_done(app, {"id": "kubernetes", "done": True})["done"]
    assert practice.kept(config.load(watchlist))["done"].keys() == {"kubernetes"}
    assert resume.read_text() == "Python, SQL"
    assert coachweb.post_practice_done(app, {"id": "kubernetes", "done": False})["done"] == ""
    with pytest.raises(ApiError, match="no practice project"):
        coachweb.post_practice_done(app, {"id": "../../x", "done": True})


def test_a_reply_with_projects_is_read_and_one_without_steps_left_out():
    reply = '{"projects": [{"n": 1, "title": "Build a CLI", "steps": ["a", "b"]}, {"n": 2, "title": "No steps"}]}'
    assert practice.parse(reply, 2) == {0: {"title": "Build a CLI", "steps": ["a", "b"], "evidence": "", "time": ""}}


@pytest.mark.parametrize("name", ["role_kinds", "practice_project"])
def test_the_planner_prompts_are_in_the_registry_and_render(name):
    text = promptbook.render(None, name)
    assert "JSON only" in text and "{" in text and promptbook.entry(name).group == "Writing"
