"""Where should jobwatch look (discover.py), and the starter directory it reads (directory.py): a first run that names
titles and places but no company finds the boards hiring for them, watches them and keeps their jobs. The boards and
the directory here are made up; nothing reaches the network (the `web` fixture)."""

from datetime import UTC, date, datetime, timedelta

import pytest

from jobwatch import config, directory, discover, sources
from jobwatch.directory import Listed
from jobwatch.store import Store

from .conftest import iso

GLOBEX = "https://boards-api.greenhouse.io/v1/boards/globexhealth/jobs?content=true"
UMBRELLA = "https://boards-api.greenhouse.io/v1/boards/umbrellabank/jobs?content=true"
INITECH = "https://initech.wd5.myworkdayjobs.com/wday/cxs/initech/External/jobs"

ITEMS = [Listed("Globex Health", "greenhouse:globexhealth", kinds=("healthcare",)),
         Listed("Umbrella Bank", "greenhouse:umbrellabank", kinds=("finance",)),
         Listed("Initech Care", "workday:initech.wd5/External", kinds=("healthcare",))]


def greenhouse(board, *jobs):
    return {"jobs": [{"id": 700 + i, "title": t, "company_name": board, "location": {"name": where},
                      "absolute_url": f"https://job-boards.greenhouse.io/{board}/jobs/{700 + i}", "offices": [],
                      "metadata": [], "departments": [], "first_published": iso(2), "content": "Patients first."}
                     for i, (t, where) in enumerate(jobs)]}


def workday(asked: list):
    """Initech's search: what it was asked for is kept; a search with "Boulder" in it finds the Boulder role."""
    def answer(body):
        asked.append(body["searchText"])
        near = "Boulder" in body["searchText"]
        rows = [{"title": "Registered Nurse, ICU", "externalPath": "/job/Boulder/RN-ICU_R1",
                 "locationsText": "Boulder, CO", "postedOn": "Posted Today"}] if near else \
            [{"title": "Registered Nurse", "externalPath": "/job/Miami/RN_R2", "locationsText": "Miami, FL",
              "postedOn": "Posted Today"}]
        return {"jobPostings": rows, "total": len(rows)}
    return answer


