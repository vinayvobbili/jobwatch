"""Tailoring a resume to a job with resume-kit: the subprocess is faked, so no resume-kit, node or LibreOffice."""

import dataclasses
import json
import re
import subprocess
from pathlib import Path

import pytest

from jobwatch import ats, cli, config, resumescore, tailor
from jobwatch.autofill import resume_for
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.web import ApiError, App

from .conftest import TOKEN, request


class FakeKit:
    """Stands in for subprocess.run of `resume`: keeps versions by name, 'renders' a PDF into --out."""

    def __init__(self, versions=(), build_code=0, build_out=None, build_err="", pdf_name="Jordan_Rivera_Resume_X.pdf"):
        self.versions = list(versions)
        self.outputs: dict[str, str] = {}  # a version's own PDF stem; others build pdf_name
        self.titles: dict[str, str] = {}  # a version's own title
        self.calls: list[tuple[list[str], str | None]] = []
        self.build_code, self.build_err, self.pdf_name = build_code, build_err, pdf_name
        self.build_out = build_out
        self.pdf = b"%PDF-1 built"
        self.worded: set[str] | None = set()  # versions with their own headline or summary; None: an older kit
        self.text = "Jordan Rivera\nExperience\nData Engineer, Globex\n- Built Python pipelines\n"  # pdftotext reads
        self.terms: list[str] = []  # keywords added to the version (add-term), printed on its skills line
        self.too_long_with: set[str] = set()  # keywords that make the build miss its page target
        self.auto: list[str] = []  # keywords auto-terms added

    def __call__(self, argv, input=None, capture_output=None, text=None, timeout=None, **kw):
        assert kw.get("shell") is not True and isinstance(argv, list) and timeout
        done = lambda code=0, out="", err="": subprocess.CompletedProcess(argv, code, out, err)  # noqa: E731
        if Path(argv[0]).name == "pdftotext":  # the keyword pass reads the built PDF
            return done(out=self.text + ("Skills\n" + ", ".join(self.terms) + "\n" if self.terms else ""))
        self.calls.append((argv, input))
        verb = argv[1]
        if verb == "auto-terms":
            self.asked = json.loads(input)
            self.auto = list(self.asked["asked"])
            return done(out=json.dumps({"added": self.auto}))
        if verb == "plan-terms":
            return done(out=json.dumps([{"term": a["term"], "line": "skills_data", "before": "Python, SQL",
                                         "after": f"Python, SQL, {a['term']}"} for a in json.loads(input)]))
        if verb == "add-term":
            term = argv[3]
            if "--remove" in argv:
                self.terms.remove(term)
                return done(out=f"Took {term} off")
            self.terms.append(term)
            return done(out=json.dumps([{"term": term, "line": "skills_data", "before": "Python, SQL",
                                         "after": f"Python, SQL, {term}"}]))
        if verb == "build" and self.too_long_with & set(self.terms):
            (Path(argv[argv.index("--out") + 1]) / f"{self.output(argv[2])}.spill.pdf").write_bytes(b"%PDF-1 long")
            return done(1, f"{argv[2]}: 3 page(s)\n  spills onto page 3:\n", "")
        if verb == "list":
            assert argv[2:] == ["--json"]
            return done(out=json.dumps([{"name": v, "title": self.titles.get(v, "A title"),
                                         "output": self.output(v), "posting": "", "applied": "",
                                         **({} if self.worded is None else {"own_summary": v in self.worded})}
                                        for v in self.versions]))
        if verb == "draft":
            self.versions.append(argv[2])
            return done(out=f"Drafted {argv[2]}")
        if verb == "verify":  # Prepare's final check: nothing to fix, the page full
            return done(out=json.dumps({"changed": False, "by": "", "items": [
                {"check": "pages", "state": "ok", "say": "2 page(s), the last 95% full."}]}))
        if verb == "wording":  # a resume-kit from before `resume wording`
            return done(2, err="resume: error: argument command: invalid choice: 'wording'")
        if verb == "build":
            if self.build_code and self.build_out is None:
                return done(1, err=self.build_err)
            out = Path(argv[argv.index("--out") + 1])
            pdf = out / f"{self.output(argv[2])}.pdf"
            pdf.write_bytes(self.pdf + ", ".join(self.terms).encode())
            summary = self.build_out or f"{argv[2]}: 2 page(s) -> {pdf}\n"
            summary += f"  Keywords added by themselves: {'; '.join(self.auto)}\n" if self.auto else ""
            return done(self.build_code, summary, self.build_err)
        raise AssertionError(argv)

    def output(self, version):
        return self.outputs.get(version) or Path(self.pdf_name).stem

    def verbs(self):
        return [argv[1] for argv, _ in self.calls]


