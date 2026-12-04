"""The one-page cue sheet (`jobwatch prep KEY --cues`): each question with one cue word and the label of the story to
tell, worked out by rules with no model, grouped under bold capital headings, and printed on exactly one US Letter
page, checked by a real headless browser's print (Playwright's Chromium; skipped where it isn't installed). Made-up
data only."""

import pytest
import yaml

from jobwatch import chat, cli, config, cues, prep, storyfit
from jobwatch.prep import Sheet
from jobwatch.store import Store
from jobwatch.stories import Story

sync_api = pytest.importorskip("playwright.sync_api")

POSTING = """About Initech
Initech builds widgets for logistics teams.

What you'll do:
- Lead the design of detection pipelines for cloud workloads
- Partner with product teams on threat models

Requirements:
- 8+ years building Python services in production
- Deep Kubernetes operations experience
"""
ALERTS = Story("alert-dedupe", "Cut duplicate on-call alerts at Initech", "Built a Python service that groups alerts.",
               "Teams named hosts differently.", "Fewer pages.", skills=("Python", "Kafka", "on-call"))
GUILD = Story("design-guild", "Started a design review guild", "Got six teams to adopt written design reviews.",
              "No one reported to me.", "Reviews became the default.", skills=("influence", "mentoring"))
MIGRATION = Story("k8s-move", "Moved Globex's services onto Kubernetes", "Moved the services over.",
                  "Two clusters, one cutover.", "No downtime.", skills=("Kubernetes", "migration"))
BANK = [ALERTS, GUILD, MIGRATION]


def q(rank, question, kind, ask="", likelihood=4):
    return {"rank": rank, "question": question, "kind": kind, "ask": ask, "likelihood": likelihood}


REALISTIC = [
    q(1, "Why Initech, and why this role?", "why_us"),
    q(2, "Walk me through a Kubernetes outage you ran.", "technical", "Deep Kubernetes operations experience"),
    q(3, "Tell me about a time you disagreed with a product team.", "behavioral"),
    q(4, "How would you design a detection pipeline for cloud workloads?", "technical",
      "Lead the design of detection pipelines for cloud workloads"),
    q(5, "Tell me about a time you mentored an engineer.", "behavioral"),
    q(6, "Describe a time something you owned failed in production.", "behavioral"),
    q(7, "How do you keep Python services reliable in production?", "technical",
      "8+ years building Python services in production"),
    q(8, "Tell me about a time you worked without clear requirements.", "behavioral"),
    q(9, "Why are you looking to move now?", "why_us"),
    q(10, "Which part of a threat model would you test first?", "technical",
      "Partner with product teams on threat models"),
]

TOPICS = ["Kafka", "Redis", "Terraform", "Postgres", "Airflow", "gRPC", "Spark", "Prometheus", "Jenkins", "Nginx"]
THEMES = ["a disagreement with a designer", "a missed deadline", "a vague brief", "a mentoring moment",
          "competing priorities", "a decision you reversed", "a tough piece of feedback", "a late-night incident"]


def sheet(ranked, status="interviewing", **kw):
    return Sheet(key="manual:initech:detection-engineer", company="Initech", title="Staff Detection Engineer",
                 status=status, posting=POSTING, ranked_questions=ranked, **kw)


def large(n):
    """n questions (a third of them behavioral) that differ enough from one another to need their own lines."""
    out = []
    for i in range(n):
        if i % 3 == 0:
            out.append(q(i + 1, f"Tell me about {THEMES[i // 3 % len(THEMES)]} on {TOPICS[i % len(TOPICS)]} "
                                f"project {i}.", "behavioral"))
        else:
            out.append(q(i + 1, f"How would you run {TOPICS[i % len(TOPICS)]} at scale, case {i}?", "technical",
                         "Lead the design of detection pipelines for cloud workloads"))
    return out


# --- the rules

