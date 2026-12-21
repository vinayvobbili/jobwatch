from datetime import UTC, datetime, timedelta

import pytest

from jobwatch.filters import (
    KINDS,
    Filters,
    office_shown,
    onsite_elsewhere,
    reject_reason,
    rejection,
    relevance,
    remote_offered,
)
from jobwatch.models import Job
from jobwatch.text import is_remote, office_time
from jobwatch.watch import warnings


def job(**kw) -> Job:
    base = dict(source="greenhouse", company="acme", id="1", title="Senior Software Engineer", url="u",
                locations=["Austin, TX"], description="Python and C++ services")
    return Job(**{**base, **kw})


def test_no_filters_pass_everything():
    assert reject_reason(job(), Filters()) is None


def test_remembered_answers_follow_a_new_pattern_or_new_text():
    f = Filters(exclude_text=["red team"])
    assert reject_reason(job(description="Lead red team work"), f) == "text matches 'red team'"
    assert reject_reason(job(description="Lead red team work"), f) == "text matches 'red team'"   # remembered
    assert reject_reason(job(description="Lead blue team work"), f) is None                        # new text
    assert reject_reason(job(description="Lead red team work"), Filters(exclude_text=["pen ?test"])) is None
    assert reject_reason(job(title="Engineering Manager"), Filters(exclude_titles=["manager"])) is not None
    assert reject_reason(job(title="Engineering Manager"), Filters(exclude_titles=["director"])) is None


def test_titles_and_exclusions():
    f = Filters(titles=["engineer"], exclude_titles=["manager", r"\bintern"])
    assert reject_reason(job(), f) is None
    assert reject_reason(job(title="Recruiter"), f) == "title"
    assert reject_reason(job(title="Engineering Manager"), f) == "title matches 'manager'"


def test_exclude_departments():
    assert reject_reason(job(department="Sales"), Filters(exclude_departments=["sales"])) is not None


@pytest.mark.parametrize("locations, remote, shown", [
    (["San Francisco, California"], True, ["San Francisco, California (Remote)"]),  # Ashby: city + Remote flag
    ([], True, ["Remote"]),
    (["Remote - US"], True, ["Remote - US"]),                                        # already says so
    (["Austin, TX"], None, ["Austin, TX"]),
])
def test_places_show_the_remote_flag(locations, remote, shown):
    j = job(locations=locations, remote=remote)
    assert j.places == shown
    assert f"Location: {'; '.join(shown)}" in j.to_text()


@pytest.mark.parametrize("locations, remote, where", [
    (["Remote - US"], None, ["remote"]),
    (["San Francisco, California"], True, ["remote"]),       # the board's remote flag: remote from that city
    (["Austin, TX"], None, ["onsite"]),
    (["Austin, TX", "Remote - US"], None, ["remote", "onsite"]),
    ([], None, []),                                          # no location given: neither, so nothing hides it
])
def test_where_a_job_is_worked(locations, remote, where):
    assert job(locations=locations, remote=remote).where == where


