"""Insights' "Where jobs went" data (insightsjobs.py) on made-up jobs: every job takes one path, a node's count is the
sum of the links out of it, the zoom starts at the scored jobs, and a node names its newest jobs."""

from jobwatch import insightsjobs as ij


def row(key, passed=True, score=None, status="new", closed=None, when="2026-10-01", company="Initech") -> ij.Row:
    return ij.Row(key, company, "Platform Engineer", when, passed, ij._band(score), ij._outcome(status, closed), score,
                  status)


JOBS = [row("a", passed=False), row("b", passed=False), row("c"), row("d", closed="2026-10-05"),
        row("e", score=85, status="applied"), row("f", score=70, status="skipped"), row("g", score=90, status="queued"),
        row("h", score=40, status="new", closed="2026-10-09"), row("i", score=82, status="interviewing")]


def test_every_job_takes_one_path_and_a_nodes_count_is_what_leaves_it():
    g = ij.graph(JOBS)
    n = {x["id"]: x["n"] for x in g["nodes"]}
    assert n["ingested"] == 9 and n["filtered"] == 2 and n["passed"] == 7
    assert n["unscored"] == 2 and n["band-80-100"] == 3 and n["band-65-79"] == 1 and n["band-0-49"] == 1
    assert (n["applied"], n["queued"], n["skipped"], n["closed"], n["open"]) == (2, 1, 1, 2, 1)
    out: dict[str, int] = {}
    for link in g["links"]:
        out[link["source"]] = out.get(link["source"], 0) + link["n"]
    assert all(out[k] == n[k] for k in ("ingested", "passed", "band-80-100", "unscored"))


def test_the_zoom_starts_at_the_scored_jobs_and_a_node_names_its_newest_few():
    z = ij.graph(JOBS, zoom=True)
    n = {x["id"]: x["n"] for x in z["nodes"]}
    assert z["total"] == n["scored"] == 5 and "ingested" not in n and n["applied"] == 2
    many = [row(f"k{i}", when=f"2026-10-{i + 1:02}", company=f"Co{i:02}") for i in range(12)]
    who = ij.graph(many)["nodes"][0]["who"]
    assert len(who) == 8 and who[0][0] == "Co11"
    got = ij.members(many, "ingested", cap=5)
    assert got["n"] == 12 and [j["company"] for j in got["jobs"]][:2] == ["Co11", "Co10"]
