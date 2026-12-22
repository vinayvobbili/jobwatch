"""The suggestion on each job (advice.py): queue it or skip it, and why; and that the page gets it."""

import json
from datetime import UTC, date, datetime, timedelta

import pytest

from jobwatch import cli, config
from jobwatch.advice import Advice, History, advise, explain, verdict
from jobwatch.models import Job
from jobwatch.score import brief, resume_id
from jobwatch.store import Store
from jobwatch.watch import Entry, save_job
from jobwatch.web import App

PAY = "pay: {target: 170000-240000, floor: 180000}\n"


def cfg_with(watchlist, text=PAY):
    watchlist.write_text(watchlist.read_text() + text)
    return config.load(watchlist)


def job(n=1, low=None, high=None, days=10, company="Globex"):
    return Job("lever", company.lower(), str(n), "Staff Engineer", f"https://example.com/{n}", company_name=company,
               salary_min=low, salary_max=high, posted=datetime.now(UTC) - timedelta(days=days))


def entry(j, fit=None, contacts=(), status="new"):
    return Entry(j, {"status": status}, 0, [], fit=fit, contacts=list(contacts))


def fit(score, met=3, total=4):
    return {"score": score, "must_haves_met": met, "must_haves_total": total}


def test_good_pay_a_strong_fit_and_someone_you_know_say_queue(watchlist):
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    said = advise(cfg, entry(job(low=190000, high=260000, days=1), fit(82), [{"name": "Pat Lee"}]), History(store))
    assert said.action == "queue"
    # (a strong fit counts, with nothing said for it: the score kept no requirements or summary to say why)
    assert said.codes == ["pay", "strong_fit", "contact", "fresh"]
    assert said.said == ["the posted pay goes up to $260K, above your $170K–$240K target",
                         "you know Pat Lee there: ask for a referral first", "posted yesterday, so it's read early"]
    assert said.line.startswith("Queue: the posted pay goes up to $260K")
    store.close()


def test_nothing_standing_out_says_nothing(watchlist):
    unset = config.load(watchlist)  # no pay settings: pay says nothing
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    assert advise(cfg, entry(job(days=1), fit(60)), History(store)) is None  # fresh alone isn't a reason
    assert advise(unset, entry(job(low=100000, high=150000)), History(store)) is None
    store.close()


def test_pay_in_another_currency_is_converted_before_it_meets_your_target(watchlist):
    """A rupee posting (₹64.1L–₹96.2L, about $115K) once read as "goes up to $9615K, above your target"; it is under
    the floor. The page's Top pay and pay chips get the same converted figure."""
    cfg = cfg_with(watchlist, PAY + "filters: {fx_rates: {INR: 0.012}}\n")
    store = Store(cfg.state)
    rupees = job(low=6_410_000, high=9_615_000)
    rupees.currency = "INR"
    said = advise(cfg, entry(rupees, fit(80)), History(store))
    assert (said.action, said.codes) == ("skip", ["under_floor"])
    assert said.reasons == ["the posted pay tops out at $115K (₹64.1L–₹96.2L), under your floor"]
    assert App._entry(cfg, entry(rupees))["salary_max"] == 115380
    rupees.currency = "XYZ"  # no rate for it: no pay reason either way, and no pay figure for the chips
    assert advise(cfg, entry(rupees, fit(80)), History(store)).codes == ["strong_fit"]
    assert App._entry(cfg, entry(rupees))["salary_max"] is None
    store.close()


def test_two_applications_there_this_week_say_skip_whatever_the_pay(watchlist):
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    today = date.today()
    for n, ago in enumerate((1, 5, 20)):
        save_job(store, company="Globex", title=f"Engineer {n}", status="applied",
                 applied=(today - timedelta(days=ago)).isoformat())
    said = advise(cfg, entry(job(high=260000), fit(80)), History(store))
    assert said == Advice("skip", ["you've applied to 2 roles at Globex this past week"],
                          ["the posted pay goes up to $260K, above your $170K–$240K target"], ["busy"])
    assert said.line.endswith("this past week (though the posted pay goes up to $260K, above your $170K–$240K target)")
    assert advise(cfg, entry(job(company="Initech", high=260000), fit(70)), History(store)).action == "queue"
    store.close()


def rejected_after_a_screen(store, company, title, applied):
    """An application that reached a screen (its status history says so: reached.find) and was then rejected."""
    j, _ = save_job(store, company=company, title=title, status="screening", applied=applied)
    store.set_status([j.key], "rejected")


def test_two_rejections_after_a_call_lately_say_hold_off_never_skip(watchlist):
    """One rejection after a screen is no reason to wait; a second within 6 months is a hold, not a skip. Older ones
    don't count."""
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    long_ago = (date.today() - timedelta(days=60)).isoformat()
    rejected_after_a_screen(store, "Globex", "Engineer 1", long_ago)
    assert advise(cfg, entry(job(high=260000), fit(85)), History(store)).action == "queue"
    rejected_after_a_screen(store, "Globex", "Engineer 2", long_ago)
    e, history = entry(job(high=260000), fit(85)), History(store)
    said = advise(cfg, e, history)
    assert said.codes == ["turned_down"]
    assert said.reasons == ["Globex turned you down after a call 2 times in the past 6 months"]
    got = verdict(e, history, said)
    assert got["call"] == "hold" and got["text"].startswith("Hold off: Globex turned you down after a call 2 times")
    assert len(got["keys"]) == 2
    later = History(store, today=date.today() + timedelta(days=200))  # both now older than 6 months
    assert advise(cfg, entry(job(high=260000), fit(85)), later).action == "queue"
    assert advise(cfg, entry(job(company="Initech", high=260000), fit(85)), History(store)).action == "queue"
    store.close()


