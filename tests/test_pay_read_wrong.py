"""Pay read wrong: a one-time payment taken for a base, a whole figure read as thousands, and one state's range shown
as if it were the job's."""

from jobwatch import estimate
from jobwatch.basepay import base_words
from jobwatch.comps import amount, base_amount
from jobwatch.models import Job
from jobwatch.text import parse_pay


def job(**more):
    return Job(source="manual", company="initech", id="pe", title="Platform Engineer", url="", **more)


def test_a_sign_on_bonus_or_make_whole_figure_is_never_a_base():
    for said in ("They offer a make-whole for the lost bonus, about 25K", "25K sign-on", "Signing bonus: $25,000",
                 "We would cover your bonus. About 25K.", "about 25K, to make you whole"):
        assert estimate.estimate(job(), comp={"note": said}) is None, said
    assert base_amount("base 120-140K plus a 25K sign-on") == (120000, 140000)
    assert base_amount("25K sign-on, 130K base") == (130000, 130000)
    assert base_amount("120-140K, plus bonus") == (120000, 140000)
    assert base_words("120K most likely their max") == "120K most likely their max"


def test_a_k_is_not_lent_to_a_whole_figure_or_taken_from_the_next_line():
    for said in ("Salary Range: $120000 - $150000\nKnowledge of Linux", "$120K - $150000", "$120,000 - $150,000 K8s"):
        assert parse_pay(said) == (120000, 150000, ""), said
    assert amount("$120K - $150000") == (120000, 150000)
    assert parse_pay("$120K - $150K") == (120000, 150000, "")


def test_a_top_already_kept_a_thousand_times_too_big_reads_right():
    kept = Job.from_dict(job(salary_min=120000, salary_max=150000000).to_dict())
    assert kept.salary_max == 150000 and kept.pay() == "$120K–$150K"
    rupees = job(salary_min=2000000, salary_max=30000000, currency="INR")
    assert Job.from_dict(rupees.to_dict()).salary_max == 30000000


def test_one_states_range_is_named_for_a_job_elsewhere():
    said = "California Salary Range: $120000 - $150000"
    pay = {"description": said, "salary_min": 120000, "salary_max": 150000}
    assert job(locations=["Boulder, CO"], **pay).pay() == "$120K–$150K (California range)"
    assert job(locations=["Remote"], **pay).pay() == "$120K–$150K (California range)"
    for places in (["Austin, TX", "Oakland, CA"], ["San Francisco"], []):
        assert job(locations=places, **pay).pay() == "$120K–$150K", places


def test_a_range_with_words_between_its_figures_is_read_and_one_across_markets_says_so():
    said = ("Initech's pay reflects several US geographic markets. The base salary for this role ranges from "
            "$140,000/year in our lowest geographic market up to $185,000/year in our highest geographic market.")
    assert parse_pay(said) == (140000, 185000, "")
    assert job(description=said, salary_min=140000, salary_max=185000).pay() == "$140K–$185K (lowest to highest market)"
    assert parse_pay("Globex pays between $150K for a new hire and $190K for this level.") == (150000, 190000, "")
    # two figures in different sentences, or a gap with another figure, are never one range
    assert parse_pay("Pay starts from $150,000 for new grads. Revenue grew to $900,000 last year.") is None
    assert parse_pay("Up from $20,000 to a $5,000 bonus and $180,000 in stock.") is None
