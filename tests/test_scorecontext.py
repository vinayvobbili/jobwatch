"""What the fit scorer reads about you (scoring.context, scorecontext.py): the resume alone by default; with the
setting, your profile's confirmed facts (never one a guardrail forbids, never anything private) and a story digest
made by plain code (no names, no internal names, no figures the resume doesn't state). The preview prints exactly
what is sent, scores record which context made them, and a change of context never makes a score stale. The
profile, stories and people here are made up."""

import json
import sys
from types import ModuleType, SimpleNamespace

import pytest
import yaml

from jobwatch import cli, config, scorecontext, scorestate, watch
from jobwatch.score import ScoringUnavailable, context_of, resume_family, resume_id, score_jobs
from jobwatch.store import Store
from jobwatch.web import App

RESUME = """Dana Acme
Staff Data Engineer at Initech
Engineering: Python, SQL, Airflow, dbt
Cut report lag from 6 hours to 15 minutes for the analytics team
Mentored 4 engineers on data modeling
"""

PROFILE = {
    "name": "Dana Acme",
    "contact": ["dana@example.com", "Boulder, CO"],
    "pay_target": 196000,
    "notes": "Ask the recruiter about the family move",
    "about": {"years": "9 years building data platforms"},
    "skills": {
        "engineering": "Engineering: Python, SQL, Airflow, dbt",
        "go": "Engineering: Python and Go, Kubernetes operators",
        "identity": "Identity: OAuth flows for partner APIs",
        "family_note": "Relocating with family in spring",
        "streaming": "Streaming: Kafka consumers and exactly-once sinks",
        "streaming_alt": "Streaming: Kafka consumers and exactly-once sinks (Python)",
    },
    "roles": [
        {"id": "initech", "title": "Staff Data Engineer", "org": "Initech, Boulder, CO", "dates": "2021 – Present",
         "bullets": {
             "pipelines": "Built streaming pipelines for the analytics team",
             "tenancy": "Designed multi-tenant isolation for the warehouse",
             "pairing": "Teach engineers to use AI coding tools through pair programming and code review",
             "typescript": "Wrote TypeScript for the Angular front ends of the reporting apps",
         }},
        {"id": "bakery", "private": True, "title": "Weekend baker", "org": "Globex Bakery",
         "bullets": {"bread": "Ran the sourdough line"}},
    ],
    "open_source": {"items": {
        "rbac": "Built user accounts and roles into the in-house platform, and used the roles to control which parts "
                "of the app each user can access (role-based access control)"}},
    "education": [{"school": "State University", "degree": "BS in Computer Science", "gpa": "3.9", "dates": "2015"}],
    "certs": {"aws": "AWS Certified Data Engineer"},
}

GUARDRAILS = {"forbidden": [
    {"id": "golang", "pattern": r"(?<![\w-])Go(?=[,;/)]|$|\s)", "case_sensitive": True, "why": "No Go."},
    {"id": "kubernetes", "pattern": "Kubernetes", "why": "Coursework only."},
    {"id": "oauth", "pattern": "OAuth", "why": "No hands-on OAuth."},
    {"id": "multi-tenant", "pattern": "multi-?tenan", "why": "A real gap."},
    {"id": "internal-names", "pattern": "Zephyrdesk", "why": "Internal tool name."},
]}

STORIES = [
    {"id": "report-lag", "title": "Streaming report pipelines at Initech",
     "did": "Rebuilt the nightly batch as a stream with Zephyrdesk alerts; Priya Raman reviewed every change.",
     "hard": "Two teams owned the same tables and disagreed on the schema.",
     "result": "Priya Raman said it saved 120 hours a month. Report lag went from 6 hours to 15 minutes "
               "(user, 2026-10-01).",
     "skills": ["Python", "Airflow", "Zephyrdesk"]},
    {"id": "pager", "title": "Taming the Zephyrdesk pager", "did": "Grouped alerts before they paged anyone.",
     "hard": "Hosts were named three ways.", "result": "Pages per week went from 120 to 35.",
     "skills": ["Python", "on-call"]},
    {"id": "migration", "title": "Bluebox migration", "did": "Moved the services off the old cluster.",
     "hard": "No downtime allowed.", "result": "Moved 40 services in a quarter.", "skills": ["SQL"]},
    {"id": "mentoring", "title": "Mentored engineers on data modeling", "did": "Ran weekly reviews.",
     "hard": "Busy teams.",
     "result": "They did not state a result; ask before using one. The model is an illustration.",
     "skills": ["mentoring"], "avoid": ["weekly reviews"]},
]

