"""`jobwatch rejections`: applications by how they ended, and what the ones rejected unseen have in common."""

import csv
import io
from datetime import date

import pytest

from jobwatch import cli, config, rejections
from jobwatch.package import _safe
from jobwatch.store import Store

TODAY = date(2026, 11, 30)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "state.db")
    yield s
    s.close()


@pytest.fixture
def seeded(store):
    unseen = store.add("Initech", "AI Tooling Engineer", url="https://boards.greenhouse.io/initech/jobs/4410001",
                       applied="2026-11-02", note="Cold application, no referral")
    store.set_status([unseen.key], "rejected")
    screened = store.add("Globex", "Principal Security Engineer", applied="2026-11-03",
                         note="Applied through Dana's referral")
    store.set_status([screened.key], "screening")
    store.set_status([screened.key], "rejected")
    talking = store.add("Umbrella", "Detection Engineer", applied="2026-11-10")
    store.set_status([talking.key], "interviewing")
    waiting = store.add("Hooli", "AI Platform Engineer", applied="2026-11-20")
    return {"unseen": unseen.key, "screened": screened.key, "talking": talking.key, "waiting": waiting.key}


def rows_of(view):
    return {r["key"]: r for r in view["applications"]}


def test_rejected_unseen_and_reached_a_person_are_told_apart(watchlist, store, seeded):
    cfg = config.load(watchlist)
    view = rejections.build(cfg, store, today=TODAY, check_ats=False, versions=None)
    rows = rows_of(view)
    assert rows[seeded["unseen"]]["group"] == rejections.UNSEEN and not rows[seeded["unseen"]]["reached"]
    assert rows[seeded["screened"]]["group"] == rejections.SEEN and rows[seeded["screened"]]["reached"]
    assert rows[seeded["talking"]]["reached"] and rows[seeded["waiting"]]["group"] == rejections.WAITING
    assert (rows[seeded["unseen"]]["channel"], rows[seeded["screened"]]["channel"]) == ("cold", "referral")
    assert rows[seeded["unseen"]]["system"] == "Greenhouse" and rows[seeded["unseen"]]["domain"] == "AI"
    s = view["summary"]
    assert (s["groups"][rejections.UNSEEN], s["groups"][rejections.SEEN], s["reached"]) == (1, 1, 2)
    # of the two decided either way at the referral and cold kinds, one reached a person each way
    assert s["by"]["channel"]["referral"]["rate"] == 100 and s["by"]["channel"]["cold"]["rate"] == 0
    assert rejections.unscored(view["applications"]) == []  # no resume-kit version built any of these
    built = [{**r, "version": "initech-staff-ai"} for r in view["applications"]]
    assert set(rejections.unscored(built)) == {seeded["unseen"], seeded["screened"], seeded["talking"]}


def test_a_skipped_application_s_package_folder_is_never_opened(watchlist, store, seeded):
    folder = store.packages / _safe(seeded["unseen"])
    folder.mkdir(parents=True, exist_ok=True)  # applying saved the posting there
    (folder / "Pat_Doe_Resume_Initech.pdf").write_bytes(b"%PDF-1.4")
    (folder / "Pat_Doe_Cover_Letter.pdf").write_bytes(b"%PDF-1.4")
    cfg = config.load(watchlist)
    opened = rows_of(rejections.build(cfg, store, today=TODAY, check_ats=False))[seeded["unseen"]]
    assert opened["cover"] == "yes" and opened["ats"]["file"] == "Pat_Doe_Resume_Initech.pdf"
    closed = rows_of(rejections.build(cfg, store, today=TODAY, check_ats=False, skip=("initech:ai-tooling-engineer",)))
    assert closed[seeded["unseen"]]["cover"] == "skipped" and closed[seeded["unseen"]]["ats"]["file"] is None


def test_the_mail_s_times_give_the_hours_to_a_rejection(watchlist, store, seeded, tmp_path):
    facts = tmp_path / "facts.yaml"
    facts.write_text(f"'{seeded['unseen']}':\n  applied: '2026-11-02T09:15:00-05:00'\n"
                     f"  rejected: '2026-11-02T09:55:00-05:00'\n", encoding="utf-8")
    view = rejections.build(config.load(watchlist), store, rejections.load_facts(facts), today=TODAY,
                            check_ats=False)
    row = rows_of(view)[seeded["unseen"]]
    assert (row["days"], row["hours"], row["rejected_basis"]) == (0, 0.7, "mail")
    timing = view["summary"]["timing"]["unseen"]
    assert (timing["from_mail"], timing["within_1h"], timing["buckets"]["same day"]) == (1, 1, 1)
    facts.write_text(f"'{seeded['unseen']}':\n  rejected_on: '2026-11-02'\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown field"):
        rejections.load_facts(facts)


def test_a_no_to_a_requirement_question_is_named_and_a_no_about_who_you_are_is_not():
    answers = [{"question": "Do you have 5+ years of experience managing engineers?", "answer": "No"},
               {"question": "Are you comfortable working in a startup environment?", "answer": "No, I prefer scale"},
               {"question": "Will you now or in the future require visa sponsorship?", "answer": "No"},
               {"question": "Have you previously worked for Initech?", "answer": "No"},
               {"question": "Have you worked at Globex before?", "answer": "No"},
               {"question": "Are you able to come into the office three days per week?", "answer": "No"},
               {"question": "Do you have experience with Rust?", "answer": "Yes"},
               {"question": "Why Initech?", "answer": "No other company builds staplers this good"}]
    noes = rejections.said_no(answers)
    assert noes == [("Do you have 5+ years of experience managing engineers?", "experience"),
                    ("Are you comfortable working in a startup environment?", "experience"),
                    ("Are you able to come into the office three days per week?", "place")]
    assert rejections.said_no_kind(noes) == "experience and place" and rejections.said_no_kind(noes[:1]) == \
        "yes: experience"


def test_fisher_s_exact_test_and_the_labels():
    assert rejections.fisher_p(1, 9, 11, 3) == 0.003  # R: fisher.test(matrix(c(1, 11, 9, 3), 2))$p.value = 0.00276
    assert rejections.fisher_p(5, 5, 5, 5) == 1.0
    assert rejections.pay_against(150000, 180000, 196000) == "posted top under your target"
    assert rejections.pay_against(0, 250000, 196000, 216000) == "your target is in the range"
    assert rejections.pay_against(260000, 300000, 196000, 216000) == "posted bottom over your target"
    assert rejections.pay_against(None, None, 196000) == "no pay posted"
    assert [rejections.domain_of(t) for t in ("AI Security Engineer", "Detection Engineer", "SRE")] == \
        ["AI security", "security", "software/other"]


def test_the_command_writes_one_csv_row_per_application(watchlist, store, seeded, tmp_path, capsys):
    store.close()
    out, page = tmp_path / "apps.csv", tmp_path / "apps.html"
    assert cli.main(["-c", str(watchlist), "rejections", "--no-ats", "--no-versions", "--csv", str(out),
                     "--html", str(page)]) in (0, None)
    rows = list(csv.DictReader(io.StringIO(out.read_text(encoding="utf-8"))))
    assert tuple(rows[0]) == rejections.CSV_COLUMNS and len(rows) == 4
    html = page.read_text(encoding="utf-8")
    assert "/*DATA*/null" not in html and '"rejected_unseen": 1' in html
    text = capsys.readouterr().out
    assert "2 rejected, 2 reached a person" in text and "Rejected unseen" in text
