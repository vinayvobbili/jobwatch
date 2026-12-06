"""Prep sheets: the posting's asks next to the resume's closest lines, found even for applications added by hand."""

import re

import pytest

from jobwatch import cli, config, prep
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.web import App

POSTING = """About us
We make widgets.

What you'll do:
- Lead the design of detection pipelines for cloud workloads
- Partner with product teams on threat models

Requirements:
- 8+ years building Python services in production
- Experience mentoring engineers and leading design reviews
- Deep Kubernetes operations experience

Nice to have:
- Published open-source security tooling

Benefits
- Dental
"""

RESUME = """Jane Doe
EXPERIENCE
• Built Python detection services running in production at 10,000
events per second, with CI/CD and on-call ownership
• Mentored four engineers and ran the team's design reviews for two years
• Published three open-source security tools on PyPI
EDUCATION
State University — BS in Computer Science, 2010
"""


@pytest.fixture
def setup(tmp_path):
    (tmp_path / "resume.txt").write_text(RESUME)
    path = tmp_path / "jobwatch.yaml"
    path.write_text(f"companies: []\nresume: {tmp_path / 'resume.txt'}\nstate: {tmp_path / 'state.db'}\n")
    cfg = config.load(path)
    store = Store(cfg.state)
    posting = Job("workday", "initech.wd5/External", "R0123456-1", "Staff Detection Engineer",
                  "https://initech.wd5.myworkdayjobs.com/External/job/x_R0123456-1", company_name="Initech",
                  description=POSTING)
    other = Job("workday", "globex.wd1/Careers", "R0123456", "Staff Detection Engineer", "", company_name="Globex",
                description="Other company, same number.")
    store.sync("workday", posting.company, [posting])
    store.sync("workday", other.company, [other])
    yield cfg, store, path
    store.close()


def test_asks_by_section():
    got = prep.asks(POSTING)
    assert [k for _, k in got] == ["need"] * 3 + ["do"] * 2 + ["nice"]
    assert got[0][0] == "8+ years building Python services in production"
    assert not any("Dental" in a or "widgets" in a for a, _ in got)


def test_resume_lines_undo_wrapping_and_skip_school():
    lines = prep._resume_lines(RESUME)
    assert lines[0].startswith("Built Python") and lines[0].endswith("on-call ownership")
    assert not any("University" in ln for ln in lines)


def test_pairs_each_ask_with_the_closest_line_or_none():
    by_ask = {m.ask: m for m in prep.pair(prep.asks(POSTING), RESUME)}
    assert by_ask["8+ years building Python services in production"].resume.startswith("Built Python")
    mentor = by_ask["Experience mentoring engineers and leading design reviews"]
    assert mentor.resume.startswith("Mentored") and "mentoring" in mentor.shared
    assert by_ask["Deep Kubernetes operations experience"].resume == ""  # nothing close: say so, don't invent


def test_a_degree_ask_gets_the_degrees_and_one_line_doesnt_answer_everything():
    resume = RESUME + "Acme Institute of Technology — Master of Science in Data Science, 2020\n" \
        "SKILLS\nPython, Go, SQL, Kubernetes operations, design reviews, mentoring, production services, CI/CD\n"
    asks = [("BS or MS degree in Computer Science or a related STEM field", "need"),
            ("Python services in production", "need"), ("Python, SQL and production services", "need")]
    degree, first, second = prep.pair(asks, resume)
    assert degree.resume == "State University — BS in Computer Science, 2010; Acme Institute of Technology — " \
        "Master of Science in Data Science, 2020"
    assert first.resume != second.resume  # the second ask gets the next closest line, not the same one again
    assert prep.pair(asks[:1], "Built Python services in production for ten years")[0].resume == ""


@pytest.mark.parametrize("title, found", [
    ("Staff Detection Engineer (R0123456)", True), ("Staff Detection Engineer R0123456", True),
    ("Staff Detection Engineer", False), ("Staff Detection Engineer (R0123457)", False),
])
def test_a_hand_added_application_finds_its_posting_by_requisition_id(setup, title, found):
    _, store, _ = setup
    job = store.add("Initech", title)
    linked = store.linked(job)
    assert (linked.key if linked else None) == ("workday:initech.wd5/External:R0123456-1" if found else None)


def test_a_hand_added_workday_application_links_its_candidate_page(setup):
    _, store, _ = setup
    linked = store.add("Initech", "Staff Detection Engineer (R0123456)")  # no link: found by requisition id
    assert store.candidate_home(linked) == "https://initech.wd5.myworkdayjobs.com/External/userHome"
    own = store.add("Umbrella", "Staff Engineer", url="https://umbrella.wd3.myworkdayjobs.com/en-US/Jobs/job/x_R9")
    assert store.candidate_home(own) == "https://umbrella.wd3.myworkdayjobs.com/Jobs/userHome"
    assert store.candidate_home(store.add("Initech", "Staff Detection Engineer")) is None


