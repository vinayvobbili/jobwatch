"""The Comps tab: open applications side by side with what recruiters said about pay; `jobwatch comp` and `comps`, the
set_comp and get_comps tools, and the page's API. No network: the jobs are made-up and added by hand."""

import asyncio
import json
from datetime import date, timedelta

import pytest

from jobwatch import cardfields, cli, comps, config
from jobwatch.score import resume_id
from jobwatch.store import Store
from jobwatch.web import ApiError, App


@pytest.fixture
def tracked(watchlist, tmp_path):
    """Three open applications (Acme interviewing, Globex screening, Initech at an offer), one only applied
    (Hooli), one rejected (Umbrella); Acme and Globex post a pay range, Acme and Initech have a fit score."""
    resume = tmp_path / "cv.md"
    resume.write_text("# Jane Doe")
    watchlist.write_text(watchlist.read_text() + f"resume: {resume}\n")
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    for company, title, status in [("Acme", "Platform Engineer", "interviewing"), ("Globex", "Data Lead", "screening"),
                                   ("Initech", "ML Engineer", "offer"), ("Hooli", "SRE", "applied"),
                                   ("Umbrella", "Architect", "rejected")]:
        store.add(company, title, status=status, applied="2026-10-01", location="Remote")
    for key, low, high in [("manual:acme:platform-engineer", 170000, 210000),
                           ("manual:globex:data-lead", 160000, 190000)]:
        job, _ = store.find(key)
        job.salary_min, job.salary_max = low, high
        store.update(job)
    rid = resume_id(cfg.resume, cfg.prompts)
    store.save_score("manual:acme:platform-engineer", rid, {"score": 84, "must_haves_met": 5, "must_haves_total": 6,
                                                            "gaps": ["Rust", "Kafka", "Go", "Terraform"]})
    store.save_score("manual:initech:ml-engineer", rid, {"score": 61, "must_haves_met": 3, "must_haves_total": 6})
    store.close()
    return watchlist


def test_amounts_are_read_as_dollars():
    assert comps.amount("165-195K") == (165000, 195000)
    assert comps.amount("$165K - $215K") == (165000, 215000)
    assert comps.amount("$150,000 to $180,000") == (150000, 180000)
    assert comps.amount("195K most likely their max") == (195000, 195000)
    assert comps.amount("2 offers, 190K") == (190000, 190000)
    assert comps.amount("1.2M") == (1_200_000, 1_200_000)


def test_what_isnt_pay_is_not_read():
    assert [comps.amount(t) for t in ("10% target", "3-4 rounds", "5", "", None)] == [None] * 5


def test_store_sets_keeps_the_rest_clears_and_forgets(tmp_path):
    store = Store(tmp_path / "s.db")
    job = store.add("Acme", "Engineer", status="screening")
    assert store.comp(job.key) is None
    store.set_comp("acme", base=" 165-195K ", bonus="10%")
    store.set_comp(job.key, note="195K likely their max")  # the rest stays
    kept = store.comp(job.key)
    assert (kept["base"], kept["bonus"], kept["note"], kept["equity"]) == ("165-195K", "10%", "195K likely their max",
                                                                         None)
    store.set_comp(job.key, bonus="")  # cleared
    assert store.comp(job.key)["bonus"] is None and list(store.comps()) == [job.key]
    store.set_comp(job.key, base="", note="")  # nothing left: forgotten
    assert store.comp(job.key) is None and store.comps() == {}
    with pytest.raises(ValueError, match="unknown compensation field"):
        store.set_comp(job.key, salary="1")
    with pytest.raises(KeyError, match="no job matches"):
        store.set_comp("nobody", base="1")
    store.close()


