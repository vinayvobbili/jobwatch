"""Your stories against a fit score's gaps (storyfit.py, `jobwatch scores --story-check`): checked by tags and the
local model only, kept beside the score as story evidence, shown on the page, in `show` and the digest, and counted
toward the fit minimum only with display.story_fit. The score itself never changes, and stories never reach a
cloud scorer or any model server that isn't on this computer or your network."""

import http.client
import json
import shutil
import subprocess

import pytest
import yaml

from jobwatch import chat, cli, config, filters, report, storyfit, watch
from jobwatch.models import Job
from jobwatch.score import resume_id
from jobwatch.store import Store
from jobwatch.stories import Story
from jobwatch.web import App

from .test_page_js import page_const, page_function

QUEUE = Story("queue-backpressure", "Tamed a backed-up event queue",
              "Added backpressure to the Kafka consumers and moved the stream processing to small batches.",
              "Three teams read the same topic at different speeds.", "Consumer lag went from hours to minutes.",
              skills=("Kafka", "stream processing"))
GUILD = Story("design-guild", "Started a design review guild",
              "Got six teams at Globex to adopt written design reviews, by asking and showing, never by mandate.",
              "No one reported to me.", "Reviews became the default within a quarter.",
              skills=("influence without authority", "engineering practices"))
BANK = [QUEUE, GUILD]

KAFKA = "Hands-on experience with Kafka and stream processing"
KAFKA_YEARS = "5+ years of Kafka in production"
GPU = "Deep expertise in GPU kernel optimization"
ADOPTION = "Driving adoption of new engineering practices through influence"
FIT = {"score": 50.0, "must_haves_met": 1, "must_haves_total": 3, "summary": "",
       "gaps": [KAFKA, GPU], "flags": [],
       "requirements": [
           {"id": "python", "requirement": "Python", "kind": "must_have", "verdict": "met", "evidence": ["Python"]},
           {"id": "kafka", "requirement": KAFKA, "kind": "must_have", "verdict": "not_met", "evidence": []},
           {"id": "gpu", "requirement": GPU, "kind": "must_have", "verdict": "not_met", "evidence": []},
           {"id": "adoption", "requirement": ADOPTION, "kind": "nice_to_have", "verdict": "partial",
            "evidence": ["design reviews"]}]}


def test_a_tagged_requirement_is_covered_by_tags():
    found = storyfit.by_tags(KAFKA, BANK)
    assert found and found.verdict == "covered" and found.story is QUEUE and found.how == "tags"
    assert "'Kafka'" in found.reason


def test_a_story_that_doesnt_match_leaves_the_gap():
    assert storyfit.by_tags(GPU, BANK) is None
    assert storyfit.by_tags("", BANK) is None


def test_a_years_requirement_is_at_most_partly_covered():
    found = storyfit.by_tags(KAFKA_YEARS, BANK)
    assert found and found.verdict == "partly"


def test_stemming_and_common_words():
    assert storyfit.words("Driving adoption of engineering practices") == storyfit.words(
        "drive adopt engineer practice")
    assert "experience" not in " ".join(storyfit.words("5+ years of experience"))


def test_no_stories_or_no_gaps_is_no_change():
    assert storyfit.check(FIT, []) is None
    assert storyfit.check({**FIT, "gaps": [], "requirements": []}, BANK) is None
    assert storyfit.annotate(FIT, None) is FIT