@pytest.mark.parametrize("locations, remote, ok", [
    (["Remote (United States)"], None, True),
    (["Remote"], None, True),
    (["Remote - Canada"], None, False),
    (["London, UK"], None, False),
    (["Austin, TX"], True, True),            # the posting's remote flag, in a US location
    (["London, UK"], True, False),
    (["Austin, TX"], None, False),           # on-site in Austin is not remote
    (["India", "Remote"], None, False),      # a bare "Remote" is remote where the posting's other places are
    (["Austin, TX", "Remote"], None, True),
    # A board's location "Remote" with an office "Remote Canada": remote in Canada, not anywhere.
    (["Remote", "Remote Canada"], None, False),
    (["Remote", "Remote - Germany", "Remote UK"], None, False),
    (["Remote - US", "Remote Canada"], None, True),
    (["Remote", "Remote Canada", "United States"], None, True),
    (["Remote, ON, Canada"], None, False),                   # reads like a list with a bare "Remote": still Canada
    (["Toronto, London, Remote"], None, True),
    (["Remote", "Remote - Global"], None, True),             # names no country
    # Remote in one state or city is remote for people there, not anywhere in the US.
    (["Maryland", "Virginia", "Remote - Washington D.C."], None, False),
    (["United States", "Remote - California"], None, False),
    (["Work At Home-Texas", "Work At Home-Florida"], None, False),
    (["Remote-Minnesota-Minneapolis Metro"], None, False),
    (["Seattle, SF, NYC, Remote in the US", "US"], None, True),
    (["San Francisco, New York City, Chicago, US-Remote", "US"], None, True),
    (["NY, SF, Chicago, Remote", "US"], None, True),
    (["Remote-Friendly US (Travel Required)"], None, True),
    (["Remote - United States of America"], None, True),
    # Greenhouse's multi-country remote: a remote head, then the countries it's open in.
    (["Remote - US: Select locations", "Canada", "US"], None, True),
    (["Remote - Canada: Select locations", "Canada", "US"], None, True),
    (["Remote - Germany: Select locations", "Germany", "France"], None, False),
    (["Remote - Canada: Select locations", "Canada", "California"], None, False),   # a state isn't the whole US
    (["Remote - California: Select locations", "California", "US"], None, False),    # a state-qualified remote
])
def test_remote_in_us(locations, remote, ok):
    f = Filters(locations=["remote"])
    assert (reject_reason(job(locations=locations, remote=remote), f) is None) is ok


def test_remote_in_a_wanted_state():
    f = Filters(locations=["remote", "Colorado"])
    assert reject_reason(job(locations=["Remote - Colorado"]), f) is None
    assert reject_reason(job(locations=["Remote - Virginia"]), f) == "location"


def test_a_bare_remote_job_paid_only_in_another_currency_is_abroad():
    us = Filters(locations=["remote"])
    rupees = dict(locations=["Remote"], salary_min=3_000_000, salary_max=4_000_000, currency="INR")
    assert rejection(job(**rupees), us) == ("place", "pay is in INR, so it looks outside the US")
    assert reject_reason(job(**rupees), Filters(locations=["remote"], remote_country="India")) is None
    assert reject_reason(job(**rupees), Filters(locations=["remote"], remote_country="any")) is None
    for kept in (dict(locations=["Remote - US"]), dict(country="US"), dict(title="Engineer (US)"),
                 dict(description="Open to people in the United States."),
                 dict(description="India: ₹30L - ₹40L\nElsewhere: $120,000 - $150,000"),
                 dict(salary_min=None, salary_max=None, currency="")):
        assert reject_reason(job(**{**rupees, **kept}), us) is None, kept
    # A plain "$" may be a Canadian's own dollar
    dollars = job(locations=["Remote"], salary_min=120_000, currency="USD")
    assert reject_reason(dollars, Filters(locations=["remote"], remote_country="Canada")) is None


def test_remote_anywhere():
    f = Filters(locations=["remote"], remote_country="any")
    assert reject_reason(job(locations=["Remote - Canada"]), f) is None


def test_named_places_match_as_text():
    f = Filters(locations=["remote", "Denver", "Boulder, CO"])
    assert reject_reason(job(locations=["Denver, CO"]), f) is None
    assert reject_reason(job(locations=["Boulder, CO, United States"]), f) is None
    assert reject_reason(job(locations=["Colorado Springs, CO"]), f) == "location"


def test_pay_floor_uses_the_top_of_the_range():
    f = Filters(min_salary=196_000)
    assert reject_reason(job(salary_min=174_000, salary_max=237_000), f) is None
    assert reject_reason(job(salary_min=120_000, salary_max=160_000), f) == "pay $120K–$160K"
    assert reject_reason(job(), f) is None  # pay not listed passes...
    assert reject_reason(job(), Filters(require_salary=True)) == "pay not listed"  # ...unless required


GOOGLE_STATES = dict(  # Google's feed: a remote role open in four states, listed as the states alone
    locations=["California, USA", "Nevada, USA", "Oregon, USA", "Washington, USA"], remote=True,
    description="Note: you can share your preferred working location from the following:\n"
                "Remote locations: California, USA; Nevada, USA; Oregon, USA; Washington, USA.\n"
                "In accordance with Washington state law, we are highlighting our benefits.")