@pytest.fixture
def kit(monkeypatch):
    fake = FakeKit()
    monkeypatch.setattr(tailor.subprocess, "run", fake)
    monkeypatch.setattr(tailor.shutil, "which", lambda name: "/bin/" + Path(name).name)
    return fake


@pytest.fixture
def ctx(watchlist, web):
    App(watchlist).post_fetch({})
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    yield cfg, store
    store.close()


def test_a_new_job_is_drafted_from_its_posting_built_and_kept_as_its_resume(ctx, kit):
    cfg, store = ctx
    r = tailor.tailor(cfg, store, "c1")
    assert [v for v in kit.verbs()] == ["list", "draft", "wording", "build"]  # no version yet: it asks if it can
    draft_argv, posting = kit.calls[1]
    assert draft_argv[:4] == ["resume", "draft", "initech-staff-data-engineer", "-"]
    assert draft_argv[draft_argv.index("--title") + 1] == "Initech: Staff Data Engineer"
    assert "Agents, RAG and evaluation" in posting  # the posting text goes in on stdin
    assert r["new"] is True and r["ok"] is True and r["pages"] == 2 and r["problems"] == []
    assert r["version"] == "initech-staff-data-engineer" and r["pdf"] == "Jordan_Rivera_Resume_X.pdf"
    kept = store.package("c1").resume()
    assert kept.name == "Jordan_Rivera_Resume_X.pdf" and kept.read_bytes() == b"%PDF-1 built"


def test_confirmed_keywords_the_posting_asks_for_are_sent_to_the_version_and_named(ctx, kit, watchlist, monkeypatch):
    """Only confirmed ones, in the posting's other spelling too; one marked a gap is sent as off instead."""
    from jobwatch import atsterms
    cfg, store = ctx
    facts = watchlist.parent / "profile.yaml"
    facts.write_text("name: Jordan Rivera\n")
    (watchlist.parent / "terms.yaml").write_text(
        "terms:\n  RAG: {said: built retrieval at Globex}\n  Agent: {said: built agents at Globex}\n"
        "  Haskell: {said: wrote Haskell at Globex}\n")
    monkeypatch.setattr(atsterms, "profile_of", lambda cfg: facts)
    atsterms.remember(store, "c1", "RAG", atsterms.GAP)
    cfg = dataclasses.replace(cfg, ats_auto_add="off")  # this test is about auto-terms, not the facts' own adds
    r = tailor.tailor(cfg, store, "c1")
    assert kit.asked["asked"] == ["Agent"] and kit.asked["off"] == ["RAG"]  # the posting asks for agents, not Haskell
    assert set(kit.asked["must"]) <= {"Agent"}
    (watchlist.parent / "terms.yaml").write_text("terms:\n  Agent: {said: a weekend build, limit: personal project}\n")
    found = ats.check(cfg, store, "c1")
    assert next(m for m in found["missing"] if m["add"] == "Agent")["limit"] == "personal project"
    assert "limit: personal project" in ats.render(found)
    assert r["added"] == ["Agent"] and r["problems"] == []
    assert kit.verbs().index("auto-terms") < kit.verbs().index("build")


