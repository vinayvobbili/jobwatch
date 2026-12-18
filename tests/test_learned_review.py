"""Learned from you: what was typed by hand is listed for review; Edit and "Don't reuse" change what later forms are
offered and never the record of what was sent. Every name and value here is made up."""

# ruff: noqa: E501  (tables of form text)

import json
import os
from pathlib import Path

import pytest

from jobwatch import answers, autofill, learnedanswers, reuse, typed
from jobwatch.config import Config
from jobwatch.store import Store
from jobwatch.web import App

from .conftest import request
from .test_extension_e2e import (  # noqa: F401  (the fixtures)
    ext,
    harness,
    open_form,
    panels,
    pw,
    stack,
    start_panel,
)

Q = "What notice period would you need?"


@pytest.fixture
def two(tmp_path):
    """A store with an application to Initech (queued) and one to Globex, which is applied to next."""
    store = Store(tmp_path / "state.db")
    first = store.add("Initech", "Platform Engineer", url="https://jobs.example.com/initech/1", status="queued")
    second = store.add("Globex", "Platform Engineer", url="https://jobs.example.com/globex/2", status="queued")
    yield store, first, second
    store.close()


def learn(store, job, *pairs, was=""):
    typed.keep_typed(store, {"url": job.url, "answers": [{"question": q, "answer": a, "was": was} for q, a in pairs]})


def sent(store, job) -> dict:
    return {a["question"]: a["answer"] for a in store.package(job.key).data()["answers"]}


def offered(store, job) -> dict:
    """What the extension is offered on the form at `job`, newest first."""
    got = autofill.context(Config(path=store.path.parent / "w.yaml", boards=[]), store, job.url)["answers"]
    return {a["question"]: a["answer"] for a in reversed(got)}


def items(store, job) -> list[dict]:
    return learnedanswers.listing(store, job.url)["items"]


def act(store, job, action, answer=None, question=Q):
    return learnedanswers.act(store, {"key": job.key, "question": question, "action": action, "answer": answer})["items"][0]


def test_each_answer_says_whether_it_is_new_or_what_it_changed(two):
    store, first, second = two
    learn(store, first, (Q, "Two weeks"))
    assert [(i["answer"], i["status"], i["before"]) for i in items(store, first)] == [("Two weeks", "new", None)]
    learn(store, second, (Q, "One month"))
    (got,) = items(store, second)
    assert got["status"] == "changed" and got["before"] == {"answer": "Two weeks", "from": "earlier", "company": "Initech"}
    # what the field held (a suggestion) wins, and typing on keeps what was there before the first touch
    learn(store, second, ("Time zone", "Mountain"), was="Eastern")
    learn(store, second, ("Time zone", "Mountain Time"), was="Mountain")
    assert items(store, second)[1]["before"] == {"answer": "Eastern", "from": "field"}


def test_dont_reuse_and_edit_change_what_is_offered_and_never_what_was_sent(two):
    store, first, second = two
    learn(store, first, (Q, "Two weeks"))
    store.set_status([first.key], "applied")
    assert offered(store, second)[Q] == "Two weeks"

    got = act(store, first, "forget")
    assert got["off"] and got["answer"] == "Two weeks"
    assert Q not in offered(store, second) and not answers.find(store, "notice")
    assert sent(store, first) == {Q: "Two weeks"}

    assert not act(store, first, "undo")["off"] and offered(store, second)[Q] == "Two weeks"

    got = act(store, first, "edit", "Three weeks")
    assert got["edited"] and got["answer"] == "Three weeks" and got["sent"] == "Two weeks"
    assert offered(store, second)[Q] == "Three weeks" and sent(store, first) == {Q: "Two weeks"}
    # edited again, then turned off: neither the edit nor the answer it replaced comes back
    act(store, first, "edit", "Four weeks")
    act(store, first, "forget")
    assert Q not in offered(store, second)
    assert act(store, first, "undo")["answer"] == "Four weeks"
    assert act(store, first, "edit", "Two weeks")["edited"] is False and offered(store, second)[Q] == "Two weeks"


def test_dont_reuse_covers_every_application_that_has_the_answer_until_it_is_typed_again(two):
    store, first, second = two
    store.package(first.key).write(answers=[{"question": Q, "answer": "Two weeks"}])
    learn(store, second, (Q + " *", "two  weeks"))
    act(store, second, "forget", question=Q)
    assert Q not in offered(store, first) and not answers.find(store, "notice")
    learn(store, second, (Q, "Two weeks"))
    assert answers.find(store, "notice") and not items(store, second)[0]["off"]


def test_an_edit_outranks_a_newer_applications_older_answer(two):
    store, first, second = two
    learn(store, first, (Q, "Two weeks"))
    store.package(second.key).write(answers=[{"question": Q, "answer": "One month"}])
    act(store, first, "edit", "Three weeks")
    assert answers.find(store, "notice")[0]["answer"] == "Three weeks"


def test_typing_after_the_application_was_sent_leaves_its_record_alone(two):
    """A field cleared or retyped on a later page took the answer out of what had been sent."""
    store, first, second = two
    learn(store, first, (Q, "Two weeks"))
    store.set_status([first.key], "applied")
    learn(store, first, (Q, ""))
    assert sent(store, first) == {Q: "Two weeks"} and items(store, first)
    learn(store, first, (Q, "One month"))
    assert sent(store, first) == {Q: "Two weeks"}
    assert offered(store, second)[Q] == "One month"
    (got,) = items(store, first)
    assert got["sent"] == "Two weeks" and got["answer"] == "One month" and got["status"] == "changed"
    # a later Submit that asks it again is what the record says from then on
    autofill.keep_answers(store, {"url": first.url, "answers": [{"question": Q, "answer": "Six weeks"}]})
    assert offered(store, second)[Q] == "Six weeks" and items(store, first)[0]["answer"] == "Six weeks"


