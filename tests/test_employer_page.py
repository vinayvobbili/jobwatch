"""A job's title opens the company's own posting once jobwatch is shown it: the extension reading that page moves a
LinkedIn alert's job onto it, and `jobwatch relink --keep-text` sets it by hand without reading it. All made up."""

import pytest

from jobwatch import autofill, boardfirst, config
from jobwatch.store import Store

from .test_cli import run

LINKEDIN = "https://www.linkedin.com/jobs/view/4000000002/"
THEIRS = "https://careers.initech.example/jobs/88"
POSTING = ("Initech builds routers for towns that have waited long enough for a good one. As a Field Engineer you "
           "will run each deployment from the first call to the day the system is handed over.\n\n"
           "You will write the tooling the field team uses, find out why a link drops only on Tuesdays, and teach "
           "the town's own staff to keep it running after you leave.\n\n"
           "Requirements: five years of Python, a driving licence, and patience with other people's networks. "
           "Pay is $150,000 to $196,000 a year.")


@pytest.fixture
def watch(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies:\n  - greenhouse:example\nstate: state.db\ncache: cache\n")
    return path


def tracked(watch, text: str = POSTING):
    cfg = config.load(watch)
    store = Store(cfg.state)
    job = store.add("Initech", "Field Engineer", url=LINKEDIN, status="queued", description=text)
    return cfg, store, job.key


def read(cfg, store, page_url: str, text: str) -> dict:
    return autofill.posting(cfg, store, {"company": "Initech", "title": "Field Engineer", "page_url": page_url,
                                         "text": text}, get=lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))


def test_reading_the_company_s_page_moves_the_title_to_it(watch):
    cfg, store, key = tracked(watch)
    got = read(cfg, store, THEIRS, f"Careers at Initech\nField Engineer\nBoulder, CO\n\n{POSTING}\n\nApply now")
    assert got["key"] == key and "its title now opens the company's posting" in got["said"]
    job, rec = store.find(key)
    assert job.url == THEIRS and boardfirst.alert_link(rec) == LINKEDIN and job.description == POSTING
    assert f"Posting found at {THEIRS}; the link before was {LINKEDIN}" in rec["note"]
    assert "its title now opens" not in read(cfg, store, THEIRS, POSTING)["said"]  # once is enough
    store.close()


@pytest.mark.parametrize("page_url,text", [
    # another opening under the same title: not the posting jobwatch has
    ("https://careers.initech.example/jobs/89", "Initech needs a junior hand to label cables in its Boulder "
     "warehouse, mornings only, no experience asked. " * 5),
    # a job site that isn't the company's, however alike its text
    ("https://jobs.example.net/view/88", POSTING),
    ("https://www.indeed.com/viewjob?jk=0123456789abcdef", POSTING),
])
def test_another_opening_or_another_site_leaves_the_link(watch, page_url, text):
    cfg, store, key = tracked(watch)
    got = read(cfg, store, page_url, text)
    assert "its title now opens" not in got["said"]
    assert store.find(got["key"])[0].url == LINKEDIN or got["key"] != key
    assert store.find(key)[0].url == LINKEDIN
    store.close()


def test_relink_keeping_the_text_never_reads_the_link(watch, capsys):
    cfg, store, key = tracked(watch)
    store.close()
    out = run(capsys, "-c", str(watch), "relink", key, THEIRS, "--keep-text").out
    assert f"also on: {LINKEDIN}" in out and "text: kept" in out
    store = Store(cfg.state)
    job, rec = store.find(key)
    assert job.url == THEIRS and job.description == POSTING and rec["alert_url"] == LINKEDIN
    store.close()