HOME = ["remote", "Denver", "Boulder"]


@pytest.mark.parametrize("title, remote", [
    ("Principal Engineer - Agentic Security Operations (remote)", True),
    ("Staff Security Engineer - Remote", True),
    ("Senior Engineer (Remote, US)", True),
    ("Remote Sensing Engineer", False),
    ("Remote Access Engineer - Network", False),
    ("Senior Software Engineer", False),
])
def test_a_title_that_says_remote_is_a_remote_job_in_the_us(title, remote):
    """A title saying "(remote)" over one office ("Santa Ana, California") is remote across the US, not only there."""
    f = Filters(locations=HOME, home_state="CO")
    office = job(title=title, locations=["USA, California, Santa Ana"])
    assert (reject_reason(office, f) is None) == remote
    assert reject_reason(job(title=title, locations=["London, UK"]), f) == "location"  # remote abroad: still out


def test_remote_for_exceptional_candidates_only_is_said_in_the_place_note():
    f = Filters(locations=["Denver", "Remote"], home_state="CO")
    rare = job(description="Based in Austin. Will consider remote in the US for exceptional candidates.")
    assert onsite_elsewhere(rare, f) == ("on-site in Austin, TX, not Denver or remote; "
                                         "remote is only considered for exceptional candidates")
    assert remote_offered(rare, f)  # still shown, with the stretch verdict
    assert onsite_elsewhere(job(description="Based in Austin. We will consider remote candidates."), f) is None


@pytest.mark.parametrize("text, offer", [
    ("Hybrid culture. In-office 3 days per week unless designated remote.", "unless designated remote"),
    ("Based in Austin; remote candidates will also be considered.", "remote candidates will also be considered"),
    ("We're open to remote candidates in the US.", "open to remote candidates"),
    ("Remote is an option for the right person.", "Remote is an option"),
    ("We are not open to remote work for this role.", None),
    ("Remote is not an option.", None),
    ("Five days a week in our Austin office.", None),
    ("Reports to: Director\nLocation: Remote US, Only\nCompensation: $150,000", "Location: Remote US"),
    ("A 100% remote work environment since 2015.", "100% remote work"),
    ("Location: Remote - Oregon", None),
    ("This is not 100% remote work.", None),
])
def test_remote_offered_in_the_text_passes_the_place_rules(text, offer):
    f = Filters(locations=HOME, home_state="CO")
    austin = job(description=text)
    assert remote_offered(austin, f) == offer
    assert (reject_reason(austin, f) is None) == bool(offer)
    # Only when remote is one of your places, and not for a job abroad
    assert remote_offered(austin, Filters(locations=["Denver"])) is None
    assert remote_offered(job(description=text, locations=["London, UK"]), f) is None


@pytest.mark.parametrize("text, said", [
    ("Logistics: client sites and our office in Austin (Downtown) 2/week.", "office in Austin (Downtown) 2/week"),
    ("This is a hybrid role.", "hybrid"),
    ("On-site 3 days a week.", "On-site 3 days"),
    ("We are in-office on Tuesdays.", "in-office"),
    ("Python services, fully remote, no office.", None),
    ("Our office has 2 floors and a cafe.", None),
    # a posting that says it asks for none is no office time (a flagged remote job was read as hybrid for this)
    ("This role can be remote or based in one of our offices; there is no minimum in-office requirement.", None),
    ("This is not a hybrid role, and there is no on-site requirement.", None),
    ("No in-office days. Python services.", None),
    ("Python services. We are hybrid.", "hybrid"),
    ("Not hiring in Austin. This is a hybrid role.", "hybrid"),                  # the "not" belongs to another sentence
    # "hybrid" as in hybrid cloud is no office time (a remote job was told "skip it: on-site" for this)
    ("Detection across hybrid, multi-clouds and security data lakes.", None),
    ("We secure hybrid cloud and on-prem environments.", None),
    ("A hybrid work model, three days in the office a week.", "hybrid"),
])
def test_office_time_in_the_text(text, said):
    assert office_time(text) == said