FIT = {"score": 65, "must_haves_met": 7, "must_haves_total": 17, "gaps": ["pairing on AI tools"], "summary": ""}


def write_setup(folder, context="resume_facts_stories"):
    (folder / "cv.md").write_text(RESUME)
    (folder / "profile.yaml").write_text(yaml.safe_dump(PROFILE, sort_keys=False))
    (folder / "guardrails.yaml").write_text(yaml.safe_dump(GUARDRAILS, sort_keys=False))
    (folder / "stories.yaml").write_text(yaml.safe_dump(STORIES, sort_keys=False))


@pytest.fixture
def setup(watchlist):
    """The test watchlist with a resume, a profile and its guardrails, and stories beside it."""
    write_setup(watchlist.parent)
    raw = yaml.safe_load(watchlist.read_text())
    raw.update({"resume": "cv.md", "stories": "stories.yaml",
                "scoring": {"backend": "local", "context": "resume_facts_stories", "context_deny": ["Bluebox"]}})
    watchlist.write_text(yaml.safe_dump(raw))
    return watchlist


def set_context(path, mode):
    raw = yaml.safe_load(path.read_text())
    raw["scoring"] = {**raw.get("scoring", {}), "context": mode}
    path.write_text(yaml.safe_dump(raw))


@pytest.fixture
def shortlist(monkeypatch):
    """A stand-in shortlist-ai whose match_jobs takes context; records what each call was given."""
    calls = []

    def extract_job(path, model, cache, **kw):
        return SimpleNamespace(requirements=[])

    def match_jobs(resume, specs, model, *, cache=None, workers=1, progress=None, prompts=None, context=None):
        calls.append({"context": context})
        result = SimpleNamespace(score=65, must_haves_met=7, must_haves_total=17, summary="", requirements=[],
                                 flags=["core requirement 'etl' not met: score capped at 40"])
        gaps = ["pairing on AI tools"]
        return SimpleNamespace(errors={}, matches=[SimpleNamespace(job_id=k, result=result, gaps=gaps) for k in specs])

    def module(name, **attrs):
        m = ModuleType(name)
        m.__dict__.update(attrs)
        return m

    for name, m in {"shortlist_ai": module("shortlist_ai"),
                    "shortlist_ai.backends": module("shortlist_ai.backends", get_backend=lambda name: name),
                    "shortlist_ai.extract": module("shortlist_ai.extract", Cache=lambda d: d, extract_job=extract_job),
                    "shortlist_ai.pipeline": module("shortlist_ai.pipeline", match_jobs=match_jobs),
                    "shortlist_ai.prompts": None, "shortlist_ai.blind": None}.items():
        monkeypatch.setitem(sys.modules, name, m)
    return calls


def test_the_default_is_the_resume_alone_and_keeps_every_score_id(watchlist, tmp_path):
    cfg = config.load(watchlist)
    assert cfg.score_context == "resume" and config.defaults()["scoring"]["context"] == "resume"
    assert cfg.context_id == "" and scorecontext.current(cfg).text == ""  # no profile, no answers: nothing to add
    write_setup(tmp_path)
    cfg = config.load(watchlist)
    ctx = scorecontext.current(cfg)  # a profile adds where you are based (candidatefacts.py), and no profile fact
    assert ctx.text.startswith(scorecontext.CANDIDATE_HEADING) and scorecontext.FACTS_HEADING not in ctx.text
    assert "- Based in the United States (Boulder, CO; the state of Colorado)" in ctx.text and ctx.facts == []
    cv = tmp_path / "cv.md"
    assert resume_id(cv, None, "") == resume_id(cv)  # scores made before the setting keep their id
    with pytest.raises(config.ConfigError, match=r"scoring\.context"):
        set_context(watchlist, "everything")
        config.load(watchlist)