def test_cold_rejections_never_hold_a_job_back_and_only_ask_for_a_referral(watchlist):
    """Rejected with no call on record: not a no from a person. Two only add "find a referral first"."""
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    long_ago = (date.today() - timedelta(days=60)).isoformat()
    for n in (1, 2):
        save_job(store, company="Umbrella", title=f"Engineer {n}", status="rejected", applied=long_ago)
    e, history = entry(job(company="Umbrella", high=260000), fit(85)), History(store)
    said = advise(cfg, e, history)
    assert said.action == "queue" and "turned_down" not in said.codes
    got = verdict(e, history, said)
    assert got["call"] == "apply"
    assert got["text"].endswith("2 earlier applications here ended without a call: find a referral first.")
    later = History(store, today=date.today() + timedelta(days=200))
    assert "referral" not in verdict(e, later, advise(cfg, e, later))["text"]
    store.close()


def test_an_interview_there_now_outweighs_old_rejections(watchlist):
    """Turned down twice, but screening for a third role: not a no. Ask the recruiter about this one instead."""
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    long_ago, lately = (date.today() - timedelta(days=60)).isoformat(), (date.today() - timedelta(days=5)).isoformat()
    for n in (1, 2):
        rejected_after_a_screen(store, "Globex", f"Engineer {n}", long_ago)
    live, _ = save_job(store, company="Globex", title="Staff Software Engineer", status="screening", applied=lately)
    e, history = entry(job(high=260000), fit(85)), History(store)
    said = advise(cfg, e, history)
    assert "turned_down" not in said.codes
    assert verdict(e, history, said)["call"] == "apply"  # related, same level: no reason to wait
    store.set_status([live.key], "rejected")
    other, _ = save_job(store, company="Globex", title="Sales Director", status="screening", applied=lately)
    e, history = entry(job(high=260000), fit(85)), History(store)
    assert verdict(e, history, advise(cfg, e, history)) == {
        "call": "hold", "text": "Hold off: it's a different kind of role from your Sales Director application at "
                                "Globex, and scattered applications confuse recruiters; ask your recruiter there "
                                "about this one (that role is at screening), or snooze it, don't skip: it comes back "
                                "to your queue once those are settled, or in 3 weeks.",
        "keys": [other.key], "named": "your Sales Director application", "named_key": other.key}
    store.close()


def test_the_bottom_line_says_apply_stretch_hold_or_skip(watchlist):
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)

    def call(e, history=None):
        history = history or History(store)
        return verdict(e, history, advise(cfg, e, history))

    paid = dict(low=190000, high=260000)
    # On Today the next step is to queue it; once it's queued, to apply.
    assert call(entry(job(**paid), fit(88, 4, 4))) == {
        "call": "apply", "text": "Queue it: the posted pay goes up to $260K, above your $170K–$240K target."}
    assert call(entry(job(**paid), fit(88, 4, 4), status="queued"))["text"].startswith("Apply: the posted pay")
    assert call(entry(job(**paid), fit(80, 1, 4))) == {  # most must-haves missing: advise says skip
        "call": "skip", "text": "Skip it: it fully meets only 1 of 4 must-haves."}
    # Missing must-haves with a strong score: a caveat that agrees with the score, not "a stretch" against it.
    assert call(entry(job(**paid), fit(80, 5, 7))) == {
        "call": "stretch", "text": "Queue it, but some must-haves aren't met, so check the gaps first."}
    assert call(entry(job(**paid), fit(84, 7, 10), status="queued"))["text"] == \
        "Apply, but some must-haves aren't met, so check the gaps first."
    # A fair score with missing must-haves: the stretch wording doesn't contradict anything.
    assert call(entry(job(**paid), fit(68, 7, 10))) == {
        "call": "stretch", "text": "Queue it, but it's a stretch: some must-haves aren't met, so check the gaps first."}
    assert call(entry(job(**paid), fit(68, 4, 4), status="queued"))["text"] == \
        "Apply, but it's a stretch: check the gaps first."
    assert call(entry(job(**paid), fit(55, 4, 4)))["text"] == "Skip it: not a close match."
    assert call(entry(job(low=100000, high=150000), fit(90, 4, 4)))["text"] == \
        "Skip it: the posted pay tops out at $150K, under your floor."
    assert call(entry(job())) is None  # no score and nothing to go on
    # A role scattered from the application in progress there (two levels apart): hold off, however good this one
    # looks. Not a skip: it turns back once that is settled.
    settles = save_job(store, company="Globex", title="Software Engineer", status="screening")[0]
    said = call(entry(job(**paid), fit(90, 4, 4)))
    assert said["call"] == "hold" and said["keys"] == [settles.key]
    assert said["text"].startswith("Hold off: it's 2 levels above your Software Engineer application at Globex")
    # Many never answer: one with no news for quiet.long days (45) is likely closed and no longer holds it.
    later = date.today() + timedelta(days=cfg.quiet.long)
    assert call(entry(job(**paid), fit(90, 4, 4)), History(store, later, cfg.quiet))["call"] == "apply"
    store.set_status([settles.key], "rejected")
    assert call(entry(job(**paid), fit(90, 4, 4)))["call"] == "apply"
    assert call(entry(job(company="Initech", **paid), fit(90, 4, 4)))["call"] == "apply"
    store.close()