@pytest.mark.parametrize("places, flag, text, said", [
    # the flag over several offices: the card's chips say (Remote), so the line says the board's flag, never on-site
    (["Austin, TX", "Chicago, IL"], True, "Python.",
     "marked remote by its board, but listed in Austin, TX; Chicago, IL, not Denver"),
    (["Austin, TX", "Chicago, IL"], True, "Hybrid, 3 days in the office.",
     "on-site in Austin, TX; Chicago, IL, not Denver or remote"),         # the text asks for office time: on-site
    (["Austin, TX", "Chicago, IL"], None, "Python.", "on-site in Austin, TX; Chicago, IL, not Denver or remote"),
    (["Canada", "Mexico"], True, "Python.", "marked remote by its board, but listed in Canada; Mexico, not Denver"),
    (["Austin, TX"], True, "Python.", None),                                    # the flag over one office: remote there
    (["Austin, TX"], True, "Our office, 2 days a week.", "on-site in Austin, TX, not Denver or remote"),
    (["Austin, TX"], None, "Python.", "on-site in Austin, TX, not Denver or remote"),    # no flag, no remote word
    (["Austin, TX", "Denver, CO"], True, "Python.", None),                      # one is theirs
    (["Remote - Texas", "Austin, TX"], None, "Python.", None),                  # remote in words: place rules own it
    (["Austin, TX"], None, "In-office 3 days a week unless designated remote.", None),
    ([], True, "Python.", None),                                                # no place at all: nothing to say
])
def test_a_job_on_site_only_elsewhere_is_said_so(places, flag, text, said):
    f = Filters(locations=HOME, home_state="CO")
    assert onsite_elsewhere(job(locations=places, remote=flag, description=text), f) == said
    assert onsite_elsewhere(job(locations=places, remote=flag, description=text), Filters()) is None


@pytest.mark.parametrize("places, flag", [
    (["United States (Remote)", "Canada (Remote)"], None),  # remote in words, per place
    (["United States", "Canada"], True),                    # Ashby: the board's flag over countries, chips say (Remote)
    (["US", "UK"], True),
    (["Remote - US", "Canada"], None),
    (["US (Remote), UK (Remote)"], None),                   # one text with a comma: each part keeps its (Remote)
    (["Remote (United States)"], None),
    (["Remote - US: Select locations", "Canada", "US"], None),
])
def test_a_remote_list_that_includes_the_whole_us_is_remote_whichever_way_it_says_so(places, flag):
    """A card that says "United States (Remote) +1 more" never also says "on-site in United States; Canada"."""
    f = Filters(locations=HOME, home_state="CO")
    j = job(locations=places, remote=flag, description="Python services.")
    assert onsite_elsewhere(j, f) is None and office_shown(j, f) is None
    assert reject_reason(j, f) is None  # the place filter agrees
    assert "remote" in j.where and any(is_remote(p) for p in j.places)  # and so do the chips


def test_a_posting_that_says_there_is_no_office_requirement_does_not_make_a_remote_job_on_site():
    """A remote job whose text said "there is no minimum in-office requirement" was read as asking for office time,
    and the card said "it's a stretch: on-site in United States; Canada"."""
    f = Filters(locations=HOME, home_state="CO")
    text = ("This role can be based remotely or from one of our offices: there is no minimum in-office requirement. "
            "Initech is remote-friendly, with offices in Boulder and London.")
    j = job(locations=["United States", "Canada"], remote=True, description=text)
    assert onsite_elsewhere(j, f) is None


def test_the_check_line_names_the_places_as_the_chips_do():
    """"location: Canada; Mexico" beside chips that say (Remote) was one card saying two things."""
    f = Filters(locations=HOME, home_state="CO")
    abroad = job(locations=["Canada", "Mexico"], remote=True)
    assert warnings(abroad, f)[0] == "location: Canada (Remote); Mexico (Remote)"
    assert warnings(job(locations=["Canada", "Mexico"]), f)[0] == "location: Canada; Mexico"
    assert warnings(job(locations=["United States", "Canada"], remote=True), f) == []