def test_view_lists_live_stages_best_value_first(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("manual:acme:platform-engineer", base="165-195K", asked="210-230K", note="max is 195K")
    store.set_comp("manual:globex:data-lead", base="150-190K", offered="180K")
    v = comps.view(cfg, store)
    assert v["today"] == date.today().isoformat()  # what the page counts "3 days ago" from
    # by what each is worth if offered (the suggestion's order), not by how far along it is: Initech is at an offer
    # and still last
    assert [o["company"] for o in v["opportunities"]] == ["Acme", "Globex", "Initech"]
    assert [o["company"] for o in v["opportunities"]] == [r["company"] for r in v["suggestion"]["ranking"]]
    acme = v["opportunities"][0]
    assert acme["pay"] == "$170K–$210K" and acme["places"] == ["Remote"] and acme["base_max"] == 195000
    assert acme["comp"]["asked"] == "210-230K" and acme["asked_max"] == 230000 and acme["offered_max"] is None
    assert acme["fit"] == {"score": 84, "met": 5, "total": 6, "gaps": ["Rust", "Kafka", "Go"], "stale": False}
    assert v["opportunities"][2]["fit"]["met"] == 3 and v["opportunities"][1]["fit"] is None
    assert v["best"] == {"pay": ["manual:acme:platform-engineer"], "base": ["manual:acme:platform-engineer"],
                         "offered": [], "total": ["manual:acme:platform-engineer"],
                         "fit": ["manual:acme:platform-engineer"]}  # one offer isn't a comparison
    store.close()


def test_applied_on_request_and_named_jobs(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    more = comps.view(cfg, store, (*comps.LIVE, "applied"))
    assert [o["company"] for o in more["opportunities"]] == ["Acme", "Globex", "Initech", "Hooli"]
    named = comps.view(cfg, store, keys=["hooli", "umbrella"])  # whatever the stage
    assert [o["status"] for o in named["opportunities"]] == ["applied", "rejected"]
    with pytest.raises(ValueError, match="can only compare open application stages"):
        comps.view(cfg, store, ("rejected",))
    store.close()


def test_a_tie_marks_neither_and_no_pay_marks_nothing(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("acme", offered="190K")
    store.set_comp("globex", offered="$190,000")
    store.set_comp("initech", offered="150K")
    assert sorted(comps.view(cfg, store)["best"]["offered"]) == ["manual:acme:platform-engineer",
                                                                 "manual:globex:data-lead"]
    store.set_comp("initech", offered="190K")
    assert comps.view(cfg, store)["best"]["offered"] == []  # all the same: nothing stands out
    store.close()


def test_text_marks_the_highest_in_a_row(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("acme", base="165-195K", note="max is 195K")
    store.set_comp("globex", base="150-190K")
    out = comps.text(comps.view(cfg, store))
    assert "Acme: Platform Engineer\n" in out and "    stage: interviewing" in out \
        and "  base (per year): $165K–$195K *\n" in out
    assert "  base (per year): $150K–$190K\n" in out and "  posted pay: $170K–$210K *" in out
    assert "  note: max is 195K" in out
    assert "gaps: Rust; Kafka; Go" in out and out.endswith("* highest in its row")
    assert comps.text({"stages": ["offer"], "opportunities": [], "best": {}}).startswith("Nothing to compare")
    store.close()


def block(out: str, head: str) -> str:
    """One company's block of `jobwatch comps`, from its heading to the blank line."""
    return out[out.index(head):].split("\n\n")[0]


def pay_block(text: str) -> list[str]:
    """The lines of a block that break the pay down by the year."""
    labels = ("base (per year)", "bonus (per year)", "equity (per year)", "one-time sign-on", "total a year",
              "first year")
    return [line for line in text.splitlines() if line.strip().startswith(labels)]


def test_cli_prints_the_pay_by_the_year_part_by_part(tracked, capsys):
    c = ["-c", str(tracked)]
    cli.main([*c, "comp", "initech", "--base", "180K", "--bonus", "7% target paid twice a year",
              "--equity", "1000 ISO at 10 strike + 2000 RSU; secondary 20/share", "--signon", "15K"])
    cli.main([*c, "comp", "globex", "--base", "165-195K", "--bonus", "10%", "--equity", "4000 RSU"])
    cli.main([*c, "comp", "acme", "--base", "170K", "--equity", "some RSUs"])
    capsys.readouterr()
    cli.main([*c, "comps"])
    out = capsys.readouterr().out
    assert pay_block(block(out, "Initech: ML Engineer\n")) == [
        "  base (per year): $180K",
        "  bonus (per year): $12.6K (7% target)",
        "  equity (per year): about $12.5K a year (1,000 ISO x $10 spread + 2,000 RSU x $20 = $50K over 4 years "
        "(4-year vesting assumed, no cliff counted)) (public or private? not kept: counted as cash)",
        "  one-time sign-on: $15K (not in the yearly total)",
        "  total a year: $205.1K (base + bonus + equity)",
        "  first year: $220.1K (total a year + sign-on)"]
    assert pay_block(block(out, "Globex: Data Lead\n")) == [  # the highest in a row is starred
        "  base (per year): $165K–$195K *",
        "  bonus (per year): $16.5K–$19.5K (10% of base)",
        "  equity (per year): not valued (no share price)",
        "  one-time sign-on: not given",
        "  total a year: $181.5K–$214.5K (base + bonus; equity not valued (no share price)) *"]
    assert pay_block(block(out, "Acme: Platform Engineer\n")) == [
        "  base (per year): $170K",
        "  bonus (per year): not given",
        "  equity (per year): not valued (no amount to read)",
        "  one-time sign-on: not given",
        "  total a year: $170K (base; equity not valued (no amount to read))"]
    assert pay_block(block(out, "Initech: ML Engineer\n")) and "equity (per year): 0" not in out
    # what was typed is kept as typed
    cli.main([*c, "comps", "--format", "json", "initech"])
    [row] = json.loads(capsys.readouterr().out)["opportunities"]
    assert row["comp"]["equity"] == "1000 ISO at 10 strike + 2000 RSU; secondary 20/share"
    assert row["pay_year"]["total"]["mid"] == 205100 and row["pay_year"]["equity"]["annual"] == 12500


def test_cli_sets_clears_and_compares(tracked, capsys):
    c = ["-c", str(tracked)]
    cli.main([*c, "comp", "acme", "--base", "165-195K", "--bonus", "10%", "--asked", "210-230K"])
    assert capsys.readouterr().out == "manual:acme:platform-engineer: base 165-195K; bonus 10%; asked 210-230K\n"
    cli.main([*c, "comp", "acme", "--bonus", "", "--note", "max is 195K"])
    assert "base 165-195K; asked 210-230K; note max is 195K" in capsys.readouterr().out
    cli.main([*c, "comps"])
    out = capsys.readouterr().out
    blocks = [out.index(head) for head in ("\nAcme: Platform Engineer\n", "\nGlobex: Data Lead\n",
                                           "\nInitech: ML Engineer\n")]
    assert blocks == sorted(blocks) and "Hooli" not in out and out.startswith("Suggestion (pay vs the best of these")
    cli.main([*c, "comps", "--applied"])
    assert "Hooli: SRE\n" in capsys.readouterr().out
    cli.main([*c, "comps", "--format", "json", "hooli"])
    assert [o["company"] for o in json.loads(capsys.readouterr().out)["opportunities"]] == ["Hooli"]
    cli.main([*c, "comp", "acme", "--clear"])
    assert "no compensation kept" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="no job matches"):
        cli.main([*c, "comp", "nobody", "--base", "1"])


def test_the_page_api_reads_and_saves(tracked):
    app = App(tracked)
    assert app.post_comp({"key": "globex", "base": "150-190K", "note": "  "}) == {"key": "manual:globex:data-lead"}
    d = app.get_comps({})
    assert d["stages"] == ["screening", "interviewing", "offer"]
    assert {o["company"]: o["comp"]["base"] for o in d["opportunities"]}["Globex"] == "150-190K"
    assert len(app.get_comps({"stages": ["applied,offer"]})["opportunities"]) == 2
    with pytest.raises(ApiError, match="can only compare"):
        app.get_comps({"stages": ["rejected"]})
    with pytest.raises(KeyError):
        app.post_comp({"key": "nobody", "base": "1"})


def test_set_and_get_comps_tools(tracked, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    ToolError = pytest.importorskip("mcp.server.mcpserver.exceptions").ToolError
    monkeypatch.setenv("JOBWATCH_CONFIG", str(tracked))
    got = mcp.set_comp("globex", base="150-190K", note="flexible")
    assert got["company"] == "Globex" and got["comp"]["base"] == "150-190K"
    mcp.set_comp("globex", note="")
    v = mcp.get_comps()
    assert [o["company"] for o in v["opportunities"]] == ["Acme", "Globex", "Initech"]
    assert v["opportunities"][1]["comp"] == {"base": "150-190K"}  # only what was typed: the cleared note is gone
    assert len(mcp.get_comps(stages=["applied"])["opportunities"]) == 1
    assert [o["company"] for o in mcp.get_comps(keys=["umbrella"])["opportunities"]] == ["Umbrella"]
    with pytest.raises(ToolError, match="no job matches"):
        mcp.set_comp("nobody", base="1")
    with pytest.raises(ToolError, match="no job matches"):
        mcp.get_comps(keys=["nobody"])
    assert {"get_comps", "set_comp"} <= {t.name for t in asyncio.run(mcp.server.list_tools())}


def test_a_typed_in_glassdoor_figure_comes_with_its_search_link(tracked, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(tracked))
    mcp.set_comp("globex", glassdoor="150-190K")
    rows = {o["company"]: o for o in mcp.get_comps()["opportunities"]}
    assert rows["Globex"]["glassdoor_url"].startswith("https://www.glassdoor.com/Search/results.htm?keyword=Globex%20")
    assert "glassdoor_url" not in rows["Acme"]  # nothing typed in: nothing to check


# -- what get_comps tells a model: each fact the records hold, and each they don't, said plainly (no inventing)

def test_an_offer_says_its_deadline_and_negotiation_steps_are_not_recorded(tracked, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(tracked))
    store = Store(config.load(tracked).state)
    store.track("manual:initech:ml-engineer", next_step="Decide on the offer", follow_up="+3")
    store.close()
    mcp.set_comp("initech", base="180K", asked="190K", offered="180K", signon="15K", note="Their usual band")
    rows = {o["company"]: o for o in mcp.get_comps()["opportunities"]}
    offer, acme = rows["Initech"], rows["Acme"]
    assert offer["next_date"].endswith(": the person's own follow-up reminder, not a deadline the company set")
    assert offer["negotiation"] == (  # in no order, so an ask isn't read as a counter-offer
        "kept: an offer of 180K and the person's ask of 190K, undated and in no order; nothing else is. When each was "
        "said, which came first (so whether an ask was a counter-offer), whether either side moved or replied, and "
        "whether the negotiation is still open are not recorded")
    assert acme["negotiation"] == "nothing recorded: no ask, offer or counter-offer"
    assert {"the offer's deadline", "bonus", "equity", "when the comp note was said"} <= set(offer["not_recorded"])
    assert "the offer's deadline" not in acme["not_recorded"]  # only an offer has one to miss
    assert "when they will decide or make an offer" in acme["not_recorded"]
    assert offer["pay_year"]["signon"] == "$15K, once" and offer["pay_year"]["bonus"] == comps.UNKNOWN_PART
    assert offer["pay_year"]["total_a_year"] == (  # unknown, never none, and never a ceiling
        "$180K (base; bonus, equity not recorded; so the whole total is not known, and may be higher)")
    assert offer["pay_year"]["base"] == "$180K (the offer)" and acme["posted_pay"] == "$170K–$210K"
    assert acme["pay_year"]["base"] == "$170K–$210K (the posted pay stands in: nothing was told)"
    v = mcp.get_comps()
    assert "no offer deadline" in v["not_kept"]
    unsure = ("at Initech bonus and equity are not recorded (unknown, not zero), so the real gap is not known; the "
              "sign-on is in neither total: at Initech $15K once")
    assert v["versus_offer"] == [  # worked out, the paying side named first, so no answer redoes (or flips) the sums,
        # with what the sum can't count (a posted base, unknown parts, the sign-ons) so no answer counts them as none
        "On recorded pay alone, Acme pays from $10K less to $30K more a year than the Initech offer (total a year "
        "$170K–$210K against $180K); at Acme the base is the posted pay: no base was told; at Acme bonus and equity "
        f"are not recorded (unknown, not zero); {unsure}, at Acme not recorded (unknown, not zero)",
        "On recorded pay alone, Globex pays from $20K less to $10K more a year than the Initech offer (total a year "
        "$160K–$190K against $180K); at Globex the base is the posted pay: no base was told; at Globex bonus and "
        f"equity are not recorded (unknown, not zero); {unsure}, at Globex not recorded (unknown, not zero)"]
    mcp.set_comp("acme", base="150K", bonus="10%", equity="$40K RSUs over 4 years")
    mcp.set_comp("initech", bonus="5%", equity="$20K RSUs over 4 years")  # every part known: a plain gap
    assert [x for x in mcp.get_comps()["versus_offer"] if x.startswith("Acme")] == [
        "Acme pays $19K less a year than the Initech offer (total a year $175K against $194K); the sign-on is in "
        "neither total: at Initech $15K once, at Acme not recorded (unknown, not zero)"]


def test_rounds_are_counted_out_and_an_unknown_count_is_said(tracked, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(tracked))
    store = Store(config.load(tracked).state)
    ahead = date.fromordinal(date.today().toordinal() + 3).isoformat()
    for key in ("manual:acme:platform-engineer", "manual:globex:data-lead"):
        store.add_round(key, kind="recruiter_screen", state="done", day="2026-10-05")
        store.add_round(key, kind="panel", day=ahead, time="10:00", final="acme" in key)
    store.close()
    rows = {o["company"]: o for o in mcp.get_comps()["opportunities"]}
    assert rows["Acme"]["rounds"] == (f"1 round done; next: Panel / onsite loop on {ahead} 10:00, flagged the final "
                                      "round; 2 rounds in all, 1 still to come; when they decide after the final "
                                      "round is not recorded")
    assert rows["Globex"]["rounds"].endswith("how many rounds are left is not recorded: none is flagged final")
    assert rows["Initech"]["rounds"] == "no interview rounds recorded"


def test_company_facts_are_only_those_kept_and_the_rest_named_missing(tracked, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(tracked))
    mcp.set_company_health("acme", listing="private", stage="Series A, $20M, 2025", layoffs="none")
    rows = {o["company"]: o for o in mcp.get_comps()["opportunities"]}
    acme = rows["Acme"]["health"]
    assert (acme["stage"], acme["layoffs"]) == ("Series A, $20M, 2025", "none") and "revenue" not in acme
    assert {"revenue", "headcount trend", "employee rating"} <= set(acme["not_recorded"])
    nothing = "nothing recorded about this company: no funding, headcount, layoffs, rating or kind kept"
    assert rows["Globex"]["health"] == nothing
    assert mcp.get_company("globex")["health"] == nothing  # get_company says the same
    assert mcp.get_company("acme")["health"]["stage"] == "Series A, $20M, 2025"
    assert mcp.get_comps()["health_versus_offer"][0].startswith(  # nothing kept for the offer's company, said so
        "Acme against Initech (the offer): no fact kept for both. Only Acme has public or private, stage")
    mcp.set_company_health("initech", listing="private", layoffs="none", rating="4.1")
    assert mcp.get_comps()["health_versus_offer"] == [  # fact by fact, so no answer compares on one side's fact
        "Acme against Initech (the offer): the same at both: listing private; layoffs none. Only Acme has stage and "
        "last round. Only Initech has employee rating. Nothing about size, runway, burn, profit, track record or "
        "growth beyond these is kept, and a funding stage or amount raised doesn't tell them",
        "Globex against Initech (the offer): no fact kept for both. Only Initech has public or private, layoffs, "
        "employee rating. Nothing about size, runway, burn, profit, track record or growth beyond these is kept, and a "
        "funding stage or amount raised doesn't tell them"]
    assert acme["not_recorded"][-1] == (  # said where the stage is: what answers read into one
        "size, runway and track record: a funding stage or amount raised doesn't tell them")
    mcp.set_company_health("acme", rating="3.5")  # the differences, then the ties apart, so none is summed up wrong
    assert mcp.get_comps()["health_versus_offer"][0].startswith(
        "Acme against Initech (the offer): they differ on rating 3.5 against 4.1. The same at both: listing private; "
        "layoffs none. Only Acme has stage and last round. Nothing about")


# -- company health, the company-only columns and the suggestion

def test_health_is_kept_per_company_whatever_its_spelling(tmp_path):
    store = Store(tmp_path / "s.db")
    assert store.health("Acme") is None
    store.set_health("Acme, Inc.", listing="Private", stage="Series B, $50M, 2025", layoffs="none")
    kept = store.health("acme")
    assert (kept["name"], kept["listing"], kept["layoffs"], kept["as_of"]) == ("Acme, Inc.", "private", "none",
                                                                               date.today().isoformat())
    store.set_health("ACME", rating="4.1", as_of="2026-01-05")  # the rest stays; the day as given
    kept = store.health("Acme")
    assert (kept["stage"], kept["rating"], kept["as_of"]) == ("Series B, $50M, 2025", "4.1", "2026-01-05")
    store.set_health("acme", layoffs="")  # one cleared
    assert store.health("acme")["layoffs"] is None and list(store.healths()) == ["acme"]
    for field in ("listing", "stage", "rating"):
        store.set_health("acme", **{field: ""})
    assert store.health("acme") is None  # only the day was left: forgotten
    with pytest.raises(ValueError, match="listing must be"):
        store.set_health("acme", listing="startup")
    with pytest.raises(ValueError, match="unknown company health field"):
        store.set_health("acme", mood="good")
    with pytest.raises(ValueError, match="needs a company name"):
        store.set_health("  ", risk="x")
    store.close()


def test_health_older_than_ninety_days_is_stale():
    fresh = {"as_of": "2026-10-20"}
    assert comps.aged(fresh, date(2026, 10, 24)) == {**fresh, "age_days": 4, "stale": False}
    assert comps.aged(fresh, date(2027, 1, 18))["stale"] is False  # 90 days exactly isn't over
    assert comps.aged(fresh, date(2027, 1, 25)) == {**fresh, "age_days": 97, "stale": True}
    assert comps.aged({"as_of": None}, date(2026, 10, 24))["stale"] is True  # no day: can't be trusted
    assert comps.aged(None) is None


def test_a_company_with_no_job_is_a_column_of_its_own(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_health("Hooli", listing="public", rating="3.9", as_of="2020-01-01")
    store.set_health("Wayne Enterprises", listing="private", stage="Series A")  # no job here at all
    v = comps.view(cfg, store, keys=["acme"], companies=["Wayne Enterprises, Inc.", "Hooli"])
    assert [(o["kind"], o["company"]) for o in v["opportunities"]] == [
        ("job", "Acme"), ("company", "Wayne Enterprises"), ("company", "Hooli")]
    wayne, hooli = v["opportunities"][1:]
    assert wayne["health"]["stage"] == "Series A" and wayne["health"]["stale"] is False and wayne["status"] == ""
    assert hooli["health"]["stale"] is True and hooli["health"]["listing"] == "public"
    assert [r["company"] for r in v["suggestion"]["ranking"]] == ["Acme"]  # only jobs are ranked
    ids = {c["id"]: c for c in v["choices"]}
    assert ids["manual:acme:platform-engineer"]["kind"] == "job" and "manual:umbrella:architect" not in ids
    assert ids["Wayne Enterprises"]["label"] == "Wayne Enterprises (company only)"  # not listed twice if it has a job
    assert "Hooli" not in ids  # it has a job (applied), so the job is the choice
    assert "Wayne Enterprises [company only]" in comps.text(v) and "company: private / Series A" in comps.text(v)
    store.close()


def test_a_private_companys_equity_is_paper_kept_out_of_the_cash_it_is_compared_on(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("acme", base="120K", bonus="20K")  # public: all cash
    store.set_comp("globex", base="120K", equity="160K RSUs over 4 years")  # private: 40K a year, on paper
    store.set_comp("initech", base="120K", equity="30K a year")  # nobody said public or private
    store.set_health("Acme", listing="public")
    store.set_health("Globex", listing="private")
    v = comps.view(cfg, store)
    year = {o["company"]: o["pay_year"] for o in v["opportunities"]}
    assert (year["Globex"]["total"]["name"], year["Globex"]["total"]["high"]) == ("cash a year", 120000)
    assert year["Globex"]["with_paper"]["high"] == 160000 and year["Globex"]["equity"]["paper"] is True
    assert year["Acme"]["total"]["name"] == "total a year" and year["Acme"]["with_paper"] is None
    # unknown: counted as before, never guessed, and asked
    assert (year["Initech"]["total"]["high"], year["Initech"]["ask_listing"]) == (150000, True)
    # the paper never wins a comparison: the highest total is Initech's 150K, then Acme's 140K, not Globex's 160K
    assert v["best"]["total"] == ["manual:initech:ml-engineer"]
    globex = next(r for r in comps.for_tool(v, {})["opportunities"] if r["company"] == "Globex")["pay_year"]
    assert "total_a_year" not in globex and globex["cash_a_year"].startswith("$120K")
    assert globex["with_paper_equity"].startswith("$160K")
    # the offer (Initech) against Globex: on cash, the paper beside it
    assert any("Globex pays $30K less a year" in line and "$160K with paper equity" in line
               for line in comps.for_tool(v, {})["versus_offer"])
    lines = cardfields.pay_lines(store.comp("manual:globex:data-lead"), None, "private")
    assert [(x["label"], x["text"], x["bold"]) for x in lines if x["key"] in ("total", "equity", "paper")] == [
        ("Cash a year", "$120K", True), ("Paper equity a year", "$40K", False), ("With paper equity", "$160K", False)]
    assert any(x.get("ask") for x in cardfields.pay_lines(store.comp("manual:initech:ml-engineer"), None, None))
    store.close()


def test_the_suggestion_weighs_career_pay_fit_and_health(tracked):
    tracked.write_text(tracked.read_text() + "pay:\n  target: 180000-210000\n")
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("initech", offered="190K")
    store.set_health("Initech", listing="public", rating="4.2")
    store.set_health("Globex", layoffs="15% in March", headcount="shrinking", listing="private", raised="$12M")
    s = comps.view(cfg, store)["suggestion"]
    assert s["target"] == "$180K-$210K" and s["weights"] == comps.WEIGHTS
    assert sum(s["weights"].values()) == pytest.approx(1)
    assert [r["company"] for r in s["ranking"]] == ["Initech", "Acme", "Globex"]
    initech, acme, globex = s["ranking"]
    assert initech["parts"]["pay"]["input"] == "$190K offered vs your $180K-$210K base target"
    assert set(initech["parts"]) == {"career", "pay", "fit", "health"}  # how far along it is has no part
    assert initech["total"] == round(sum(comps.WEIGHTS[k] * p["score"] for k, p in initech["parts"].items()))
    # no real value found: the default 50 is the last resort, marked, never quietly counted
    assert acme["parts"]["health"] == {"score": 50, "input": "no company health kept", "known": False}
    assert "health: not found, default 50 assumed (no company health kept)" in comps.suggestion_text(s)
    assert "counts as 50" not in comps.suggestion_text(s)
    assert acme["assumed"] == ["career", "health"] and not acme["mostly_assumed"] and initech["assumed"] == ["career"]
    assert "health 20 (recent layoffs" in comps.suggestion_text(s)
    assert acme["parts"]["fit"]["score"] == 84 and "fit is 84/100" not in initech["reason"]
    # layoffs -25, shrinking -10, thin funding -15 from 70
    assert globex["parts"]["health"] == {"score": 20, "input": "recent layoffs, shrinking headcount, "
                                                                "thin funding ($12.0M raised)", "known": True}
    # pay is the middle of the range posted ($160K-$190K): a band's top isn't what anyone is paid. The range is said
    # with it, so the middle never reads as a figure someone gave
    assert globex["reason"] == ("Posted pay $175K (the middle of $160K–$190K) is 10% under your $180K-$210K base "
                                "target, but its health counts against it: recent layoffs, shrinking headcount, thin "
                                "funding ($12.0M raised).")
    assert comps.suggestion_text(s).startswith("Suggestion (pay vs your $180K-$210K base target; weights: career 28%, "
                                               "pay 33%, fit 22%, health 17%)")
    store.close()


def test_a_default_is_called_out_with_what_fills_it_and_goes_when_the_real_value_is_kept(tracked, capsys):
    c = ["-c", str(tracked)]
    cfg = config.load(tracked)
    store = Store(cfg.state)
    v = comps.view(cfg, store)
    initech = next(r for r in v["suggestion"]["ranking"] if r["company"] == "Initech")
    # Initech has a fit, but no pay, kind, role or health
    assert initech["assumed"] == ["career", "pay", "health"] and initech["mostly_assumed"] is True
    by_part = {s["part"]: s for s in initech["fill"]}
    assert by_part["health"]["command"].startswith("jobwatch health Initech --listing")
    assert by_part["career"]["command"] == ("jobwatch health Initech --kind tech|consulting|enterprise; "
                                            "jobwatch comp manual:initech:ml-engineer --role product|customer|internal")
    assert by_part["pay"]["command"] == "jobwatch comp manual:initech:ml-engineer --base 165-195K"
    cli.main([*c, "comps", "--missing"])
    out = capsys.readouterr().out
    assert "Initech: ML Engineer  [offer]" in out
    assert "  health: not found, default 50 assumed. Needs what you know" in out
    assert "Globex: Data Lead" in out and "fit: not found, default 50 assumed" in out
    cli.main([*c, "comp", "initech", "--role", "product", "--base", "190K"])
    cli.main([*c, "health", "initech", "--kind", "tech", "--listing", "public", "--rating", "4.2"])
    capsys.readouterr()
    cli.main([*c, "comps", "--missing", "initech"])
    assert capsys.readouterr().out == "Every part of every compared job has a real value.\n"
    cli.main([*c, "comps", "--missing", "--format", "json", "globex"])
    [row] = json.loads(capsys.readouterr().out)
    assert row["company"] == "Globex" and [s["part"] for s in row["steps"]] == ["career", "fit", "health"]
    store.close()


def test_the_pay_marker_is_the_figure_the_pay_part_reads(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("acme", base="$90/hr W-2, 12 months")
    store.set_comp("initech", offered="190K")
    tracked.write_text(tracked.read_text() + "pay:\n  target: 150000-170000\n")
    s = comps.view(config.load(tracked), store)["suggestion"]
    assert (s["target_low"], s["target_high"]) == (150000, 170000)
    pay = {r["company"]: r["pay"] for r in s["ranking"]}
    assert pay["Initech"] == {"kind": "offered", "figure": 190000, "rate": None, "w2": False}
    assert pay["Acme"] == {"kind": "base", "figure": 187200, "rate": "$90/hr", "w2": True}
    assert pay["Globex"] == {"kind": "posted", "figure": 175000, "rate": None, "w2": False}
    store.close()


BASE_TARGET = "pay:\n  target: 180000-210000\n"


def pay_of(s: dict) -> dict:
    """{company: its pay part} of a suggestion."""
    return {r["company"]: r["parts"]["pay"] for r in s["ranking"]}


def test_a_role_with_big_equity_is_scored_on_its_base_against_the_base_target(tracked):
    tracked.write_text(tracked.read_text() + BASE_TARGET)
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("initech", base="150K", bonus="10% target", equity="$80K RSUs over 4 years", signon="30K")
    store.set_comp("globex", base="150K", signon="30K")  # the same base, nothing to add: a sign-on is one-time
    s = comps.view(cfg, store)["suggestion"]
    pay = pay_of(s)
    # $150K is 23% under the $195K middle: 11. The $185K total a year does not lift it (that would score 40)
    assert pay["Initech"]["score"] == pay["Globex"]["score"] == 11
    assert pay["Initech"]["input"] == ("$150K base told vs your $180K-$210K base target; "
                                       "total a year $185K (base + bonus + equity)")
    assert pay["Globex"]["input"] == "$150K base told vs your $180K-$210K base target"
    marker = {r["company"]: r["pay"] for r in s["ranking"]}
    assert (marker["Initech"]["kind"], marker["Initech"]["figure"]) == ("base", 150000)
    assert s["weights"] == config.load(tracked).comps.weights  # the weights are untouched
    out = comps.suggestion_text(s)
    assert "pay scores the base" in out and "shown beside it, never scored" in out and "total a year $185K" in out
    store.close()


def test_a_job_with_only_a_base_is_scored_as_before(tracked):
    tracked.write_text(tracked.read_text() + BASE_TARGET)
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("initech", base="190K")
    pay = pay_of(comps.view(cfg, store)["suggestion"])["Initech"]
    assert pay["score"] == 72 and pay["input"] == "$190K base told vs your $180K-$210K base target"
    store.close()


def test_a_bonus_or_equity_that_could_not_be_valued_adds_no_total(tracked):
    tracked.write_text(tracked.read_text() + BASE_TARGET)
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("initech", base="190K", equity="4000 RSU")  # no share price: not valued
    pay = pay_of(comps.view(cfg, store)["suggestion"])["Initech"]
    assert pay["input"] == "$190K base told vs your $180K-$210K base target"
    store.close()


def test_a_job_with_no_base_told_scores_its_posted_band_and_shows_the_total_beside_it(tracked):
    tracked.write_text(tracked.read_text() + BASE_TARGET)
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("acme", equity="$40K RSUs over 4 years")  # posted $170K-$210K, middle $190K
    pay = pay_of(comps.view(cfg, store)["suggestion"])
    assert pay["Acme"]["score"] == 72  # the posted middle, $190K, as a base
    assert pay["Acme"]["input"] == ("$190K posted (the middle of $170K–$210K) vs your $180K-$210K base target; "
                                    "total a year $180K–$220K (base + equity)")  # a range's total, never its middle
    assert pay["Globex"]["input"] == "$175K posted (the middle of $160K–$190K) vs your $180K-$210K base target"
    store.close()


def test_the_offer_is_the_base_when_one_was_made(tracked):
    tracked.write_text(tracked.read_text() + BASE_TARGET)
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("initech", base="150K", offered="170K", equity="$80K RSUs over 4 years")
    pay = pay_of(comps.view(cfg, store)["suggestion"])["Initech"]
    assert pay["input"] == "$170K offered vs your $180K-$210K base target; total a year $190K (base + equity)"
    store.close()


def test_without_a_target_pay_is_set_against_the_best_base_told(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("initech", base="150K", equity="$200K RSUs over 4 years")  # $200K a year in all
    store.set_comp("globex", base="180K")
    pay = pay_of(comps.view(cfg, store)["suggestion"])
    assert pay["Globex"]["score"] == 80 and pay["Initech"]["score"] < 80  # the base is what is compared
    assert pay["Initech"]["input"] == "$150K base told vs the best of these; total a year $200K (base + equity)"
    store.close()


def test_a_total_target_shows_how_the_total_compares_and_never_drives_the_score(tracked):
    tracked.write_text(tracked.read_text() + BASE_TARGET)
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("initech", base="150K", bonus="10% target", equity="$80K RSUs over 4 years")
    plain = pay_of(comps.view(cfg, store)["suggestion"])["Initech"]
    tracked.write_text(tracked.read_text() + "  target_total: 186K-196K\n")
    cfg = config.load(tracked)
    assert (cfg.pay.target_total, cfg.pay.target_total_max) == (186000, 196000)
    store.set_comp("globex", base="150K")
    s = comps.view(cfg, store)["suggestion"]
    with_total = pay_of(s)["Initech"]
    assert with_total["score"] == plain["score"] == 11
    assert with_total["input"] == ("$150K base told vs your $180K-$210K base target; total a year $185K "
                                   "(base + bonus + equity) is 3% under your $186K-$196K total target")
    assert pay_of(s)["Globex"]["input"] == "$150K base told vs your $180K-$210K base target"  # no total to compare
    store.set_comp("initech", equity="$104K RSUs over 4 years")  # $150K + $15K + $26K = $191K, the range's middle
    got = pay_of(comps.view(cfg, store)["suggestion"])["Initech"]["input"]
    assert got.endswith("total a year $191K (base + bonus + equity) is about at your $186K-$196K total target")
    store.close()


@pytest.mark.parametrize("pay, want", [
    ("{target_total: 186000}", (186000, 0)), ("{target_total: 186K-196K}", (186000, 196000)),
    ("{target_total: 186000, target_total_max: 196000}", (186000, 196000)), ("{}", (0, 0))])
def test_the_total_target_is_a_number_or_a_range(tmp_path, pay, want):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(f"companies: []\npay: {pay}\n")
    cfg = config.load(path)
    assert (cfg.pay.target_total, cfg.pay.target_total_max) == want


@pytest.mark.parametrize("pay", ["{target_total: 196000-186000}", "{target_total: lots}",
                                 "{target_total: 186000, target_total_max: 176000}"])
def test_a_bad_total_target_is_refused(tmp_path, pay):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(f"companies: []\npay: {pay}\n")
    with pytest.raises(config.ConfigError, match=r"pay\.target_total"):
        config.load(path)


def test_worth_scores_the_base_too(tracked):
    tracked.write_text(tracked.read_text() + BASE_TARGET)
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("initech", base="150K", bonus="10%", equity="$80K RSUs over 4 years")
    job = store.find("initech")[0]
    got = comps.worth(cfg, store, [(job, None)])[job.key]["parts"]["pay"]
    assert got["score"] == 11 and got["input"].startswith("$150K base told vs your $180K-$210K base target")
    store.close()


def test_pay_is_measured_against_the_best_of_them_without_a_target(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    s = comps.view(cfg, store)["suggestion"]
    assert s["target"] is None
    pay = {r["company"]: r["parts"]["pay"] for r in s["ranking"]}
    # the middle of $170K-$210K
    assert pay["Acme"] == {"score": 80, "input": "$190K posted (the middle of $170K–$210K) vs the best of these",
                           "known": True}
    assert pay["Initech"] == {"score": 50, "input": "no pay known", "known": False}  # nothing to go on: neutral
    store.close()


@pytest.mark.parametrize("headcount, reads", [("66-128 (sources disagree), likely growing", "growing headcount"),
                                              ("1,400-1,480", None), ("down 10%", "shrinking headcount"),
                                              ("-5% this year", "shrinking headcount"), ("+20%", "growing headcount")])
def test_a_range_of_heads_is_no_fall(tracked, headcount, reads):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_health("Acme", headcount=headcount)
    acme = next(r for r in comps.view(cfg, store)["suggestion"]["ranking"] if r["company"] == "Acme")
    seen = acme["parts"]["health"]["input"]
    assert (reads in seen) if reads else ("headcount" not in seen)
    store.close()


def test_cli_keeps_health_and_compares_a_company_alone(tracked, capsys):
    c = ["-c", str(tracked)]
    cli.main([*c, "health", "Wayne Enterprises", "--listing", "private", "--stage", "Series A, $9M, 2026",
              "--rating", "3.2", "--sources", "https://example.com/wayne"])
    out = capsys.readouterr().out
    assert out.startswith("Wayne Enterprises: company private / Series A, $9M, 2026; rating 3.2; sources "
                          "https://example.com/wayne; health as of ")
    cli.main([*c, "health", "acme", "--risk", "one big customer", "--as-of", "2026-01-01"])  # a job's company
    assert "health as of 2026-01-01 (stale, " in capsys.readouterr().out
    cli.main([*c, "comps", "--company", "wayne enterprises"])
    out = capsys.readouterr().out
    assert "Wayne Enterprises [company only]" in out and "Suggestion" not in out
    cli.main([*c, "health", "Wayne Enterprises", "--clear"])
    assert "no company health kept" in capsys.readouterr().out


def test_the_page_api_keeps_health_and_compares_a_pick(tracked):
    app = App(tracked)
    assert app.post_health({"company": "globex", "layoffs": "none", "listing": "public"}) == {"company": "Globex"}
    with pytest.raises(ApiError, match="listing must be"):
        app.post_health({"company": "Globex", "listing": "maybe"})
    d = app.get_comps({"key": ["initech"], "company": ["Globex", "Newco"]})
    assert [o["company"] for o in d["opportunities"]] == ["Initech", "Globex", "Newco"]
    assert d["opportunities"][1]["health"]["layoffs"] == "none" and d["opportunities"][2]["health"] is None
    with pytest.raises(ApiError, match="no job matches"):
        app.get_comps({"key": ["nobody"]})


def test_set_company_health_tool(tracked, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    ToolError = pytest.importorskip("mcp.server.mcpserver.exceptions").ToolError
    monkeypatch.setenv("JOBWATCH_CONFIG", str(tracked))
    recent = (date.today() - timedelta(days=5)).isoformat()
    got = mcp.set_company_health("globex", listing="private", stage="Series C", layoffs="none",
                                 sources="https://example.com/globex", as_of=recent)
    assert got["company"] == "Globex" and got["health"]["stage"] == "Series C" and got["health"]["stale"] is False
    v = mcp.get_comps(companies=["Globex", "Newco"])
    assert [o["company"] for o in v["opportunities"]] == ["Globex", "Newco"]
    assert v["opportunities"][0]["health"]["sources"] == "https://example.com/globex"
    with pytest.raises(ToolError, match="listing must be"):
        mcp.set_company_health("globex", listing="startup")
    assert "set_company_health" in {t.name for t in asyncio.run(mcp.server.list_tools())}


def test_career_follows_the_kind_of_company_and_the_role(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_health("Acme", kind="Tech")  # a kind alone is no health: it doesn't make the health known or fresh
    store.set_comp("acme", role="product", career_note="observability product, staff IC")
    store.set_health("Globex", kind="enterprise")
    store.set_comp("globex", role="internal")
    store.set_comp("initech", role="customer")  # a role with no kind: from the neutral 50
    v = comps.view(cfg, store)
    parts = {r["company"]: r["parts"] for r in v["suggestion"]["ranking"]}
    assert parts["Acme"]["career"] == {"score": 95, "input": "tech company, builds product", "known": True}
    assert parts["Globex"]["career"] == {"score": 35, "input": "enterprise, internal tools", "known": True}
    assert parts["Initech"]["career"] == {"score": 55, "input": "customer-facing", "known": True}
    assert parts["Acme"]["health"] == {"score": 50, "input": "no company health kept", "known": False}
    acme = next(o for o in v["opportunities"] if o["company"] == "Acme")
    assert acme["comp"]["career_note"] == "observability product, staff IC" and acme["health"]["kind"] == "tech"
    assert "career note: observability product, staff IC" in comps.text(v)
    assert "career 95 (tech company, builds product)" in comps.suggestion_text(v["suggestion"])
    store.close()


def test_career_by_the_rules_clamped_and_neutral_when_unknown():
    def career(kind, role):
        return comps._career({"health": {"kind": kind} if kind else None, "comp": {"role": role}})[:2]

    assert career(None, None) == (50, "no kind or role kept")
    assert [career(k, "product")[0] for k in ("tech", "consulting", "enterprise")] == [95, 70, 55]
    assert [career(k, None)[0] for k in ("tech", "consulting", "enterprise")] == [80, 55, 40]
    assert career("consulting", "customer") == (60, "consulting, customer-facing")
    assert career("tech", "customer")[0] == 85 and career("enterprise", "internal")[0] == 35


def test_kind_and_role_are_checked_and_cleared(tracked, capsys):
    c = ["-c", str(tracked)]
    cli.main([*c, "comp", "acme", "--role", "product", "--career-note", "principal IC"])
    assert "role product; career_note principal IC" in capsys.readouterr().out
    cli.main([*c, "health", "Acme", "--kind", "tech"])
    assert "kind tech company" in capsys.readouterr().out
    cli.main([*c, "comp", "acme", "--role", "", "--career-note", ""])
    assert "no compensation kept" in capsys.readouterr().out
    store = Store(config.load(tracked).state)
    with pytest.raises(ValueError, match="role must be product, customer or internal"):
        store.set_comp("acme", role="boss")
    with pytest.raises(ValueError, match="kind must be tech, consulting or enterprise"):
        store.set_health("Acme", kind="startup")
    assert store.health("Acme")["as_of"] is None  # the kind alone doesn't date the health
    store.close()
    app = App(tracked)
    with pytest.raises(ApiError, match="role must be"):
        app.post_comp({"key": "acme", "role": "boss"})
    assert app.post_health({"company": "Acme", "kind": "consulting"}) == {"company": "Acme"}


def test_old_state_files_get_the_new_columns(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript("CREATE TABLE comps (key TEXT PRIMARY KEY, base TEXT, bonus TEXT, equity TEXT, signon TEXT, "
                     "asked TEXT, offered TEXT, note TEXT, set_at TEXT NOT NULL);"
                     "CREATE TABLE company_health (company TEXT PRIMARY KEY, name TEXT NOT NULL, listing TEXT, "
                     "stage TEXT, raised TEXT, revenue TEXT, headcount TEXT, layoffs TEXT, rating TEXT, risk TEXT, "
                     "sources TEXT, as_of TEXT, set_at TEXT NOT NULL);"
                     "INSERT INTO company_health VALUES ('acme', 'Acme', 'private', NULL, NULL, NULL, NULL, NULL, "
                     "NULL, NULL, NULL, '2026-10-01', 'x');")
    db.commit()
    db.close()
    store = Store(path)
    assert store.health("Acme")["kind"] is None and store.health("Acme")["listing"] == "private"
    store.set_health("Acme", kind="tech")
    assert store.health("Acme")["kind"] == "tech"
    store.close()


def test_the_watchlist_sets_the_weights(tracked):
    def load(text):
        tracked.write_text(tracked.read_text().split("comps:")[0] + text)
        return config.load(tracked)

    assert config.load(tracked).comps.weights == pytest.approx(config.COMP_WEIGHTS)
    cfg = load("comps:\n  weights: {career: 50, pay: 50, fit: 0, health: 0}\n")
    assert cfg.comps.weights == pytest.approx({"career": .5, "pay": .5, "fit": 0, "health": 0})
    # a watchlist from before still names the weight of how far along it is: read, and ignored
    cfg = load("comps:\n  weights: {career: 50, pay: 50, fit: 0, progress: 40, health: 0}\n")
    assert cfg.comps.weights == pytest.approx({"career": .5, "pay": .5, "fit": 0, "health": 0})
    cfg = load("comps:\n  weights: {career: 2}\n")  # the rest keep their defaults, then all add up to 1
    assert sum(cfg.comps.weights.values()) == pytest.approx(1) and cfg.comps.weights["career"] > 0.6
    for bad, message in [("{taste: 1}", "unknown comps.weights name"), ("{pay: -1}", "comps.weights.pay must be"),
                         ("{pay: x}", "comps.weights.pay must be"), ("[1]", "comps.weights looks like"),
                         ("{career: 0, pay: 0, fit: 0, health: 0}", "can't all be 0")]:
        with pytest.raises(config.ConfigError, match=message):
            load(f"comps:\n  weights: {bad}\n")
    with pytest.raises(config.ConfigError, match="unknown comps setting"):
        load("comps:\n  mood: 1\n")


def test_the_weights_change_the_ranking(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_health("Globex", kind="tech")
    store.set_comp("globex", role="product")
    tracked.write_text(tracked.read_text() + "comps:\n  weights: {career: 1, pay: 0, fit: 0, health: 0}\n")
    only_career = config.load(tracked)
    s = comps.view(only_career, store)["suggestion"]
    assert s["ranking"][0]["company"] == "Globex" and s["ranking"][0]["total"] == 95
    assert comps.suggestion_text(s).startswith("Suggestion (pay vs the best of these; weights: career 100%, pay 0%")
    store.close()


def test_worth_orders_jobs_by_the_same_rules_as_the_suggestion(tracked):
    tracked.write_text(tracked.read_text() + "pay:\n  target: 180000-210000\ncomps:\n"
                               "  weights: {career: 25, pay: 25, fit: 20, health: 15}\n")
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_health("Acme", kind="tech")
    store.set_comp("acme", role="product")
    jobs = {c: store.find(c)[0] for c in ("acme", "globex", "initech")}
    fits = {"acme": {"score": 84, "must_haves_met": 5, "must_haves_total": 6}, "globex": None, "initech": None}
    w = comps.worth(cfg, store, [(jobs[c], fits[c]) for c in jobs])
    acme, globex = w[jobs["acme"].key], w[jobs["globex"].key]
    # pay $190K posted middle is near the $195K target middle; career tech + product = 95; no progress part
    assert acme["parts"]["career"] == {"score": 95, "input": "tech company, builds product", "known": True}
    assert acme["parts"]["fit"]["score"] == 84 and "progress" not in acme["parts"]
    assert globex["parts"]["career"]["score"] == 50 and globex["parts"]["fit"]["input"] == "not scored"
    assert globex["parts"]["pay"]["input"] == "$175K posted (the middle of $160K–$190K) vs your $180K-$210K base target"
    parts = acme["parts"]
    assert acme["score"] == round((0.25 * parts["career"]["score"] + 0.25 * parts["pay"]["score"]
                                   + 0.2 * parts["fit"]["score"] + 0.15 * parts["health"]["score"]) / 0.85)
    assert acme["score"] > globex["score"] > 0
    assert w[jobs["initech"].key]["parts"]["pay"]["input"] == "no pay known"
    store.close()


def test_the_page_lists_carry_a_worth_score(tracked):
    app = App(tracked)
    app.post_health({"company": "Initech", "kind": "tech"})
    app.post_comp({"key": "initech", "role": "product"})
    store = Store(config.load(tracked).state)
    store.set_status(["manual:initech:ml-engineer"], "queued")
    store.close()
    jobs = app.get_queue({})
    initech = next(j for j in jobs if j["key"] == "manual:initech:ml-engineer")
    assert initech["worth"]["parts"]["career"]["score"] == 95 and 0 <= initech["worth"]["score"] <= 100
    assert set(initech["worth"]["parts"]) == {"career", "pay", "fit", "health"}


def test_a_suffix_counts_only_right_after_the_number():
    # "12 months" is a length of time: not 12, and its M is not millions
    assert comps.amount("$80/hr W-2, 6 months") == (166400, 166400)
    assert comps.amount("90/hr W-2, 12 months") == (187200, 187200)
    assert [comps.amount(t) for t in ("12 months", "12mo", "2 yrs", "3 years", "12 M", "6 months, 80")] == [None] * 6
    assert comps.amount("185K, 12 months") == (185000, 185000)
    assert comps.amount("$1.2M") == (1_200_000, 1_200_000)


@pytest.mark.parametrize("text, rate, yearly", [
    ("$90/hr", (90, 90), (187200, 187200)), ("90/hr", (90, 90), (187200, 187200)),
    ("$90 per hour", (90, 90), (187200, 187200)), ("$85-95/hr", (85, 95), (176800, 197600)),
    ("$80/h W-2, 6 months", (80, 80), (166400, 166400)), ("130/hr W-2", (130, 130), (270400, 270400))])
def test_hourly_rates_are_read_and_set_at_2080_hours(text, rate, yearly):
    assert comps.hourly(text) == rate and comps.amount(text) == yearly


def test_an_hourly_offer_is_scored_and_explained_as_a_contract_rate(tracked):
    tracked.write_text(tracked.read_text() + "pay:\n  target: 180000-210000\n")
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("acme", offered="$90/hr W-2, 12 months", asked="130/hr W-2")
    v = comps.view(cfg, store)
    row = next(o for o in v["opportunities"] if o["key"] == "manual:acme:platform-engineer")
    assert (row["offered_mid"], row["asked_mid"]) == (187200, 270400)
    acme = next(r for r in v["suggestion"]["ranking"] if r["company"] == "Acme")
    pay = acme["parts"]["pay"]
    assert pay["known"] and pay["input"] == "$90/hr, about $187K a year as W-2 offered vs your $180K-$210K base target"
    assert "no benefits or paid time off" in acme["reason"] and "M offered" not in acme["reason"]
    store.close()


def test_a_base_the_recruiter_told_stands_in_for_a_pay_the_posting_lacks():
    assert comps.told_pay("", {"base": "180K"}) == "$180K"
    assert comps.told_pay("", {"base": "165-195K, maybe more"}) == "$165K–$195K"
    assert comps.told_pay("$150K–$196K", {"base": "180K"}) == ""  # a posted pay always wins
    assert comps.told_pay("", {"base": "none yet"}) == "" and comps.told_pay("", {"bonus": "10%"}) == ""
    assert comps.told_pay("", None) == ""
    rows = comps.with_told([{"key": "a", "pay": ""}, {"key": "b", "pay": "$150K"}, {"key": "c", "pay": ""}],
                           {"a": {"base": "180K"}, "b": {"base": "180K"}})
    assert [r["told_pay"] for r in rows] == ["$180K", "", ""]


def test_the_application_and_job_cards_carry_the_told_base_beside_the_posted_pay(tracked):
    store = Store(config.load(tracked).state)
    store.set_comp("hooli", base="180K")
    store.set_comp("acme", base="190K")  # Acme posts a range: the told base is not shown in its place
    store.close()
    app = App(tracked)
    cards = {c["company"]: c for c in app.get_applications({})["applications"]}
    assert (cards["Hooli"]["pay"], cards["Hooli"]["told_pay"]) == ("", "$180K")
    assert (cards["Acme"]["pay"], cards["Acme"]["told_pay"]) == ("$170K–$210K", "")
    assert cards["Globex"]["told_pay"] == ""
    assert app.get_job({"key": ["hooli"]})["told_pay"] == "$180K" and app.get_job({"key": ["acme"]})["told_pay"] == ""