def test_queued_roles_never_hold_another_role_at_that_company(watchlist):
    """12/20: "queued doesn't mean anything": one role queued at Initech, or several, said "Hold off" on its other
    cards. Only an application in progress can; a queued role leaves them free (Snooze still waits on it by hand)."""
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    queued = [save_job(store, company="Initech", title=t, status="queued")[0] for t in ("Sales Director", "Intern")]
    e, history = entry(job(company="Initech", high=260000), fit(90, 4, 4)), History(store)
    assert verdict(e, history, advise(cfg, e, history))["call"] == "apply"
    assert sorted(a["key"] for a in store.waiting_on(job(company="Initech"))) == sorted(q.key for q in queued)
    store.close()


@pytest.mark.parametrize("applied, held", [
    ("Staff Software Engineer", ""),  # related, same level
    ("Senior Software Engineer", ""),  # related, one level apart
    ("Software Engineer", "it's 2 levels above your Software Engineer application"),
    ("Sales Director", "it's a different kind of role from your Sales Director application"),
])
def test_an_application_in_progress_holds_only_a_scattered_role(watchlist, applied, held):
    """Related to the application and within a level of it: go ahead. A different kind of work, or two levels apart:
    hold off, naming the application and why. Queued or not, the role is judged the same."""
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    sent = save_job(store, company="Umbrella", title=applied, status="applied")[0]
    for status in ("new", "queued"):
        e, history = entry(job(company="Umbrella", high=260000), fit(90, 4, 4), status=status), History(store)
        got = verdict(e, history, advise(cfg, e, history))
        if held:
            assert got["call"] == "hold" and got["text"].startswith(f"Hold off: {held} at Umbrella")
            assert got["keys"] == [sent.key] and got["named_key"] == sent.key
        else:
            assert got["call"] == "apply"
    store.close()


def test_close_to_any_one_application_there_is_enough(watchlist):
    """Two applications at Hooli, one of them a different kind of work: a role related to the other, within a level,
    goes ahead."""
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    save_job(store, company="Hooli", title="Sales Director", status="applied")
    save_job(store, company="Hooli", title="Senior Software Engineer", status="interviewing")
    e, history = entry(job(company="Hooli", high=260000), fit(90, 4, 4)), History(store)
    assert verdict(e, history, advise(cfg, e, history))["call"] == "apply"
    store.close()


def test_pay_alone_is_no_reason_to_queue_a_poor_fit(watchlist):
    """The posted pay (or Levels.fyi's ask) counts only with a fit score of 60 or more, or none yet."""
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    history = History(store)
    rich = dict(low=300000, high=375000)
    assert advise(cfg, entry(job(**rich), fit(59, 0, 0)), history) is None
    assert advise(cfg, entry(job(**rich), fit(60, 0, 0)), history).codes == ["pay"]
    ask = {"base": 230000, "ask": 245000}
    assert advise(cfg, entry(job(), fit(45)), history, ask) is None
    assert advise(cfg, entry(job(), fit(65)), history, ask).codes == ["pay"]
    # The other reasons stand, without the pay: someone you know there, or a strong fit.
    said = advise(cfg, entry(job(**rich), fit(50), [{"name": "Pat Lee"}]), history)
    assert said.codes == ["contact"]
    assert advise(cfg, entry(job(**rich), fit(80)), history).codes == ["pay", "strong_fit"]
    # The bottom line agrees: a poor fit is a skip however much the job pays.
    e = entry(job(**rich), fit(59, 0, 0))
    assert verdict(e, history, advise(cfg, e, history)) == {
        "call": "skip", "text": "Skip it: not a close match."}
    store.close()


PAY_FACT = "the posted pay goes up to $260K, above your $170K–$240K target"


def test_pay_alone_says_score_it_first_to_a_job_with_no_score_yet(watchlist):
    """With no score there is nothing but the pay to go on, and that isn't a green Queue it: the card says to score
    it first (the Score button, or Read posting when the text isn't there yet) and still shows the pay fact."""
    (watchlist.parent / "cv.md").write_text("Python, LLMs, RAG")
    cfg = cfg_with(watchlist, PAY + "resume: cv.md\n")
    store = Store(cfg.state)
    history = History(store)
    rich = dict(low=190000, high=260000)
    posted = job(**rich)
    posted.description = "Build Python services."
    said = advise(cfg, entry(posted), history)
    assert (said.action, said.codes, said.reasons) == ("score", ["pay"], [PAY_FACT])
    assert said.line == f"Score first: {PAY_FACT}"
    assert verdict(entry(posted), history, said) == {
        "call": "score", "text": f"Score it first (press Score on the card): {PAY_FACT}."}
    unread = job(**rich)  # no posting text yet: reading the posting scores it
    assert verdict(entry(unread), history, advise(cfg, entry(unread), history))["text"] == \
        f"Score it first (Read posting scores it): {PAY_FACT}."
    with pytest.MonkeyPatch.context() as plain:  # a plain install: no Score button to press (12/5, first run)
        plain.setattr("jobwatch.score.installed", lambda: False)
        assert verdict(entry(posted), history, advise(cfg, entry(posted), history))["text"].startswith(
            "Score it first (scores need the add-on: ")
    ask = advise(cfg, entry(job(), None), history, {"base": 230000, "ask": 245000})  # Levels.fyi's ask, no posted pay
    assert (ask.action, ask.codes) == ("score", ["pay"]) and ask.reasons[0].startswith("Levels.fyi suggests")
    assert advise(cfg, entry(job(), fit(None, 0, 0)), history, {"ask": 245000}).action == "score"  # a row with no score
    # A reason that needs no score still decides: the pay is only "though" on a skip, a trailing note on a contact.
    skip = advise(cfg, entry(job(low=100000, high=150000), None), history)
    assert skip.action == "skip" and skip.codes == ["under_floor"] and skip.though == []
    said = advise(cfg, entry(posted, None, [{"name": "Pat Lee"}]), history)
    assert (said.action, said.codes) == ("queue", ["contact", "pay"])
    assert verdict(entry(posted, None, [{"name": "Pat Lee"}]), history, said)["text"].startswith("Queue it: you know")
    # With a score (stale too) the real advice takes over: a poor fit skips, a fair one is a stretch.
    for scored, call in ((fit(45), "skip"), ({**fit(68), "stale": True}, "stretch"), (fit(88, 4, 4), "apply")):
        e = entry(posted, scored)
        assert verdict(e, history, advise(cfg, e, history))["call"] == call
    store.close()


