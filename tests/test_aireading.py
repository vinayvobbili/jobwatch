"""The fit scorer's reading of a posting (aireading.py): travel and the knockout asks ride in the requirements call,
are taken out before the resume is matched, and count only with the posting's own words. Anything missing, malformed
or unquoted falls back to the patterns. All data is made up."""

import sys
from types import ModuleType, SimpleNamespace

import pytest

from jobwatch import aifields, aireading, knockout, travel
from jobwatch.filters import Filters, onsite_elsewhere
from jobwatch.knockout import Truth
from jobwatch.models import Job
from jobwatch.score import score_jobs

POSTING = ("About the role\nYou will run the Globex platform team in Boulder, CO.\n"
           "Requirements\n"
           "- Travel to client sites about 50% of the time.\n"
           "- 5+ years managing engineers.\n"
           "- 12+ years of professional experience.\n"
           "- Master's degree in Computer Science.\n"
           "- Python and Kubernetes.\n")
LIMIT = SimpleNamespace(max_travel=25)
YOU = Truth(managing=0.0, career=8, degree=1, clearance=False)


def job(text=POSTING):
    return Job("lever", "globex", "1", "Platform Lead", "https://example.com/1", company_name="Globex",
               description=text)


@pytest.mark.parametrize("policy, counts", [
    ("Hybrid Work Model: we have a flexible hybrid working environment for our office-based roles.", False),
    ("Hybrid Work Model\nWe have a flexible hybrid working environment for our office-based roles.", False),
    ("Some roles follow a hybrid schedule.", False),
    ("This role is hybrid, like our other office-based roles.", True),
])
def test_an_office_policy_for_other_roles_says_nothing_of_this_one(policy, counts):
    """A job its board marks remote everywhere was said to be on-site, on a company-wide benefits line."""
    text = f"{POSTING}\n{policy}"
    remote = job(text)
    remote.locations, remote.remote = ["Austin, TX", "Chicago, IL"], True
    f = Filters(locations=["Denver", "remote"])
    quote = policy.split("\n")[-1].split(" for our")[0]  # a model may quote only the part before the scope
    cached = {"reading": aireading.parse(
        [SimpleNamespace(id="jw_read", kind="nice_to_have", description="read"),
         SimpleNamespace(id="jw_arrangement_hybrid", kind="nice_to_have", description=quote)],
        job(text).to_text())}
    for fit in (None, cached):  # the pattern, and a quote kept from before the model was told
        assert onsite_elsewhere(remote, f, fit).startswith("on-site in" if counts else "marked remote by its board")
        assert bool(aifields.on_site_asked(text, fit)[0]) >= counts


def item(id, description, kind="must_have"):
    return SimpleNamespace(id=id, description=description, kind=kind, core=False)


READ = item("jw_read", "read", "nice_to_have")


def reading(*items, text=POSTING):
    return {"reading": aireading.parse([READ, *items], job(text).to_text())}


# -- what the model said, checked against the posting

def test_claims_quoting_the_posting_are_kept_and_the_kinds_count_as_read():
    fit = reading(item("jw_travel_50", "Travel to client sites about 50% of the time."),
                  item("jw_managing_5", "5+ years managing engineers."))
    assert fit["reading"]["read"] == list(aireading.KINDS)
    assert [(a["kind"], a["n"], a["required"]) for a in fit["reading"]["asks"]] == [("travel", 50, True),
                                                                                     ("managing", 5, True)]


@pytest.mark.parametrize("bad", [
    item("jw_travel_75", "Travel 75% of the time."),                  # not the posting's words
    item("jw_travel_75", "Travel to client sites about 50% of the time."),  # a figure its quote doesn't show
    item("jw_travel", "Travel to client sites about 50% of the time."),     # no figure at all
    item("jw_travel_500", "Travel to client sites about 50% of the time."),  # out of range
])
def test_a_claim_that_cannot_be_shown_leaves_its_kind_to_the_pattern(bad):
    fit = reading(bad, item("jw_managing_5", "5+ years managing engineers."))
    assert "travel" not in fit["reading"]["read"] and "managing" in fit["reading"]["read"]
    assert travel.for_job(job(), fit) == travel.for_job(job())  # the pattern's reading, as before
    assert travel.for_job(job(), fit).by == ""


