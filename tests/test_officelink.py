"""The link on the city in an ask-first line (officelink.py): the company's own board's search for jobs there when its
board type takes a place in its address, else a LinkedIn jobs search for the company and the city."""

import pytest

from jobwatch import cli, config
from jobwatch.advice import History, advise, verdict
from jobwatch.models import Job
from jobwatch.officelink import board_search_url, linkedin_jobs_url, office_jobs_url, search_place
from jobwatch.store import Store
from jobwatch.watch import Entry


@pytest.mark.parametrize("source, board, url", [
    ("avature", "jobs.initech.example/careers", "https://jobs.initech.example/careers/SearchJobs/?search=Denver%2C%20CO"),
    ("amazon", "amazon", "https://www.amazon.jobs/en/search?base_query=&loc_query=Denver%2C%20CO"),
    ("google", "google", "https://www.google.com/about/careers/applications/jobs/results/?location=Denver%2C%20CO"),
    ("jibe", "careers.initech.example", "https://careers.initech.example/careers-home/jobs?location=Denver%2C%20CO"),
    ("eightfold", "initech/initech.example",
     "https://initech.eightfold.ai/careers?domain=initech.example&location=Denver%2C%20CO"),
])
def test_a_board_that_takes_a_place_in_its_address_is_searched_for_the_city(source, board, url):
    assert board_search_url(source, board, "Denver, CO") == url


@pytest.mark.parametrize("source", ["greenhouse", "lever", "ashby", "workday", "icims", "oracle", "smartrecruiters"])
def test_a_board_that_cant_be_asked_a_place_has_no_search(source):
    assert board_search_url(source, "initech", "Denver") is None


def test_a_board_name_that_doesnt_fit_its_type_has_no_search():
    assert board_search_url("avature", "initech", "Denver") is None  # an Avature board is a host and a portal
    assert board_search_url("jibe", "careers.initech.example", "  ") is None


def test_the_linkedin_search_names_the_company_and_the_city_and_encodes_both():
    assert linkedin_jobs_url("Initech", "Boulder, CO") == (
        "https://www.linkedin.com/jobs/search/?keywords=Initech&location=Boulder%2C%20CO")
    assert linkedin_jobs_url("Globex & Sons, Inc.", "Salt Lake City") == (
        "https://www.linkedin.com/jobs/search/?keywords=Globex%20%26%20Sons%2C%20Inc.&location=Salt%20Lake%20City")


def test_the_home_state_goes_after_a_city_written_without_one():
    assert search_place("Denver", "CO") == "Denver, CO"
    assert search_place("Boulder, CO", "CO") == "Boulder, CO"
    assert search_place("Denver", "") == "Denver"


def cfg_with(watchlist, extra=""):
    watchlist.write_text(watchlist.read_text() + extra)
    return config.load(watchlist)


def test_a_job_on_its_companys_own_searchable_board_links_to_that_boards_search(watchlist):
    cfg = cfg_with(watchlist)
    job = Job("jibe", "careers.umbrella.example", "7", "Engineer", "https://careers.umbrella.example/x",
              company_name="Umbrella")
    assert office_jobs_url(cfg, job, "Denver") == "https://careers.umbrella.example/careers-home/jobs?location=Denver"


def test_a_job_with_no_searchable_board_links_to_linkedin(watchlist):
    cfg = cfg_with(watchlist)
    lever = Job("lever", "initech", "7", "Engineer", "https://jobs.lever.co/initech/7", company_name="Initech")
    assert office_jobs_url(cfg, lever, "Denver") == "https://www.linkedin.com/jobs/search/?keywords=Initech&location=Denver"
    # one added by hand: no board of its own
    hand = Job("manual", "globex-corporation", "ml-engineer", "ML Engineer", "https://example.com/j",
               company_name="Globex Corporation")
    assert office_jobs_url(cfg, hand, "Denver") == (
        "https://www.linkedin.com/jobs/search/?keywords=Globex%20Corporation&location=Denver")


def test_a_job_added_by_hand_uses_the_watched_board_named_for_its_company(watchlist):
    watchlist.write_text(watchlist.read_text().replace(
        "  - lever:globex\n", "  - {source: jibe, board: careers.globex.example, name: Globex}\n"))
    cfg = config.load(watchlist)
    hand = Job("manual", "globex", "ml-engineer", "ML Engineer", "https://example.com/j", company_name="Globex")
    assert office_jobs_url(cfg, hand, "Denver") == "https://careers.globex.example/careers-home/jobs?location=Denver"
    other = Job("manual", "umbrella", "x", "Engineer", "https://example.com/k", company_name="Umbrella")
    assert office_jobs_url(cfg, other, "Denver").startswith("https://www.linkedin.com/jobs/search/")


def test_a_board_of_many_companies_is_not_a_companys_board(watchlist):
    cfg = cfg_with(watchlist)
    hn = Job("hn", "whoishiring", "1", "Engineer", "https://news.ycombinator.com/item?id=1", company_name="Initech")
    assert office_jobs_url(cfg, hn, "Denver").startswith("https://www.linkedin.com/jobs/search/?keywords=Initech")


def ask_first(watchlist):
    """The watchlist's filters count Initech as having an office near Denver (known: the ask has no doubt in it); a
    security job of its in Austin."""
    watchlist.write_text(watchlist.read_text().replace(
        "filters:\n", "filters:\n  nearby_offices: [Initech]\n  known_offices: [Initech]\n"))
    cfg = config.load(watchlist)
    job =Job("manual", "initech", "sec-eng", "Security Engineer", "https://example.com/1", company_name="Initech",
              locations=["Austin, Texas"], description="Hybrid, 3 days a week.")
    return cfg, job


def test_the_ask_first_advice_carries_the_city_and_the_link_to_its_companys_jobs_there(watchlist):
    cfg, job = ask_first(watchlist)
    store = Store(cfg.state)
    e, history = Entry(job, {"status": "new"}, 0, [], fit={"score": 85, "must_haves_met": 3, "must_haves_total": 4}), \
        History(store)
    said = advise(cfg, e, history)
    link = {"city": "Denver", "url": "https://www.linkedin.com/jobs/search/?keywords=Initech&location=Denver"}
    assert said.link == link
    # the wording is as it was; the city in it is what the page links
    assert said.reasons == ["Initech has an office near Denver; role is on-site Austin, Texas: ask if the Denver "
                            "office is an option"]
    assert verdict(e, history, said)["link"] == link
    assert said.to_dict()["link"] == link
    store.close()


def test_advice_that_is_not_an_ask_first_has_no_link(watchlist):
    cfg, job = ask_first(watchlist)
    job.locations = ["Denver, Colorado"]  # in your place: nothing to ask
    store = Store(cfg.state)
    e = Entry(job, {"status": "new"}, 0, [], fit={"score": 85, "must_haves_met": 3, "must_haves_total": 4})
    said = advise(cfg, e, History(store))
    assert said.action == "queue" and said.to_dict()["link"] is None and "link" not in verdict(e, History(store), said)
    store.close()


def test_the_cli_prints_the_link_on_its_own_line_after_the_sentence(watchlist, capsys):
    cfg, job = ask_first(watchlist)
    store = Store(cfg.state)
    store.sync(job.source, job.company, [job])
    store.close()
    cli.main(["-c", str(watchlist), "advice", job.key])
    out = capsys.readouterr().out.splitlines()
    assert "  jobs in Denver:" in out
    assert out[out.index("  jobs in Denver:") + 1] == "  https://www.linkedin.com/jobs/search/?keywords=Initech&location=Denver"
    assert not any("https://" in line for line in out if "Initech has an office" in line)