def test_the_check_keeps_only_what_a_story_covers_and_never_touches_the_fit():
    before = json.dumps(FIT, sort_keys=True)
    ev = storyfit.check(FIT, BANK, model=False)
    assert ev["by"] == "tags" and ev["checked"] == 3
    by_req = {i["requirement"]: i for i in ev["items"]}
    assert by_req[KAFKA]["verdict"] == "covered" and by_req[KAFKA]["story"] == "queue-backpressure"
    assert GPU not in by_req
    # skills "engineering practices" named whole, and most of the words: the nice-to-have the score called partly
    assert by_req[ADOPTION]["verdict"] == "covered" and by_req[ADOPTION]["story"] == "design-guild"
    shown = storyfit.annotate(FIT, ev)
    assert json.dumps(FIT, sort_keys=True) == before  # the fit itself is never changed
    assert shown["score"] == 50.0 and shown["must_haves_met"] == 1 and shown["gaps"] == [KAFKA, GPU]
    s = shown["story"]
    assert s["must_met"] == 2 and s["must_total"] == 3 and "story_score" not in shown  # not counted: off
    assert storyfit.open_gaps(shown) == [GPU]


def test_counting_stories_works_the_score_out_with_shortlists_weights():
    ev = storyfit.check({**FIT, "requirements": FIT["requirements"][:3]}, BANK, model=False)
    counted = storyfit.annotate(FIT, ev, count=True)
    # Python met (3), Kafka now met (3), GPU missing (0), the nice-to-have still partly (0.5): 6.5 of 10, not 3.5
    assert counted["story_score"] == 80.0
    assert counted["score"] == 50.0 and storyfit.fit_value(counted) == counted["story_score"]
    assert storyfit.fit_value(FIT) == 50.0


def test_a_core_cap_goes_when_a_story_covers_the_core_must_have():
    rows = [{"id": "core", "requirement": KAFKA, "kind": "must_have", "verdict": "partial"},
            {"id": "other", "requirement": "Python", "kind": "must_have", "verdict": "met"}]
    # 4.5 of 6 is 75, capped at 65 plus a quarter of the 10 above it
    fit = {"score": 67.5, "requirements": rows,
           "flags": ["core requirement 'core' partial: score capped at 67.5 (was 75.0)"]}
    assert storyfit.adjusted_score(fit, {storyfit._norm(KAFKA): "met"}) == 100.0
    # not covered: the cap stays, so nothing changes
    assert storyfit.adjusted_score(fit, {}) == 67.5


def test_evidence_for_a_gap_the_fit_no_longer_has_is_left_out():
    ev = storyfit.check(FIT, BANK, model=False)
    rescored = {**FIT, "requirements": [{**r, "verdict": "met"} for r in FIT["requirements"]], "gaps": []}
    assert "story" not in storyfit.annotate(rescored, ev)


def test_the_fit_minimum_compares_the_story_fit_only_when_counted():
    f = filters.Filters(min_fit=70)
    job = Job(source="greenhouse", company="acme", id="1", title="Engineer", url="https://example.com/1")
    assert filters.rejection(job, f, {"score": 60}) == ("fit", "fit 60/100")
    assert filters.rejection(job, f, {"score": 60, "story_score": 75}) is None
    assert filters.rejection(job, f, {"score": 60, "story_score": 65}) == ("fit", "fit 60/100 (65 with your stories)")


# -- the local model, and only the local model

def test_the_local_models_verdicts_win_and_are_read_carefully():
    reply = json.dumps({"verdicts": [
        {"requirement": "R1", "verdict": "no", "story": ""},                 # Kafka: the model says no
        {"requirement": "R2", "verdict": "covered", "story": "made-up-id"},  # GPU: a story not in the bank: left out
        {"requirement": "R3", "verdict": "covered", "story": "design-guild", "reason": "six teams adopted reviews"},
        {"requirement": "R9", "verdict": "covered", "story": "design-guild"}]})  # no such requirement
    asked = []
    ev = storyfit.check(FIT, BANK, model=True, ask=lambda system, messages: asked.append(system) or reply)
    assert ev["by"] == "local" and len(asked) == 1
    by_req = {i["requirement"]: i for i in ev["items"]}
    assert KAFKA not in by_req and GPU not in by_req
    assert by_req[ADOPTION] == {**by_req[ADOPTION], "verdict": "covered", "story": "design-guild", "how": "local",
                                "reason": "six teams adopted reviews"}