def test_no_read_marker_means_no_reading_at_all():
    assert aireading.parse([item("jw_travel_50", "Travel to client sites about 50% of the time.")],
                           job().to_text()) is None
    assert aireading.parse([], job().to_text()) is None
    assert aireading.of({"reading": "junk"}) is None and aireading.of({"reading": {"read": "travel"}}) is None


def test_quotes_match_through_markdown_case_and_an_ellipsis():
    text = "**Travel:** up to 30% — domestic.\nOther words here. Must hold an active Secret clearance."
    assert aireading.quoted("travel: up to 30% - domestic", text)
    assert aireading.quoted("Travel: up to 30% ... active Secret clearance", text)
    assert not aireading.quoted("active Secret clearance ... Travel: up to 30%", text)  # out of order
    assert not aireading.quoted("30%", text)  # too short to show anything


# -- travel

def test_the_model_s_travel_reading_wins_over_the_pattern():
    text = POSTING.replace("Travel to client sites about 50% of the time.", "Travel: 10-20%, rarely; 60% at launch.")
    fit = reading(item("jw_travel_60", "60% at launch", "must_have"), text=text)
    t = travel.for_job(job(text), fit)
    assert (t.percent, t.ceiling, t.by) == (60, False, "ai")
    assert travel.as_dict(job(text), LIMIT, fit)["over"] and travel.as_dict(job(text), LIMIT, fit)["by"] == "ai"


def test_a_required_claim_whose_own_words_cap_it_is_only_flagged():
    text = POSTING.replace("about 50% of the time", "up to 50% of the time")
    fit = reading(item("jw_travel_50", "Travel to client sites up to 50% of the time.", "must_have"), text=text)
    d = travel.as_dict(job(text), LIMIT, fit)
    assert d["ceiling"] and d["ask"] and not d["over"]
    assert travel.over(job(text), LIMIT, fit) is None


def test_no_travel_in_a_reading_is_no_travel():
    fit = reading(item("jw_managing_5", "5+ years managing engineers."))
    assert travel.for_job(job(), fit) is None and travel.for_job(job()).percent == 50


# -- knockouts

def test_knockouts_come_from_the_reading_with_its_quotes():
    fit = reading(item("jw_travel_50", "Travel to client sites about 50% of the time."),
                  item("jw_managing_5", "5+ years managing engineers."),
                  item("jw_years_12", "12+ years of professional experience."),
                  item("jw_degree_master", "Master's degree in Computer Science."))
    hits = knockout.check(job(), YOU, fit, LIMIT)
    assert [(h.kind, h.what, h.by) for h in hits] == [
        ("managing", "5+ years managing people", "ai"), ("years", "12+ years of experience", "ai"),
        ("degree", "a master's degree", "ai"), ("travel", "50% travel", "ai")]
    assert hits[0].to_dict()["by"] == "ai" and hits[0].quote == "5+ years managing engineers."


def test_a_kind_the_model_read_as_absent_or_preferred_hides_nothing():
    assert knockout.check(job(), YOU, reading(), LIMIT) == []  # every kind read: none asked
    # a requirements line it called optional is in dispute (managejudge.py): it hides nothing once a model says so
    fit = reading(item("jw_managing_5", "5+ years managing engineers.", "nice_to_have"))
    cleared = knockout.replace(YOU, managed={knockout.managejudge.key("5+ years managing engineers."): False})
    assert knockout.check(job(), cleared, fit, LIMIT) == []


def test_a_board_s_clearance_field_counts_whatever_the_reading_says():
    text = POSTING + "Final clearance: Secret\n"
    hits = knockout.check(job(text), YOU, reading(text=text), LIMIT)
    assert [(h.kind, h.quote, h.by) for h in hits] == [("clearance", "Final clearance: Secret", "")]


def test_a_score_without_a_reading_keeps_the_pattern_knockouts():
    pattern = knockout.check(job(), YOU, None, LIMIT)
    assert [h.kind for h in pattern] == ["managing", "years", "degree", "travel"]
    assert all(h.by == "" for h in pattern) and "by" not in pattern[0].to_dict()
    assert knockout.check(job(), YOU, {"score": 80}, LIMIT) == pattern