def test_a_job_that_cannot_be_scored_says_score_it_first_without_a_pointer(watchlist):
    cfg = cfg_with(watchlist)  # no resume: there is no Score button to point at
    store = Store(cfg.state)
    e = entry(job(low=190000, high=260000))
    history = History(store)
    assert verdict(e, history, advise(cfg, e, history))["text"] == f"Score it first: {PAY_FACT}."
    store.close()


@pytest.mark.parametrize("status", ["new", "queued"])
@pytest.mark.parametrize("score", [60, 68, 71, 74])
@pytest.mark.parametrize("met, total", [(0, 0), (10, 17), (4, 4)])
def test_a_fair_fit_never_gets_a_plain_queue_it_bottom_line(watchlist, score, met, total, status):
    """Whatever carries the advice (pay, a contact), a fit under 75 reads as a stretch, never a plain go-ahead."""
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    history = History(store)
    for e in (entry(job(low=300000, high=375000), fit(score, met, total), status=status),
              entry(job(), fit(score, met, total), [{"name": "Pat Lee"}], status=status)):
        said = verdict(e, history, advise(cfg, e, history))
        assert said["call"] == "stretch" and "it's a stretch" in said["text"]
    store.close()


def test_a_rejection_there_is_no_reason_to_skip_another_role(watchlist):
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    save_job(store, company="Globex", title="Platform Engineer", status="rejected")
    assert advise(cfg, entry(job(high=260000), fit(70)), History(store)).action == "queue"
    store.close()


def test_pay_under_the_floor_and_missing_must_haves_say_skip(watchlist):
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    assert advise(cfg, entry(job(low=140000, high=170000)), History(store)).reasons == [
        "the posted pay tops out at $170K, under your floor"]
    low = {"base": 160000, "ask": 170000}
    assert advise(cfg, entry(job()), History(store), low).reasons == [
        "Levels.fyi's median base for this level is $160K, under your floor"]
    assert advise(cfg, entry(job()), History(store), {"base": 230000, "ask": 245000}).reasons == [
        "Levels.fyi suggests asking ~$245K base, above your $170K–$240K target"]
    assert advise(cfg, entry(job(low=180000, high=230000)), History(store)).reasons == [
        "the posted pay goes up to $230K, within your $170K–$240K target"]
    assert advise(cfg, entry(job()), History(store), {"pending": True}) is None
    assert advise(cfg, entry(job(), fit(70, met=1, total=4)), History(store)).codes == ["must_haves"]
    store.close()


def test_the_same_opening_already_applied_to_has_nothing_to_queue_or_skip(watchlist):
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)

    class Same:  # a dupes.Match by a req id, to an application
        strong, applied, day, status, reposted, back = True, True, "2026-01-05", "applied", False, False
    e = entry(job(low=190000, high=260000), fit(90, 4, 4))
    e.duplicate = Same()
    said = advise(cfg, e, History(store))
    assert said.reasons == ["you already applied to this opening on 2026-01-05"]
    bottom = verdict(e, History(store), said)
    assert bottom == {"call": "applied",
                      "text": "Nothing to send here: you already applied to this opening on 2026-01-05."}
    assert said.beyond(bottom["text"]) == ([], [])
    e.duplicate.reposted = True  # posted again under a new req: the person decides, so the line stays a caution
    assert verdict(e, History(store), advise(cfg, e, History(store)))["call"] == "skip"
    e.duplicate.strong = False  # the same title only: maybe another opening
    assert verdict(e, History(store), advise(cfg, e, History(store)))["call"] == "apply"
    store.close()


def test_today_and_the_queue_carry_the_advice(watchlist, web):
    cfg = cfg_with(watchlist, "pay: {target: 100000, floor: 90000}\n")
    app = App(watchlist)
    app.post_fetch({})
    jobs = app.get_digest({})["jobs"]
    assert jobs and all("advice" in j and "verdict" in j for j in jobs)
    paid = [j for j in jobs if j["salary_max"]]
    assert paid and all(j["advice"]["action"] == "score" for j in paid)  # no score yet: pay alone says score it first
    assert all(j["verdict"]["call"] == "score" for j in paid)
    store = Store(cfg.state)
    store.set_status([jobs[0]["key"]], "queued")
    store.close()
    assert [("advice" in j) for j in app.get_queue({})] == [True]


def test_the_cli_counts_the_advice_by_rule(watchlist, web, capsys):
    cfg_with(watchlist, "pay: {target: 100000, floor: 90000}\n")
    cli.main(["-c", str(watchlist), "fetch"])
    capsys.readouterr()
    cli.main(["-c", str(watchlist), "advice"])
    out = capsys.readouterr().out
    assert out.startswith("3 jobs: queue 0, score first 3, skip 0, no suggestion 0\n")
    assert "  3  pay: the posted pay" in out
    cli.main(["-c", str(watchlist), "advice", "--format", "json"])
    s = json.loads(capsys.readouterr().out)
    assert s["jobs"] == sum(s["by_action"].values()) == 3 and s["by_reason"]["pay"] == s["by_action"]["score"]


