"""A board found by guessing its name isn't offered when it names another company as its owner. All data is made up."""

import pytest

from jobwatch import sources, suggest
from jobwatch.store import Store

from .conftest import FakeWeb

API = "https://quill.recruitee.com/api/offers/"


def board(owner: str) -> FakeWeb:
    return FakeWeb({API: {"offers": [{"id": 1, "slug": "gardener", "title": "Head Gardener", "company_name": owner}]}})


def found(company: str, owner: str) -> list[str]:
    return [f"{s}:{b}" for s, b, _ in sources.probe(company, board(owner), board(owner))]


@pytest.mark.parametrize("owner", ["Lakeside Botanic Society", "Quill Nederland B.V."])
def test_a_board_that_only_shares_the_slug_is_not_offered(owner):
    assert found("Quill Feather Robotics", owner) == []


@pytest.mark.parametrize("company, owner", [
    ("Quill", "Quill"),
    ("Quill", "Quill, Inc."),
    ("Quill", "Quill Nederland B.V."),
    ("Quill Feather Robotics", "Quill Feather"),
    ("Quill HQ", "Quill"),
    ("Quill Under Inked Library Lamps", "QUILL"),
])
def test_a_board_that_could_be_theirs_is_offered(company, owner):
    assert found(company, owner) == ["recruitee:quill"]


def test_a_company_looked_up_keeps_no_board_of_anothers(tmp_path, monkeypatch):
    store = Store(tmp_path / "state.db")
    store.note_company("quill", "Quill")
    s = suggest.Suggestion("quill", "Quill", None)
    web, probe = board("Lakeside Botanic Society"), sources.probe
    monkeypatch.setattr(sources, "probe", lambda name, get=None, page=None: probe(name, web, web))
    suggest.look_up(store, s)
    assert s.entry == "" and store.unwatched()[0]["entry"] == ""


def test_boards_guessed_before_are_forgotten_once(tmp_path):
    path = tmp_path / "state.db"
    store = Store(path)
    for company, entry, by in (("quill", "recruitee:quill", "name"), ("inkwell", "recruitee:inkwell", "posting"),
                               ("blotter", "lever:blotter", "name")):
        store.note_company(company, company.title())
        store.set_unwatched_board(company, entry, by)
    store.db.execute("PRAGMA user_version=2")
    store.db.commit()
    kept = {r["company"]: r["entry"] for r in Store(path).unwatched()}
    assert kept == {"quill": None, "inkwell": "recruitee:inkwell", "blotter": "lever:blotter"}
    again = Store(path)
    again.set_unwatched_board("quill", "recruitee:quill", "name")
    assert {r["company"]: r["entry"] for r in Store(path).unwatched()}["quill"] == "recruitee:quill"