def test_the_extension_tailors_the_resume_for_the_job_on_its_page(ctx, kit, monkeypatch):
    """From an application form, the extension asks for a tailored resume; from then on it attaches that one."""
    from jobwatch import autofill
    cfg, store = ctx
    monkeypatch.setattr(tailor, "ready", lambda setting: True)
    form = "https://jobs.ashbyhq.com/initech/c1/application"
    before = autofill.context(cfg, store, form)
    assert before["can_tailor"] is True and before["resume"] is None  # this watchlist has no default resume
    got = autofill.tailored(cfg, store, form)
    assert got["resume"] == {"name": "Jordan_Rivera_Resume_X.pdf", "type": "application/pdf", "tailored": True,
                             "auto_draft": True, "general": None, "review": got["resume"]["review"]}
    assert got["resume"]["review"].startswith("Not ready: its headline and summary weren't written for this job")
    assert autofill.context(cfg, store, form)["resume"]["tailored"] is True
    assert autofill.resume_file(cfg, store, form)[2] == "Jordan_Rivera_Resume_X.pdf"
    with pytest.raises(KeyError, match="doesn't track this job"):
        autofill.tailored(cfg, store, "https://careers.umbrella.example/jobs/42/apply")


def test_an_existing_version_is_rebuilt_not_redrafted(ctx, kit):
    cfg, store = ctx
    kit.versions = ["initech-staff-data-engineer", "base"]  # you may have edited it
    r = tailor.tailor(cfg, store, "c1")
    assert kit.verbs() == ["list", "build"] and r["new"] is False
    kit.pdf = b"%PDF-1 rebuilt"
    tailor.tailor(cfg, store, "c1")
    pkg = store.package("c1")
    assert pkg.resume().read_bytes() == b"%PDF-1 rebuilt" and len(pkg.data()["files"]) == 1  # replaced, same name


def test_a_resume_tailored_by_hand_is_rebuilt_under_its_own_name(ctx, kit):
    """The version that built the package's resume is the job's, whatever it's called: no second, generic draft."""
    cfg, store = ctx
    kit.versions = ["initech-data", "base"]
    kit.outputs = {"initech-data": "Jordan_Rivera_Resume_Initech", "base": "Jordan_Rivera_Resume"}
    store.package("c1").attach("Jordan_Rivera_Resume_Initech.pdf", b"%PDF-1 by hand", "resume")
    r = tailor.tailor(cfg, store, "c1")
    assert kit.verbs() == ["list", "build"] and (r["version"], r["new"]) == ("initech-data", False)
    pkg = store.package("c1")
    assert [f["name"] for f in pkg.data()["files"]] == ["Jordan_Rivera_Resume_Initech.pdf"]
    assert pkg.resume().read_bytes() == b"%PDF-1 built"


def test_a_version_written_by_hand_under_the_companys_short_name_is_the_one_every_command_reads(
        watchlist, web, kit):
    watchlist.write_text(watchlist.read_text().replace("name: Initech}", "name: Initech Financial Group}"))
    App(watchlist).post_fetch({})
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        kit.versions = ["initech-data", "base"]
        kit.titles = {"initech-data": "Initech — Staff Data Engineer"}
        kit.outputs = {"initech-data": "Jordan_Rivera_Resume_Initech"}
        assert resumescore.version_for(cfg, store, "c1")[1] == "initech-data"
        assert tailor.tailor(cfg, store, "c1")["version"] == "initech-data" and "draft" not in kit.verbs()
        assert ats.check(cfg, store, "c1", ai=False)["file"] == "Jordan_Rivera_Resume_Initech.pdf"
        # another file with the job: the score says so rather than reading some other version's
        store.package("c1").attach("Elsewhere.pdf", b"%PDF-1 elsewhere", "resume")
        with pytest.raises(resumescore.ResumeScoreError, match=r"Elsewhere\.pdf"):
            resumescore.version_for(cfg, store, "c1")
    finally:
        store.close()


def test_an_old_resume_kit_is_asked_to_update(ctx, kit, monkeypatch):
    cfg, store = ctx
    monkeypatch.setattr(tailor.subprocess, "run", lambda argv, **kw: subprocess.CompletedProcess(
        argv, 2, "", "resume: error: unrecognized arguments: --json"))
    with pytest.raises(tailor.TailorError, match=r"too old.*update it"):
        tailor.tailor(cfg, store, "c1")


