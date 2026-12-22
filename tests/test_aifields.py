"""aifields.py: each pattern reader takes the scorer's stored reading of a posting when the fit score has a claim of
its kind, and the pattern's answer otherwise. Fake model output; every company, place and figure is made up."""

from types import SimpleNamespace

from jobwatch import aifields, aireading, hardreqs, knockout
from jobwatch.filters import Filters
from jobwatch.knockout import Truth
from jobwatch.models import Job
from jobwatch.placefit import place_rejection, remote_states
from jobwatch.store import Store

POSTING = ("Globex is hiring a platform lead.\n"
           "This role is remote, but you must reside in one of CO, UT or NM.\n"
           "We do not sponsor visas for contractors. We sponsor visas for employees.\n"
           "You must be willing to relocate to Boulder.\n"
           "Salary: $120,000 - $160,000 a year, with an hourly rate of $75 for contract work.\n")
TEXT_ONLY_PATTERNS = "Remote in TX, OH or NV. No sponsorship available. You must be willing to relocate."


def item(id, description, kind="must_have"):
    return SimpleNamespace(id=id, description=description, kind=kind, core=False)


def reading(*items, text=POSTING):
    read = item("jw_read", "read", "nice_to_have")
    return {"reading": aireading.parse([read, *items], text)}


def test_remote_states_follow_the_model_else_the_pattern():
    assert aifields.remote_states_in_text(POSTING) == ["CO", "UT", "NM"]  # no score: the pattern
    anywhere = reading(item("jw_eligibility_us", "This role is remote, but you must reside in one of CO, UT or NM."))
    assert aifields.remote_states_in_text(POSTING, anywhere) == []  # the model read it as open across the US
    places = reading(item("jw_eligibility_places", "you must reside in one of CO, UT or NM."))
    assert aifields.remote_states_in_text(TEXT_ONLY_PATTERNS, places) == ["CO", "UT", "NM"]  # the model wins
    assert aifields.remote_states_in_text(TEXT_ONLY_PATTERNS) == ["TX", "OH", "NV"]
    j = Job("lever", "globex", "1", "Platform Lead", "https://example.com/1", company_name="Globex",
            locations=["Remote"], remote=True, description=POSTING)
    assert remote_states(j) == ["CO", "UT", "NM"] and remote_states(j, anywhere) == []
    f = Filters(locations=["remote"], home_state="TX")
    assert place_rejection(j, f) == "remote only in CO, UT, NM" and place_rejection(j, f, anywhere) is None


def test_hard_requirements_follow_the_model_else_the_pattern():
    assert aifields.sponsorship_refused(POSTING)[0] == "not sponsor"
    offered = reading(item("jw_sponsorship_offered", "We sponsor visas for employees."))
    assert aifields.sponsorship_refused(POSTING, offered) == ("", None)  # the pattern's hit overridden
    refused = reading(item("jw_sponsorship_notoffered", "We do not sponsor visas for contractors."))
    assert aifields.sponsorship_refused("x", refused) == ("We do not sponsor visas for contractors.", None)
    assert aifields.relocation_asked(POSTING)[0].startswith("must be willing to relocate")
    help_moving = reading(item("jw_relocation_offered", "You must be willing to relocate to Boulder."))
    assert aifields.relocation_asked(POSTING, help_moving)[0] == ""
    asked = reading(item("jw_relocation_required", "You must be willing to relocate to Boulder."))
    assert aifields.relocation_asked("x", asked)[0] == "You must be willing to relocate to Boulder."
    remote = reading(item("jw_arrangement_remote", "This role is remote, but you must reside in one of CO, UT or NM."))
    assert aifields.on_site_asked(POSTING)[0] and aifields.on_site_asked(POSTING, remote) == ("", None)
    office = reading(item("jw_arrangement_hybrid", "You must be willing to relocate to Boulder."))
    assert aifields.on_site_asked("x", office)[0] == "You must be willing to relocate to Boulder."
    ask = hardreqs.asked(POSTING, fit=offered)
    assert ask["no_sponsorship"] == "" and hardreqs.asked(POSTING)["no_sponsorship"]


def test_the_knockout_check_uses_the_model_quote():
    j = Job("lever", "globex", "1", "Platform Lead", "https://example.com/1", company_name="Globex",
            description=POSTING)
    you = Truth(sponsorship=True)
    assert [h.kind for h in knockout.check(j, you)] == ["sponsorship"]
    assert knockout.check(j, you, reading(item("jw_sponsorship_offered", "We sponsor visas for employees."))) == []
    hit = knockout.check(j, you, reading(item("jw_sponsorship_notoffered", "We do not sponsor visas for contractors.")))
    assert [h.quote for h in hit] == ["We do not sponsor visas for contractors."]