def test_a_quoted_preference_or_other_way_in_is_never_a_knockout():
    text = POSTING.replace("Master's degree in Computer Science.", "Master's degree or equivalent experience.") \
        .replace("12+ years of professional experience.", "12+ years building systems in Python or Go.")
    fit = reading(item("jw_degree_master", "Master's degree or equivalent experience."),
                  item("jw_years_12", "12+ years building systems in Python or Go."), text=text)  # (seen from a model)
    assert knockout.check(job(text), YOU, fit, LIMIT) == []  # (it read no managing or travel)


# -- in the scoring call

def _shortlist(monkeypatch, extracted, matched):
    def match_jobs(resume, specs, model, **kw):
        matched.update({k: [r.id for r in s.requirements] for k, s in specs.items()})
        result = SimpleNamespace(score=70, must_haves_met=1, must_haves_total=1, summary="", flags=[], requirements=[])
        return SimpleNamespace(errors={}, matches=[SimpleNamespace(job_id=k, result=result, gaps=[]) for k in specs])

    def module(name, **attrs):
        m = ModuleType(name)
        m.__dict__.update(attrs)
        return m

    for name, m in {
        "shortlist_ai": module("shortlist_ai"),
        "shortlist_ai.backends": module("shortlist_ai.backends",
                                        get_backend=lambda name, model=None: SimpleNamespace(name=name, model="m")),
        "shortlist_ai.extract": module("shortlist_ai.extract", Cache=lambda d: d,
                                       extract_job=lambda path, model, cache, **kw: extracted),
        "shortlist_ai.pipeline": module("shortlist_ai.pipeline", match_jobs=match_jobs),
    }.items():
        monkeypatch.setitem(sys.modules, name, m)


def test_the_reading_is_kept_with_the_score_and_never_scored(monkeypatch, tmp_path):
    extracted = SimpleNamespace(title="Platform Lead", requirements=[
        item("python", "Python"), READ, item("jw_travel_50", "Travel to client sites about 50% of the time.")])
    matched = {}
    _shortlist(monkeypatch, extracted, matched)
    cv = tmp_path / "cv.md"
    cv.write_text("Dana Initech")
    results, errors = score_jobs([job()], cv, "local", tmp_path)
    assert not errors and list(matched.values()) == [["python"]]  # the resume is matched on the real ones only
    fit = results[job().key]
    assert fit["reading"]["asks"][0]["n"] == 50 and travel.over(job(), LIMIT, fit).by == "ai"


def test_an_extraction_without_the_items_scores_as_before(monkeypatch, tmp_path):
    _shortlist(monkeypatch, SimpleNamespace(title="Platform Lead", requirements=[item("python", "Python")]), {})
    cv = tmp_path / "cv.md"
    cv.write_text("Dana Initech")
    results, _ = score_jobs([job()], cv, "local", tmp_path)
    assert "reading" not in results[job().key]


def test_a_real_job_spec_splits_into_its_requirements_and_the_reading():
    schema = pytest.importorskip("shortlist_ai.schema")
    spec = schema.JobSpec(title="Platform Lead", requirements=[
        schema.Requirement(id="python", description="Python", kind="must_have"),
        schema.Requirement(id="jw_read", description="read", kind="nice_to_have")])
    kept, ours = aireading.split(spec)
    assert [r.id for r in kept.requirements] == ["python"] and [r.id for r in ours] == ["jw_read"]
    assert [r.id for r in spec.requirements] == ["python", "jw_read"]  # (the cached one is left as it was)
    with pytest.raises(ValueError, match="no requirements"):
        aireading.split(schema.JobSpec(title="X", requirements=[schema.Requirement(
            id="jw_read", description="read", kind="nice_to_have")]))


# -- where the work is done (arrangement.py): the model's reading, else the pattern

HYBRID_TEAMS = "Hybrid teams span three time zones at Globex. This role is fully remote.\nPython services.\n"
ONSITE_SAID = "on-site in Austin, TX, not Boulder or remote"
BOULDER = Filters(locations=["remote", "Boulder"], home_state="CO")