def test_profile_facts_leave_out_forbidden_and_private_lines(setup):
    ctx = scorecontext.build(config.load(setup), "resume_facts")
    assert ctx.text.startswith(scorecontext.CANDIDATE_HEADING)
    text = ctx.text.split(scorecontext.FACTS_HEADING, 1)[1]  # the profile facts, after where you are based
    for sent in ("9 years building data platforms", "Staff Data Engineer at Initech: Built streaming pipelines",
                 "Built user accounts and roles into the in-house platform",  # an open_source item
                 "Wrote TypeScript for the Angular front ends",  # a role bullet, not only the skills list
                 "Teach engineers to use AI coding tools through pair programming and code review",
                 "BS in Computer Science", "AWS Certified Data Engineer",
                 "Streaming: Kafka consumers and exactly-once sinks (Python)"):
        assert sent in text
    for never in ("Go,", "Kubernetes", "OAuth", "multi-tenant", "196000", "family", "sourdough", "Weekend baker",
                  "dana@example.com", "Dana", "Boulder", "State University", "3.9", "2021"):
        assert never not in text, never
    left = {x.what: x.why for x in ctx.left}
    assert left["skills.go"] == "trips the guardrail golang"
    assert left["initech.tenancy"] == "trips the guardrail multi-tenant"
    assert left["skills.engineering"] == "the resume says it already"
    assert left["skills.streaming"] == "a near copy of skills.streaming_alt"  # the longer twin is the one sent
    assert ctx.stories == [] and "Project digest" not in text  # facts only: no story is read


def test_the_story_digest_keeps_resume_style_claims_only(setup):
    ctx = scorecontext.build(config.load(setup))
    lines = [s.line for s in ctx.stories]
    assert lines == [
        "- Streaming report pipelines at Initech: Report lag went from 6 hours to 15 minutes; skills: Python, Airflow",
        "- skills: Python, on-call",  # the title names an internal tool: the story gives only its tags
        "- skills: SQL",              # the title says a word in scoring.context_deny
        "- Mentored engineers on data modeling; skills: mentoring",  # its result is a note to self, not a claim
    ]
    digest = ctx.text.split(scorecontext.STORIES_HEADING)[1]
    for never in ("Priya", "Raman", "Zephyrdesk", "Bluebox", "120", "35", "40", "2026", "user", "nightly batch",
                  "Two teams", "weekly reviews", "ask before"):
        assert never not in digest, never
    why = {s.story: s.dropped for s in ctx.stories}
    lag = why["Streaming report pipelines at Initech"]
    assert "result sentence: word 'Priya' isn't on the resume or in the facts" in lag
    assert "tag Zephyrdesk: trips internal-names" in lag
    assert why["Taming the Zephyrdesk pager"][0] == "title: trips internal-names"
    assert why["Bluebox migration"][0] == "title: trips deny:Bluebox"


def test_a_figure_the_resume_does_not_state_drops_its_sentence():
    vocab = scorecontext.Vocabulary.of(["Cut lag from 6 hours to 15 minutes, 90% of the time, for 140,000+ users"])
    assert vocab.unknown("Lag went from 6 hours to 15 minutes") == ""
    assert vocab.unknown("Lag for 140,000 users, cut 90% of the time") == ""
    assert vocab.unknown("Lag went from 120 hours to 35") == "120"
    assert vocab.unknown("Cut 30% of the lag") == "30%"
    assert vocab.unknown("Three teams adopted it") == "Three"
    assert vocab.unknown("Priya liked it") == "Priya"


def test_a_first_word_you_write_in_lower_case_is_a_word_not_a_name():
    vocab = scorecontext.Vocabulary.of(["Built the pipelines"], also=["while rebuilding the queue", "Priya helped"])
    assert vocab.unknown("Rebuilding the queue") == ""     # "rebuilding" is in your own lower-case writing
    assert vocab.unknown("Priya rebuilt the queue") == "Priya"  # a name is never written in lower case
    assert vocab.unknown("The queue, by Rebuilding") == "Rebuilding"  # only the first word gets the benefit


def test_context_deny_also_keeps_a_fact_out(setup):
    raw = yaml.safe_load(setup.read_text())
    raw["scoring"]["context_deny"] = ["Kafka"]
    setup.write_text(yaml.safe_dump(raw))
    ctx = scorecontext.build(config.load(setup), "resume_facts")
    left = {x.what: x.why for x in ctx.left}
    assert "Kafka" not in ctx.text and left["skills.streaming"] == "trips the guardrail deny:Kafka"