@pytest.fixture
def nurse(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("filters:\n  titles: [Registered Nurse]\n  locations: ['Boulder, CO']\n"
                    "companies: []\nstate: state.db\ncache: cache\n")
    return path


def test_clinical_titles_read_only_healthcare_boards_and_watched_ones_are_skipped(nurse):
    cfg = config.load(nurse)
    assert [i.name for i in discover.picked(cfg, ITEMS)] == ["Globex Health", "Initech Care"]
    cfg = config.add_board(nurse, "greenhouse:globexhealth", "Globex Health")
    assert [i.name for i in discover.picked(cfg, ITEMS)] == ["Initech Care"]
    assert discover.clinical(["Registered Nurse", "Physical Therapist"]) and not discover.clinical(["Data Analyst"])


def test_a_board_whose_search_matches_places_is_asked_for_the_title_near_each_place(nurse):
    cfg = config.load(nurse)
    assert discover.terms(cfg, "workday") == [("Registered Nurse Boulder", discover.NEAR_CAP)]
    assert discover.terms(cfg, "eightfold") == [("Registered Nurse", discover.LIST_CAP)]
    remote = config.save(nurse, {"filters": {"titles": ["Registered Nurse"], "locations": ["Boulder, CO", "remote"]}})
    assert [t for t, _ in discover.terms(remote, "workday")] == ["Registered Nurse Boulder", "Registered Nurse"]


def test_nothing_to_look_for_without_a_title(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("filters:\n  locations: [remote]\ncompanies: []\nstate: state.db\n")
    assert "Add a job title" in discover.why_not(config.load(path))


def test_a_run_watches_the_boards_with_matching_jobs_and_keeps_their_jobs(web, nurse):
    asked = []
    web.responses[GLOBEX] = greenhouse("globexhealth", ("Registered Nurse", "Boulder, CO"),
                                       ("Registered Nurse", "Tampa, FL"), ("Accountant", "Boulder, CO"))
    web.responses[INITECH] = workday(asked)
    heard = []
    found = discover.run(config.load(nurse), Store(config.load(nurse).state), add=True, items=ITEMS,
                         progress=lambda p: heard.append(p.to_dict()))
    hits = {f.item.name: [j.title for j in f.matching] for f in found}
    assert hits == {"Globex Health": ["Registered Nurse"], "Initech Care": ["Registered Nurse, ICU"]}
    assert asked == ["Registered Nurse Boulder"]  # the place in the search; nothing read in full
    assert not any("/job/" in c for c in web.calls)
    cfg = config.load(nurse)
    assert {b.entry for b in cfg.boards} == {"greenhouse:globexhealth", "workday:initech.wd5/External"}
    assert cfg.suggest.auto_watch  # the companies that keep coming in are watched by its rules from now on
    store = Store(cfg.state)
    kept = {j.title for j, _ in store.jobs()}
    assert {"Registered Nurse", "Registered Nurse, ICU"} <= kept  # on Today before any check
    last = heard[-1]
    assert (last["finished"], last["done"], last["total"], last["companies"], last["matching"], last["watching"]) == \
        (True, 2, 2, 2, 2, 2)
    assert sorted(f["company"] for f in last["found"]) == ["Globex Health", "Initech Care"]


def test_without_add_nothing_is_watched_or_kept(web, nurse):
    web.responses[GLOBEX] = greenhouse("globexhealth", ("Registered Nurse", "Boulder, CO"))
    web.responses[INITECH] = workday([])
    found = discover.run(config.load(nurse), Store(config.load(nurse).state), items=ITEMS)
    assert sum(len(f.matching) for f in found) == 2
    cfg = config.load(nurse)
    assert not cfg.boards and not cfg.suggest.auto_watch
    assert "--add` watches them" in discover.text(found, add=False)


def test_a_board_that_fails_is_counted_and_the_rest_go_on(web, nurse):
    web.responses[GLOBEX] = sources.Unavailable("busy")
    web.responses[INITECH] = workday([])
    heard = []
    found = discover.run(config.load(nurse), Store(config.load(nurse).state), add=True, items=ITEMS,
                         progress=lambda p: heard.append(p.to_dict()))
    assert heard[-1]["failed"] == 1 and heard[-1]["watching"] == 1
    assert [f.item.name for f in found if f.error] == ["Globex Health"]


def test_a_feeders_matching_jobs_count_each_company(web, nurse, monkeypatch):
    """A fund's portfolio board lists many companies' jobs: each matching one is its own company to watch."""
    from jobwatch.models import Job

    def fetch(source, board, get=None, search=(), wanted=None, known=None, cap=0, **kw):
        return [Job(source="vc", company=board, id=str(i), title="Registered Nurse", company_name=name,
                    url=f"https://jobs.fund.example/{i}", locations=["Boulder, CO"]) for i, name in
                enumerate(["Hooli Care", "Vandelay Clinics"])]
    monkeypatch.setattr(sources, "fetch", fetch)
    feeder = Listed("Example Fund portfolio", "vc:jobs.fund.example", kinds=("healthcare",), feeder=True)
    [f] = discover.run(config.load(nurse), Store(config.load(nurse).state), add=True, items=[feeder])
    assert f.companies == ["Hooli Care", "Vandelay Clinics"]
    assert {b.entry for b in config.load(nurse).boards} == {"vc:jobs.fund.example"}


def test_one_posting_on_two_funds_boards_is_one_company_and_one_card(web, nurse, monkeypatch):
    """Two portfolio boards listing Hooli Care's one opening said "2 companies hiring" (Hooli Care twice) and put two
    identical cards on Today."""
    from jobwatch.models import Job
    from jobwatch.watch import build_digest

    def fetch(source, board, get=None, search=(), wanted=None, known=None, cap=0, **kw):
        return [Job(source="vc", company=board, id="hooli-1", title="Registered Nurse", company_name="Hooli Care",
                    url=f"https://{board}/hooli-1", locations=["Boulder, CO"],
                    posted=datetime.now(UTC) - timedelta(days=1))]
    monkeypatch.setattr(sources, "fetch", fetch)
    funds = [Listed(f"{n} portfolio", f"vc:jobs.{n}.example", kinds=("healthcare",), feeder=True)
             for n in ("acme", "globex")]
    heard = []
    discover.run(config.load(nurse), Store(config.load(nurse).state), add=True, items=funds,
                 progress=lambda p: heard.append(p.to_dict()))
    assert (heard[-1]["companies"], heard[-1]["matching"]) == (1, 1)
    assert [(f["company"], f["jobs"]) for f in heard[-1]["found"]] == [("Hooli Care", 1)]
    cfg = config.load(nurse)
    shown = build_digest(cfg, Store(cfg.state), include_seen=True).entries
    assert [(e.job.display_company, len(e.same_title)) for e in shown] == [("Hooli Care", 1)]


def test_the_page_starts_a_run_answers_at_once_and_hears_how_it_goes(nurse):
    from jobwatch.web import ApiError, App, Discoverer

    app = App(nurse)
    went = []

    def run(cfg, store, add, progress, by):
        went.append((add, by))
        progress(discover.Progress(total=3, done=3, companies=1, matching=2, watching=1, finished=True))
    app.discoverer = Discoverer(app, run)
    assert app.get_discover({})["progress"] is None
    app.post_discover({})
    app.discoverer.wait(5)
    st = app.get_discover({})
    assert went == [(True, "page")] and not st["running"] and st["progress"]["companies"] == 1 and not st["error"]
    config.save(nurse, {"filters": {"titles": []}})
    with pytest.raises(ApiError, match="Add a job title"):
        app.post_discover({})


# -- the directory


def test_the_shipped_directory_reads_and_every_feeder_is_a_board_of_many_companies():
    items = directory.load()
    assert any(i.feeder for i in items) and any(not i.feeder for i in items)
    assert len({i.name for i in items}) == len(items)
    assert any("healthcare" in i.kinds for i in items if i.board)


def test_a_bad_entry_is_refused(tmp_path):
    f = tmp_path / "d.yaml"
    f.write_text("companies:\n  - name: Globex\n    board: nosuch:globex\n")
    with pytest.raises(ValueError, match="isn't source:board"):
        directory.load(f)
    f.write_text("feeders:\n  - name: Globex\n    board: greenhouse:globex\n")
    with pytest.raises(ValueError, match="board of many companies"):
        directory.load(f)


def test_resolve_keeps_the_board_with_most_roles_and_never_another_companys():
    from jobwatch.models import Job

    def jobs(n, owner=""):
        return [Job(source="workable", company="x", id=str(i), title="Nurse", url=f"https://x.example/{i}",
                    company_name=owner) for i in range(n)]

    def probe(name, limited=None):
        return [("workable", "globex", jobs(9, "Globex Pastries")), ("lever", "globex", jobs(2)),
                ("greenhouse", "globexhealth", jobs(5))]
    assert directory.resolve_one(Listed("Globex Health"), probe) == "greenhouse:globexhealth"
    assert directory.resolve_one(Listed("Globex Health"), lambda n, limited=None: []) == ""
    # a careers page's link to a board named by a page word, or another listed company's board, isn't this one's
    assert directory.resolve_one(Listed("Globex Health"), lambda n, limited=None: [
        ("gem", "careers", jobs(40)), ("ashby", "globex", jobs(1))]) == "ashby:globex"
    assert directory.resolve_one(Listed("Globex Health"), probe, taken={"greenhouse:globexhealth"}) == "lever:globex"


def test_check_and_mark(tmp_path):
    f = tmp_path / "d.yaml"
    f.write_text("# kept\ncompanies:\n  - name: Globex\n    board: greenhouse:globex\n"
                 "  - name: Initech\n    board: lever:initech\n")
    items = directory.load(f)

    def peek(source, board):
        if board == "initech":
            raise sources.NotFound("404")
        return [object()] * 3
    results = [directory.check_one(i, peek) for i in items]
    assert [(c.result, c.roles) for c in results] == [(directory.OK, "3"), (directory.GONE, "")]
    assert directory.mark(results, f, date(2026, 3, 1)) == 1
    assert "# kept" in f.read_text() and directory.load(f)[0].verified == "2026-03-01"
    assert directory.save_boards({"Initech": "ashby:initech"}, f) == 1 and directory.load(f)[1].board == "ashby:initech"
    f.write_text("companies:\n  - name: Hooli\n    kinds: [tech]\n")
    directory.save_boards({"Hooli": "lever:hooli"}, f)
    assert f.read_text() == "companies:\n  - name: Hooli\n    board: lever:hooli\n    kinds: [tech]\n"
