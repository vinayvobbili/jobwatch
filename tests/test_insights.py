"""The Insights tab's numbers (insights.py), counted on made-up applications: catch-up days, the funnel, Holm's
adjustment, what is and isn't tested, scorers never mixed, the kept keyword checks, and the command and the page's
calls."""

import csv
import io
import json
from datetime import date

import pytest

from jobwatch import cli, config, insights, insightsflow, rejections
from jobwatch.package import _safe
from jobwatch.rejections import SEEN, TALKING, UNSEEN, WAITING
from jobwatch.store import Store

from .conftest import TOKEN, request

TODAY = date(2026, 11, 30)
POSTING = "Requirements: Python, Kubernetes, Terraform, SQL, AWS and LLM experience. Nice to have: Go."
RESUME = "Pat Doe\nSenior Software Engineer\n- Built Python services on AWS with Terraform and SQL.\n"


def row(key, group=UNSEEN, reached=False, **more) -> dict:
    """An application's row as rejections.application gives it, with only what these tests need set."""
    r = {"key": key, "company": "Initech", "title": "Platform Engineer", "group": group, "reached": reached,
         "status": "rejected" if group in (UNSEEN, SEEN) else "applied", "applied": "2026-10-01", "month": "2026-10",
         "rejected": "", "rejected_basis": "", "days": None, "hours": None, "channel": "cold", "system": "Greenhouse",
         "level": "Senior", "domain": "AI", "pay": "no pay posted", "cover": "no", "closed": "no", "said_no": "no",
         "said_no_to": "", "fit": None, "resume_score": None, "resume_score_by": "", "posting_age": None,
         "posting_age_basis": "", "interview": "", "stage": "none", "went_through": [],
         "ats": {"score": None, "keywords": 0, "file": None, "why": "no resume kept"}}
    return {**r, **more}


def test_a_catch_up_day_is_flagged_and_left_out_of_every_timing_figure():
    caught = [row(f"c{i}", rejected="2026-10-20", rejected_basis="marked", days=19) for i in range(insights.BATCH)]
    mailed = [row(f"m{i}", rejected="2026-10-20", rejected_basis="mail", days=d) for i, d in enumerate((2, 4))]
    alone = row("a", rejected="2026-10-09", rejected_basis="marked", days=8)
    rows = insights.mark([*caught, *mailed, alone])
    assert insights.batch_days(rows) == {"2026-10-20": insights.BATCH}
    assert [r["batch"] for r in rows] == [True] * insights.BATCH + [False, False, False]  # mail says the real day
    t = insights.tiles(rows)
    assert (t["timed"], t["median_days"], t["batch"], t["unseen"]) == (3, 4, insights.BATCH, 8)


def test_the_funnel_counts_each_application_at_the_furthest_step_it_reached():
    rows = insights.mark([
        row("applied"), row("waiting", group=WAITING),
        row("screened", group=SEEN, reached=True, went_through=["screening"]),
        row("tech", group=SEEN, reached=True, stage="technical"),
        row("panel", group=TALKING, reached=True, stage="panel", went_through=["interviewing"]),
        row("offer", group=TALKING, reached=True, went_through=["interviewing", "offer"])])
    assert [r["step"] for r in rows] == [0, 0, 1, 2, 3, 4]
    assert [(s["id"], s["n"], s["of_previous"]) for s in insights.funnel(rows)] == [
        ("applied", 6, None), ("screen", 4, 67), ("interview", 3, 75), ("final", 2, 67), ("offer", 1, 50)]