@pytest.mark.parametrize("question, kind, cue", [
    ("Tell me about a time you disagreed with a product team.", "behavioral", "DISAGREEMENT"),
    ("Describe a time something you owned failed in production.", "behavioral", "FAILURE"),
    ("Tell me about a time you worked without clear requirements.", "behavioral", "AMBIGUITY"),
    ("Tell me about a time you mentored an engineer.", "behavioral", "MENTORING"),
    ("How would you approach the first 90 days here?", "behavioral", "PLAN"),
    ("Why Initech, and why this role?", "why_us", "ROLE"),
    ("Why are you looking to move now?", "why_us", "TIMING"),
    ("Why this company?", "why_us", "COMPANY"),
    ("What are you looking for in pay?", "basics", "PAY"),
    ("Are you authorized to work here, and will you need sponsorship?", "basics", "AUTHORIZATION"),
])
def test_a_themed_question_gets_its_theme_as_the_cue(question, kind, cue):
    assert cues.topic(question, kind=kind, company="Initech") == cue


def test_a_technical_question_leans_on_the_noun_its_posting_line_names():
    ask = "Deep Kubernetes operations experience"
    assert cues.topic("Walk me through a Kubernetes outage you ran.", ask, POSTING) == "KUBERNETES"
    assert cues.topic("How do you keep Python services reliable in production?", "", POSTING) == "PYTHON"
    # a name or a technology outweighs a plain word; the company's own name never is the cue
    assert cues.topic("How did Initech tune Redis for latency?", company="Initech") == "REDIS"
    assert cues.topic("Explain how you would handle it.") == "QUESTION"  # nothing left that says anything


def test_questions_without_a_kind_are_sorted_into_groups():
    assert cues.classify("Tell me about a time you disagreed with a decision.") == "behavioral"
    assert cues.classify("Why this company, and why now?") == "why_us"
    assert cues.classify("What are you looking for in pay? (Have your range ready.)") == "basics"
    assert cues.classify("Are you authorized to work here, and will you need sponsorship?") == "basics"
    assert cues.classify("How would you design a payment service?") == "technical"


def test_a_story_label_is_its_title_cut_short():
    assert cues.short_label("Cut duplicate on-call alerts at Initech") == "Cut duplicate on-call alerts"
    assert cues.short_label("How I rebuilt the billing pipeline end to end for three regions") == \
        "Rebuilt the billing pipeline"
    assert cues.short_label("Started a design review guild") == "Started a design review"
    assert cues.short_label("", "alert-dedupe") == "Alert dedupe"
    assert len(cues.short_label("Reorganised unbelievably long-winded documentation")) <= cues.LABEL_CHARS


def test_a_story_is_matched_by_skill_and_words_and_a_line_with_none_shows_only_its_cue():
    got = {c.question: c for g in cues.groups(sheet(REALISTIC), BANK) for c in g.cues}
    assert got["Walk me through a Kubernetes outage you ran."].story == "Moved Globex's services"
    assert got["How do you keep Python services reliable in production?"].story == "Cut duplicate on-call alerts"
    assert got["Tell me about a time you mentored an engineer."].story == "Started a design review"  # skill tag
    assert got["Why Initech, and why this role?"].story == ""  # nothing of yours fits
    assert cues.groups(sheet(REALISTIC), [])[0].cues[0].story == ""  # no story file at all


def test_the_groups_follow_the_stage_and_basics_come_last():
    interview = [g.kind for g in cues.groups(sheet(REALISTIC), BANK)]
    assert interview == ["technical", "behavioral", "why_us"]
    screen = [g.kind for g in cues.groups(sheet(REALISTIC, "screening"), BANK)]
    assert screen == ["why_us", "behavioral", "technical"]
    generic = cues.groups(prep.Sheet("k", "Initech", "Engineer", "screening", expect=prep.SCREEN_QUESTIONS), BANK)
    assert generic[0].kind == "why_us" and generic[-1].kind == "basics"
    assert {c.cue for c in generic[-1].cues} >= {"PAY", "LOCATION", "AUTHORIZATION"}