def test_a_reply_that_isnt_json_keeps_the_tags_verdicts():
    ev = storyfit.check(FIT, BANK, model=True, ask=lambda s, m: "I think so!")
    assert {i["requirement"]: i["how"] for i in ev["items"]}[KAFKA] == "tags"


def test_the_local_reply_is_kept_and_asked_once(tmp_path):
    store = Store(tmp_path / "state.db")
    calls = []

    def ask(system, messages):
        calls.append(1)
        return json.dumps({"verdicts": [{"requirement": "R2", "verdict": "partly", "story": "queue-backpressure"}]})
    storyfit.check(FIT, BANK, store, "greenhouse:acme:1", model=True, ask=ask)
    storyfit.check(FIT, BANK, store, "greenhouse:acme:1", model=True, ask=ask)
    assert len(calls) == 1
    store.close()


def test_no_local_model_falls_back_to_tags(monkeypatch):
    def down(backend, *a):
        raise chat.ChatUnavailable("no local model server at http://127.0.0.1:8010/v1")
    monkeypatch.setattr(chat, "check", down)
    monkeypatch.delenv("LOCAL_LLM_URL", raising=False)
    ev = storyfit.check(FIT, BANK, model=True)
    assert ev["by"] == "tags" and "checked by tags only" in ev["note"]
    assert any(i["requirement"] == KAFKA for i in ev["items"])


@pytest.mark.parametrize("url, local", [
    ("http://127.0.0.1:8010/v1", True), ("http://localhost:8010/v1", True), ("http://llm.localhost:8010/v1", True),
    ("http://[::1]:8010/v1", True), ("http://192.168.1.20:8010/v1", True), ("http://studio.local:8010/v1", True),
    ("https://api.anthropic.com/v1", False), ("https://api.example.com/v1", False), ("http://8.8.8.8/v1", False),
    ("", False)])
def test_only_this_computer_or_your_network_is_local(url, local):
    assert storyfit.is_local(url) is local


def test_a_hosted_endpoint_is_never_sent_your_stories(monkeypatch):
    """LOCAL_LLM_URL set to a hosted API: the check refuses before connecting to anything, and says why."""
    monkeypatch.setenv("LOCAL_LLM_URL", "https://api.example.com/v1")
    tried = []

    class Refused:
        def __init__(self, host, *a, **kw):
            tried.append(host)
            raise AssertionError(f"the story check connected to {host}")
    monkeypatch.setattr(http.client, "HTTPConnection", Refused)
    monkeypatch.setattr(http.client, "HTTPSConnection", Refused)
    ev = storyfit.check(FIT, BANK, model=True)
    assert tried == [] and ev["by"] == "tags"
    assert "isn't on this computer or your network" in ev["note"]


def test_the_local_call_goes_to_the_local_backend_only(monkeypatch):
    monkeypatch.delenv("LOCAL_LLM_URL", raising=False)
    monkeypatch.setattr(chat, "check", lambda backend, *a: None)
    seen = []

    def reply(backend, system, messages, model="", max_tokens=0):
        seen.append(backend)
        return iter(['{"verdicts": []}'])
    monkeypatch.setattr(chat, "reply", reply)
    storyfit.check(FIT, BANK, model=True)
    assert seen == ["local"]


# -- the store, the CLI, show and the digest, the page

@pytest.fixture
def env(watchlist, web):
    base = watchlist.parent
    (base / "cv.md").write_text("Python, LLMs, RAG")
    (base / "stories.yaml").write_text(yaml.safe_dump([s.to_dict() for s in BANK], sort_keys=False))
    raw = yaml.safe_load(watchlist.read_text())
    watchlist.write_text(yaml.safe_dump({**raw, "resume": "cv.md", "stories": "stories.yaml"}))
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    rid = resume_id(cfg.resume, cfg.prompts)
    key = store.db.execute("SELECT key FROM jobs ORDER BY key LIMIT 1").fetchone()["key"]
    store.save_score(key, rid, {**FIT, "scored_by": "local:stub"})
    yield cfg, store, rid, key
    store.close()


