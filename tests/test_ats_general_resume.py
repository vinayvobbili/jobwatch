"""A keyword check is never run on the general resume by an automatic or batch path, and a saved one that did read it
is cleared by a command (an application's number is the job's own resume, never the general one)."""

import json

import pytest

from jobwatch import appscores, ats, cli, config, prepare, prepsteps
from jobwatch.store import Store

POSTING = """Requirements:
- 6+ years of Python and AWS in production
- Experience with Terraform
"""


@pytest.fixture
def ctx(tmp_path):
    (tmp_path / "resume.txt").write_text("Python and AWS, ten years")
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies: []\nresume: resume.txt\nstate: state.db\n")
    cfg = config.load(path)
    store = Store(cfg.state)
    job = store.add("Initech", "Platform Engineer", status="queued", description=POSTING)
    yield cfg, store, job.key, path
    store.close()


def test_an_automatic_check_refuses_the_general_resume_before_any_model_call(ctx, monkeypatch):
    cfg, store, key, _ = ctx

    def no_model(*a, **k):
        raise AssertionError("a model was asked to read keywords")
    monkeypatch.setattr(ats.atsai, "terms", no_model)
    with pytest.raises(ats.NoTailored):
        ats.check(cfg, store, key, general=False)
    with pytest.raises(prepsteps.StepFailed):
        prepsteps.run(cfg, store, key, "ats")
    job, _ = store.find(key)
    assert prepare.saved_ats(cfg, store, job) is None  # nothing was kept
    assert "ats" not in prepsteps.missing(cfg, store, key) and "gate" not in prepsteps.missing(cfg, store, key)


def test_a_pressed_check_reads_the_general_resume_and_the_card_does_not_count_it(ctx):
    cfg, store, key, _ = ctx
    got = ats.check(cfg, store, key, ai=False, general=True)
    assert got["tailored"] is False
    job, _ = store.find(key)
    saved = prepare.saved_ats(cfg, store, job)
    assert saved["tailored"] is False
    assert appscores.keyword_figure(saved) is None
    assert "ats" in appscores.missing(cfg, store, job, None, None, saved)
    assert "offer" not in appscores.missing(cfg, store, job, None, None, saved)["ats"]  # no bulk "Check" for it


def test_the_command_clears_every_saved_check_of_the_general_resume(ctx, capsys):
    cfg, store, key, path = ctx
    ats.check(cfg, store, key, ai=False, general=True)
    other = store.add("Globex", "Staff Engineer", status="queued", description=POSTING)
    mine = prepare.cover.folder_of(store, other.key)
    mine.mkdir(parents=True)
    (mine / prepare.ATS_FILE).write_text(json.dumps({"tailored": True, "found": [], "missing": [], "checks": []}))
    cli.main(["-c", str(path), "ats", "--drop-general", "--dry-run"])
    assert "1 saved keyword check(s) of the general resume found" in capsys.readouterr().out
    cli.main(["-c", str(path), "ats", "--drop-general"])
    assert "1 saved keyword check(s) of the general resume removed" in capsys.readouterr().out
    job, _ = store.find(key)
    assert prepare.saved_ats(cfg, store, job) is None
    assert (mine / prepare.ATS_FILE).exists()  # a tailored resume's result stays