def test_drafted_answers_name_their_own_stories():
    drafted = [{"question": "Walk me through a hard Kafka migration.", "probes": "", "kind": "need",
                "stories": [{"id": "alert-dedupe", "title": "Cut duplicate on-call alerts"},
                            {"id": "k8s-move", "title": "Moved services onto Kubernetes"}],
                "outline": ["a point"], "no_story": False, "angle": ""}]
    got = cues.groups(prep.Sheet("k", "Initech", "Engineer", "interviewing", drafted=drafted), [])
    assert got[0].cues[0].story == "Cut duplicate on-call alerts and Moved services onto Kubernetes"


def test_the_page_shows_bold_capital_headings_and_no_story_text():
    gs = cues.groups(sheet(REALISTIC), BANK)
    page = cues.render(cues.title_of(sheet(REALISTIC)), gs, 16, 1)
    assert "<h2>Tell me about a time</h2>" in page and "text-transform: uppercase" in page  # not colour alone
    assert "@page { size: letter" in page and "font-size: 16pt" in page
    assert ">KUBERNETES<" in page and "Teams named hosts" not in page and "Built a Python service" not in page
    plain = cues.text("T", gs)
    assert "TECHNICAL QUESTIONS" in plain and "Walk me through a Kubernetes outage you ran.  >>  KUBERNETES" in plain


# --- printed on one page

@pytest.fixture(scope="module")
def chromium():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(f"no Chromium for Playwright: {e.message.splitlines()[0]}")
        yield b
        b.close()


def printed_pages(chromium, page_file, tmp_path):
    """The pages Chromium's own print makes of the file, by its @page rules (not by the code's count)."""
    page = chromium.new_page()
    page.goto(page_file.resolve().as_uri())
    pdf = tmp_path / "checked.pdf"
    pdf.write_bytes(page.pdf(prefer_css_page_size=True, print_background=True))
    page.close()
    return cues.pdf_pages(pdf)


@pytest.fixture
def browser(monkeypatch):
    found = cues.find_browser()
    if not found:
        pytest.skip("no Chrome, Chromium or Edge to print with")
    return found


def test_a_realistic_sheet_prints_on_one_page_at_the_largest_type(chromium, browser, tmp_path):
    got, page, pdf = cues.write(sheet(REALISTIC), BANK, tmp_path / "cues.html", browser)
    assert got.fits and got.checked and (got.size, got.columns) == cues.STEPS[0]  # 18 pt, one column
    assert printed_pages(chromium, page, tmp_path) == 1
    assert pdf and cues.pdf_pages(pdf) == 1
    assert cues.report(got, page, pdf).startswith("One page at 18 pt, one column.")


def few_steps(monkeypatch):
    """Only the largest and the smallest step: each step is a cold Chrome print, and the walk between them is the same
    loop, so two prints show the stepping down that ten would."""
    monkeypatch.setattr(cues, "STEPS", (cues.STEPS[0], cues.STEPS[-1]))


def test_a_large_sheet_steps_the_type_down_and_still_prints_on_one_page(chromium, browser, tmp_path, monkeypatch):
    few_steps(monkeypatch)
    ranked = large(30)
    got, page, pdf = cues.write(sheet(ranked), BANK, tmp_path / "big.html", browser)
    assert got.fits and (got.size, got.columns) != cues.STEPS[0]
    assert got.size >= cues.FLOOR
    assert printed_pages(chromium, page, tmp_path) == 1
    assert page.read_text().count('<li>') == 30  # no cue dropped
    assert cues.pdf_pages(pdf) == 1


def test_a_sheet_that_cannot_fit_at_the_floor_is_reported_not_split(chromium, browser, tmp_path, monkeypatch):
    few_steps(monkeypatch)
    got, page, pdf = cues.write(sheet(large(150)), BANK, tmp_path / "huge.html", browser)
    assert not got.fits and got.pages > 1 and (got.size, got.columns) == cues.STEPS[-1]
    assert page.read_text().count('<li>') == 150  # written whole, for a look
    assert "Does not fit one page even at 12 pt" in cues.report(got, page, pdf)
    assert printed_pages(chromium, page, tmp_path) > 1