def test_the_flag_over_the_whole_us_and_another_country_is_not_remote_when_the_text_asks_for_office_time():
    f = Filters(locations=HOME, home_state="CO")
    j = job(locations=["United States", "Canada"], remote=True, description="Hybrid: 2 days a week in our office.")
    assert onsite_elsewhere(j, f) == "on-site in United States; Canada, not Denver or remote"


def test_a_nearby_office_job_on_site_elsewhere_says_why_it_shows():
    f = Filters(locations=HOME, home_state="CO", nearby_offices=["Initech"])
    austin = job(company="initech", locations=["Austin, TX"], description="Hybrid.")
    assert reject_reason(austin, f) is None  # it still passes the place rules
    assert office_shown(austin, f) == ("Initech has an office near Denver; role is on-site Austin, TX: "
                                       "ask if the Denver office is an option")
    assert onsite_elsewhere(austin, f) is None  # no skip reason: it's the other note
    flagged = job(company="initech", locations=["Austin, TX", "Chicago, IL"], remote=True, description="Python.")
    assert office_shown(flagged, f) == ("Initech has an office near Denver; marked remote by its board, but listed in "
                                        "Austin, TX; Chicago, IL: ask if the Denver office is an option")
    assert office_shown(job(company="initech", locations=["Denver, CO"]), f) is None  # in your place
    assert office_shown(job(locations=["Austin, TX"]), f) is None  # a company without an office near you
    assert office_shown(austin, Filters(locations=HOME)) is None


def test_a_place_that_is_only_the_country_passes_when_the_text_says_remote():
    f = Filters(locations=HOME, home_state="CO")
    country = dict(locations=["United States of America"])
    assert reject_reason(job(description="Location: Remote US, Only", **country), f) is None
    assert reject_reason(job(description="In our office daily.", **country), f) == "location"


def test_remote_only_in_other_states_is_left_out_for_a_home_state():
    assert reject_reason(job(**GOOGLE_STATES), Filters(locations=HOME, home_state="CO")) == \
        "remote only in CA, NV, OR, WA"
    assert reject_reason(job(**GOOGLE_STATES), Filters(locations=HOME, home_state="CA")) is None
    assert reject_reason(job(**GOOGLE_STATES), Filters(locations=HOME)) is None  # no home state: as before


@pytest.mark.parametrize("kw, ok", [
    (dict(locations=["Remote - US"]), True),
    (dict(locations=["Remote (United States)"], description="Must reside in the United States."), True),
    (dict(locations=["Austin, TX"], remote=True), True),                  # a city: not a list of states
    (dict(locations=["New York, United States"], remote=True), True),     # one place: maybe just the office
    (dict(locations=["Washington DC, United States"], remote=True), True),
    (dict(locations=["Work At Home-Connecticut"], remote=True), False),   # Workday: remote for people in CT
    (dict(locations=["TX - Work from home", "MA - Boston"], remote=True), False),
    (dict(locations=["Texas, USA", "Colorado, USA"], remote=True), True),
    (dict(locations=["Remote - Colorado"]), True),                 # remote in the home state
    (dict(locations=["Remote - Texas"]), False),
    (dict(locations=["Remote - US"], description="This role is remote in CA, NV, OR or WA only."), False),
    (dict(locations=["Remote - US"], description="Candidates must reside in one of the following states: "
                                                  "Arizona, Colorado, Texas."), True),
    (dict(locations=["Remote - US"], description="Remote from anywhere in the United States, with travel to "
                                                  "Austin, TX."), True),
    (dict(locations=["Remote"], remote=True, description="Remote locations: Washington D.C.; Virginia."), False),
    (dict(locations=["Denver, CO", "Remote - Texas"]), True),             # a wanted place: the rest doesn't matter
    (dict(locations=["Colorado Springs, CO"], description="Must reside in Colorado."), False),  # not remote
])
def test_home_state(kw, ok):
    assert (reject_reason(job(**kw), Filters(locations=HOME, home_state="Colorado")) is None) is ok


