"""Where you live and may work, as the fit scorer is told it (candidatefacts.py): the blind profile drops the home
location, so a posting's "Based in the United States" or "no sponsorship" requirement showed as an unmet gap. The
profile, the answers and the town here are made up."""

import sys
from types import ModuleType, SimpleNamespace

import pytest
import yaml

from jobwatch import candidatefacts, config, scorecontext, watch
from jobwatch.candidatefacts import lines
from jobwatch.score import resume_id
from jobwatch.store import Store

PHONE = " ".join(["+1", "555", "010", "0100"])  # made up, built from parts
PROFILE = {"name": "Dana Acme", "contact": ["dana@example.com", PHONE, "Boulder, CO"]}
ANSWERS = {
    "contact": {"address": "12 Elm St, Boulder, CO 80301", "location_on_resume": "Boulder, CO"},
    "work_authorization": {"authorized_us": True, "sponsorship_now_or_future": False,
                           "status": "Permanent resident", "citizenship": ["Atlantis"],
                           "lpr_since": "2020-01-02", "date_of_birth": "1990-03-04"},
}


def test_the_country_the_region_remote_and_work_authorization_are_all_stated():
    got = lines(PROFILE, ANSWERS)
    assert got == [
        "Based in the United States (Boulder, CO; the state of Colorado)",
        "Open to remote work within the United States",
        "Authorized to work in the United States; needs no visa sponsorship now or in the future",
    ]


def test_nothing_private_is_sent_beside_them():
    text = "\n".join(lines(PROFILE, ANSWERS))
    for never in ("Elm", "80301", "Permanent", "Atlantis", "2020", "1990", "dana@example.com", "555", PHONE, "Dana"):
        assert never not in text, never


def test_a_state_written_in_full_or_as_a_location_key_is_read_too():
    US = "Based in the United States"
    assert lines({"location": "Austin, Texas"}, {})[0] == f"{US} (Austin, Texas; the state of Texas)"
    assert lines({"contact": ["x@example.com"], "location": "Denver, CO"}, {})[0].startswith(US)


def test_a_place_outside_the_united_states_is_not_called_american():
    assert lines({"contact": ["Toronto, ON"]}, {}) == []
    assert lines({"contact": ["Initech, Boulder"]}, {}) == []  # no state: no claim about a country


def test_a_place_in_another_country_says_that_country():
    assert lines({"location": "Halifax, Nova Scotia, Canada"}, {}) == [
        "Based in Canada (Halifax, Nova Scotia, Canada)", "Open to remote work within Canada"]
    assert lines({"contact": ["dana@example.com", "Leeds, UK"]}, {})[0] == "Based in the United Kingdom (Leeds, UK)"
    assert lines({"location": "Lyon, Europe"}, {}) == []  # a region names no country
    assert lines({"location": "Boulder, CO"}, {})[0].startswith("Based in the United States")


def test_a_sponsorship_need_is_said_not_hidden():
    answers = {"work_authorization": {"authorized_us": True, "sponsorship_now_or_future": True}}
    assert lines({}, answers) == ["Authorized to work in the United States; will need visa sponsorship"]


def test_no_authorization_answer_means_no_claim():
    assert lines({}, {"work_authorization": {"authorized_us": False}}) == []
    assert lines({}, {"work_authorization": {"sponsorship_now_or_future": False}}) == []
    assert lines({}, {}) == [] and lines(None, None) == []


def test_the_answers_file_sits_beside_the_watchlist_or_in_the_content_folder(tmp_path, monkeypatch):
    content = tmp_path / "content"
    content.mkdir()
    monkeypatch.setenv("RESUME_KIT_CONTENT", str(content))
    site = tmp_path / "site"
    site.mkdir()
    watchlist = site / "jobwatch.yaml"
    assert candidatefacts.answers_file(watchlist) is None
    (content / "answers.yaml").write_text("x: 1")
    assert candidatefacts.answers_file(watchlist) == content / "answers.yaml"
    (site / "answers.yaml").write_text("x: 2")
    assert candidatefacts.answers_file(watchlist) == site / "answers.yaml"


