"""The pay floor preview (floorpreview.py) counts what the filters would really keep at each floor."""

from __future__ import annotations

import yaml

from jobwatch import config, jobpass
from jobwatch.demo import session
from jobwatch.filters import rejection
from jobwatch.floorpreview import ladder, preview
from jobwatch.models import Job
from jobwatch.store import Store

PAY = {"low": (120_000, 140_000), "near": (170_000, 192_000), "at": (180_000, 200_000), "high": (220_000, 260_000),
       "none": (None, None)}


def job(board: str, name: str, title: str = "Engineer", currency: str = "") -> Job:
    low, top = PAY[name]
    return Job(source="greenhouse", company=board, id=f"{name}-{title}-{currency}", title=title,
               url=f"https://example.com/{board}/{name}/{title}{currency}", locations=["Remote - US"], remote=True,
               salary_min=low, salary_max=top, currency=currency)


def setup(tmp_path, **filters):
    path = tmp_path / "watchlist.yaml"
    path.write_text(yaml.safe_dump({
        "state": str(tmp_path / "state.db"),
        "filters": {"titles": ["engineer"], "min_salary": 200_000, **filters},
        "companies": ["greenhouse:globex",
                      {"source": "greenhouse", "board": "initech", "filters": {"min_salary": 130_000}}],
        "tracks": [{"titles": ["adjunct"], "filters": {"min_salary": 0, "titles": ["adjunct"]}}],
    }))
    cfg = config.load(path)
    store = Store(cfg.state)
    jobs = [job("globex", n) for n in PAY] + [job("globex", "high", "Recruiter"), job("globex", "near", currency="EUR")]
    store.sync("greenhouse", "globex", jobs)
    own = [job("initech", n) for n in ("low", "at", "none")]
    store.sync("greenhouse", "initech", own)
    jobpass.forget()
    return cfg, store, jobs + own


def really_kept(cfg, jobs, floor) -> int:
    """The filters themselves, with the watchlist saved at `floor`."""
    raw = yaml.safe_load(cfg.path.read_text())
    raw["filters"]["min_salary"] = floor or None
    cfg.path.write_text(yaml.safe_dump(raw))
    now = config.load(cfg.path)
    return sum(rejection(j, now.filters_for(j)) is None for j in jobs)


def test_each_floor_s_count_is_what_the_filters_would_keep(tmp_path):
    cfg, store, jobs = setup(tmp_path)
    got = preview(cfg, store, extra=195_000)
    floors = {f["floor"]: f["kept"] for f in got["floors"]}
    assert got["current"] == 200_000 and {0, 180_000, 190_000, 195_000, 210_000, 220_000} <= set(floors)
    assert got["unposted"] == 2 and got["own"] == 3  # initech's three pass its own floor, or have no pay
    for floor, kept in floors.items():
        assert kept == really_kept(cfg, jobs, floor), floor


def test_only_jobs_that_list_pay_as_ticked_before_saving(tmp_path):
    cfg, store, _ = setup(tmp_path)
    loose, ticked = preview(cfg, store, listed=False), preview(cfg, store, listed=True)
    assert ticked["unposted"] < loose["unposted"]
    cfg, store, jobs = setup(tmp_path, require_salary=True)
    for f in preview(cfg, store)["floors"]:
        assert f["kept"] == really_kept(cfg, jobs, f["floor"])
    assert preview(cfg, store, listed=False)["unposted"] == loose["unposted"]


def test_the_demo_s_watchlist_names_each_setting_once_so_save_works(tmp_path):
    path = session.make(tmp_path)
    config.save(path, {"filters": {"titles": ["engineer"], "min_salary": 200_000}})
    assert config.load(path).filters.min_salary == 200_000


def test_the_ladder_steps_around_the_saved_floor_or_the_posted_pay():
    assert ladder(200_000, []) == [0, 180_000, 190_000, 200_000, 210_000, 220_000]
    assert ladder(0, []) == [0]
    assert ladder(0, [100_000, 150_000, 200_000])[0] == 0 and len(ladder(0, [100_000, 150_000, 200_000])) > 2