def test_a_hand_added_application_gets_its_link_later(setup):
    _, store, path = setup
    gone = store.add("Umbrella", "Staff Engineer (R7)")  # the posting came down after applying
    cli.main(["--config", str(path), "mark", "interviewing", gone.key, "--url",
              "https://umbrella.wd3.myworkdayjobs.com/en-US/Jobs"])
    job, rec = store.find(gone.key)
    assert rec["status"] == "interviewing" and job.url.endswith("/Jobs")
    assert store.candidate_home(job) == "https://umbrella.wd3.myworkdayjobs.com/Jobs/userHome"
    with pytest.raises(ValueError, match="sets its link"):
        store.set_url("workday:initech.wd5/External:R0123456-1", "https://example.com")


def test_requisition_formats():
    from jobwatch.store import _same_req
    assert _same_req("REQ-47040", "REQ-47040") and _same_req("JOB 20769", "20769")
    assert _same_req("R0970084", "R0970084-1") and not _same_req("R097008", "R0970084")
    assert not _same_req("4711", "c0ffee12-4711-4711-4711-123456789abc")


def test_sheet(setup):
    cfg, store, _ = setup
    job = store.add("Initech", "Staff Detection Engineer (R0123456)", status="screening",
                    next_step="Recruiter call Tuesday")
    store.package(job.key).write(answers=[{"question": "Why us?", "answer": "Detection at scale."}])
    s = prep.build(cfg, store, job.key)
    assert s.posting_key == "workday:initech.wd5/External:R0123456-1" and s.url.startswith("https://initech")
    assert s.resume_used == "base" and s.expect == prep.SCREEN_QUESTIONS and s.ask == prep.ASK_SCREEN
    assert any(g["name"] == "Kubernetes" for g in s.gaps)
    md = prep.markdown(s)
    for text in ("# Prep: Staff Detection Engineer (R0123456), Initech", "Recruiter call Tuesday",
                 "  - You: Built Python", "**Why us?** Detection at scale.", "## Be ready to be honest about"):
        assert text in md, text
    assert "**Stage:** screening  \n**Applied:**" in md and "  \n**Next step:** Recruiter" in md and " · **" not in md
    store.set_status([job.key], "interviewing")
    assert prep.build(cfg, store, job.key).expect == prep.INTERVIEW_QUESTIONS


def test_cli_and_web(setup, capsys):
    _, store, path = setup
    job = store.add("Initech", "Staff Detection Engineer (R0123456)")
    cli.main(["--config", str(path), "prep", job.key])
    assert "# Prep: Staff Detection Engineer" in capsys.readouterr().out
    got = App(path).get_prep({"key": [job.key]})
    assert got["posting_key"].endswith("R0123456-1") and got["markdown"].startswith("# Prep:")


def test_html_has_the_sections_and_the_resume_lines(setup):
    cfg, store, _ = setup
    job = store.add("Initech", "Staff Detection Engineer (R0123456)", status="screening")
    store.package(job.key).write(answers=[{"question": "Why us?", "answer": "Detection at scale."}])
    page = prep.html(prep.build(cfg, store, job.key))
    head = page.split("</style>")[0]
    assert page.startswith("<!DOCTYPE html>") and "<script" not in page and not re.search(r"https?:", head)
    # it opens in the app's own origin: no script runs there
    assert f'<meta http-equiv="Content-Security-Policy" content="{prep.NO_SCRIPT}">' in head
    for text in ("<h1>Prep: Staff Detection Engineer (R0123456), Initech</h1>", "Their asks and your closest line",
                 "Built Python detection services", "Be ready to be honest about", "What you sent",
                 "<b>Why us?</b> Detection at scale.", "They&#x27;ll likely ask", "Ask them",
                 '<a href="https://initech.wd5.myworkdayjobs.com'):
        assert text in page, text


NOTE = ("Spotted on Initech's board (2031-03-02): hybrid. 2031-03-09: Recruiter is Priya Sol.\n"
        "2031-03-20: Booked the intro call.")


def test_a_note_reads_as_its_dated_lines_newest_first():
    assert prep.note_entries(NOTE) == [("2031-03-20", "Booked the intro call."),
                                       ("2031-03-09", "Recruiter is Priya Sol."),
                                       ("", "Spotted on Initech's board (2031-03-02): hybrid.")]
    assert prep.note_entries("") == []


def test_the_brief_names_each_person_you_know_on_a_line_in_the_sheet_and_the_page(setup):
    cfg, store, _ = setup
    job = store.add("Initech", "Staff Detection Engineer (R0123456)", status="interviewing")
    s = prep.build(cfg, store, job.key)
    people = [{"name": "Ana Li", "position": "Staff Engineer", "why": "messaged 3×"},
              {"name": "Bo Chen", "position": "", "why": ""}]
    s.brief = {"about": ["A security company."], "facts": [], "notes": "", "source": "Drawn from the posting.",
               "contacts": people}
    assert "\nYou know:\n  - Ana Li (Staff Engineer) [messaged 3×]\n  - Bo Chen\n" in prep.markdown(s)
    page = prep.html(s)
    assert "<p><b>You know:</b></p><ul><li>Ana Li (Staff Engineer)" in page and "<li>Bo Chen</li></ul>" in page
    s.brief = {**s.brief, "contacts": people[1:]}
    assert "\nYou know: Bo Chen\n" in prep.markdown(s) and "<p><b>You know:</b> Bo Chen</p>" in prep.html(s)


