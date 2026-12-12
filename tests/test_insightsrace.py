"""Insights' race card data (insightsrace.py) on made-up applications: running totals per week, empty weeks kept,
only groups ever in the top kept, missing values left out and counted."""

from jobwatch import insightsrace


def app(key, applied, company="Initech", found="Greenhouse", domain="AI", side="open") -> dict:
    return {"key": key, "applied": applied, "company": company, "found": found, "domain": domain, "side": side}


def test_running_totals_per_week_keep_empty_weeks_and_only_ever_top_groups():
    rows = [app("a", "2026-09-01", "Initech", side="reached"), app("b", "2026-09-02", "Globex"),
            app("c", "2026-09-16", "Globex"), app("d", "2026-09-17", "Umbrella", side="reached"),
            app("e", "2026-09-18", "Umbrella"), app("f", "2026-09-18", "Hooli", found="unknown"), app("g", "", "Acme")]
    got = insightsrace.race(rows, top=2)
    assert got["weeks"] == ["2026-08-31", "2026-09-07", "2026-09-14"]  # the empty middle week too
    companies = got["series"]["applied"]["company"]
    # Hooli finishes with 1 like Initech but was never in the top 2 (Globex, Initech led week one; Globex, Umbrella
    # the last): left out
    assert [s["name"] for s in companies] == ["Globex", "Umbrella", "Initech"]
    assert companies[0]["n"] == [1, 1, 2] and companies[1]["n"] == [0, 0, 2] and companies[2]["n"] == [1, 1, 1]
    assert [(s["name"], s["n"]) for s in got["series"]["reached"]["company"]] == [("Initech", [1, 1, 1]),
                                                                                 ("Umbrella", [0, 0, 1])]
    # each group names the applications behind its count, with the week each came in (oldest first)
    assert companies[0]["who"] == [[0, "Globex", ""], [2, "Globex", ""]] and companies[2]["who"] == [[0, "Initech", ""]]
    assert got["left_out"]["applied"]["found"] == 1 and got["left_out"]["reached"]["found"] == 0
    assert [s["name"] for s in got["series"]["applied"]["found"]] == ["Greenhouse"]


def test_the_groups_never_in_the_top_add_up_with_the_named_ones_to_the_total_in_every_week():
    rows = [app(f"k{i}", f"2026-09-{1 + i // 2:02}", f"Co{i % 5}", side="reached" if i % 3 == 0 else "open")
            for i in range(24)]
    got = insightsrace.race(rows, top=2)
    for what in ("applied", "reached"):
        named, rest = got["series"][what]["company"], got["rest"][what]["company"]
        extra = {}
        for name, week, n in rest["events"]:
            extra.setdefault(name, [0] * len(got["weeks"]))[week] += n
        for i in range(len(got["weeks"])):
            others = sum(sum(v[:i + 1]) for v in extra.values())
            assert sum(s["n"][i] for s in named) + others == rest["total"][i]
    # with every group in the top there is nothing left over: the page then draws no "Others"
    every = insightsrace.race(rows, top=20)["rest"]["applied"]["company"]
    assert every["events"] == [] and every["total"][-1] == 24


def test_no_applications_gives_no_weeks():
    got = insightsrace.race([])
    assert got["weeks"] == [] and got["series"]["applied"]["domain"] == []