def test_what_is_kept_is_judged_by_a_model_and_outlasts_one_that_stops_answering(env, capsys, monkeypatch):
    cfg, store, _rid, key = env
    none_fits = json.dumps({"verdicts": [{"requirement": f"R{n}", "verdict": "no"} for n in (1, 2, 3)]})
    one = json.dumps({"verdicts": [{"requirement": "R1", "verdict": "covered", "story": "design-guild",
                                    "reason": "the model's pick"}]})
    monkeypatch.setattr(storyfit, "_ask_local", lambda system, messages: one)
    cli.main(["-c", str(cfg.path), "scores", "--story-check", "--apply", "--all"])
    assert store.story_evidence(key)["by"] == "local"
    assert store.story_evidence(key)["items"][0]["story"] == "design-guild"

    def gone(system, messages):
        raise chat.ChatUnavailable("stopped")
    monkeypatch.setattr(storyfit, "_ask_local", gone)
    store.db.execute("DELETE FROM drafts")  # or the kept reply answers again
    store.db.commit()
    cli.main(["-c", str(cfg.path), "scores", "--story-check", "--apply", "--all"])
    assert "left as they were" in capsys.readouterr().out
    assert store.story_evidence(key)["items"][0]["story"] == "design-guild"

    monkeypatch.setattr(storyfit, "_ask_local", lambda system, messages: none_fits)  # a model's "no" does clear it
    store.db.execute("DELETE FROM drafts")
    store.db.commit()
    cli.main(["-c", str(cfg.path), "scores", "--story-check", "--apply", "--all"])
    assert store.story_evidence(key) is None


def test_dry_run_keeps_nothing_and_apply_keeps_evidence_without_touching_the_score(env, capsys):
    cfg, store, rid, key = env
    before = store.db.execute("SELECT result FROM scores WHERE key=?", (key,)).fetchone()["result"]
    cli.main(["-c", str(cfg.path), "scores", "--story-check", "--by", "tags"])
    out = capsys.readouterr().out
    assert "Checked 1 scored job against your 2 stories" in out and "1 job would have gaps covered" in out
    assert "+1 must-have  1/3 -> 2/3  fit 50 -> 85" in out and "Dry run: nothing was kept" in out
    assert store.story_evidence(key) is None
    with pytest.raises(SystemExit):
        cli.main(["-c", str(cfg.path), "scores", "--story-check", "--apply"])  # names no job: refused
    cli.main(["-c", str(cfg.path), "scores", "--story-check", "--apply", "--all", "--by", "tags"])
    assert "Kept story evidence for 1 job" in capsys.readouterr().out
    assert store.story_evidence(key)["items"][0]["story"] == "queue-backpressure"
    assert store.db.execute("SELECT result FROM scores WHERE key=?", (key,)).fetchone()["result"] == before
    fit = store.score(key, rid)
    assert fit["score"] == 50.0 and fit["story"]["must_met"] == 2 and "story_score" not in fit


def test_no_stories_file_says_so(env, capsys):
    cfg, store, rid, key = env
    raw = yaml.safe_load(cfg.path.read_text())
    del raw["stories"]
    cfg.path.write_text(yaml.safe_dump(raw))
    cli.main(["-c", str(cfg.path), "scores", "--story-check"])
    assert "No stories yet" in capsys.readouterr().out
    assert store.score(key, rid).get("story") is None


def test_show_and_the_digest_say_what_your_stories_cover(env):
    _cfg, store, rid, key = env
    store.save_story_evidence(key, storyfit.check(store.score(key, rid), BANK, model=False))
    fit = store.score(key, rid)
    lines = report.fit_lines(fit)
    assert any(line.startswith("With your stories (checked by tags only): must-haves 1/3 from the resume · 2/3 "
                               "with your stories") for line in lines)
    assert any(f'covered [must] {KAFKA}: your story "Tamed a backed-up event queue"' in line for line in lines)


