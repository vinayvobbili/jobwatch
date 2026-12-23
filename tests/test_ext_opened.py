"""The tab a card's Apply opened is that job's, on any host (autofill.match's `opened`): an applicant-profile page whose
address and words name no job jobwatch keeps still gets the job's resume, and its address is kept on the job so every
later step, and Submit, find it by the address alone. A page nobody opened from a card is matched as before."""

import pytest

from jobwatch import autofill, config
from jobwatch.store import Store
from tests.test_ext_match import app  # noqa: F401 (fixture)

KEY = "ashby:initech:c1"  # Initech, Staff Data Engineer (its board's job, from the fake board)
PROFILE = "https://apply.talent.example/candidate/profile"


@pytest.fixture
def store(app):  # noqa: F811
    cfg = config.load(app.path)
    store = Store(cfg.state)
    store.set_status([KEY], "queued", None)
    yield store
    store.close()


def how(store, url, **kw):
    got = autofill.match(store, url, **kw)
    return got and (got[0].key, got[2])


def test_a_page_on_another_host_is_the_job_its_apply_opened_and_stays_so(store):
    assert how(store, PROFILE) is None  # nothing in the address or the words names the job
    assert how(store, PROFILE, opened=KEY) == (KEY, "opened")
    # the address is kept on the job: the next steps send no key, and a query that only differs finds it too
    assert how(store, PROFILE) == (KEY, "form")
    assert how(store, PROFILE + "?step=3&session=abc") == (KEY, "form")


def test_the_opened_job_beats_a_kept_form_address_of_another_job(store):
    other = store.add("Umbrella", "Platform Engineer", url="https://jobs.example/umbrella/1", status="queued").key
    autofill.match(store, PROFILE, opened=other)
    assert how(store, PROFILE) == (other, "form")
    assert how(store, PROFILE, opened=KEY) == (KEY, "opened")  # this tab's own Apply says which


@pytest.mark.parametrize("url", ["https://www.linkedin.com/jobs/view/4000000009/", "http://apply.talent.example/profile",
                                 "https://www.indeed.com/viewjob?jk=0000000000000009"])
def test_only_an_https_form_of_a_company_is_kept(store, url):
    assert how(store, url, opened=KEY) is None
    assert how(store, url) is None


def test_a_key_jobwatch_does_not_have_names_nothing(store):
    assert how(store, PROFILE, opened="ashby:nobody:zz") is None