def test_a_rebuild_after_applying_keeps_the_copy_that_was_sent(ctx, kit):
    cfg, store = ctx
    kit.versions = ["initech-staff-data-engineer"]
    tailor.tailor(cfg, store, "c1")
    store.set_status([store.find("c1")[0].key], "applied")
    kit.pdf = b"%PDF-1 later"
    tailor.tailor(cfg, store, "c1")
    files = store.package("c1").data()["files"]
    assert sorted(f["name"] for f in files) == ["Jordan_Rivera_Resume_X-2.pdf", "Jordan_Rivera_Resume_X.pdf"]
    assert (store.package("c1").dir / "Jordan_Rivera_Resume_X.pdf").read_bytes() == b"%PDF-1 built"


def test_a_build_that_misses_its_target_is_kept_but_flagged(ctx, kit):
    cfg, store = ctx
    kit.build_code = 1
    kit.build_out = "initech: 3 page(s) -> /x/y.pdf\n  spills onto page 3:\n    Skills line\n"
    r = tailor.tailor(cfg, store, "c1")
    assert r["ok"] is False and r["pages"] == 3
    assert r["problems"] == ["spills onto page 3:", "Skills line"]
    assert store.package("c1").resume()  # still there to review


def test_a_spilled_build_never_outlives_or_replaces_a_good_one(ctx, kit):
    cfg, store = ctx
    kit.versions = ["initech-staff-data-engineer"]
    kit.outputs = {"initech-staff-data-engineer": "Jordan_Rivera_Resume_X.spill"}  # resume-kit's spill name
    kit.build_code, kit.build_out = 1, "initech: 3 page(s)\n  spills onto page 3:\n"
    assert tailor.tailor(cfg, store, "c1")["pdf"] == "Jordan_Rivera_Resume_X.spill.pdf"  # all there is: review it
    kit.outputs, kit.build_code, kit.build_out = {}, 0, None
    tailor.tailor(cfg, store, "c1")
    pkg = store.package("c1")
    assert [f["name"] for f in pkg.data()["files"]] == ["Jordan_Rivera_Resume_X.pdf"]
    kit.outputs = {"initech-staff-data-engineer": "Jordan_Rivera_Resume_X.spill"}
    kit.build_code, kit.build_out, kit.pdf = 1, "initech: 3 page(s)\n  spills onto page 3:\n", b"%PDF-1 long"
    r = tailor.tailor(cfg, store, "c1")
    assert r["ok"] is False and r["pdf"] == "Jordan_Rivera_Resume_X.pdf"
    assert [f["name"] for f in pkg.data()["files"]] == ["Jordan_Rivera_Resume_X.pdf"]


def test_a_failed_fact_check_builds_nothing_and_says_why(ctx, kit):
    cfg, store = ctx
    kit.versions = ["initech-staff-data-engineer"]
    kit.build_code, kit.build_err = 1, "error: initech-staff-data-engineer fails fact checks:\n  retired claim"
    with pytest.raises(tailor.TailorError, match=r"build failed: error: .*fails fact checks:\n  retired claim"):
        tailor.tailor(cfg, store, "c1")
    assert store.package("c1").resume() is None


def test_a_failing_draft_shows_the_tools_error_trimmed(ctx, kit, monkeypatch):
    cfg, store = ctx

    def fail(argv, **kw):
        if argv[1] == "list":
            return subprocess.CompletedProcess(argv, 0, "[]", "")
        return subprocess.CompletedProcess(argv, 1, "", "error: boom " + "x" * 2000)
    monkeypatch.setattr(tailor.subprocess, "run", fail)
    with pytest.raises(tailor.TailorError, match=r"draft failed: …x+$") as e:
        tailor.tailor(cfg, store, "c1")
    assert len(str(e.value)) < 700


def test_resume_kit_missing_says_how_to_set_it_up(ctx, monkeypatch):
    cfg, store = ctx
    monkeypatch.setattr(tailor.shutil, "which", lambda name: None)
    assert tailor.ready(cfg.resume_kit) is False
    with pytest.raises(tailor.NotInstalled, match=r"resume-kit.*PATH.*Settings"):
        tailor.tailor(cfg, store, "c1")


def test_a_timeout_is_an_error_not_a_hang(ctx, kit, monkeypatch):
    cfg, store = ctx

    def slow(argv, **kw):
        raise subprocess.TimeoutExpired(argv, kw["timeout"])
    monkeypatch.setattr(tailor.subprocess, "run", slow)
    with pytest.raises(tailor.TailorError, match="took over"):
        tailor.tailor(cfg, store, "c1")


