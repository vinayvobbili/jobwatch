"""The pay you asked for, read from a sent application's answers (jobwatch/askedpay.py)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from jobwatch import askedpay, paysuggest
from jobwatch.models import Job
from jobwatch.store import Store

LOGIC = Path(__file__).parent.parent / "chrome-extension" / "logic.js"
Q = "What are your salary expectations?"


def job(places=("Boulder, CO",), currency=""):
    return Job(source="manual", company="Initech", id="1", title="Engineer", url="https://example.com/1",
               locations=list(places), currency=currency)


def read(answer, question=Q, **kw):
    return askedpay.from_answers([{"question": question, "answer": answer}], job(**kw))


def test_only_a_clear_yearly_dollar_figure_is_taken():
    for ok in ("$180,000", "180K", "$170K - $190K", "170-190k base", "around 180,000 per year", "USD 180000"):
        assert read(ok) == ok
    for no in ("Negotiable", "180", "$90/hr", "€90,000", "180K plus equity", "Yes", "2 weeks", ""):
        assert read(no) == "", no
    assert read("160K", question="Total compensation expectations") == "160K total"
    for other in ("What is your current salary?", "Salary expectation (EUR)", "Hourly compensation wanted", "Name"):
        assert read("180000", question=other) == "", other
    assert read("$180,000", places=("Toronto, Canada",)) == ""
    assert read("180000 USD", places=("Toronto, Canada",)) == "180000 USD"
    two = [{"question": Q, "answer": "180K"}, {"question": "Desired compensation", "answer": "190K"}]
    assert askedpay.from_answers(two, job()) == ""


def test_the_job_gets_it_once_sent_and_what_you_typed_stays(tmp_path):
    store = Store(tmp_path / "jobs.db")
    j = store.add("Initech", "Engineer", status="queued", location="Boulder, CO")

    def answer(value):
        store.package(j.key).write(answers=[{"question": Q, "answer": value}])
        askedpay.keep(store, j.key)
        return (store.comp(j.key) or {}).get("asked")

    assert answer("180K") is None  # not sent yet
    store.set_status([j.key], "applied")
    assert askedpay.shown(store, *store.find(j.key), None)["asked"] == "180K"  # recorded before: read, not written
    assert store.comp(j.key) is None
    assert answer("180K") == "180K"
    assert answer("190K") == "190K"  # an edited answer carries through
    store.set_comp(j.key, asked="")
    assert answer("190K") is None  # cleared by you: stays cleared
    store.set_comp(j.key, asked="210K")
    assert answer("160K") == "210K"
    store.close()


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_pay_question_rule_is_the_extensions():
    questions = [Q, "Desired compensation", "Current salary", "Most recent remuneration", "Salary per month",
                 "Salary expectation (GBP)", "Salary expectation in USD or CAD", "Notice period"]
    wanted = ["What is your desired pay?", "Expected base pay", "Ideal pay", "Pay expectations",
              "What are you looking to make?", "How much are you hoping to earn in this role?"]
    rates = ["Rate expectations", "Desired hourly rate"]  # yours to give: nothing is converted
    # the pay you have or had, in other words: your desired figure never goes in ("Salary history" took it, 12/8)
    others = ["Salary history", "Latest salary", "What is your base salary today?", "Recent compensation",
              "What is your current pay?", "Pay frequency", "Preferred pay schedule", "Are you able to pay for travel?",
              "What are you looking to make of this role?", "Expected rate of growth"]
    questions += wanted + rates + others
    script = (f"const JW = require({json.dumps(str(LOGIC))});\n"
              f"const asks = {json.dumps(questions)}.map((q) => "
              "JW.classifyField({ question: q, kind: 'text' }).key === 'salary' && !JW.payHeld(q));\n"
              "const waits = JW.waitsForClick({ key: JW.classify('What is your desired pay?'), value: '1' }, "
              "JW.holdChoice());\n"
              "console.log(JSON.stringify({ asks, waits, words: JW.PAY_ASKED_WORDS }));")
    out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert out["words"] == paysuggest.PAY_ASKED_WORDS
    assert out["asks"] == [paysuggest.asks_pay(q) for q in questions]
    assert out["waits"]
    assert all(paysuggest.asks_pay(q) for q in wanted)
    assert not any(paysuggest.asks_pay(q) for q in rates + others)
    assert all(paysuggest.pay_wanted(q) for q in rates)