def test_the_estimate_with_no_browser_never_calls_a_page_that_overflows_a_fit(chromium, tmp_path):
    for n in (10, 30, 60):
        gs = cues.groups(sheet(large(n)), BANK)
        got = cues.fit(cues.title_of(sheet([])), gs, tmp_path, None)
        assert not got.checked
        if got.fits:  # what it called one page really is one
            f = tmp_path / f"est{n}.html"
            f.write_text(got.html)
            assert printed_pages(chromium, f, tmp_path) == 1
    assert cues.estimate_pages(cues.groups(sheet(large(150)), BANK), 12, 2) > 1


def test_find_browser_takes_the_one_named_in_the_environment(monkeypatch, tmp_path):
    fake = tmp_path / "my-chrome"
    fake.write_text("")
    monkeypatch.setenv(cues.BROWSER_ENV, str(fake))
    assert cues.find_browser() == fake


def test_the_print_command_uses_a_profile_of_its_own(tmp_path):
    cmd = cues.print_command(tmp_path / "chrome", tmp_path / "a.html", tmp_path / "a.pdf", tmp_path / "p")
    assert "--headless=new" in cmd and "--no-pdf-header-footer" in cmd and f"--user-data-dir={tmp_path / 'p'}" in cmd


# --- the command

@pytest.fixture
def setup(tmp_path, monkeypatch):
    (tmp_path / "resume.txt").write_text("Built Python services in production for nine years\n")
    (tmp_path / "stories.yaml").write_text(yaml.safe_dump([
        {"id": s.id, "title": s.title, "did": s.did, "hard": s.hard, "result": s.result, "skills": list(s.skills)}
        for s in BANK]))
    path = tmp_path / "jobwatch.yaml"
    path.write_text(f"companies: []\nstate: {tmp_path / 'state.db'}\nresume: {tmp_path / 'resume.txt'}\n"
                    f"stories: {tmp_path / 'stories.yaml'}\n")
    cfg = config.load(path)
    store = Store(cfg.state)
    job = store.add("Initech", "Staff Detection Engineer", status="screening", description=POSTING)
    store.close()
    # a model is never to be asked: --cues works from what the sheet already holds
    monkeypatch.setattr(chat, "reply", lambda *a, **k: pytest.fail("the cue sheet must not call a model"))
    return path, job.key, tmp_path


def test_prep_cues_writes_the_page_and_the_pdf_and_calls_no_model(setup, capsys):
    path, key, tmp = setup
    out = tmp / "mine.html"
    cli.main(["--config", str(path), "prep", key, "--cues", "-o", str(out), "--no-open"])
    said = capsys.readouterr().err
    page = out.read_text()
    assert "Cue sheet: Initech, Staff Detection Engineer" in page and "<h2>The basics</h2>" in page
    assert ">PAY<" in page and "One page at" in said
    if cues.find_browser():
        assert out.with_suffix(".pdf").is_file()


def test_prep_cues_exits_non_zero_when_it_cannot_fit(setup, monkeypatch, capsys):
    path, key, tmp = setup
    few_steps(monkeypatch)
    monkeypatch.setattr(prep, "SCREEN_QUESTIONS", [f"Tell me about the {TOPICS[i % 10]} case number {i} you owned "
                                                   "and what you would change about how it ended." for i in range(150)])
    with pytest.raises(SystemExit) as e:
        cli.main(["--config", str(path), "prep", key, "--cues", "-o", str(tmp / "x.html"), "--no-open"])
    assert e.value.code == 1
    assert "Does not fit one page" in capsys.readouterr().err
    assert (tmp / "x.html").is_file()


def test_the_story_match_is_storyfits_and_never_sends_anything(monkeypatch):
    monkeypatch.setattr(chat, "reply", lambda *a, **k: pytest.fail("a model was asked"))
    assert storyfit.best("a Kubernetes outage", BANK) == MIGRATION
    assert storyfit.best("a question about nothing at all", BANK) is None
    used = {MIGRATION.id: 3}  # the story used least wins a tie
    assert storyfit.best("Python Kafka Kubernetes migration", BANK, used).id in ("alert-dedupe", "k8s-move")