def test_the_fit_minimum_reads_the_same_score_without_working_out_the_gaps(env, monkeypatch):
    """The filters' last rule needs a job's score (and story score) only: Scores.for_min_fit gives those at once, and
    the full fit (gaps, tiers) only for a job with story evidence, whose story score the evidence makes."""
    from jobwatch import gaptier
    cfg, store, rid, key = env
    plain = store.scores(rid)
    runs = []
    real = gaptier.annotate
    monkeypatch.setattr(gaptier, "annotate", lambda *a, **k: runs.append(1) or real(*a, **k))
    assert plain.for_min_fit(key)["score"] == 50.0 and plain.for_min_fit("greenhouse:nobody:1") is None
    assert runs == []
    store.save_story_evidence(key, storyfit.check(store.score(key, rid), BANK, model=False))
    counted = Store(cfg.state, story_fit=True)
    scores = counted.scores(rid)
    assert scores.for_min_fit(key)["story_score"] == scores[key]["story_score"] == 85.0
    counted.close()


def test_story_fit_counts_toward_the_fit_minimum_when_set(env):
    cfg, store, rid, key = env
    store.save_story_evidence(key, storyfit.check(store.score(key, rid), BANK, model=False))
    counted = Store(cfg.state, story_fit=True)
    assert counted.score(key, rid)["story_score"] == counted.scores(rid)[key]["story_score"] == 85.0
    assert counted.score(key, rid)["score"] == 50.0
    counted.close()
    raw = yaml.safe_load(cfg.path.read_text())
    cfg.path.write_text(yaml.safe_dump({**raw, "display": {"story_fit": True}}))
    assert config.load(cfg.path).story_fit is True
    cfg.path.write_text(yaml.safe_dump({**raw, "display": {"story_fit": "yes"}}))
    with pytest.raises(config.ConfigError, match=r"display\.story_fit"):
        config.load(cfg.path)


def test_a_story_too_long_is_left_out_and_the_rest_are_checked(env, capsys):
    cfg = env[0]
    long = {**GUILD.to_dict(), "id": "too-long", "result": "word " * 300}
    cfg.stories.write_text(yaml.safe_dump([long, QUEUE.to_dict()], sort_keys=False))
    cli.main(["-c", str(cfg.path), "scores", "--story-check", "--by", "tags"])
    out = capsys.readouterr()
    assert "Left out of the check: stories.yaml: story 1 (too-long): result is" in out.err
    assert "against your 1 story" in out.out and "1 job would have gaps covered" in out.out


def test_the_page_reads_a_story_by_id(env):
    cfg, store, rid, key = env
    app = App(cfg.path)
    assert app.get_story({"id": ["design-guild"]})["story"]["title"] == "Started a design review guild"
    with pytest.raises(Exception, match="No story"):
        app.get_story({"id": ["nope"]})
    job = app.get_job({"key": [key]})
    assert job["fit"].get("story") is None  # nothing kept yet: nothing shown
    store.save_story_evidence(key, storyfit.check(store.score(key, rid), BANK, model=False))
    assert app.get_job({"key": [key]})["fit"]["story"]["covered"][0]["title"] == "Tamed a backed-up event queue"