HUBS = ["Austin, Texas", "Chicago, Illinois", "Portland, Oregon", "Atlanta, Georgia"]  # none is Denver
OFFICE = "Logistics: on-site visits to clients and our office in Austin (Downtown) 2/week."
BIG_PAY = "pay: {target: 150000-170000, floor: 120000}\n"


def abroad(locations=HUBS, remote=True, description=OFFICE, company="Globex"):
    """A job on the board's remote flag over places that aren't Denver, with pay at the top of the target."""
    j = job(low=130000, high=170000, company=company)
    j.locations, j.remote, j.description = list(locations), remote, description
    return j


def test_a_job_on_site_only_outside_your_places_never_says_queue_whatever_the_pay(watchlist):
    """The board's remote flag over a list of other cities passed the place filter, and good pay made the advice
    green: "Queue it" for a job with nothing in Denver."""
    cfg = cfg_with(watchlist, BIG_PAY)
    store = Store(cfg.state)
    history = History(store)
    for fit_ in (fit(85), None):  # scored well, or not scored yet
        e = entry(abroad(), fit_)
        said = advise(cfg, e, history)
        assert (said.action, said.codes) == ("skip", ["place"])
        assert said.reasons == ["on-site in Austin, Texas; Chicago, Illinois; Portland, Oregon and 1 more, "
                                "not Denver or remote"]
        assert said.line.endswith("(though the posted pay goes up to $170K, within your $150K–$170K target)")
        call = verdict(e, history, said)  # still the person's call (they may pick an office elsewhere), never green
        # scored: a stretch to ask about; never scored (and nobody there): nothing speaks for it, so skip it
        assert call["call"] == ("stretch" if fit_ else "skip") and "not Denver or remote" in call["text"]
        assert fit_ or not call["text"].startswith("Queue it")
    poor = entry(abroad(), fit(40))
    assert verdict(poor, history, advise(cfg, poor, history)) == {
        "call": "skip", "text": "Skip it: not a close match."}
    store.close()


@pytest.mark.parametrize("job_", [
    abroad(locations=["Denver, Colorado", "Austin, Texas"]),                   # one of the places is theirs
    abroad(locations=["Remote - US"], remote=None),                            # remote in words: place rules own it
    abroad(locations=["Austin, Texas"], description="Python services."),      # the flag over one office
    abroad(description="In-office 3 days a week unless designated remote."),  # remote by arrangement
])
def test_jobs_in_your_places_or_remote_get_no_place_reason(watchlist, job_):
    cfg = cfg_with(watchlist, BIG_PAY)
    store = Store(cfg.state)
    assert advise(cfg, entry(job_, fit(85)), History(store)).action == "queue"
    store.close()


def test_a_job_with_no_remote_flag_in_one_other_city_is_on_site_there(watchlist):
    cfg = cfg_with(watchlist, BIG_PAY)
    store = Store(cfg.state)
    said = advise(cfg, entry(abroad(["Austin, Texas"], remote=None, description="Python."), fit(85)), History(store))
    assert said.codes == ["place"] and said.reasons == ["on-site in Austin, Texas, not Denver or remote"]
    store.close()


def test_a_remote_card_over_two_countries_does_not_also_say_on_site(watchlist):
    """The card: header "United States (Remote) +1 more", fit 100, and an advice box that said "it's a stretch:
    on-site in United States; Canada, not Denver or remote". The board's flag over the whole US is remote."""
    cfg = cfg_with(watchlist, BIG_PAY)
    store = Store(cfg.state)
    history = History(store)
    both = abroad(["United States", "Canada"], description="Python services.")
    assert both.places == ["United States (Remote)", "Canada (Remote)"]
    e = entry(both, {**fit(100, 0, 0), "summary": "Strong match."})
    said = advise(cfg, e, history)
    assert said.action == "queue" and "place" not in said.codes
    call = verdict(e, history, said)
    assert call["call"] == "apply" and "on-site" not in call["text"] and "stretch" not in call["text"]
    store.close()


def test_a_stretch_for_the_place_says_the_fit_is_about_skills(watchlist):
    """A fit of 100 and "it's a stretch" side by side read as two opinions of the job; the line says which is which."""
    cfg = cfg_with(watchlist, BIG_PAY)
    store = Store(cfg.state)
    history = History(store)
    e = entry(abroad(), fit(100, 4, 4))  # on-site over four other cities, office time in the text
    call = verdict(e, history, advise(cfg, e, history))
    assert call["call"] == "stretch"
    assert call["text"].startswith("Queue it, but the place is the stretch, not the fit (the score is about skills): "
                                   "on-site in Austin, Texas;")
    fair = entry(abroad(), fit(68, 4, 4))  # a fair fit is itself part of the stretch: no claim that the fit is fine
    said = verdict(fair, history, advise(cfg, fair, history))["text"]
    assert said.startswith("Queue it, but it's a stretch: on-site")
    flagged = abroad(description="Python services.")  # the flag over several offices, no office time in the text
    f = entry(flagged, fit(100, 4, 4))
    text = verdict(f, history, advise(cfg, f, history))["text"]
    assert "marked remote by its board, but listed in Austin, Texas;" in text and "on-site" not in text
    store.close()


def req(text, verdict_="met", kind="must_have", core=False):
    return {"id": text, "requirement": text, "kind": kind, "core": core, "verdict": verdict_, "evidence": []}