@pytest.mark.parametrize("question, answer", [
    ("Password", "Plum-Teapot-0000"), ("Social Security Number", "000-00-0000"), ("Passport number", "X0000000"),
    ("Bank account number", "00000000"), ("Date of birth", "01/02/1990"), ("Gender", "Woman"), ("Race / ethnicity", "Asian"),
    ("Veteran status", "I am not a protected veteran"), ("Please check one", "No, I do not have a disability"),
    ("Sexual orientation", "Prefer not to say"), ("Are you Hispanic or Latino?", "No"),
])
def test_what_is_never_kept_is_never_listed_even_when_a_log_already_holds_it(two, question, answer):
    store, first, _ = two
    learn(store, first, (question, answer), (Q, "Two weeks"))
    folder = store.package(first.key).dir
    assert answer not in (folder / reuse.LOG).read_text(encoding="utf-8")
    reuse.keep_log(folder, [*reuse.log(folder), {"question": question, "answer": answer, "at": reuse.now(), "before": None}])
    assert [i["question"] for i in items(store, first)] == [Q]
    with pytest.raises(KeyError):
        act(store, first, "edit", "x", question=question)


def test_the_extensions_calls(server, watchlist):
    store = Store(watchlist.parent / "state.db")
    job = store.add("Initech", "Platform Engineer", url="https://jobs.example.com/initech/1", status="queued")
    learn(store, job, (Q, "Two weeks"))
    store.close()
    head = {"X-Jobwatch-Extension": App(watchlist).ext_token()}
    status, body = request(server, "GET", "/ext/learned?url=https%3A%2F%2Fjobs.example.com%2Finitech%2F1", headers=head)
    assert status == 200 and json.loads(body)["items"][0]["answer"] == "Two weeks"
    # a thank-you page is no job's address: the key the extension noted finds it
    status, body = request(server, "GET", f"/ext/learned?url=https%3A%2F%2Fexample.com%2Fthanks&key={job.key}", headers=head)
    assert status == 200 and json.loads(body)["job"]["company"] == "Initech"
    status, body = request(server, "POST", "/ext/learned", {"key": job.key, "question": Q, "action": "forget"}, head)
    assert status == 200 and json.loads(body)["items"][0]["off"] is True
    assert request(server, "POST", "/ext/learned", {"key": job.key, "question": Q, "action": "drop"}, head)[0] == 400
    assert request(server, "GET", "/ext/learned")[0] == 403


def shot(panel, name: str):
    """A screenshot of the panel in both themes, when JOBWATCH_SHOTS names a folder (to look at the section)."""
    if not (folder := os.environ.get("JOBWATCH_SHOTS")):
        return
    panel.set_viewport_size({"width": 400, "height": 900})
    for theme in ("light", "dark"):
        panel.emulate_media(color_scheme=theme)
        panel.screenshot(path=str(Path(folder) / f"{name}-{theme}.png"))


def test_the_panel_lists_what_was_learned_and_edit_and_dont_reuse_work(server, watchlist, stack, ext, panels):  # noqa: F811
    """In a real browser, against a real jobwatch (one test): type by hand, then review it in the side panel."""
    url = f"http://127.0.0.1:{stack.site_port}/generic.html"
    store = Store(watchlist.parent / "state.db")
    job = store.add("Globex Corporation", "Site Reliability Engineer", url=url, status="queued")
    harness.pair(stack, f"http://127.0.0.1:{server}", App(watchlist).ext_token())
    try:
        page = open_form(stack, ext, url)
        panel = start_panel(stack, panels, url)
        assert panel.locator("#learned").is_hidden()
        page.click("#exp")
        page.keyboard.type("A made-up incident on a made-up Friday.")
        page.fill("#np", "Two weeks")  # in the field before the person touches it
        page.click("#np")
        page.keyboard.press("ControlOrMeta+a")
        page.keyboard.type("One month")
        page.click("#sal")
        summary = panel.locator("#learned summary")
        summary.wait_for()
        harness.wait_until(lambda: "(2)" in summary.inner_text(), 15, "both typed answers")
        summary.click()
        notice = panel.locator(".lr-row", has_text="notice period")
        assert "Changed" in notice.inner_text() and "Was in the field: Two weeks" in notice.inner_text()
        shot(panel, "learned")

        notice.get_by_role("button", name="Edit").click()
        panel.locator(".lr-input").fill("Six weeks")
        shot(panel, "editing")
        notice.get_by_role("button", name="Save").click()
        notice.locator(".lr-tag.edited").wait_for()
        assert answers.find(store, "notice")[0]["answer"] == "Six weeks"
        notice.get_by_role("button", name="Don't reuse").click()
        notice.get_by_role("button", name="Undo").wait_for()
        assert not answers.find(store, "notice") and sent(store, job)[Q] == "One month"
        shot(panel, "not-reused")
        notice.get_by_role("button", name="Undo").click()
        notice.get_by_role("button", name="Don't reuse").wait_for()
        assert answers.find(store, "notice")[0]["answer"] == "Six weeks"
        page.close()
    finally:
        harness.pair(stack, stack.api_url, harness.TOKEN)
        store.close()