def austin(text):
    return Job("lever", "globex", "2", "Platform Lead", "https://example.com/2", company_name="Globex",
               locations=["Austin, TX"], remote=True, description=text)


def test_a_stored_remote_reading_overrides_a_pattern_hit():
    j = austin(HYBRID_TEAMS)
    assert onsite_elsewhere(j, BOULDER) == ONSITE_SAID  # no score: the pattern's hit
    fit = reading(item("jw_arrangement_remote", "This role is fully remote."), text=HYBRID_TEAMS)
    assert onsite_elsewhere(j, BOULDER, fit) is None


def test_with_no_stored_reading_the_pattern_decides():
    j = austin("Hybrid: 3 days a week in our Austin office.\nPython services.\n")
    assert onsite_elsewhere(j, BOULDER) == onsite_elsewhere(j, BOULDER, {"score": 80}) == ONSITE_SAID  # old score
    fit = reading(item("jw_travel_50", "Travel to client sites about 50% of the time."))
    assert onsite_elsewhere(j, BOULDER, fit) == ONSITE_SAID  # a reading that left the arrangement out


REMOTE_POSTING = ("Globex is hiring in Boulder, CO.\n"
                  "This remote role may be worked from anywhere in the US.\n"
                  "You must be authorized to work in the US; we do not sponsor visas.\n"
                  "Relocation assistance is offered.\nPay range: $120,000 - $160,000 a year.\n")


def test_eligibility_authorization_sponsorship_relocation_and_pay_are_stored_with_their_quotes():
    fit = reading(
        item("jw_eligibility_us", "This remote role may be worked from anywhere in the US."),
        item("jw_authorization_required", "You must be authorized to work in the US"),
        item("jw_sponsorship_notoffered", "we do not sponsor visas."),
        item("jw_relocation_offered", "Relocation assistance is offered."),
        item("jw_pay_120000_160000_usd_year", "Pay range: $120,000 - $160,000 a year."), text=REMOTE_POSTING)
    asks = {a["kind"]: a for a in fit["reading"]["asks"]}
    assert [asks[k]["value"] for k in ("eligibility", "authorization", "sponsorship", "relocation")] == [
        "us", "required", "notoffered", "offered"]
    assert (asks["pay"]["low"], asks["pay"]["high"], asks["pay"]["currency"], asks["pay"]["period"]) == (
        120000, 160000, "USD", "year")


@pytest.mark.parametrize("bad, kind", [
    (item("jw_pay_120000_160000_usd_year", "Pay range: $90,000 - $110,000 a year."), "pay"),   # figures not in quote
    (item("jw_pay_120000_160000_usd_year", "Salary is between 120k and 160k at Globex."), "pay"),  # not the posting's
    (item("jw_pay_160000_120000_usd_year", "Pay range: $120,000 - $160,000 a year."), "pay"),      # out of order
    (item("jw_sponsorship_offered", "We will sponsor every visa, always."), "sponsorship"),        # not its words
    (item("jw_relocation_unclear", "Relocation assistance is offered."), "relocation"),            # no such value
])
def test_a_new_field_that_cannot_be_shown_is_ignored(bad, kind):
    fit = reading(bad, text=REMOTE_POSTING)
    assert kind not in fit["reading"]["read"] and aireading.asks(fit, kind) == []


def test_a_score_made_before_the_new_fields_has_none():
    for kind in ("arrangement", "eligibility", "authorization", "sponsorship", "relocation", "pay"):
        assert aireading.asks(None, kind) == [] == aireading.asks({"score": 80, "reading": {"read": ["travel"],
                                                                                           "asks": []}}, kind)


def test_an_arrangement_quote_not_in_the_posting_is_ignored():
    j = austin(HYBRID_TEAMS)
    fit = reading(item("jw_arrangement_remote", "Work from anywhere, fully distributed."), text=HYBRID_TEAMS)
    assert "arrangement" not in fit["reading"]["read"]
    assert onsite_elsewhere(j, BOULDER, fit) == ONSITE_SAID  # the pattern again
    unclear = reading(item("jw_arrangement_unclear", "This role is fully remote."), text=HYBRID_TEAMS)
    assert "arrangement" not in unclear["reading"]["read"]