def test_the_command_comes_from_the_setting_else_path(watchlist, monkeypatch):
    monkeypatch.setattr(tailor.shutil, "which", lambda name: name)
    assert tailor.command(config.load(watchlist).resume_kit) == ["resume"]
    app = App(watchlist)
    app.post_settings({"resume_kit": "~/tools/kit/.venv/bin/resume --content ~/x"})
    argv = tailor.command(config.load(watchlist).resume_kit)
    assert argv[0].endswith("/tools/kit/.venv/bin/resume") and not argv[0].startswith("~")
    assert argv[1:] == ["--content", "~/x"]
    assert app.get_settings({})["resume_kit"].startswith("~/tools/kit")
    with pytest.raises(config.ConfigError, match="resume_kit"):
        app.post_settings({"resume_kit": ["a list"]})


@pytest.mark.parametrize("company, title", [
    ("Initech", "Staff Data Engineer"),
    ("Umbrella Pharmaceuticals International", "Principal Machine Learning Platform Engineer (Remote, Boulder, CO)"),
    ("Globex", "Sr. Engineer / Architect, AI & Data"),
    ("Ünïcode Co", "资深工程师"),
    ("", ""),
])
def test_version_names_are_slugs_within_the_limit(company, title):
    job = Job("ashby", "", "k1", title, "https://example.com/1", company_name=company)
    name = tailor.version_name(job)
    assert name and len(name) <= tailor.NAME_MAX <= 55
    assert re.fullmatch(r"[a-z0-9][a-z0-9-]*", name) and not name.endswith("-")


def test_a_long_name_is_cut_at_a_word():
    job = Job("ashby", "x", "k1", "Principal Machine Learning Platform Engineer", "https://example.com/1",
              company_name="Umbrella Pharmaceuticals")
    assert tailor.version_name(job) == "umbrella-pharmaceuticals-principal"


def test_the_extension_attaches_the_tailored_resume_over_the_default(ctx, kit, tmp_path):
    cfg, store = ctx
    default = tmp_path / "general.pdf"
    default.write_bytes(b"%PDF general")
    cfg.resume = default
    job, _ = store.find("c1")
    assert resume_for(cfg, store, job) == default  # nothing tailored yet
    tailor.tailor(cfg, store, "c1")
    assert resume_for(cfg, store, job).name == "Jordan_Rivera_Resume_X.pdf"
    other, _ = store.find("aaaa-1111")
    assert resume_for(cfg, store, other) == default  # another job still gets the general one


def test_a_fresh_draft_is_an_auto_draft_until_its_version_has_its_own_summary(ctx, kit, tmp_path):
    """A draft keeps its parent's headline and summary: the extension labels it an auto draft. Once the version has
    its own (a person tailored it), its rebuild isn't one; the general resume stays one click away."""
    from jobwatch import autofill
    cfg, store = ctx
    cfg.resume = tmp_path / "general.pdf"
    cfg.resume.write_bytes(b"%PDF general")
    form = "https://jobs.ashbyhq.com/initech/c1/application"
    assert tailor.tailor(cfg, store, "c1")["auto_draft"] is True
    got = autofill.context(cfg, store, form)["resume"]
    assert (got["tailored"], got["auto_draft"], got["general"]) == (True, True, "general.pdf")
    assert autofill.resume_file(cfg, store, form, general=True)[2] == "general.pdf"
    assert autofill.resume_file(cfg, store, form)[2] == "Jordan_Rivera_Resume_X.pdf"
    tailor.tailor(cfg, store, "c1")  # rebuilt, still the draft's words
    assert autofill.context(cfg, store, form)["resume"]["auto_draft"] is True
    kit.worded = {"initech-staff-data-engineer"}
    kit.pdf = b"%PDF-1 tailored by hand"
    assert tailor.tailor(cfg, store, "c1")["auto_draft"] is False
    assert autofill.context(cfg, store, form)["resume"]["auto_draft"] is False


