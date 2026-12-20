"""A people-management ask the fit scorer's reading calls optional, though the posting's requirements section asks it
(managejudge.py, knockout.disputed), and the counts of scores that read a requirements section as optional
(musthaves.py). All data is made up."""

from types import SimpleNamespace

from jobwatch import aireading, knockout, managejudge, musthaves, score
from jobwatch.knockout import check, truth
from jobwatch.models import Job

YOU = truth({"leadership": {"direct_reports": False}}, None)
ASK = "5-8 years of previous people management experience"
TEXT = ("About the role\nYou will lead the detection team at Initech.\nExperience and Education Requirements:\n"
        f"- Typically requires a Bachelor's degree with 13+ years of industry experience\n- {ASK}\n")


def job(text=TEXT) -> Job:
    return Job("eightfold", "initech", "7", "Senior Manager", "https://example.com/7", company_name="Initech",
               description=text)


def fit(required: bool, must: int = 0) -> dict:
    """A score whose reading stands in for every kind and read the ask as `required`."""
    return {"score": 82, "must_haves_met": 0, "must_haves_total": must,
            "reading": {"read": list(aireading.KINDS),
                        "asks": [{"kind": "managing", "required": required, "quote": ASK, "n": 8}]}}


def test_an_ask_the_reading_called_optional_is_flagged_until_a_model_clears_it():
    assert [h.kind for h in check(job(), YOU, fit(required=False))] == ["managing"]  # the miss, fixed
    said_no = knockout.replace(YOU, managed={managejudge.key(ASK): False})
    assert check(job(), said_no, fit(required=False)) == []
    said_yes = knockout.replace(YOU, managed={managejudge.key(ASK): True})
    assert [h.kind for h in check(job(), said_yes, fit(required=False))] == ["managing"]
    # a reading that requires it answers alone, as before: one hit, from the model's words
    assert [(h.kind, h.by) for h in check(job(), YOU, fit(required=True))] == [("managing", "ai")]


def test_a_preferred_line_is_never_in_dispute():
    text = TEXT.replace(f"- {ASK}\n", "Preferred:\n- People management experience is a plus\n")
    assert knockout.disputed(text, fit(required=False)) == []


def test_judge_asks_once_per_line_and_keeps_the_answers(tmp_path, monkeypatch):
    db = tmp_path / "jobwatch.db"
    asked = []

    def fake(cfg, content):
        asked.append(content)
        return '{"verdicts": [{"item": 1, "required": false}]}'

    monkeypatch.setattr(managejudge, "ask", fake)
    entry = SimpleNamespace(job=job(), fit=fit(required=False))
    assert managejudge.judge(None, db, [entry, entry]) == (1, 1)
    assert ASK in asked[0]
    assert managejudge.load(db) == {managejudge.key(ASK): False}
    assert managejudge.judge(None, db, [entry]) == (0, 0) and len(asked) == 1  # kept: not asked again


def test_tally_counts_scores_with_no_must_have_and_the_cleared_asks():
    counts = musthaves.tally([(fit(required=False), TEXT), (fit(required=True, must=3), TEXT),
                              ({"score": 50, "must_haves_total": 0}, "Nothing to read here.")])
    assert (counts["scores"], counts["no_must"], counts["no_must_with_section"]) == (3, 2, 1)
    assert (counts["managing_not_required"], counts["managing_disputed"]) == (1, 1)


def test_the_reading_rule_is_no_part_of_a_score_s_id(monkeypatch, tmp_path):
    """Editing RULE must never make the stored scores stale (that would score the queue again)."""
    resume = tmp_path / "resume.md"
    resume.write_text("Made-up resume")
    before = score.resume_id(resume)
    monkeypatch.setattr(aireading, "RULE", aireading.RULE + "\n- one more line")
    assert score.resume_id(resume) == before
