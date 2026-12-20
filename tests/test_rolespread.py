"""Whether a role scatters your applications at a company (rolespread.py): the patterns until a model's reading is
kept, then the model's, asked once per pair. Fake model output only; made-up titles."""

import json

from jobwatch import config, rolespread
from jobwatch.rolespread import Judge, holds, pattern


def test_the_patterns_read_kind_and_level_from_the_titles():
    assert pattern("Senior Detection Engineer", "Threat Hunter") == rolespread.Pair(True, 1, "pattern")
    assert pattern("Principal Security Analyst", "Senior Security Engineer").gap == 2
    assert not pattern("Security Engineer", "Data Engineer").related  # narrower kinds that differ
    assert not pattern("Account Executive", "Software Engineer").related
    assert pattern("Engineer III", "Engineer II").gap == 1


def test_a_role_is_held_only_when_scattered_from_every_application():
    near, far = rolespread.Pair(True, 1, "ai"), rolespread.Pair(False, 0, "ai")
    assert holds([far]) and holds([rolespread.Pair(True, -2, "ai")])
    assert not holds([near]) and not holds([far, near]) and not holds([])


def test_a_models_reading_is_kept_and_wins_over_the_patterns(watchlist, monkeypatch):
    cfg = config.load(watchlist)
    asked = []

    def ask(cfg, pairs):
        asked.append(pairs)
        return json.dumps({"pairs": [{"n": 1, "related": True, "levels": 1}]}), "Claude (test)"
    monkeypatch.setattr(rolespread, "ask", ask)
    judge = Judge(cfg)
    assert judge.pair("Sales Engineer", "Account Executive").by == "pattern"  # read by pattern until it's kept
    assert judge.fill() == 1 and asked == [[("Sales Engineer", "Account Executive")]]
    again = Judge(cfg)
    assert again.pair("sales  engineer", "Account Executive") == rolespread.Pair(True, 1, "ai")
    assert again.fill() == 0 and len(asked) == 1  # asked once
    assert Judge().pair("Sales Engineer", "Account Executive").by == "pattern"  # no cfg: patterns only


def test_a_reply_with_nothing_usable_keeps_the_patterns(watchlist, monkeypatch):
    cfg = config.load(watchlist)
    monkeypatch.setattr(rolespread, "ask", lambda cfg, pairs: ('{"pairs": [{"n": 1, "related": "yes"}]}', "x"))
    judge = Judge(cfg)
    judge.pair("Data Engineer", "Data Analyst")
    assert judge.fill() == 0
    assert Judge(cfg).pair("Data Engineer", "Data Analyst").by == "pattern"
