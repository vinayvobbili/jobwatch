"""Knockouts (knockout.py): a must-have a posting states that your own files say you'd answer No to. Precision first:
each true flag has a case beside it that reads alike and must not flag. All data is made up."""

import re

import pytest

from jobwatch import config, knockout
from jobwatch.advice import History, advise
from jobwatch.applynext import order
from jobwatch.knockout import Truth, check, truth
from jobwatch.models import Job
from jobwatch.scorecontext import Rule
from jobwatch.store import Store
from jobwatch.watch import Entry, build_digest, queue, save_job
from jobwatch.web import App

ANSWERS = {"leadership": {"direct_reports": False},
           "experience_years": {"llm": 2, "terraform": 0, "security": 6, "python_professional": 12}}
YOU = truth(ANSWERS, None)


def posting(*needs: str, nice: tuple[str, ...] = (), heading: str = "Requirements") -> Job:
    text = "About the role\nYou will build the platform at Initech.\n" + f"{heading}\n" + \
           "".join(f"- {n}\n" for n in needs) + ("Nice to have\n" + "".join(f"- {n}\n" for n in nice) if nice else "")
    return Job("lever", "initech", "1", "Staff Engineer", "https://example.com/1", company_name="Initech",
               description=text)


def kinds(job, t=YOU, **kw) -> list[str]:
    return [h.kind for h in check(job, t, **kw)]


def test_years_managing_people_against_no_direct_reports_is_flagged_with_the_posting_s_words():
    hits = check(posting("5+ years managing engineers in a fast-moving team"), YOU)
    assert [(h.kind, h.what) for h in hits] == [("managing", "5+ years managing people")]
    assert hits[0].quote == "5+ years managing engineers in a fast-moving team"
    assert hits[0].you == "your answers say no direct reports"


@pytest.mark.parametrize("line", [
    "Experience leading and mentoring engineers on a platform team",
    "Manage engineers or lead a technical workstream end to end",
    "Proven ability to drive results without direct reports, through influence",
    "Experience managing cross-functional stakeholders across Globex and Umbrella",
])
def test_leading_mentoring_alternatives_and_no_direct_reports_are_not_people_management(line):
    assert kinds(posting(line)) == []


def test_more_years_of_a_topic_than_you_have_and_a_tool_you_have_none_of_are_flagged():
    hits = check(posting("4+ years building products with LLMs in production",
                         "Hands-on experience with Terraform for cloud infrastructure"), YOU)
    assert [h.what for h in hits] == ["4+ years of LLM", "terraform"]
    assert [h.you for h in hits] == ["your answers say 2 years", "your answers say 0 years"]


@pytest.mark.parametrize("line", [
    "Experience with Terraform, Pulumi or CloudFormation",             # one of alternatives
    "Infrastructure as code using tools such as Terraform and Pulumi",  # an example
    "Experience with infrastructure tools like Ansible, Packer and Terraform",
    "Experience with Terraform, release automation, and secure development practices",  # one item of a list
    "Familiarity with Terraform is useful for this team",               # familiarity only
    "Terraform experience is valuable to the team",                     # a preference in the line
    "15+ years in software engineering and security architecture",     # a joint ask, not 15 years of security
    "2+ years building with LLMs",                                      # you have them
])
def test_alternatives_examples_familiarity_and_years_you_have_are_not_flagged(line):
    assert kinds(posting(line)) == []


def test_a_guardrail_flags_only_when_the_fit_score_also_finds_that_must_have_unmet_and_it_is_no_list_item():
    t = Truth(rules=(Rule("rust-services", re.compile(r"\bRust"), why="Rust is coursework only. Never shipped."),))
    gap = {"gaps": ["Experience with Rust"]}
    hits = check(posting("Hands-on experience with Rust for backend services"), t, fit=gap)
    assert [(h.what, h.you) for h in hits] == [("rust services", "Rust is coursework only")]
    assert kinds(posting("Hands-on experience with Rust for backend services"), t) == []
    assert kinds(posting("Experience with Rust, release automation, and secure coding"), t, fit=gap) == []


def test_a_must_have_under_a_nice_to_have_heading_is_not_flagged():
    assert kinds(posting("Strong Python in production services", nice=("Hands-on experience with Terraform",))) == []


def test_the_employer_s_own_boilerplate_is_not_a_requirement():
    job = posting("Initech values diverse experiences: we encourage candidates to apply without Terraform experience",
                  "For candidates without a doctorate, 5+ years of research experience")
    assert kinds(job, Truth(managing=0, topics=YOU.topics, degree=2, career=12)) == []


def test_a_degree_above_yours_is_flagged_unless_the_posting_offers_another_way_in():
    t = Truth(degree=2)
    assert kinds(posting("Doctoral degree in Computer Science or a closely related field"), t) == ["degree"]
    assert kinds(posting("Master's degree in Computer Science",
                         "OR Doctorate in Computer Science with 2 years of research"), t) == []
    assert kinds(posting("PhD in Computer Science or equivalent practical experience"), t) == []