def test_an_answers_file_that_does_not_read_gives_no_facts(tmp_path):
    bad = tmp_path / "answers.yaml"
    bad.write_text("work_authorization: [unclosed")
    assert candidatefacts.load(bad) == {}
    assert candidatefacts.load(None) == {} and candidatefacts.load(tmp_path / "missing.yaml") == {}


# The scorer end to end: a stand-in shortlist-ai records what the scorer is given as context.

@pytest.fixture
def scorer(monkeypatch):
    calls = []

    def match_jobs(resume, specs, model, *, cache=None, workers=1, progress=None, prompts=None, context=None):
        calls.append(context)
        result = SimpleNamespace(score=65, must_haves_met=1, must_haves_total=1, summary="", requirements=[], flags=[])
        return SimpleNamespace(errors={}, matches=[SimpleNamespace(job_id=k, result=result, gaps=[]) for k in specs])

    def module(name, **attrs):
        m = ModuleType(name)
        m.__dict__.update(attrs)
        return m

    for name, m in {"shortlist_ai": module("shortlist_ai"),
                    "shortlist_ai.backends": module("shortlist_ai.backends", get_backend=lambda name: name),
                    "shortlist_ai.extract": module("shortlist_ai.extract", Cache=lambda d: d,
                                                   extract_job=lambda *a, **k: SimpleNamespace(requirements=[])),
                    "shortlist_ai.pipeline": module("shortlist_ai.pipeline", match_jobs=match_jobs),
                    "shortlist_ai.prompts": None, "shortlist_ai.blind": None}.items():
        monkeypatch.setitem(sys.modules, name, m)
    return calls


@pytest.fixture
def resume_only(watchlist):
    """The test watchlist at its default scoring.context (the resume alone), with a profile and answers beside it."""
    folder = watchlist.parent
    (folder / "cv.md").write_text("Dana Acme\nStaff Data Engineer at Initech\n")
    (folder / "profile.yaml").write_text(yaml.safe_dump(PROFILE))
    (folder / "answers.yaml").write_text(yaml.safe_dump(ANSWERS))
    raw = yaml.safe_load(watchlist.read_text())
    raw.update({"resume": "cv.md", "scoring": {"backend": "local"}})
    watchlist.write_text(yaml.safe_dump(raw))
    return watchlist


def test_the_scorer_is_told_the_country_even_with_the_resume_alone(resume_only, scorer, web):
    """Reproduces the bug: with scoring.context at its default the scorer got no context at all, so it could not
    tell that "Based in the United States" was met."""
    cfg = config.load(resume_only)
    assert cfg.score_context == "resume"
    kwargs = watch.context_kwargs(cfg)
    assert "Based in the United States" in kwargs["context"]
    assert "Authorized to work in the United States; needs no visa sponsorship" in kwargs["context"]
    assert kwargs["context_mode"] == "resume"
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    todo = watch.unscored(cfg, store)[:1]
    assert watch.score_entries(cfg, store, todo, progress=lambda m: None) == (1, {})
    assert scorer == [scorecontext.current(cfg).text]
    assert scorecontext.CANDIDATE_HEADING in scorer[0] and "the state of Colorado" in scorer[0]
    fit = store.score(todo[0].job.key, resume_id(cfg.resume, cfg.prompts, cfg.context_id))
    assert fit["context"] == {"mode": "resume", "id": cfg.context_id} and cfg.context_id
    store.close()


def test_with_no_profile_and_no_answers_the_resume_stays_alone_and_keeps_its_score_ids(watchlist, tmp_path):
    (tmp_path / "cv.md").write_text("Dana Acme\n")
    raw = yaml.safe_load(watchlist.read_text())
    raw["resume"] = "cv.md"
    watchlist.write_text(yaml.safe_dump(raw))
    cfg = config.load(watchlist)
    assert scorecontext.current(cfg).text == "" and cfg.context_id == "" and watch.context_kwargs(cfg) == {}


def test_the_preview_shows_them_in_every_setting(resume_only, capsys):
    from jobwatch import cli

    cli.main(["-c", str(resume_only), "scores", "--show-context"])
    out = capsys.readouterr().out
    assert "== Added to the resume" in out and scorecontext.CANDIDATE_HEADING in out
    assert "- Based in the United States (Boulder, CO; the state of Colorado)" in out
    assert "no profile facts, no stories" in out