ENTITIES = ("This role is eligible for full-time remote work in one of our entities: CA, CO, ID, IL, FL, GA, MA, "
            "MI, MN, MO, NJ, NV, NY, OR, PA, TX, UT, and WA. The preferred location is the Pacific time zone.")


@pytest.mark.parametrize("text, states", [
    (ENTITIES, "CA, CO, ID, IL, FL, GA, MA, MI, MN, MO, NJ, NV, NY, OR, PA, TX, UT, WA"),
    ("Remote work is open to candidates in California, Oregon and Washington.", "CA, OR, WA"),
    ("We're hiring remotely in the following states: Texas, Utah.", "TX, UT"),
    ("Must reside in one of: TX, UT, WA.", "TX, UT, WA"),
])
def test_a_state_list_in_the_posting_text_leaves_out_a_remote_job_for_another_home_state(text, states):
    j = job(locations=["United States (Remote)", "Canada"], remote=True, description=text)
    assert reject_reason(j, Filters(locations=HOME, home_state="VT")) == f"remote only in {states}"
    assert reject_reason(j, Filters(locations=HOME, home_state=states.split(", ")[0])) is None  # a listed state


@pytest.mark.parametrize("text", [
    "Our entities: Initech Inc., Globex LLC. This role is eligible for full-time remote work.",
    "We have offices in CA, CO, TX and WA. Remote work is part of our culture.",       # offices, not a limit
    "Remote work in one of our entities: CA.",                                           # one state alone
    "Open to candidates in Springfield, IL, Austin, TX and Denver, CO.",                 # cities
    "Founded in Texas, we are open to candidates in the US.",
    "Eligible for remote work in the US. Entities: CA, NY and WA hold our offices.",   # the list isn't about remote
])
def test_a_state_mention_in_the_text_that_is_not_a_residency_list_changes_nothing(text):
    j = job(locations=["United States (Remote)"], remote=True, description=text)
    assert reject_reason(j, Filters(locations=HOME, home_state="VT")) is None


def test_home_state_is_a_us_state():
    assert Filters.from_dict({"home_state": "colorado"}).home_state == "CO"
    assert Filters.from_dict({"home_state": "co"}).home_state == "CO"
    with pytest.raises(ValueError, match="isn't a US state"):
        Filters.from_dict({"home_state": "Ontario"})


def test_age_hides_only_jobs_jobwatch_cant_tell_are_still_up():
    """An old job on a company's board is open while it shows (an evergreen req): only a job added by hand or from
    an alert's link, or an HN post, is hidden for its age."""
    posted = datetime.now(UTC) - timedelta(days=45)
    for source in ("manual", "hn"):
        assert reject_reason(job(source=source, posted=posted), Filters(max_age_days=30)) == "posted 45 days ago"
    assert reject_reason(job(posted=posted), Filters(max_age_days=30)) is None  # greenhouse: checked every fetch
    assert reject_reason(job(source="manual"), Filters(max_age_days=30)) is None  # unknown date passes


def test_rejection_names_the_filter():
    """Which filter hid a job, for "hidden by your filters": the same checks as reject_reason, in its order."""
    f = Filters(titles=["engineer"], exclude_titles=["manager"], exclude_departments=["sales"], locations=["remote"],
                min_salary=196_000, require_salary=True, max_age_days=30, min_fit=60, exclude_companies=["Initech"])
    ok = dict(locations=["Remote (United States)"], salary_min=196_000, salary_max=246_000)
    old = datetime.now(UTC) - timedelta(days=45)
    low = {"score": 42.0}
    cases = [
        (job(**ok), None, None),
        (job(**ok, title="Recruiter", company="initech"), None, ("company", "company 'Initech'")),  # before the rest
        (job(**ok, source="manual", company="ladders", company_name="Ladders"), None,
         ("client", "client not named")),
        (job(**ok, title="Recruiter"), None, ("title", "title")),
        (job(**ok, title="Engineering Manager"), None, ("excluded", "title matches 'manager'")),
        (job(**ok, department="Sales"), None, ("department", "department matches 'sales'")),
        (job(**{**ok, "locations": ["London, UK"]}), None, ("place", "location")),
        (job(**{**ok, "salary_min": None, "salary_max": None}), None, ("pay", "pay not listed")),
        (job(**{**ok, "salary_min": 120_000, "salary_max": 160_000}), None, ("pay", "pay $120K–$160K")),
        (job(**ok, posted=old, source="manual"), None, ("age", "posted 45 days ago")),
        (job(**ok), low, ("fit", "fit 42/100")),
        (job(**{**ok, "title": "Recruiter", "locations": ["London, UK"]}), low, ("title", "title")),  # the first one
    ]
    for j, fit, want in cases:
        assert rejection(j, f, fit) == want
        assert reject_reason(j, f, fit) == (want[1] if want else None)
    assert {r[0] for _, _, r in cases if r} == set(KINDS)