def test_accents_do_not_hide_an_internal_name(setup, tmp_path):
    stories = [{**STORIES[1], "title": "Taming the Zéphyrdesk pager"}]
    (setup.parent / "stories.yaml").write_text(yaml.safe_dump(stories))
    ctx = scorecontext.build(config.load(setup))
    assert ctx.stories[0].dropped[0] == "title: trips internal-names"
    assert "Zéphyrdesk" not in ctx.text


def test_the_preview_prints_exactly_what_is_sent(setup, shortlist, web, capsys):
    cfg = config.load(setup)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    todo = watch.unscored(cfg, store)[:1]
    assert watch.score_entries(cfg, store, todo, progress=lambda m: None) == (1, {})
    ctx = scorecontext.build(cfg)
    assert shortlist == [{"context": ctx.text}] and ctx.text
    cli.main(["-c", str(setup), "scores", "--show-context"])
    out = capsys.readouterr().out
    assert f"== Added to the resume (about {scorecontext.tokens(ctx.sent):,} tokens)\n{ctx.sent}\n" in out
    assert "== The resume" in out and RESUME.strip() in out
    assert scorecontext.LOCAL_ONLY in out and "== Left out (shown here only, never sent)" in out
    fit = store.score(todo[0].job.key, resume_id(cfg.resume, cfg.prompts, cfg.context_id))
    assert fit["context"] == {"mode": "resume_facts_stories", "id": ctx.id}
    store.close()


def test_show_context_for_another_setting_and_as_json(setup, capsys):
    cli.main(["-c", str(setup), "scores", "--show-context", "--context", "resume"])
    out = capsys.readouterr().out
    assert "no profile facts, no stories" in out and "Profile facts:" not in out  # only where you are based is added
    cli.main(["-c", str(setup), "scores", "--show-context", "--context", "resume_facts", "--json"])
    d = json.loads(capsys.readouterr().out)
    assert d["mode"] == "resume_facts" and d["stories"] == [] and d["facts"] and d["local_only"] == ""
    assert d["candidate"][0] == "Based in the United States (Boulder, CO; the state of Colorado)"


def test_scores_record_their_context_and_a_switch_stales_none(setup, shortlist, web, capsys):
    set_context(setup, "resume")
    cfg = config.load(setup)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    key = watch.unscored(cfg, store)[0].job.key
    plain = resume_id(cfg.resume, cfg.prompts)  # a score made before any context (the resume alone)
    store.save_score(key, plain, FIT)
    store.close()

    set_context(setup, "resume_facts_stories")
    cfg = config.load(setup)
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    assert rid == f"{plain}:context-{cfg.context_id}" and context_of(rid) == cfg.context_id
    assert resume_family(rid) == resume_family(plain)  # the same baseline: the resume and the prompts
    store = Store(cfg.state)
    fit = store.score(key, rid)
    assert fit["score"] == 65 and not fit.get("stale")  # stands as made
    s = scorestate.status(cfg, store)
    assert (s["older"], s["other_context"], s["context"]["mode"]) == (0, 1, "resume_facts_stories")
    assert key not in [e.job.key for e in watch.unscored(cfg, store)]  # not scored again on its own
    store.close()

    cli.main(["-c", str(setup), "scores", "--keep"])
    out = capsys.readouterr().out
    assert "Kept 0 scores as made" in out and "1 score made with another scoring.context stand as made too" in out
    cli.main(["-c", str(setup), "scores"])
    assert "1 were made with another scoring.context: they stand as made" in capsys.readouterr().out
    store = Store(cfg.state)
    assert not store.score(key, rid).get("stale")
    store.close()