@pytest.mark.parametrize("requirement, named", [
    ("Deep, hands-on experience with Kubernetes", ["Kubernetes"]),
    ("Experience designing and deploying production-grade AI systems", ["production-grade AI systems"]),
    ("Deep understanding of distributed systems", ["distributed systems"]),
    ("A hands-on, technical leader", ["technical leader"]),
    ("Strong", []),
    ("Has designed, built and operated large-scale ML systems", ["large-scale ML systems"]),
    ("Has designed", []),
    ("Comfortable with rapid prototyping", []),
    ("prototyping", []),
])
def test_a_requirement_is_never_named_as_a_broken_off_piece(requirement, named):
    """The cards read "Resume shows Deep" and "Resume shows and deploying ...": a whole phrase, or no bullet."""
    assert brief({**fit(96), "requirements": [req(requirement)]}).get("strengths", []) == named


def test_a_strong_fit_says_what_it_rests_on_never_the_score_again(watchlist):
    """The card: Why "A strong fit (96/100)" beside a ring that said 96 already. The line names what the score found
    met (core requirements first, each cut to its subject), else the scorer's summary, else nothing at all."""
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    history = History(store)
    rows = [req("Bachelor's degree in Computer Science"), req("Kubernetes", "not_met", core=True),
            req("5+ years of experience building Python services, ideally on AWS"),
            req("Excellent written communication across distributed product and research teams worldwide"),
            req("Proficiency in Rust or Go", core=True), req("Kafka", kind="nice_to_have")]
    for total in (4, 0):  # scored by a model that found must-haves, or one that found none
        scored = brief({**fit(96, 3, total), "summary": "Platform work lines up. Kubernetes isn't shown.",
                        "requirements": rows})
        e = entry(job(days=1), scored)
        said = advise(cfg, e, history)
        assert said.said[0] == "your resume shows Rust or Go and Python services"
        assert verdict(e, history, said)["text"] == "Queue it: your resume shows Rust or Go and Python services."
        assert not any("96" in r or "strong fit" in r or "must-have" in r for r in said.said)
    summed = entry(job(days=1), brief({**fit(96), "summary": "Platform work lines up. Kubernetes isn't shown."}))
    assert advise(cfg, summed, history).said == ["Platform work lines up", "posted yesterday, so it's read early"]
    bare = entry(job(days=1), fit(96))  # nothing kept to say why: the call stands, with no line for it
    said = advise(cfg, bare, history)
    assert said.action == "queue" and said.said == ["posted yesterday, so it's read early"]
    assert verdict(bare, history, said)["text"] == "Queue it: posted yesterday, so it's read early."
    assert verdict(entry(job(), fit(96)), history, advise(cfg, entry(job(), fit(96)), history))["text"] == "Queue it."
    store.close()


def test_a_score_that_comes_in_changes_the_cards_advice_and_bottom_line(watchlist, web):
    """A card drawn before its job was scored said "Score it first: the posted pay ..."; the score (40, from Read
    posting or Score) then swapped the rings but left that line, so the card read Weak fit over a "Score it first".
    The page asks /api/advice for the card's lines again when a score comes in."""
    (watchlist.parent / "cv.md").write_text("Python, LLMs, RAG")
    cfg_with(watchlist, "pay: {target: 100000, floor: 90000}\nresume: cv.md\n")
    app = App(watchlist)
    app.post_fetch({})
    paid = next(j for j in app.get_digest({})["jobs"] if j["salary_max"])
    key = paid["key"]
    assert paid["advice"]["action"] == "score" and paid["verdict"]["call"] == "score"  # unscored: pay is all there is
    assert paid["verdict"]["text"].startswith("Score it first (")  # the resume is set: it points at the way to score
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    store.save_score(key, resume_id(cfg.resume, cfg.prompts), fit(40, 7, 10) | {"gaps": [], "summary": ""})
    store.close()
    now = app.post_advice({"keys": [key, "no:such:key"]})["advice"]
    assert list(now) == [key]
    assert now[key]["advice"] is None  # pay alone is no reason under a fit of 60
    assert now[key]["verdict"] == {"call": "skip", "text": "Skip it: not a close match."}
    store = Store(cfg.state)
    store.set_status([key], "applied")
    store.close()
    assert app.post_advice({"keys": [key]})["advice"][key] == {"advice": None, "verdict": None, "why_points": None,
                                                               "apply_limit": None}


def test_a_stale_score_advises_like_any_score(watchlist):
    """A score made under an older resume still decides the suggestion and the bottom line (its ring says stale)."""
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    stale = {**fit(82), "stale": True, "stale_why": "older_resume"}
    said = advise(cfg, entry(job(low=190000, high=260000, days=1), stale), History(store))
    assert said.action == "queue" and "strong_fit" in said.codes
    assert verdict(entry(job(), {**fit(45), "stale": True}), History(store), None)["call"] == "skip"
    store.close()


def test_the_cli_explains_one_jobs_card(watchlist, capsys):
    cfg = cfg_with(watchlist, BIG_PAY)
    store = Store(cfg.state)
    j = abroad()
    store.sync(j.source, j.company, [j])
    key = j.key
    store.close()
    cli.main(["-c", str(watchlist), "advice", key])
    out = capsys.readouterr().out
    assert "fit:     not scored" in out and "verdict: Skip it: on-site in Austin, Texas;" in out
    # the verdict says the place reason, so the Why bullets only add what it left out (the pay)
    assert "+ The posted pay goes up to $170K" in out and out.count("on-site in Austin") == 1
    cli.main(["-c", str(watchlist), "advice", key, "--format", "json"])
    row = json.loads(capsys.readouterr().out)[0]
    assert row["key"] == key and row["fit"] is None and row["places"][0] == "Austin, Texas (Remote)"
    with pytest.raises(SystemExit):
        cli.main(["-c", str(watchlist), "advice", "nope"])


