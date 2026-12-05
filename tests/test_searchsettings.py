"""set_search: a person's search written into the watchlist from plain words, losing nothing of theirs."""

import asyncio

import pytest

from jobwatch import config, filters, searchsettings

mcp = pytest.importorskip("jobwatch.mcp_server")


def test_a_first_run_sets_a_search_from_plain_words(monkeypatch, tmp_path):
    path = tmp_path / "jobwatch.yaml"
    monkeypatch.setattr(mcp, "_changed_since_start", lambda: None)
    monkeypatch.setenv("JOBWATCH_CONFIG", str(path))
    asyncio.run(mcp.server.call_tool("set_search", {
        "titles": ["registered nurse", "RN"], "exclude_titles": ["travel"], "locations": ["remote", "Maplewick"],
        "min_salary": 78000, "keywords": ["ICU", "BLS"], "resume_text": "Dana Whitlock, RN\nSix years in an ICU."}))
    cfg = config.load(path)
    f = cfg.filters
    assert filters.title_ok("RN - Medical Surgical", f) and filters.title_ok("Registered Nurse II", f)
    assert not filters.title_ok("Intern, Marketing", f)  # "RN" is a word, not two letters inside one
    assert not filters.title_ok("Travel RN", f)
    assert filters.search_terms(f) == ["registered nurse", "RN"]  # a big board is still searched for both
    assert f.min_salary == 78000 and list(cfg.keywords) == ["ICU", "BLS"]
    assert cfg.resume.read_text(encoding="utf-8").startswith("Dana Whitlock")
    assert mcp.list_boards()["search"]["titles"] == f.titles


def test_a_change_leaves_the_rest_and_the_persons_own_resume(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    mine = tmp_path / "resume.txt"
    mine.write_text("written by hand\n", encoding="utf-8")
    path.write_text("# my notes\ncompanies: [greenhouse:acme]\nresume: resume.txt\n"
                    "filters:\n  titles: ['nurse (?:ii|iii)']  # levels\n  max_age_days: 30\n  min_salary: 70000\n"
                    "keywords: {ICU: 3}\n", encoding="utf-8")
    kept = config.load(path).filters.titles
    cfg = searchsettings.update(path, titles=[*kept, "charge nurse"], keywords=["icu", "telemetry"], min_salary=0)
    assert cfg.filters.titles == ["nurse (?:ii|iii)", "charge nurse"]  # a pattern read back isn't escaped
    assert cfg.filters.max_age_days == 30 and cfg.filters.min_salary is None
    assert cfg.keywords == {"icu": 3, "telemetry": 1}
    assert [b.entry for b in cfg.boards] == ["greenhouse:acme"] and "# my notes" in path.read_text()
    searchsettings.update(path, resume_text="first")
    cfg = searchsettings.update(path, resume_text="second")
    assert mine.read_text(encoding="utf-8") == "written by hand\n"
    assert cfg.resume.read_text(encoding="utf-8") == "second\n"
    assert cfg.resume.with_name(cfg.resume.name + ".bak").read_text(encoding="utf-8") == "first\n"


def test_nothing_is_written_for_nothing_given(tmp_path):
    with pytest.raises(config.ConfigError, match="nothing to set"):
        searchsettings.update(tmp_path / "jobwatch.yaml")
    assert not list(tmp_path.iterdir())
