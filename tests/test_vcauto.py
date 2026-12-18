"""The weekly vc-gap after a scheduled check (vcauto.py): what it adds to the watchlist, what it leaves alone, and
when it runs again. The web and the model are canned (test_vcgap's setup); every company is made up."""

from datetime import UTC, datetime, timedelta

import pytest

from jobwatch import config, officeverify, vcauto, vcgap

from .test_vcgap import setup  # noqa: F401

VC = "  - vc:jobs.example-ventures.vc\n"


def configure(cfg, auto: bool = True, extra: str = "") -> config.Config:
    text = cfg.path.read_text().replace("companies:\n", "companies:\n" + VC)
    cfg.path.write_text(text + f"suggestions: {{auto_watch: {str(auto).lower()}, min_jobs: 1{extra}}}\n")
    return config.load(cfg.path)


def go(cfg, store, web, **kw):
    return vcauto.run(cfg, store, get=web, page=web, pause=0, say=lambda _: None, **kw)


def entries(cfg) -> list[str]:
    return [b.entry for b in config.load(cfg.path).boards]


def test_the_verified_board_with_a_matching_job_is_watched_and_activity_says_why(setup):  # noqa: F811
    cfg, store, web, _ = setup
    cfg = configure(cfg)
    assert [f.name for f in go(cfg, store, web)] == ["Initech"]  # Globex's one job is in London
    assert entries(cfg)[-1] == "greenhouse:initech"
    said = store.activity()[0]
    assert "Now watching 1 more board" in said["text"]
    assert "Initech: greenhouse:initech (AI; 1 matching job; their posting on the VC list links to it)" in str(said)


def test_it_runs_weekly_and_a_board_taken_off_stays_off(setup):  # noqa: F811
    cfg, store, web, asked = setup

    cfg = configure(cfg)
    now = datetime.now(UTC)
    go(cfg, store, web, now=now)
    cfg = config.remove_board(cfg.path, "greenhouse:initech")
    assert not vcauto.due(cfg, now + timedelta(days=6)) and vcauto.due(cfg, now + timedelta(days=8))
    assert go(cfg, store, web, now=now + timedelta(days=8)) == []
    assert "greenhouse:initech" not in entries(cfg) and len(asked) == 1  # the judgements are cached


@pytest.mark.parametrize("auto, extra", [(False, ""), (True, ", vc_gap: false")])
def test_off_without_auto_watch_or_by_its_own_setting(setup, auto, extra):  # noqa: F811
    cfg, store, web, asked = setup
    cfg = configure(cfg, auto, extra)
    assert go(cfg, store, web) == [] and not asked


@pytest.mark.parametrize("extra", [", never_watch: [Initech]", ", min_jobs: 2"])
def test_auto_watchs_rules_hold(setup, extra):  # noqa: F811
    cfg, store, web, _ = setup
    cfg = configure(cfg, extra=extra)
    assert go(cfg, store, web) == [] and "greenhouse:initech" not in entries(cfg)


def test_with_no_model_it_is_tried_again_tomorrow(setup, monkeypatch):  # noqa: F811
    cfg, store, web, _ = setup
    cfg = configure(cfg)

    def none(*a, **k):
        raise officeverify.NoModel("off")
    monkeypatch.setattr(officeverify, "ask", none)
    now = datetime.now(UTC)
    assert go(cfg, store, web, now=now) == []
    assert not vcauto.due(cfg, now + timedelta(hours=1)) and vcauto.due(cfg, now + timedelta(days=2))


@pytest.mark.parametrize("name, entry, theirs", [("Initech", "comeet:comeet", False), ("Comeet", "comeet:comeet", True),
                                                 ("Initech", "google:google", False),
                                                 ("Initech", "greenhouse:initech", True)])
def test_a_job_systems_or_big_employers_own_board_is_never_a_smaller_companys(name, entry, theirs):
    assert vcauto._theirs(vcgap.Found(name, "AI", entry, vcgap.LINKS, [])) is theirs