def test_a_nearby_office_job_on_site_elsewhere_says_why_it_shows_and_to_ask_first(watchlist):
    """A job at a company with an office near you passes the place rules wherever it's posted. When it's on-site
    somewhere else it isn't a plain green Queue: one line says why it shows, and the bottom line says to ask first."""
    cfg = cfg_with(watchlist, BIG_PAY)
    cfg.filters.nearby_offices = cfg.filters.known_offices = ["Initech"]  # known: the ask has no doubt in it
    store = Store(cfg.state)
    history = History(store)
    hybrid = abroad(["Austin, Texas"], remote=None, description="Hybrid, 3 days a week.", company="Initech")
    e = entry(hybrid, fit(85))
    said = advise(cfg, e, history)
    assert (said.action, said.codes) == ("ask", ["place_office"])
    assert said.reasons == ["Initech has an office near Denver; role is on-site Austin, Texas: ask if the Denver "
                            "office is an option"]
    assert said.line.startswith("Ask first: Initech has an office near Denver;")
    assert verdict(e, history, said) == {
        "call": "stretch", "text": "Queue it, ask first: Initech has an office near Denver; role is on-site Austin, "
                                   "Texas: ask if the Denver office is an option.",
        "link": {"city": "Denver", "url": "https://www.linkedin.com/jobs/search/?keywords=Initech&location=Denver"}}
    poor = entry(hybrid, fit(40))  # a poor match is skipped for that, as before
    assert verdict(poor, history, advise(cfg, poor, history))["text"] == "Skip it: not a close match."
    # in one of your places, or at a company without a nearby office elsewhere: nothing to ask
    here = abroad(["Denver, Colorado"], remote=None, description="Python.", company="Initech")
    assert advise(cfg, entry(here, fit(85)), history).action == "queue"
    other = abroad(["Austin, Texas"], remote=None, description="Python.", company="Umbrella")
    assert advise(cfg, entry(other, fit(85)), history).codes == ["place"]
    store.close()


def card(cfg, e, history):
    """What the page gets for one card: {"advice", "verdict", "why_points"}."""
    return App._advice(cfg, e, history, {})


def bullets(c, shown="beside"):
    return [(p["sign"], p["text"]) for p in c["why_points"][shown]]


def test_the_why_row_leads_with_the_fit_and_pay_follows_it(watchlist):
    """A strong fit whose bottom line is about the place showed one Why line, "In its favor: the posted pay ...", as if
    pay were the reason to apply: the fit's own reasons were behind it and never drawn."""
    cfg = cfg_with(watchlist, BIG_PAY)
    store = Store(cfg.state)
    j = abroad()
    j.salary_max = 200000
    c = card(cfg, entry(j, {**fit(98, 7, 7), "strengths": ["Python services", "Kafka"]}), History(store))
    assert "the place is the stretch" in c["verdict"]["text"]
    assert bullets(c) == [("favor", "Resume shows Python services"), ("favor", "Resume shows Kafka"),
                          ("favor", "The posted pay goes up to $200K, above your $150K–$170K target")]
    store.close()


def test_the_why_row_never_repeats_what_the_bottom_line_says(watchlist):
    """The bottom line carries the call and its reason; the Why row's bullets beside it are what it left out (all of
    them "alone", for a card without the line)."""
    cfg = cfg_with(watchlist)
    store = Store(cfg.state)
    long_ago = (date.today() - timedelta(days=60)).isoformat()
    for n in (1, 2):
        rejected_after_a_screen(store, "Globex", f"Engineer {n}", long_ago)
    history = History(store)
    pay = "the posted pay goes up to $390K, above your $170K–$240K target"
    turned = "Globex turned you down after a call 2 times in the past 6 months"

    high = ("favor", "T" + pay[1:])
    line = "Python and RAG line up with the resume"

    # held off: the bottom line says why, so the Why row keeps only what speaks for the job anyway
    e = entry(job(low=300000, high=390000), {**fit(85), "summary": f"{line}."})
    c = card(cfg, e, history)
    assert c["verdict"]["text"].startswith(f"Hold off: {turned};")
    assert c["advice"]["reasons"] == [turned] and c["advice"]["though"][0] == pay  # the full advice is kept
    assert c["advice"]["line"].startswith(f"Hold off: {turned} (though {pay}")
    assert bullets(c) == [("favor", line), high]
    assert bullets(c, "alone") == [("ask", turned), ("favor", line), high]  # a card without the line

    # never scored, pay the only fact: "Score it first: <the pay>" says all of it, nothing is left for the Why row
    c = card(cfg, entry(job(n=2, company="Initech", low=300000, high=390000)), history)
    assert c["verdict"]["text"] == f"Score it first: {pay}."
    assert bullets(c) == [] and bullets(c, "alone") == [("score", high[1])]

    # the score kept nothing to say: pay is all there is
    c = card(cfg, entry(job(n=3, company="Umbrella", low=300000, high=390000), fit(70)), history)
    assert c["verdict"]["text"] == "Queue it, but it's a stretch: check the gaps first."
    assert bullets(c) == [high]

    # pay in the bottom line: the Why row has the fit and the contact
    c = card(cfg, entry(job(n=4, company="Hooli", low=300000, high=390000, days=1),
                        {**fit(88, 4, 4), "summary": f"{line}."}, [{"name": "Pat Lee"}]), history)
    assert c["verdict"]["text"] == f"Queue it: {pay}."
    assert [t for _, t in bullets(c)][:2] == [line, "You know Pat Lee there: ask for a referral first"]

    # the bottom line gives the summary: the Why row doesn't give it again
    c = card(cfg, entry(job(n=5, company="Vandelay"), {**fit(88, 4, 4), "summary": "Python lines up. Go doesn't."}),
             history)
    assert c["verdict"]["text"] == "Queue it: Python lines up." and bullets(c) == []
    store.close()