def test_pay_follows_the_model_else_the_pattern():
    assert aifields.dollar_pay(POSTING)[:2] == (120000, 160000)
    hourly = reading(item("jw_pay_75_75_usd_hour", "an hourly rate of $75 for contract work."))
    assert aifields.dollar_pay("x", hourly) == (156000, 156000, "hour", "USD")
    assert aifields.parse_pay("x", hourly) == (156000, 156000, "hour")
    cad = reading(item("jw_pay_120000_160000_cad_year", "Salary: $120,000 - $160,000 a year"))
    assert aifields.dollar_pay("x", cad) == (120000, 160000, "", "CAD")
    assert aifields.parse_pay("Pay: $90,000 - $110,000 a year.", cad) == (90000, 110000, "")  # not in dollars: pattern
    two = reading(item("jw_pay_120000_160000_usd_year", "Salary: $120,000 - $160,000 a year"),
                  item("jw_pay_75_75_usd_hour", "an hourly rate of $75 for contract work."))
    assert aifields.dollar_pay("Pay: $90,000 - $110,000 a year.", two)[:2] == (90000, 110000)  # two ranges: pattern


def test_a_job_without_a_stored_pay_reads_it_from_its_score_then_its_text(tmp_path):
    text = "Globex platform work.\nBand for Austin, TX: $90,000 - $110,000 a year.\n" + POSTING
    store = Store(tmp_path / "state.db")
    jobs = [Job("lever", "globex", str(n), "Platform Lead", f"https://example.com/{n}", company_name="Globex",
                description=text) for n in (1, 2)]
    store.sync("lever", "globex", jobs)
    assert store.reading_of(jobs[0].key) is None
    store.save_score(jobs[0].key, "r1", {"score": 70, **reading(item("jw_pay_120000_160000_usd_year",
                                                                  "Salary: $120,000 - $160,000 a year"), text=text)})
    assert store.find(jobs[0].key)[0].salary_min == 120000  # the score kept the model's range at once
    assert not store.read_pay(jobs[0].key)
    assert store.read_pay(jobs[1].key) and store.find(jobs[1].key)[0].salary_min == 90000  # no score: the pattern
    store.close()


def test_the_scorers_pay_fields_are_kept_over_a_pattern_read_and_survive_the_next_fetch(tmp_path):
    text = ("Initech platform work.\nThe base salary ranges from $140,000/year in our lowest geographic market up to "
            "$185,000/year in our highest geographic market.\nA referral bonus of $5,000 is paid.\n")
    store = Store(tmp_path / "state.db")
    job = Job("lever", "initech", "7", "Platform Lead", "https://example.com/7", description=text)
    job.set_pay(5000 * 30, 5000 * 30, "USD", read="text")  # a pattern's wrong read
    store.sync("lever", "initech", [job])
    said = "The base salary ranges from $140,000/year in our lowest geographic market up to $185,000/year"
    store.save_score(job.key, "r1", {"score": 80, **reading(item("jw_pay_140000_185000_usd_year_markets", said),
                                                            text=text)})
    kept = store.find(job.key)[0]
    assert (kept.salary_min, kept.salary_max, kept.pay_read) == (140000, 185000, "model")
    assert kept.pay() == "$140K–$185K (lowest to highest market)"
    again = Job("lever", "initech", "7", "Platform Lead", "https://example.com/7", description=text)
    again.set_pay(150000, 150000, "USD", read="text")
    store.sync("lever", "initech", [again])  # the board's next fetch, same text: the model's read stays
    assert store.find(job.key)[0].salary_max == 185000
    store.sync("lever", "initech", [Job("lever", "initech", "7", "Platform Lead", "https://example.com/7",
                                        description=text + "Updated.", salary_min=150000, salary_max=170000)])
    assert store.find(job.key)[0].salary_max == 170000  # new text, a board's own pay: no stale model read
    # a figure the quote doesn't show is no reading
    bad = reading(item("jw_pay_140000_999000_usd_year", said), text=text)
    assert aifields.model_pay(bad) is None
    store.close()


OTHERS = ("Initech is hiring a data platform engineer.\n"
          "While candidates in the listed location(s) are encouraged for this role, candidates in other (US) "
          "locations will be considered.\n")


def test_a_remote_job_listed_for_two_states_that_considers_other_us_locations_passes():
    def posting(text):
        return Job("greenhouse", "initech", "9", "Data Platform Engineer", "https://example.com/9",
                   company_name="Initech", locations=["Remote - California", "Remote - Virginia"], remote=True,
                   description=text)
    j, f = posting(OTHERS), Filters(locations=["remote"], home_state="CO")  # a person in Boulder, CO
    assert place_rejection(j, f) is None and remote_states(j) == []  # the pattern
    assert place_rejection(posting("Initech is hiring.\n"), f) == "remote only in CA, VA"  # no such sentence
    said = reading(item("jw_eligibility_open", OTHERS.splitlines()[1]), text=OTHERS)
    assert place_rejection(j, f, said) is None  # the model's reading
    stays = reading(item("jw_eligibility_places", "candidates in the listed location(s) are encouraged"), text=OTHERS)
    assert place_rejection(j, f, stays) == "remote only in CA, VA"  # the model says the list limits it: it wins
