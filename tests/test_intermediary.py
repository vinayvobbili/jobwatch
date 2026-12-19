"""A posting put up by a hiring intermediary: the employer it names is the job's company, the poster stays as "via",
and a place on it is no office of the poster's. Every company here is made up."""

from dataclasses import replace
from types import SimpleNamespace

from jobwatch import aireading, config, offices, placefit
from jobwatch.filters import STAFFING_VIA, staffing_source
from jobwatch.store import Store

POSTER, EMPLOYER = "Umbrella", "Initech Labs"
TEXT = (f"{POSTER} is collaborating with {EMPLOYER} to connect them with exceptional professionals for this role.\n\n"
        "We build printers. Boulder office days are expected.")


def test_the_employer_is_the_company_and_the_poster_is_no_office_near_you(watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    job = store.add(POSTER, "Principal Engineer", status="queued", location="Austin, TX (On-site)", description=TEXT)
    assert (job.display_company, job.agency) == (EMPLOYER, POSTER)
    assert staffing_source(job) == STAFFING_VIA
    near = replace(cfg.filters, nearby_offices=[POSTER], locations=["Boulder"])
    assert placefit.office_shown(job, near) is None  # it claimed the poster had an office in the person's city

    store.add(POSTER, "Staff Engineer", location="Boulder, CO", status="queued")  # a post of theirs with no text
    looking = replace(cfg, filters=replace(cfg.filters, nearby_offices=[], locations=["Boulder"]))
    assert POSTER not in [c["name"] for c in offices.found(looking, store)]
    store.close()


def test_a_job_kept_under_its_poster_is_named_when_the_state_is_next_opened(tmp_path):
    store = Store(tmp_path / "state.db")
    job = store.add(POSTER, "Principal Engineer", status="queued")
    old = store.find(job.key)[0]
    old.description = TEXT  # as an earlier version saved it
    store.update(old)
    store.set_flag("intermediaries_named", 0)
    store.close()
    store = Store(tmp_path / "state.db")
    assert store.find(job.key)[0].display_company == EMPLOYER
    store.close()


def test_the_model_s_reading_names_an_employer_the_wording_missed(tmp_path):
    text = f"{POSTER} is recruiting for our client {EMPLOYER}, a maker of printers."
    store = Store(tmp_path / "state.db")
    job = store.add(POSTER, "Principal Engineer", status="queued", description=text)
    assert job.display_company == POSTER
    items = [SimpleNamespace(id="jw_read", description="read", kind="nice_to_have"),
             SimpleNamespace(id="jw_employer_initech_labs", description=text, kind="nice_to_have")]
    store.save_score(job.key, "r1", {"score": 70, "reading": aireading.parse(items, text)})
    named = store.find(job.key)[0]
    assert (named.display_company, named.agency) == (EMPLOYER, POSTER)
    store.close()