def test_the_ask_says_unconfirmed_when_few_tech_jobs_were_seen_at_the_nearby_office(watchlist):
    """A company counted as having an office near you from one alert, or from nothing, isn't known to hire tech
    there: the ask says so until two tech jobs were seen in your places, or you list it in known_offices."""
    cfg = cfg_with(watchlist, BIG_PAY)
    cfg.filters.nearby_offices = ["Initech"]
    store = Store(cfg.state)
    hybrid = abroad(["Austin, Texas"], remote=None, description="Hybrid, 3 days a week.", company="Initech")
    ask = "Initech has an office near Denver; role is on-site Austin, Texas: ask if the Denver office is an option"

    def reason():
        return advise(cfg, entry(hybrid, fit(85)), History(store)).reasons

    assert reason() == [f"{ask} (unconfirmed: no tech job seen there)"]
    seen = [Job("lever", "initech", str(n), title, f"https://example.com/i{n}", company_name="Initech",
                locations=["Denver, CO"]) for n, title in enumerate(("Security Engineer", "Account Executive"))]
    store.sync("lever", "initech", seen)  # a tech job and field sales: one tech job
    assert reason() == [f"{ask} (unconfirmed: one tech job seen there)"]
    store.sync("lever", "initech", [*seen, Job("lever", "initech", "9", "Machine Learning Engineer",
                                               "https://example.com/i9", company_name="Initech",
                                               locations=["Denver, CO"])])
    assert reason() == [ask]  # two tech jobs seen in your places
    cfg.filters.nearby_offices = cfg.filters.known_offices = ["Umbrella"]
    other = abroad(["Austin, Texas"], remote=None, description="Hybrid, 3 days a week.", company="Umbrella")
    assert advise(cfg, entry(other, fit(85)), History(store)).reasons[0].endswith("is an option")  # known: no doubt
    store.close()


def test_a_skipped_job_gets_no_queue_it_however_it_is_judged(watchlist):
    """The card under a company's "Closed (1)": an on-site admin role from a whole-board read, skipped from the page,
    unscored, no text, and a bottom line that said "Queue it, but it's a stretch". Skipped is decided: no advice."""
    cfg = cfg_with(watchlist, BIG_PAY)
    store = Store(cfg.state)
    history = History(store)
    for status in ("skipped", "applied", "rejected"):
        e = entry(abroad(), fit(85), status=status)
        assert verdict(e, history, advise(cfg, e, history)) is None
        assert App._advice(cfg, e, history, {}) == {"advice": None, "verdict": None, "why_points": None,
                                                    "apply_limit": None}
    j = abroad()
    store.sync(j.source, j.company, [j])
    store.set_status([j.key], "skipped")
    shown = explain(cfg, store, j.key)
    assert (shown["why"], shown["verdict"]) == ([], None)
    store.close()


def test_an_unscored_job_on_site_elsewhere_says_skip_unless_someone_there_speaks_for_it(watchlist):
    cfg = cfg_with(watchlist, BIG_PAY)
    store = Store(cfg.state)
    history = History(store)
    alone = entry(abroad(), None)
    assert verdict(alone, history, advise(cfg, alone, history)) == {
        "call": "skip", "text": "Skip it: on-site in Austin, Texas; Chicago, Illinois; Portland, Oregon and 1 more, "
                                "not Denver or remote."}
    known = entry(abroad(), None, [{"name": "Pat Lee"}])  # someone to ask: still the person's call, a stretch
    assert verdict(known, history, advise(cfg, known, history))["call"] == "stretch"
    store.close()


# A remote-tagged posting whose text ties it to offices (the wording's shape only; the firm and places are made up)
TIED = ("Initech is looking for a Security Operations Engineer to join our team in our Boulder, Tempe or Madison "
        "offices.\n\nThis position offers the flexibility to be fully remote while working within reasonable "
        "commuting distance from any of our offices.\n\nYou will run detections and automate response.")


def test_a_remote_tag_the_text_ties_to_offices_says_ask_first_never_a_plain_apply(watchlist):
    """The card: "Remote" from an alert, fit 90, "Apply: a strong fit (90/100)", while the posting says remote only
    within commuting distance of its offices, none near the person."""
    cfg = cfg_with(watchlist, BIG_PAY)
    store = Store(cfg.state)
    history = History(store)
    tied = abroad(["Remote"], remote=True, description=TIED, company="Initech")
    e = entry(tied, fit(90, 4, 4), status="queued")
    said = advise(cfg, e, history)
    assert (said.action, said.codes) == ("ask", ["place_tied"])
    note = "tagged remote, but its text ties it to offices in Boulder, Tempe or Madison: confirm Denver works first"
    assert said.reasons == [note]
    assert verdict(e, history, said) == {
        "call": "stretch", "text": f"Apply, ask first: {note}. The score is about skills, not the place."}
    # the text naming one of your places (an office may be yours), or a plain remote posting: no flag
    near = abroad(["Remote"], remote=True, description=TIED.replace("Madison", "Denver"), company="Initech")
    plain = abroad(["Remote"], remote=True, description="Fully remote. We have offices in Boulder and Tempe.")
    for j in (near, plain):
        assert "place_tied" not in (advise(cfg, entry(j, fit(90, 4, 4)), history).codes)
    store.close()
