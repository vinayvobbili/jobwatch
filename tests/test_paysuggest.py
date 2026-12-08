"""The pay figure suggested for a desired-salary question: plain rules, made-up figures only."""

from jobwatch import paysuggest
from jobwatch.config import Applicant, Config, Pay
from jobwatch.models import Job


def cfg(target=0, floor=0, salary=""):
    return Config(path=None, boards=[], pay=Pay(target=target, floor=floor), applicant=Applicant(salary=salary))


def job(low=None, high=None, currency="", per="", places=("Boulder, CO",)):
    j = Job("greenhouse", "initech", "1", "Platform Engineer", "https://jobs.example.com/initech/1",
            locations=list(places))
    j.salary_min, j.salary_max, j.currency, j.pay_per = low, high, currency, per
    return j


def test_each_rule_picks_its_figure_and_says_why():
    mid = paysuggest.suggest(cfg(target=160000, floor=130000), job(150000, 190000))
    assert mid["value"] == 170000
    assert mid["why"] == ("The posting's range is $150K to $190K, so I chose the midpoint, $170K, which is within "
                          "your target.")
    # the midpoint under the target, the range reaching it: the target
    assert paysuggest.suggest(cfg(target=180000, floor=130000), job(150000, 190000))["value"] == 180000
    # the range ending under the target, over the floor: its top; the floor only in the panel's words
    top = paysuggest.suggest(cfg(target=196000, floor=140000), job(120000, 150000))
    assert top["value"] == 150000 and "$140K" in top["panel"] and "floor" not in top["why"] and "140" not in top["why"]
    # under the floor: nothing, and the panel says so
    low = paysuggest.suggest(cfg(target=196000, floor=160000), job(120000, 150000))
    assert low["value"] is None and low["why"] == "" and "floor" in low["panel"]
    # no posted range: the target, saying the posting gives none
    none = paysuggest.suggest(cfg(target=180000, floor=150000), job())
    assert none["value"] == 180000 and "gives no pay range" in none["why"]
    # no target: the midpoint, rounded to the thousand; neither: nothing
    assert paysuggest.suggest(cfg(), job(151000, 190500))["value"] == 171000
    assert paysuggest.suggest(cfg(), job())["value"] is None
    # only the top posted: that top
    assert paysuggest.suggest(cfg(target=150000), job(0, 196000))["value"] == 196000


def test_a_salary_in_your_details_wins_and_nothing_is_ever_converted():
    own = paysuggest.suggest(cfg(target=180000, salary="175K"), job(150000, 190000))
    assert own["value"] == 175000 and "your jobwatch details" in own["why"]
    for posting, said in [(job(83000, 166000, per="hour"), "per hour"),
                          (job(60000, 80000, currency="EUR"), "EUR"),
                          (job(places=["Lyon, France"]), "France")]:
        got = paysuggest.suggest(cfg(target=180000, floor=150000, salary="175000"), posting)
        assert got["value"] is None and said in got["panel"], said
    # a job abroad whose posting is in dollars is compared as usual
    abroad = job(150000, 190000, currency="USD", places=["Lyon, France"])
    assert paysuggest.suggest(cfg(target=150000), abroad)["value"] == 170000
