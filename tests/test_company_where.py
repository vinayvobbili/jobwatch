"""`company` and `list` show each job's location and `--where TEXT` (repeatable) keeps the jobs placed there."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from jobwatch import cli, company, config
from jobwatch.models import Job
from jobwatch.store import Store


def run(capsys, *argv):
    cli.main(list(argv))
    return capsys.readouterr().out


def board_job(id_, title, locations, remote=None):
    return Job(source="ashby", company="initech", id=id_, title=title, url=f"https://jobs.example/initech/{id_}",
               company_name="Initech", locations=locations, remote=remote,
               posted=(datetime.now(UTC) - timedelta(days=3)).replace(hour=0, minute=0, second=0, microsecond=0))


@pytest.fixture
def initech(watchlist):
    """Initech: an engineer in Springfield, an analyst in Lakeside (a closed posting) and a data role in three places,
    and a hand-added job with no place. Globex: one role in Springfield."""
    store = Store(config.load(watchlist).state)
    store.sync("ashby", "initech", [
        board_job("a1", "Platform Engineer", ["Springfield, MO"]),
        board_job("a2", "Data Analyst", ["Lakeside, MO"]),
        board_job("a3", "Data Lead", ["Springfield, MO", "Lakeside, MO", "Fairview, CO"]),
        board_job("a4", "Cloud Engineer", ["Boulder, CO"], remote=True)])
    store.set_closed(store.find("ashby:initech:a2")[0].key, True)
    store.add("Initech", "Staff Engineer", status="applied", applied="2026-09-01")
    store.sync("lever", "globex", [Job(source="lever", company="globex", id="g1", title="SRE", company_name="Globex",
                                       url="https://jobs.example/globex/g1", locations=["Springfield, MO"],
                                       posted=datetime.now(UTC) - timedelta(days=2))])
    store.close()
    return ("-c", str(watchlist))


def test_located_matches_whole_words_in_any_case():
    job = board_job("x", "Engineer", ["Fairview, CO", "Financial Center, OH"])
    assert company.located(job, ["fairview"]) and company.located(job, ["CO"]) and company.located(job, ["co"])
    assert not company.located(job, ["fair"]) and not company.located(job, ["Fin"])
    assert not company.located(board_job("z", "Engineer", ["Concord, NH"]), ["CO"])
    assert company.located(job, ["Dallas", "Financial Center"])  # any of them
    assert company.located(job, []) and company.located(job, [" "])  # no text: every job
    assert company.located(board_job("y", "Engineer", ["Boulder, CO"], remote=True), ["remote"])


def test_a_job_says_where_it_is_on_its_status_line(initech, capsys):
    out = run(capsys, *initech, "company", "initech", "--all")
    assert "    new · posted" in out
    assert "· Springfield, MO\n" in out
    assert "· Springfield, MO; Lakeside, MO +1\n" in out  # a long list is cut to two places
    assert "· Boulder, CO (Remote)\n" in out
    assert "    applied · applied 2026-09-01\n" in out  # a job with no place gets no " · "
    assert company.place_text([]) == "" and company.place_text(None) == ""


def test_where_lists_every_job_placed_there_closed_ones_too(initech, capsys):
    out = run(capsys, *initech, "company", "initech", "--where", "lakeside")
    assert "2 jobs: 2 new." in out and "Data Analyst" in out and "Data Lead" in out
    assert "posting may have closed" in out and "Platform Engineer" not in out and "Staff Engineer" not in out
    keys = run(capsys, *initech, "company", "initech", "--where", "Lakeside", "--keys")
    assert sorted(keys.splitlines()) == ["ashby:initech:a2", "ashby:initech:a3"]


def test_where_repeated_means_any_of_them_and_combines_with_status(initech, capsys):
    keys = run(capsys, *initech, "company", "initech", "--where", "Fairview", "--where", "Boulder", "--keys")
    assert sorted(keys.splitlines()) == ["ashby:initech:a3", "ashby:initech:a4"]
    assert run(capsys, *initech, "company", "initech", "--where", "Springfield", "--status", "applied") \
        == "No applied job at Initech in Springfield.\n"
    keys = run(capsys, *initech, "company", "initech", "--where", "Springfield", "--status", "new", "--keys")
    assert sorted(keys.splitlines()) == ["ashby:initech:a1", "ashby:initech:a3"]


def test_where_with_no_job_there_says_so(initech, capsys):
    assert run(capsys, *initech, "company", "initech", "--where", "Nowhere") == "No job at Initech in Nowhere.\n"
    v = json.loads(run(capsys, *initech, "company", "initech", "--where", "Nowhere", "--format", "json"))
    assert v["jobs"] == [] and v["where"] == ["Nowhere"]


def test_title_keeps_the_jobs_whose_title_holds_a_word_any_case_and_combines(initech, capsys):
    keys = run(capsys, *initech, "company", "initech", "--title", "ENGINEER", "--keys")
    assert sorted(keys.splitlines()) == ["ashby:initech:a1", "ashby:initech:a4", "manual:initech:staff-engineer"]
    keys = run(capsys, *initech, "company", "initech", "--title", "analyst", "--title", "lead", "--keys")
    assert sorted(keys.splitlines()) == ["ashby:initech:a2", "ashby:initech:a3"]  # a closed posting too
    keys = run(capsys, *initech, "company", "initech", "--title", "engineer", "--where", "Boulder", "--keys")
    assert keys == "ashby:initech:a4\n"
    assert run(capsys, *initech, "company", "initech", "--title", "chef") == "No job at Initech titled 'chef'.\n"


def test_count_prints_how_many_jobs_the_view_lists(initech, capsys):
    assert run(capsys, *initech, "company", "initech", "--where", "Springfield", "--count") == "2\n"
    assert run(capsys, *initech, "company", "initech", "--where", "Nowhere", "--count") == "0\n"
    with pytest.raises(SystemExit, match="leave --format json out"):
        cli.main([*initech, "company", "initech", "--count", "--format", "json"])
    with pytest.raises(SystemExit, match="no tracked job is at a company matching 'nobody'"):
        cli.main([*initech, "company", "nobody", "--count"])


def test_list_shows_the_place_and_filters_by_it_across_companies(initech, capsys):
    out = run(capsys, *initech, "list")
    assert "Initech: Platform Engineer · Springfield, MO  `ashby:initech:a1`" in out
    assert "Initech: Staff Engineer  `manual:initech:staff-engineer`" in out  # no place: nothing added
    out = run(capsys, *initech, "list", "--where", "springfield")
    assert "Globex: SRE · Springfield, MO" in out and "Platform Engineer" in out and "Cloud Engineer" not in out
    assert run(capsys, *initech, "list", "--where", "Fairview", "--where", "Boulder", "--count") == "2\n"
    assert run(capsys, *initech, "list", "--where", "Springfield", "--status", "new", "--count") == "3\n"
    assert run(capsys, *initech, "list", "--where", "Nowhere") == "no jobs\n"