def test_score_one_job_with_a_context_and_dry_run_saves_nothing(setup, shortlist, web, capsys):
    set_context(setup, "resume")
    cfg = config.load(setup)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    key = watch.unscored(cfg, store)[0].job.key
    store.save_score(key, resume_id(cfg.resume, cfg.prompts, cfg.context_id), FIT)
    before = store.db.execute("SELECT COUNT(*) FROM scores").fetchone()[0]
    store.close()
    cli.main(["-c", str(setup), "score", key, "--force", "--dry-run", "--context", "resume_facts_stories"])
    out = capsys.readouterr().out
    assert "(dry run: nothing saved)" in out
    assert "stored: 65/100, must-haves 7/17 (by an unnamed scorer; read: resume only)" in out
    assert "now: 65/100, must-haves 7/17" in out and "read: Resume, profile facts and a story digest, context" in out
    assert "  gap: pairing on AI tools" in out and "  flag: core requirement 'etl' not met" in out
    assert shortlist[-1]["context"] == scorecontext.build(config.load(setup), "resume_facts_stories").text
    store = Store(cfg.state)
    assert store.db.execute("SELECT COUNT(*) FROM scores").fetchone()[0] == before
    store.close()
    assert config.load(setup).score_context == "resume"  # the watchlist keeps its own
    with pytest.raises(SystemExit, match="--dry-run goes with a job"):
        cli.main(["-c", str(setup), "score", "--dry-run"])


def test_a_shortlist_ai_without_context_refuses_rather_than_scoring_the_resume_alone(tmp_path, monkeypatch):
    def match_jobs(resume, specs, model, *, cache=None, workers=1, progress=None):
        raise AssertionError("never called")
    pipeline = ModuleType("shortlist_ai.pipeline")
    pipeline.match_jobs = match_jobs
    for name, m in {"shortlist_ai": ModuleType("shortlist_ai"), "shortlist_ai.pipeline": pipeline,
                    "shortlist_ai.backends": ModuleType("shortlist_ai.backends"),
                    "shortlist_ai.extract": ModuleType("shortlist_ai.extract")}.items():
        monkeypatch.setitem(sys.modules, name, m)
    sys.modules["shortlist_ai.backends"].get_backend = lambda n: n
    sys.modules["shortlist_ai.extract"].Cache, sys.modules["shortlist_ai.extract"].extract_job = object, object
    with pytest.raises(ScoringUnavailable, match="can't add facts to the resume"):
        score_jobs([], tmp_path / "cv.md", "local", tmp_path, context="- a fact", context_mode="resume_facts")


def test_the_page_api_previews_any_setting(setup):
    app = App(setup)
    d = app.get_scoring_context({"mode": ["resume_facts_stories"]})
    assert d["saved"] == "resume_facts_stories" and d["sent"] and d["stories"] and d["local_only"]
    assert d["tokens"] == d["resume_tokens"] + d["sent_tokens"]
    only = app.get_scoring_context({"mode": ["resume"]})  # the resume and where you are based, no profile fact
    assert only["facts"] == [] and only["candidate"] and scorecontext.CANDIDATE_HEADING in only["sent"]
    with pytest.raises(Exception, match="mode is one of"):
        app.get_scoring_context({"mode": ["all"]})


def test_with_a_real_shortlist_ai_the_preview_is_the_payload(setup, tmp_path):
    """The real pipeline (when installed and new enough) with a stand-in model: the section added to the profile
    it scores is, character for character, the one the preview shows."""
    pipeline = pytest.importorskip("shortlist_ai.pipeline")
    if not hasattr(pipeline, "with_context"):
        pytest.skip("this shortlist-ai takes no context")
    from shortlist_ai.prompts import request_text
    from shortlist_ai.schema import CandidateAssessment, JobSpec, Requirement, Resume

    sent = []

    class Model:
        name, model, reads_documents = "fake", "fake-1", False

        def structured(self, system, content, output_type):
            if output_type is Resume:
                return Resume(full_name="Dana Acme", email=None, phone=None, location=None, links=[], summary=None,
                              experience=[], education=[], skills=["Python"], certifications=[], languages=[])
            sent.append(request_text(content))
            return CandidateAssessment(assessments=[], summary="")

    ctx = scorecontext.build(config.load(setup))
    job = JobSpec(title="Data Engineer", requirements=[Requirement(id="py", description="Python", kind="must_have")])
    pipeline.match_jobs(setup.parent / "cv.md", {"de": job}, Model(), context=ctx.text)
    assert ctx.sent.startswith(pipeline.CONTEXT_HEADING) and ctx.sent in sent[0]