def test_a_company_left_out_matches_by_name_whatever_its_case_or_suffix():
    f = Filters(exclude_companies=["Globex Corporation"])
    assert rejection(job(company="globex"), f) == ("company", "company 'Globex Corporation'")
    assert rejection(job(source="linkedin", company="x", company_name="GLOBEX, Inc."), f)[0] == "company"
    assert rejection(job(company="globexdata"), f) is None  # another company, however alike
    assert rejection(job(company="globex"), Filters(exclude_companies=[])) is None


def test_exclude_text_rejects_by_the_description():
    f = Filters.from_dict({"exclude_text": [r"penetration test\w*|red team", "GPU kernels?"]})
    red = job(title="Security Engineer", description="Join Initech's red team and run exploits.")
    assert rejection(red, f) == ("excluded", r"text matches 'penetration test\\w*|red team'")
    assert reject_reason(job(description="We write GPU kernels at Globex."), f) == "text matches 'GPU kernels?'"
    assert reject_reason(job(title="Red Team Lead", description=""), f) is not None  # the title counts as text
    assert reject_reason(job(description="Build APIs at Acme."), f) is None


def test_exclude_text_passes_a_job_without_a_description():
    """A job listed but not read in full has no text to exclude on."""
    assert reject_reason(job(title="Security Engineer", description=""), Filters(exclude_text=["red team"])) is None


def test_unknown_filter_setting_is_an_error():
    with pytest.raises(ValueError, match="min_pay"):
        Filters.from_dict({"min_pay": 1})


@pytest.mark.parametrize("key", ["titles", "exclude_titles", "exclude_text", "exclude_departments"])
def test_a_pattern_that_does_not_compile_is_an_error(key):
    with pytest.raises(ValueError, match=rf"filters\.{key}: '\(staff' isn't a valid pattern"):
        Filters.from_dict({key: ["engineer", "(staff"]})
    assert Filters.from_dict({key: [r"\(staff\)", "data platform"]})


def test_relevance_weights_title_hits_double_and_handles_symbols():
    score, hits = relevance(job(title="Python Engineer"), {"Python": 2, "C++": 1, "Go": 5, "re:servic(e|es)": 1})
    assert hits == ["Python", "C++", "re:servic(e|es)"]
    assert score == 2 * 2 + 1 + 1


def test_relevance_matches_whole_words_only():
    assert relevance(job(description="Django and Golang"), {"Go": 1})[0] == 0


def test_relevance_counts_plurals():
    assert relevance(job(description="Build AI agents and LLMs"), {"agent": 1, "LLM": 1, "agentic": 1})[1] == [
        "agent", "LLM"]


def test_relevance_is_kept_but_follows_a_changed_posting_or_keywords():
    posting = job(title="Platform Engineer", description="Rust services")
    assert relevance(posting, {"Rust": 1}) == (1, ["Rust"])
    assert relevance(posting, {"Rust": 1}) == (1, ["Rust"])           # kept
    assert relevance(posting, {"Rust": 3}) == (3, ["Rust"])           # a reweighted keyword
    assert relevance(job(title="Platform Engineer", description="Kotlin services"), {"Rust": 1}) == (0, [])