def test_the_page_has_the_apps_look_and_shows_the_note_once(setup):
    cfg, store, _ = setup
    job = store.add("Initech", "Staff Detection Engineer (R0123456)", status="interviewing")
    store.db.execute("UPDATE jobs SET note=? WHERE key=?", (NOTE, job.key))
    store.db.commit()
    s = prep.build(cfg, store, job.key)
    page = prep.html(s, "dark", "wide")
    assert "<script" not in page and page.count("Booked the intro call.") == 1  # not again in the company brief
    assert '<span class="day">2031-03-20</span><span>Booked the intro call.</span>' in page
    assert page.index("2031-03-20") < page.index("2031-03-09")  # newest first
    assert 'id="theme-dark" checked' in page and 'id="width-wide" checked' in page
    assert ":root:has(#theme-dark:checked)" in page and 'class="stage s-interviewing"' in page
    assert prep.markdown(s).count("Booked the intro call.") == 1
    # an unknown setting falls back to the defaults
    page = prep.html(s, "sepia", "huge")
    assert 'id="theme-system" checked' in page and 'id="width-standard" checked' in page


def test_html_escapes_what_the_posting_says(setup):
    cfg, store, _ = setup
    evil = "<script>alert(1)</script>"
    store.sync("workday", "Hooli", [Job("workday", "hooli.wd1/Jobs", "R9", f"Engineer {evil}", "javascript:alert(2)",
                                        company_name="Hooli", description="Requirements:\n"
                                        f"- 5+ years of Python {evil} <img src=x onerror=alert(3)> in production\n")])
    job, _ = store.find("workday:hooli.wd1/Jobs:R9")
    store.set_status([job.key], "applied")
    page = prep.html(prep.build(cfg, store, job.key))
    assert "<script>" not in page and "<img" not in page and "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "&lt;img src=x onerror=alert(3)&gt;" in page  # shown as text, so it can't run
    assert "href" not in page.split("<body>")[1]  # a javascript: link is text, not a link


def test_the_sheet_header_links_the_posting_in_a_new_tab(setup):
    cfg, store, _ = setup
    store.sync("workday", "Globex", [Job("workday", "globex.wd1/Jobs", "R5", "Staff Engineer",
                                         "https://globex.example.com/jobs/R5", company_name="Globex")])
    job, _ = store.find("workday:globex.wd1/Jobs:R5")
    store.set_status([job.key], "applied")
    page = prep.html(prep.build(cfg, store, job.key))
    assert '<a href="https://globex.example.com/jobs/R5" target="_blank" rel="noopener noreferrer">The posting' in page


def test_cli_html(setup, capsys, tmp_path, monkeypatch):
    _, store, path = setup
    job = store.add("Initech", "Staff Detection Engineer (R0123456)")
    cli.main(["--config", str(path), "prep", job.key, "--format", "html"])
    assert capsys.readouterr().out.startswith("<!DOCTYPE html>")
    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    out = tmp_path / "prep.html"
    cli.main(["--config", str(path), "prep", job.key, "--open", "-o", str(out)])
    assert "<h1>Prep:" in out.read_text() and opened == [out.resolve().as_uri()]


def test_web_returns_html(setup):
    _, store, path = setup
    job = store.add("Initech", "Staff Detection Engineer (R0123456)")
    got = App(path).get_prep({"key": [job.key]})
    assert got["html"].startswith("<!DOCTYPE html>") and "Staff Detection Engineer" in got["html"]


DRAFTED = [{"question": "How did you cut alert noise?", "probes": "Lead the design of detection pipelines",
            "kind": "do", "stories": [{"id": "alert-dedupe", "title": "Cut duplicate alerts"}],
            "outline": ["Grouped alerts <before> paging"], "no_story": False, "angle": ""},
           {"question": "How deep is your Kubernetes?", "probes": "", "kind": "", "stories": [], "outline": [],
            "no_story": True, "angle": "Say what's closest."}]


def test_drafted_questions_take_the_generic_ones_place(setup):
    cfg, store, _ = setup
    job, _ = store.find("workday:initech.wd5/External:R0123456-1")
    store.set_status([job.key], "applied")
    sheet = prep.build(cfg, store, job.key)
    sheet.drafted, sheet.draft_note = DRAFTED, "Drafted by a test model."
    text, page = prep.markdown(sheet), prep.html(sheet)
    for out in (text, page):
        assert "Likely questions for this role, with drafted answers" in out and "They'll likely ask" not in out
        assert "Drafted by a test model." in out and "No story yet. Say what" in out
    assert "Cut duplicate alerts (`alert-dedupe`)" in text and "&lt;before&gt;" in page
    # Drafting asked for but nothing came of it: the generic questions stand, with the reason.
    sheet.drafted, sheet.draft_note = [], "Not drafted: no model."
    assert "They'll likely ask\n_Not drafted: no model._" in prep.markdown(sheet)
    assert "Not drafted: no model." in prep.html(sheet) and sheet.expect[0] in prep.html(sheet)