def test_the_flow_splits_applied_by_outcome_and_each_step_by_how_the_ones_that_stopped_there_ended():
    rows = insights.mark([
        row("unseen1"), row("unseen2"), row("waiting", group=WAITING),
        row("screened", group=SEEN, reached=True, went_through=["screening"]),
        row("dropped", group=TALKING, reached=True, status="withdrawn", went_through=["screening"]),
        row("tech", group=SEEN, reached=True, stage="technical"),
        row("talking", group=TALKING, reached=True, status="interviewing", stage="technical"),
        row("offer", group=TALKING, reached=True, status="offer", went_through=["interviewing", "offer"])])
    assert [r["path"][-1] for r in rows] == ["unseen", "unseen", "open", "screen-rejected", "screen-withdrawn",
                                             "interview-rejected", "interview-waiting", "offer"]
    f = insightsflow.flow(rows)
    nodes = {n["id"]: (n["col"], n["n"]) for n in f["nodes"]}
    assert nodes == {"applied": (0, 8), "screen": (1, 5), "unseen": (1, 2), "open": (1, 1),  # none withdrawn unseen
                     "interview": (2, 3), "screen-rejected": (2, 1), "screen-withdrawn": (2, 1),
                     "final": (3, 1), "interview-rejected": (3, 1), "interview-waiting": (3, 1), "offer": (4, 1)}
    after_final = {n["id"]: n["col"] for n in insightsflow.flow(insights.mark([
        row("lost", group=TALKING, reached=True, status="rejected", stage="panel")]))["nodes"]}
    assert after_final["final-rejected"] > after_final["offer"]  # rejected after the final sits right of Offer
    # one way into each step, and a step's count is the sum of the branches out of it
    assert len(f["links"]) == len(f["nodes"]) - 1
    for n in f["nodes"]:
        out = [x["n"] for x in f["links"] if x["source"] == n["id"]]
        assert not out or sum(out) == n["n"], n["id"]
    # each node names the newest applications in it (capped), newest first
    many = insights.mark([row(f"k{i}", company=f"Co{i:02}", applied=f"2026-10-{i + 1:02}") for i in range(12)])
    big = {n["id"]: n for n in insightsflow.flow(many)["nodes"]}["unseen"]
    assert big["n"] == 12 and len(big["who"]) == insightsflow.NAMES
    assert big["who"][0] == ["Co11", "Platform Engineer"] and big["who"][-1] == ["Co04", "Platform Engineer"]
    # nobody yet: the spine and the first split are still there, at zero
    empty = insightsflow.flow([])
    assert [(n["id"], n["n"]) for n in empty["nodes"]] == [
        ("applied", 0), ("screen", 0), ("unseen", 0), ("open", 0), ("interview", 0), ("final", 0), ("offer", 0)]


def test_holm_s_adjustment_keeps_the_order_given_and_never_drops_below_a_smaller_p():
    assert insights.holm([0.01, 0.04, 0.03]) == [0.03, 0.06, 0.06]
    assert insights.holm([0.5, 0.001]) == [0.5, 0.002]
    assert insights.holm([]) == []


def test_a_missing_value_is_shown_but_never_tested_and_noise_is_at_most_worth_watching():
    rows = insights.mark(
        [row(f"r{i}", channel="referral", group=SEEN, reached=True) for i in range(8)]
        + [row(f"r{i}u", channel="referral") for i in range(2)]
        + [row(f"c{i}", channel="cold", group=SEEN, reached=True) for i in range(2)]
        + [row(f"c{i}u", channel="cold") for i in range(8)]
        + [row(f"n{i}", channel="not recorded", group=SEEN, reached=i < 10) for i in range(20)])
    kinds = {e["value"]: e for e in insights.breakdown(rows, "channel")}
    assert [k for k in kinds] == ["cold", "referral", "not recorded"]  # most first, a missing fact last
    assert kinds["not recorded"]["missing"] and kinds["not recorded"]["p"] is None
    assert kinds["referral"]["p"] == kinds["cold"]["p"] < insights.ALPHA  # 8 of 10 against 2 of 10, known ones only
    one = insights.tests({"channel": list(kinds.values())}, [])
    assert len(one) == 1 and one[0]["holds"]  # a yes/no kind counts once
    # the same split among twenty comparisons, the rest flat: allowed for, it no longer holds
    flat = [{"value": "x", "n": 20, "p": 1.0, "missing": False}, {"value": "y", "n": 20, "p": 1.0, "missing": False},
            {"value": "z", "n": 20, "p": 1.0, "missing": False}]
    many = insights.tests({"channel": list(kinds.values()), **{f"k{i}": flat for i in range(7)}}, [])
    assert len(many) == 22 and not any(t["holds"] for t in many)
    lines = insights.suggest(insights.tiles(rows), [], {"channel": list(kinds.values())}, many, [])
    assert {s["kind"] for s in lines} >= {"none", "lean"} and "finding" not in {s["kind"] for s in lines}


