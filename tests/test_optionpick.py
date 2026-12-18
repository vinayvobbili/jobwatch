"""POST /ext/pick (optionpick.py): a model picks the list entry that states the profile's fact; fake model output,
made-up data."""

from pathlib import Path
from types import SimpleNamespace

from jobwatch import optionpick


def cfg(tmp_path: Path):
    return SimpleNamespace(state=tmp_path / "store" / "jobs.db", llm=SimpleNamespace(order=[]))


ASKS = [{"question": "Degree", "want": "MS in Computer Science (Master's)",
         "options": ["Select One", "Master of Arts", "Master of Science", "MBA"]},
        {"question": "School or University", "want": "Globex Tech University",
         "options": ["Globex Institute of Technology", "Globex Technological University - Springfield"]}]


def test_each_list_gets_the_model_s_pick_and_a_second_ask_is_answered_from_the_kept_picks(tmp_path, monkeypatch):
    calls = []

    def fake(_cfg, content):
        calls.append(content)
        return '{"picks": [{"q": 1, "choice": 3}, {"q": 2, "choice": 2}]}', "Fake model"

    monkeypatch.setattr(optionpick, "ask", fake)
    got = optionpick.pick(cfg(tmp_path), ASKS)
    assert [(p["index"], p["option"], p["by"]) for p in got["picks"]] == [
        (2, "Master of Science", "Fake model"), (1, "Globex Technological University - Springfield", "Fake model")]
    assert optionpick.pick(cfg(tmp_path), ASKS)["picks"] == got["picks"] and len(calls) == 1


def test_no_fit_out_of_range_or_no_model_leaves_the_list_to_the_person(tmp_path, monkeypatch):
    reply = '{"picks": [{"q": 1, "choice": 0}, {"q": 2, "choice": 9}]}'
    monkeypatch.setattr(optionpick, "ask", lambda *_: (reply, "m"))
    assert [p["index"] for p in optionpick.pick(cfg(tmp_path), ASKS)["picks"]] == [-1, -1]

    def none(*_):
        raise optionpick.NoModel("offline")

    monkeypatch.setattr(optionpick, "ask", none)
    other = [{**ASKS[0], "question": "Highest degree"}]
    got = optionpick.pick(cfg(tmp_path), other)
    assert got["picks"][0]["index"] == -1 and "offline" in got["note"]