class NewerKit(FakeKit):
    """A resume-kit with `resume wording` and `resume fit-page`: a draft starts with the general resume's wording;
    a model's wording passes unless its headline leads with a title the person never held ("Staff ...")."""

    def __init__(self):
        super().__init__()
        self.words: dict[str, dict] = {}
        self.short_once = False  # the first build ends in blank space

    def state(self, v):
        return self.words.setdefault(v, {"version": v, "headline": "Data Engineer  •  Pipelines", "summary": "General.",
                                         "source": "general", "from": "base", "from_title": "Base resume", "by": "",
                                         "reviewed": "", "ready": False, "applied": "",
                                         "why": "Your general resume's (Base resume), not written for this posting."})

    def __call__(self, argv, input=None, **kw):
        done = lambda code=0, out="", err="": subprocess.CompletedProcess(argv, code, out, err)  # noqa: E731
        verb = argv[1] if Path(argv[0]).name != "pdftotext" else ""
        if verb == "list":
            self.calls.append((argv, input))
            return done(out=json.dumps([{"name": v, "title": "A title", "output": self.output(v), "posting": "",
                                         "applied": "", "own_summary": self.state(v)["ready"],
                                         "wording": self.state(v)} for v in self.versions]))
        if verb in ("wording", "show", "fit-page"):
            self.calls.append((argv, input))
            v = argv[2]
            if verb == "show":
                return done(out="Jordan Rivera\nData Engineer\n")
            if verb == "fit-page":
                return done(out=json.dumps({"added": ["etl_bullet"], "removed": [], "full": True, "changed": True,
                                            "note": "fits its page target, last page full"}))
            if "--reviewed" in argv:
                self.state(v).update(reviewed="2026-12-04", ready=True, why="You read them and said they fit.")
            elif "--set" in argv:
                got = json.loads(input)
                by = argv[argv.index("--by") + 1] if "--by" in argv else ""
                if by and got["headline"].startswith("Staff"):
                    return done(1, err="error: the headline leads with 'Staff', which is no title you held")
                self.state(v).update(got, source="model" if by else "person", by=by, ready=True)
            return done(out=json.dumps({**self.state(v), **({"titles": ["Data Engineer"]} if "--titles" in argv
                                                            else {})}))
        if verb == "build" and self.short_once:
            self.short_once = False
            self.build_out = f"{argv[2]}: 2 page(s) -> x\n  page 2 is 70% full; add content so it doesn't end\n"
            got = super().__call__(argv, input, **kw)
            self.build_out = None
            return got
        return super().__call__(argv, input, **kw)


@pytest.fixture
def newer(monkeypatch):
    fake = NewerKit()
    monkeypatch.setattr(tailor.subprocess, "run", fake)
    monkeypatch.setattr(tailor.shutil, "which", lambda name: "/bin/" + Path(name).name)
    return fake


def test_prepare_writes_a_headline_for_the_posting_or_holds_the_resume_for_review(ctx, newer, monkeypatch):
    """The bug that reached an application: a drafted resume carried a headline written for another role, and the
    extension attached it as ready. A model now writes them from the facts (checked by resume-kit); when nothing it
    writes passes, the resume is held as not ready, says whose wording it is, and one approval makes it ready."""
    from jobwatch import autofill, fitwording
    cfg, store = ctx
    newer.versions = ["base"]
    newer.short_once = True
    answers = iter(['{"headline": "Staff Data Engineer", "summary": "Invented."}'] * 5)
    monkeypatch.setattr(fitwording, "chain", lambda cfg: ["agy:m", "local"])
    monkeypatch.setattr(fitwording, "_ask", lambda cfg, store, entry, prompt, ask: (next(answers), entry))
    r = tailor.tailor(cfg, store, "c1")
    assert r["auto_draft"] is True and r["wording"]["source"] == "general" and len(r["wording"]["tried"]) == 3
    assert newer.verbs()[-3:] == ["build", "fit-page", "build"] and r["fitted"]["full"]  # filled, built again
    assert r["problems"] == []
    form = "https://jobs.ashbyhq.com/initech/c1/application"
    got = autofill.context(cfg, store, form)["resume"]
    assert got["auto_draft"] is True and "Base resume" in got["review"] and "Data Engineer • Pipelines" in got["review"]
    prep = App(cfg.path).get_prepare({"key": ["c1"]})["resume_review"]
    assert prep["auto_draft"] is True and prep["wording"]["from_title"] == "Base resume"
    assert tailor.review(cfg, store, "c1")["auto_draft"] is False
    assert autofill.context(cfg, store, form)["resume"]["auto_draft"] is False
    # a new job: the model's first answer passes resume-kit's checks, so the resume is ready as built
    answers = iter(['{"headline": "Data Engineer  •  Streaming", "summary": "Built Python pipelines."}'])
    r = tailor.tailor(cfg, store, "aaaa-1111")
    assert r["auto_draft"] is False and r["wording"]["source"] == "model" and r["wording"]["by"] == "agy:m"