def test_resume_scores_from_different_scorers_are_never_mixed():
    rows = insights.mark([row(f"a{i}", resume_score=80, resume_score_by="local:model-a") for i in range(3)]
                         + [row(f"b{i}", resume_score=40, resume_score_by="cloud:model-b") for i in range(2)])
    assert insights.scorer_of(rows) == ("local:model-a", {"local:model-a": 3, "cloud:model-b": 2})
    assert insights.scorer_of(rows, "cloud:model-b")[0] == "cloud:model-b"
    assert insights.scorer_of(rows, "nobody")[0] == "local:model-a"
    v = insights.view(rows, TODAY)
    scored = next(m for m in v["measures"] if m["id"] == "resume_score")
    assert scored["spread"]["unseen"]["median"] == 80 and scored["spread"]["unseen"]["n"] == 3
    cover = next(c for c in v["coverage"] if c["id"] == "resume_score")
    assert (cover["have"], cover["why"]) == (3, {"scored by cloud:model-b": 2})


@pytest.fixture
def store(watchlist):
    s = Store(config.load(watchlist).state)
    yield s
    s.close()


def applied_with_a_resume(store, company, applied, status="rejected"):
    job = store.add(company, "Platform Engineer", applied=applied, description=POSTING)
    if status != "applied":
        store.set_status([job.key], status)
    folder = store.packages / _safe(job.key)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Pat_Doe_Resume.txt").write_text(RESUME, encoding="utf-8")
    return job.key, folder / "Pat_Doe_Resume.txt"


def test_a_kept_keyword_check_counts_until_the_resume_sent_changes(watchlist, store):
    cfg = config.load(watchlist)
    key, resume = applied_with_a_resume(store, "Initech", "2026-11-02")
    first = insights.rows(cfg, store, TODAY)
    assert insights.checkable(first) == 1 and first[0]["ats"]["why"] == rejections.NOT_CHECKED  # not worked out unasked
    checked = insights.rows(cfg, store, TODAY, check=True)
    assert checked[0]["ats"]["score"] is not None and insights.checkable(checked) == 0
    assert key in json.loads((store.path.parent / rejections.AtsCache.FILE).read_text(encoding="utf-8"))
    assert insights.rows(cfg, store, TODAY)[0]["ats"] == checked[0]["ats"]  # kept: read, not worked out again
    resume.write_text(RESUME + "- Ran Kubernetes clusters.\n", encoding="utf-8")
    assert insights.checkable(insights.rows(cfg, store, TODAY)) == 1


def test_the_command_and_the_page_s_calls(watchlist, store, server, capsys, tmp_path):
    applied_with_a_resume(store, "Initech", "2026-10-02")
    applied_with_a_resume(store, "Globex", "2026-11-12", status="applied")
    store.close()
    out = tmp_path / "apps.csv"
    assert cli.main(["-c", str(watchlist), "insights", "--from", "2026-11-01", "--csv", str(out),
                     "--format", "json"]) in (0, None)
    v = json.loads(capsys.readouterr().out)
    assert (v["all"], v["tiles"]["applications"], v["tiles"]["open"]) == (2, 1, 1)
    assert [r["company"] for r in csv.DictReader(io.StringIO(out.read_text(encoding="utf-8")))] == ["Globex"]

    auth = {"X-Jobwatch-Token": TOKEN}
    status, body = request(server, "GET", "/api/insights", headers=auth)
    v = json.loads(body)
    assert status == 200 and (v["tiles"]["applications"], v["tiles"]["unseen"], v["checkable"]) == (2, 1, 2)
    assert set(v["rows"][0]) == {*insights.ROW_KEYS, "ats", "ats_keywords"}  # no posting text, answers or files
    status, body = request(server, "POST", "/api/insights/check", {}, headers=auth)
    assert status == 200 and json.loads(body)["checked"] == 2
    status, body, headers = request(server, "GET", "/api/insights/csv?to=2026-10-31", headers=auth, with_headers=True)
    assert status == 200 and "attachment" in headers["Content-Disposition"]
    assert [r["company"] for r in csv.DictReader(io.StringIO(body.decode()))] == ["Initech"]
    assert request(server, "GET", "/api/insights?from=2026-13-01", headers=auth)[0] == 400
    assert request(server, "GET", "/api/insights/csv")[0] == 403  # the token guards the download too