def test_files_that_say_nothing_flag_nothing():
    job = posting("5+ years managing engineers", "Hands-on experience with Terraform", "Active TS/SCI clearance",
                  "PhD in Computer Science", "12+ years of experience in software engineering")
    assert check(job, truth({}, None)) == []


def test_a_clearance_flags_only_when_you_said_you_hold_none_and_it_must_be_held_already():
    job = posting("Must hold an active Secret clearance")
    assert kinds(job, Truth(clearance=False)) == ["clearance"]
    assert kinds(job, Truth()) == []
    assert kinds(posting("Ability to obtain a Secret clearance"), Truth(clearance=False)) == []


def test_a_board_s_final_clearance_line_is_a_clearance_must_have_unless_it_says_none():
    job = posting("Strong Python in production services")
    job.description = "Final clearance: Top Secret\nClearance required to start: None\n\n" + job.description
    hits = check(job, Truth(clearance=False))
    assert [(h.kind, h.quote) for h in hits] == [("clearance", "Final clearance: Top Secret")]
    job.description = job.description.replace("Final clearance: Top Secret", "Final clearance: None")
    assert kinds(job, Truth(clearance=False)) == []


def test_the_place_is_no_knockout_unless_the_setting_is_on_and_you_said_you_won_t_relocate():
    job = posting("Strong Python in production services", "Must be willing to relocate to Boulder, CO")
    assert kinds(job, Truth(relocate="no")) == []
    assert kinds(job, Truth(relocate="yes", location=True)) == []
    assert kinds(job, Truth(relocate="no", location=True)) == ["location"]


def test_the_setting_is_off_for_an_existing_watchlist_and_on_in_a_new_one(watchlist, tmp_path):
    assert config.load(watchlist).knockouts.location is False
    fresh = tmp_path / "new.yaml"
    fresh.write_text(config.EXAMPLE)
    assert config.load(fresh).knockouts.location is True
    watchlist.write_text(watchlist.read_text() + "knockouts:\n  location: maybe\n")
    with pytest.raises(config.ConfigError):
        config.load(watchlist)


@pytest.fixture
def flagged(watchlist):
    """A watchlist whose answers file says no direct reports, and a queued job asking for them."""
    (watchlist.parent / "answers.yaml").write_text("leadership:\n  direct_reports: false\n")
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    job, _ = save_job(store, company="Initech", title="Engineering Manager", location="Remote",
                      text="Requirements\n- 5+ years managing engineers in a product company\n- Python")
    save_job(store, company="Globex", title="Staff Engineer", location="Remote",
             text="Requirements\n- 8+ years of Python services")
    yield cfg, store, job.key
    store.close()


def test_a_flagged_job_leaves_apply_next_and_the_advice_until_you_keep_it_and_keeping_sticks(flagged):
    cfg, store, key = flagged
    got = order(cfg, store, queue(cfg, store))
    assert [p.entry.job.company_name for p in got.ranked] == ["Globex"]
    assert got.not_now[0].not_now.startswith("A must-have you'd answer No to: 5+ years managing people")
    e = next(e for e in queue(cfg, store) if e.job.key == key)
    assert advise(cfg, e, History(store)).codes[0] == "knockout"

    assert store.keep_knockout(key) is True
    store.close()
    store = Store(cfg.state)  # it sticks across a restart
    entries = queue(cfg, store)
    e = next(e for e in entries if e.job.key == key)
    assert e.knockouts and e.knockout_kept and not knockout.flagged(e)
    assert len(order(cfg, store, entries).ranked) == 2
    assert store.keep_knockout(key, keep=False) is True and knockout.flagged(next(
        e for e in queue(cfg, store) if e.job.key == key))
    store.close()


def test_the_digest_lists_a_flagged_job_apart_and_the_page_shows_it_last_with_its_reason(flagged, watchlist):
    cfg, store, key = flagged
    store.set_status([j.key for j, _ in store.jobs(("queued",))], "new")
    d = build_digest(cfg, store, include_seen=True, score_top=0)
    assert key in [e.job.key for e in d.flagged] and key not in [e.job.key for e in d.entries]
    assert knockout.left_out_line(len(d.flagged)).startswith("1 job left out")

    app = App(watchlist)
    page = app.get_digest({})
    assert page["left_out"] == 1 and page["jobs"][-1]["key"] == key
    assert page["jobs"][-1]["knockout"]["out"] and page["jobs"][-1]["knockout"]["hits"][0]["label"] == \
        "Managing people"
    assert app.post_knockout_keep({"key": key, "keep": True}) == {"kept": True}
    page = app.get_digest({})
    assert page["left_out"] == 0 and next(j for j in page["jobs"] if j["key"] == key)["knockout"]["kept"]


def test_an_entry_without_knockouts_is_never_flagged():
    e = Entry(posting("Python"), {"status": "new"}, 0, [])
    assert not knockout.flagged(e) and knockout.as_dict(e) is None
