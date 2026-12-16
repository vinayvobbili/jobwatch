"""A job title tried against the title filters (ruletry.py): shown or left out, with the reason in the title's own
words: the words that let it through, the word that hides it and where it is written, or the closest rule and what it
lacks. Made-up rules and titles."""

import pytest

from jobwatch.ruletry import try_title, try_titles

# Two rules of the long shape: a level, a topic and a role, minus words neither ever shows (and one of its own each).
DATA = (r"^(?!.*\b(sales|scientist|intern\w*|owner)\b)(?=.*\b(senior|staff)\b)(?=.*\b(data|analytics)\b)"
        r".*\b(engineer\w*)\b")
GAME = (r"^(?!.*\b(sales|scientist|intern\w*|artist)\b)(?=.*\b(senior|staff)\b)(?=.*(game\w*|graphics))"
        r".*\b(programmer)\b")
RULES = {"titles": [DATA, GAME], "exclude_titles": [r"\b(contract)\b"]}


def test_a_title_is_tried_with_the_reason_in_its_own_words():
    f = {"titles": ["Backend Engineer", r"\bplatform\b"], "exclude_titles": [r"\b(intern|new grad)\b"],
         "exclude_text": [r"\bclearance\b"]}
    assert try_title(f, "Engineer, Backend") == {
        "shown": True, "why": "Shown: it has the words of “Backend Engineer”, in another order (Job titles).",
        "rule": {"list": "titles", "index": 0}}
    out = try_title(f, "Backend Engineer Intern")
    assert out["shown"] is False and out["why"] == "Left out: it has “Intern” (Leave out titles with)."
    assert out["rule"] == {"list": "exclude_titles", "index": 0} and out["word"] == "Intern"
    assert try_title(f, "Designer")["why"] == "Left out: none of your job titles match it."
    assert try_title({}, "Designer")["shown"] is True


def test_a_long_rule_says_which_words_of_the_title_let_it_through():
    out = try_title(RULES, "Staff Analytics Engineer, Globex Maps")
    assert out["shown"] and out["rule"] == {"list": "titles", "index": 0}
    assert out["hits"] == ["Staff", "Analytics", "Engineer"]  # in the title's order
    assert out["why"] == "Shown: it has “Staff”, “Analytics” and “Engineer” (Job titles)."


def test_a_title_stopped_by_a_rules_none_of_word_names_that_word_and_rule():
    """The bug that reached the user: a real role hidden by one word of a rule's "but none of" list, with only "none of
    your job titles match it" to go on."""
    out = try_title(RULES, "Staff Applied Data Scientist Engineer")
    assert out["shown"] is False
    assert out["word"] == "Scientist" and out["rule"] == {"list": "titles", "index": 0}
    assert out["part"] == 3  # has, also, also, not: the not part
    assert "“Scientist”" in out["why"]


def test_a_title_no_rule_comes_near_gets_the_closest_rule_and_what_it_lacks():
    out = try_title(RULES, "Data Engineer")  # no level word
    assert out["rule"] is None and out["near"] == {"index": 0, "missing": [1]}
    assert "near" not in try_title(RULES, "Office Coordinator")
    out = try_title(RULES, "Staff Applied Data Scientist")  # no role word, and a word the rule never shows
    assert out["near"] == {"index": 0, "missing": [0], "word": "Scientist"}


def test_pasted_titles_are_tried_one_per_line():
    got = try_titles(RULES, ["Senior Graphics Programmer", "", "  Senior   Game Artist Programmer "])
    assert [g["title"] for g in got] == ["Senior Graphics Programmer", "Senior Game Artist Programmer"]
    assert [g["shown"] for g in got] == [True, False] and got[1]["rule"]["index"] == 1
    with pytest.raises(ValueError):
        try_titles(RULES, ["", " "])