def test_an_older_resume_kit_keeps_a_rebuilt_auto_draft_one(ctx, kit):
    cfg, store = ctx
    kit.worded = None  # it doesn't say whether a version has its own summary
    assert tailor.tailor(cfg, store, "c1")["auto_draft"] is True
    kit.pdf = b"%PDF-1 rebuilt"
    assert tailor.tailor(cfg, store, "c1")["auto_draft"] is True
    store.package("c1").attach("Jordan_Rivera_Resume_Mine.pdf", b"%PDF by hand", "resume")
    assert tailor.auto_draft(False, {}, store.package("c1").file("Jordan_Rivera_Resume_Mine.pdf")) is False


def test_a_redo_with_a_note_from_the_page_runs_the_ready_bar_as_prepare_does(watchlist, web, monkeypatch):
    # 12/20: redos through the page skipped the bar, so the confirmed keywords never went back on (15 of 27 found)
    from jobwatch import prepgate, resumeredo
    app = App(watchlist)
    app.post_fetch({})
    ran = []
    monkeypatch.setattr(resumeredo, "redo",
                        lambda cfg, store, key, note: ran.append(("redo", note)) or {"pdf": "R.pdf"})
    monkeypatch.setattr(ats, "check", lambda cfg, store, key, wait=True, general=True: ran.append("ats") or
                        {"score": 56, "found_n": 15, "total": 27})
    monkeypatch.setattr(prepgate, "run", lambda cfg, store, key: ran.append("gate") or "Ready: 74% of the keywords")
    got = app.post_tailor({"key": "c1", "note": "Lead with the detection work"})
    assert ran == [("redo", "Lead with the detection work"), "ats", "gate"]
    assert got["pdf"] == "R.pdf" and got["gate"] == "Ready: 74% of the keywords"


def test_the_endpoint_and_the_queue_card(watchlist, web, kit):
    app = App(watchlist)
    app.post_fetch({})
    app.post_mark({"keys": ["c1"], "status": "queued"})
    card = app.get_queue({})[0]
    assert card["can_tailor"] is True and card["resume"] is None and card["tailor_setup"] is None
    r = app.post_tailor({"key": "c1"})
    assert r["pdf"] == "Jordan_Rivera_Resume_X.pdf" and r["new"] is True
    assert app.get_queue({})[0]["resume"] == "Jordan_Rivera_Resume_X.pdf"
    assert app.post_tailor({"key": "c1"})["new"] is False
    with pytest.raises(ApiError) as e:
        app.post_tailor({"key": "no-such-job"})
    assert e.value.status == 404
    kit.build_code, kit.build_err = 1, "error: fails fact checks"
    kit.build_out = None
    with pytest.raises(ApiError, match="fails fact checks"):
        app.post_tailor({"key": "c1"})


def test_the_queue_says_when_resume_kit_is_missing(watchlist, web, monkeypatch):
    monkeypatch.setattr(tailor.shutil, "which", lambda name: None)
    app = App(watchlist)
    app.post_fetch({})
    app.post_mark({"keys": ["c1"], "status": "queued"})
    card = app.get_queue({})[0]
    assert card["can_tailor"] is False and "resume-kit" in card["tailor_setup"]
    s = app.get_settings({})
    assert s["tailor_ready"] is False and s["tailor_setup"] == card["tailor_setup"]
    with pytest.raises(ApiError, match="resume-kit"):
        app.post_tailor({"key": "c1"})