def test_cloud_scorers_never_get_story_text(env, monkeypatch):
    """The scorer (Claude, agy, a provider) is sent the resume and the postings only."""
    cfg, store, _rid, _key = env
    store.db.execute("DELETE FROM scores")
    store.db.commit()
    sent = []

    def fake(jobs, resume, backend, cache_dir, *a, **kw):
        sent.append(" ".join([resume.read_text(), repr(a), repr(kw), *(j.to_text() for j in jobs)]))
        return {j.key: {**FIT, "scored_by": "claude:stub"} for j in jobs}, {}
    monkeypatch.setattr(watch, "score_jobs", fake)
    cli.main(["-c", str(cfg.path), "score"])
    assert sent
    for story in BANK:
        for text in (story.title, story.did, story.result, *story.skills):
            assert all(text not in s for s in sent)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_marks_covered_gaps_and_shows_both_counts(tmp_path):
    fit = {"score": 68, "must_haves_met": 7, "must_haves_total": 10, "story_score": 74,
           "gaps": ["Kafka and stream processing", "GPU kernels", "Influence across teams"],
           "story": {"by": "local", "must_met": 8, "must_total": 10, "note": "",
                     "covered": [{"requirement": "Kafka and stream processing", "kind": "must_have",
                                  "verdict": "covered", "story": "queue-backpressure", "title": "Tamed a queue",
                                  "reason": "r", "how": "local"}],
                     "partly": [{"requirement": "Influence across teams", "kind": "must_have", "verdict": "partly",
                                 "story": "design-guild", "title": "A review guild", "reason": "r", "how": "tags"}]}}
    js = tmp_path / "story.js"
    js.write_text("""
const h = (tag, attrs, ...kids) => ({ tag, attrs: attrs || {},
  kids: kids.flat(Infinity).filter(k => k != null && k !== false) });
const icon = () => null, openStory = () => null;
const text = n => n == null ? "" : typeof n !== "object" ? String(n) : n.kids.map(text).join("");
""" + "\n".join([page_function("fitGaps"), page_function("gapsLine"), page_const("normGap"), page_function("storyFor"),
                 page_function("openGaps"), page_const("storyHow"), page_function("storyChip"),
                 page_function("splitGap"), page_const("GAP_TIERS"), page_const("gapRank"), page_function("gapRows"),
                 page_const("gapBullets"), page_const("GAPS_FOLD_AT"), page_function("storyCovered"),
                 page_function("storyMust"), page_const("fitValue")]) + f"""
const fit = {json.dumps(fit)};
const [gaps, covered] = gapsLine(fit, true);
const must = storyMust(fit);
console.log(JSON.stringify({{ gaps: gaps.kids[0].kids.map(text), covered: text(covered),
  must: must.filter(Boolean).map(text), open: openGaps(fit), value: fitValue(fit),
  plain: fitValue({{ score: 68 }}), none: gapsLine({{ gaps: [] }}) }}));
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["gaps"] == ["GPU kernels", "Influence across teams partly: A review guild"]  # one bullet each
    assert out["covered"] == "Covered by your stories: Tamed a queue"
    assert out["must"] == ["8/10 with stories", "68 · 74 with stories"]
    assert out["open"] == ["GPU kernels", "Influence across teams"] and out["value"] == 74 and out["plain"] == 68
    assert out["none"] is None


# -- a requirement for years is never covered: a story shows the work, not the years

AI_YEARS = "7+ years of professional software engineering experience with a strong focus on AI systems"
YEARS_FIT = {"score": 33.3, "must_haves_met": 1, "must_haves_total": 3, "summary": "", "flags": [],
             "gaps": [AI_YEARS, KAFKA],
             "requirements": [
                 {"id": "py", "requirement": "Python", "kind": "must_have", "verdict": "met", "evidence": ["Python"]},
                 {"id": "ai", "requirement": AI_YEARS, "kind": "must_have", "verdict": "not_met", "evidence": []},
                 {"id": "kafka", "requirement": KAFKA, "kind": "must_have", "verdict": "not_met", "evidence": []}]}
AI_STORY = Story("agent-platform", "Built the agent platform at Initech",
                 "Designed the retrieval and agent runtime that every AI feature at Initech used.",
                 "Teams each had their own prompts and evals.", "Shipping a new AI feature took days, not months.",
                 skills=("AI systems", "software engineering"))
COVERED_YEARS = {"by": "local", "note": "", "at": "2026-11-01T00:00:00+00:00", "stories": "x", "checked": 1, "items": [
    {"id": "ai", "requirement": AI_YEARS, "kind": "must_have", "was": "not_met", "verdict": "covered",
     "story": "agent-platform", "title": AI_STORY.title, "reason": "built it", "how": "local"}]}


@pytest.mark.parametrize("text", [
    "7+ years of professional software engineering experience", "5 or more years of Kafka", "At least 3 years of Go",
    "3-5 years of Python", "3 - 5 yrs building APIs", "three to five years of SRE work", "10+yrs of Java",
    "A 5-year track record in data engineering", "Several years of Kubernetes", "Years of professional experience",
    "A decade of distributed systems", "8 years experience in AI"])
def test_every_phrasing_of_years_is_recognised(text):
    assert storyfit.asks_years(text)
    assert storyfit.cap("covered", text) == "partly" and storyfit.cap("partly", text) == "partly"


@pytest.mark.parametrize("text", [KAFKA, GPU, "Experience with year-over-year forecasting", "Python 3 and Rust",
                                  "Strong experience in AI systems", ""])
def test_a_requirement_without_years_keeps_its_verdict(text):
    assert not storyfit.asks_years(text)
    assert storyfit.cap("covered", text) == "covered" and storyfit.cap("no", text) == "no"


@pytest.mark.parametrize("years", ["7+ years of", "5 or more years of", "at least 3 years of", "3-5 years of"])
def test_the_tags_pass_never_covers_a_years_requirement(years):
    found = storyfit.by_tags(f"{years} Kafka and stream processing", BANK)
    assert found and found.verdict == "partly"


def test_the_local_model_saying_covered_for_a_years_requirement_is_partly():
    reply = json.dumps({"verdicts": [
        {"requirement": "R1", "verdict": "covered", "story": "agent-platform", "reason": "built the platform"},
        {"requirement": "R2", "verdict": "covered", "story": "queue-backpressure", "reason": "tamed the queue"}]})
    ev = storyfit.check(YEARS_FIT, [*BANK, AI_STORY], model=True, ask=lambda system, messages: reply)
    by_req = {i["requirement"]: i for i in ev["items"]}
    assert by_req[AI_YEARS]["verdict"] == "partly" and by_req[AI_YEARS]["how"] == "local"
    assert by_req[KAFKA]["verdict"] == "covered"  # no years there: the model's verdict stands
    shown = storyfit.annotate(YEARS_FIT, ev, count=True)
    s = shown["story"]
    assert [r["requirement"] for r in s["covered"]] == [KAFKA]
    assert [r["requirement"] for r in s["partly"]] == [AI_YEARS] and s["partly"][0]["years"] is True
    assert s["must_met"] == 2 and s["must_total"] == 3  # the years line is not a met must-have
    assert storyfit.open_gaps(shown) == [AI_YEARS]  # it stays on the Gaps line
    # Python met (3), Kafka met (3), the years line half credit (1.5): 7.5 of 9, not 9 of 9
    assert s["score"] == shown["story_score"] == 83.3


def test_evidence_stored_as_covered_for_years_is_capped_on_read():
    shown = storyfit.annotate(YEARS_FIT, COVERED_YEARS, count=True)
    s = shown["story"]
    assert s["covered"] == [] and s["partly"][0]["verdict"] == "partly" and s["partly"][0]["years"] is True
    assert s["must_met"] == YEARS_FIT["must_haves_met"] and storyfit.covered_texts(shown) == set()
    assert storyfit.open_gaps(shown) == YEARS_FIT["gaps"]
    assert shown["story_score"] == 50.0  # half credit for the years line, as for any partly


def test_stored_covered_evidence_is_capped_when_the_store_reads_the_score(env):
    _cfg, store, rid, key = env
    store.save_score(key, rid, {**YEARS_FIT, "scored_by": "local:stub"})
    store.save_story_evidence(key, COVERED_YEARS)
    fit = store.score(key, rid)
    assert fit["story"]["covered"] == [] and fit["story"]["partly"][0]["years"] is True
    assert storyfit.open_gaps(fit) == YEARS_FIT["gaps"]
    assert store.scores(rid)[key]["story"]["must_met"] == 1


def test_show_and_the_digest_word_a_years_gap_as_partly(env):
    _cfg, store, rid, key = env
    store.save_score(key, rid, {**YEARS_FIT, "scored_by": "local:stub"})
    store.save_story_evidence(key, COVERED_YEARS)
    fit = store.score(key, rid)
    lines = report.fit_lines(fit)
    assert any("must-haves 1/3 from the resume · 1/3 with your stories" in line for line in lines)
    assert (f'  partly  [must] {AI_YEARS}: your story "{AI_STORY.title}" (Partly: a story shows the work, not the '
            "years)") in lines
    assert not any(line.lstrip().startswith("covered") for line in lines)
    note = f"Partly: a story shows the work, not the years: {AI_YEARS} ({AI_STORY.title})"
    assert storyfit.years_lines(fit) == [note] and storyfit.years_lines(YEARS_FIT) == []


def test_a_degree_or_a_clearance_is_never_shown_by_a_story():
    assert storyfit.cap("covered", "Bachelor's degree in Computer Science") == "no"
    assert storyfit.cap("partly", "Active TS/SCI clearance") == "no"
    assert storyfit.cap("covered", KAFKA) == "covered"
    stored = {"by": "tags", "items": [
        {"requirement": "Active TS/SCI clearance", "kind": "must_have", "verdict": "partly", "story": "x",
         "title": "t", "reason": "r", "how": "tags"}]}
    fit = {**YEARS_FIT, "gaps": ["Active TS/SCI clearance"],
           "requirements": [{"id": "c", "requirement": "Active TS/SCI clearance", "kind": "must_have",
                             "verdict": "not_met"}]}
    assert storyfit.annotate(fit, stored) is fit  # nothing a story shows: the fit is untouched


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_words_a_years_gap_as_partly_with_the_story_title_under_it(tmp_path):
    fit = {"score": 33, "must_haves_met": 1, "must_haves_total": 3, "gaps": [AI_YEARS],
           "story": {"by": "local", "must_met": 1, "must_total": 3, "note": "", "covered": [],
                     "partly": [{"requirement": AI_YEARS, "kind": "must_have", "verdict": "partly", "years": True,
                                 "story": "agent-platform", "title": "Built the agent platform", "reason": "r",
                                 "how": "local"}]}}
    js = tmp_path / "years.js"
    js.write_text("""
const h = (tag, attrs, ...kids) => ({ tag, attrs: attrs || {},
  kids: kids.flat(Infinity).filter(k => k != null && k !== false) });
const icon = () => null, openStory = () => null;
const text = n => n == null ? "" : typeof n !== "object" ? String(n) : n.kids.map(text).join("");
""" + "\n".join([page_function("fitGaps"), page_function("gapsLine"), page_const("normGap"), page_function("storyFor"),
                 page_function("openGaps"), page_const("storyHow"), page_const("YEARS_NOTE"),
                 page_function("storyChip"), page_function("splitGap"), page_const("GAP_TIERS"),
                 page_const("gapRank"), page_function("gapRows"), page_const("gapBullets"),
                 page_const("GAPS_FOLD_AT"), page_function("storyCovered")]) + f"""
const fit = {json.dumps(fit)};
const line = gapsLine(fit, true);
const chip = line.kids[0].kids[0].kids.find(k => k && k.tag === "button");
console.log(JSON.stringify({{ covered: storyCovered(fit, true), gap: text(line.kids[0]),
  cls: chip.attrs.class, parts: chip.kids.filter(k => k).map(text) }}));
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["covered"] is None  # no green "Covered by your stories" line
    assert out["gap"].startswith(AI_YEARS)  # the requirement stays on the Gaps line
    assert out["cls"] == "storychip partly years"
    assert out["parts"] == ["Partly: a story shows the work, not the years", "Built the agent platform"]