def test_the_route_needs_the_token(server, kit):
    ok = {"X-Jobwatch-Token": TOKEN}
    request(server, "POST", "/api/fetch", {}, headers=ok)
    assert request(server, "POST", "/api/tailor", {"key": "c1"})[0] == 403
    status, data = request(server, "POST", "/api/tailor", {"key": "c1"}, headers=ok)
    assert status == 200 and json.loads(data)["version"] == "initech-staff-data-engineer"


def test_command_line_and_mcp(watchlist, web, kit, capsys, monkeypatch):
    cli.main(["-c", str(watchlist), "fetch"])
    cli.main(["-c", str(watchlist), "tailor", "c1"])
    out = capsys.readouterr().out
    assert "Drafted initech-staff-data-engineer: 2 page(s), ok; kept Jordan_Rivera_Resume_X.pdf" in out
    assert "Review the PDF before you apply." in out
    cli.main(["-c", str(watchlist), "tailor", "c1"])
    assert "Rebuilt " in capsys.readouterr().out
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    assert mcp.tailor_resume("c1")["new"] is False
    monkeypatch.setattr(tailor.shutil, "which", lambda name: None)
    with pytest.raises(Exception, match="resume-kit"):
        mcp.tailor_resume("c1")
    with pytest.raises(SystemExit, match="resume-kit"):
        cli.main(["-c", str(watchlist), "tailor", "c1"])


def test_tailoring_ends_with_a_keyword_pass_whose_supported_keyword_one_click_adds(ctx, kit, watchlist):
    """A fact shows RAG in other words: adding it confirms it from that fact, puts it on the version and rebuilds;
    a keyword that makes the resume miss its page target is taken off again."""
    cfg, store = ctx
    (watchlist.parent / "profile.yaml").write_text(
        "roles:\n  - title: Data Engineer\n    org: Globex\n    bullets:\n"
        "      b_search: Built semantic search over FAISS for support tickets\n")
    first = ats.tailor_and_check(cfg, store, "c1")["keywords"]
    rag = next(m for m in first["missing"] if m["term"] == "RAG and vector search")
    assert rag["sort"] == "supported" and rag["evidence"][0]["id"] == "b_search"
    assert rag["evidence"][0]["how"] == "other words" and rag["plan"]["after"].endswith(rag["add"])
    assert next(m for m in first["missing"] if m["term"] == "AI agents")["sort"] == "ask"
    got = ats.act(cfg, store, "c1", "add", "RAG and vector search")
    add = next(argv for argv, _ in kit.calls if argv[1] == "add-term")
    assert add[3] == rag["add"] and add[add.index("--backed-by") + 1] == "b_search"
    assert kit.terms == [rag["add"]] and "RAG and vector search" in {f["term"] for f in got["found"]}
    assert got["before"]["found"] == first["found_n"] and got["found_n"] == first["found_n"] + 1
    with pytest.raises(ValueError, match="confirm it in your own words"):
        ats.act(cfg, store, "c1", "add", "AI agents")  # nothing shows it: only the person's words can
    kit.too_long_with = {"AI agents"}
    with pytest.raises(tailor.TailorError, match="taken off again"):
        ats.act(cfg, store, "c1", "confirm", "AI agents", said="Built triage agents with tool calling at Globex")
    assert kit.terms == [rag["add"]]


def test_a_keyword_stays_when_the_build_has_a_resume_and_goes_with_the_reason_when_it_has_none(ctx, kit):
    """add_term judges the rebuild by what it made, not its exit code: a good non-spilled resume that exits 1 (a last
    page short of full) keeps the keyword; no resume at all takes it off and says resume-kit's own words."""
    cfg, store = ctx
    kit.versions = ["initech-staff-data-engineer"]
    kit.build_code, kit.build_out = 1, "initech: 2 page(s) -> /x/y.pdf\n  page 2 is 80% full; add content\n"
    r = tailor.add_term(cfg, store, "c1", "RAG", said="built it")
    assert kit.terms == ["RAG"] and r["ok"] is False and r["term"] == "RAG"
    kit.build_out, kit.build_err = None, "error: x fails fact checks:\n  kafka: only coursework"
    why = r"Kafka was taken off again.*fails fact checks:\n  kafka: only coursework"
    with pytest.raises(tailor.TailorError, match=why):
        tailor.add_term(cfg, store, "c1", "Kafka", said="built it")
    assert kit.terms == ["RAG"]
