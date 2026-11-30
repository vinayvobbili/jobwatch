"""The loading panel's tips (WAIT_LINES in the page): job-hunt tips and jobwatch usage tips, one list. Plain tests (no
browser; tests/test_loading_screen_browser.py plays them in the panel). Every tip has its fields and a short text; the
usage tips are about the page only (the people reading them never use a terminal: none names a command, a flag or the
terminal) and true for the code: each control label a tip quotes is on the page or in the extension."""

from __future__ import annotations

import re
from importlib import resources

import pytest

from .test_docs import ROOT

PAGE = resources.files("jobwatch").joinpath("static/index.html").read_text(encoding="utf-8")
BLOCK = re.search(r"// WAIT-LINES-START\n(.*?)// WAIT-LINES-END", PAGE, re.S).group(1)
FIELD = re.compile(r'(\w+): "((?:[^"\\]|\\.)*)"')
KINDS = {"hunt": 100, "usage": 110}  # each kind's longest text
EXTENSION = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "chrome-extension").glob("*.js")))


def tips() -> list[dict[str, str]]:
    """Each tip of WAIT_LINES (one object a line) as its fields."""
    lines = [ln for ln in BLOCK[BLOCK.index("const WAIT_LINES = ["):].splitlines() if ln.startswith("  { icon:")]
    return [dict(FIELD.findall(ln)) for ln in lines]


USAGE = [t for t in tips() if t.get("kind") == "usage"]


def icons() -> set[str]:
    """The icon names: the ICONS table and the ones added to it later (Object.assign(ICONS, {...}))."""
    blocks = [PAGE[PAGE.index(start):] for start in ("const ICONS = {", "Object.assign(ICONS, {")]
    return {name for block in blocks for name in re.findall(r"^  (\w+): \"", block[:block.index("\n}")], re.M)}


def accents() -> list[str]:
    return re.findall(r'"(\w+)"', re.search(r"const WAIT_ACCENTS = \[(.*?)\]", BLOCK).group(1))


def test_every_tip_has_its_fields_and_a_short_text_with_its_key_phrase_once():
    every = tips()
    assert len(every) == len(BLOCK.split("\n  { icon:")) - 1 and every
    for tip in every:
        assert set(tip) >= {"icon", "accent", "kind", "text", "em"}, tip
        assert set(tip) <= {"icon", "accent", "kind", "text", "em", "control"}, tip
        assert tip["kind"] in KINDS, tip
        assert len(tip["text"]) <= KINDS[tip["kind"]] and tip["text"][-1] in ".!", tip
        assert tip["text"].count(tip["em"]) == 1 and 0 < len(tip["em"]) < len(tip["text"]), tip
        assert tip["icon"] in icons() and tip["accent"] in accents(), tip
    texts = [t["text"] for t in every]
    assert len(set(texts)) == len(texts)


def test_every_kind_has_its_label_in_the_one_kind_label_map_and_no_tip_types_its_own():
    labels = dict(FIELD.findall(re.search(r"const KIND_LABEL = \{(.*?)\};", BLOCK, re.S).group(1)))
    assert labels == {"hunt": "Job hunt tip", "usage": "Jobwatch usage tip"}
    assert set(labels) == set(KINDS)                                      # a new kind needs its label here
    assert [t["text"] for t in tips() if any(label in t["text"] for label in labels.values())] == []


def test_there_are_15_to_25_usage_tips_and_the_job_hunt_ones_are_still_there():
    assert 15 <= len(USAGE) <= 25
    hunt = [t for t in tips() if t["kind"] == "hunt"]
    assert 25 <= len(hunt) <= 30
    assert len({t["accent"] for t in USAGE}) >= 5 and len({t["icon"] for t in USAGE}) >= 15   # varied, like the rest


TERMINAL = re.compile(r"\bjobwatch [a-z]|(?<![\w-])--[a-z]|\bterminal\b|\bCLI\b|\bcommand[ -]line\b", re.I)


def test_no_usage_tip_names_a_terminal_command_the_people_reading_them_use_the_page_only():
    assert [t["text"] for t in USAGE if TERMINAL.search(t["text"])] == []
    assert [t["em"] for t in USAGE if TERMINAL.search(t["em"]) or TERMINAL.search(t.get("control", ""))] == []
    for bad in ("jobwatch tidy clears it", "Pass --add-note to log", "In a terminal, type it", "The CLI has it",
                "On the command line, run it", "Use the command-line tool"):   # the check catches what it is for
        assert TERMINAL.search(bad), bad
    for good in ("Save this posting to jobwatch.", "Press Score again to redo it."):
        assert not TERMINAL.search(good), good


@pytest.mark.parametrize("tip", [t for t in USAGE if "control" in t], ids=lambda t: t["control"])
def test_each_control_label_a_usage_tip_quotes_is_on_the_page_or_in_the_extension(tip):
    label = tip["control"]
    assert label in tip["em"] and tip["em"] in tip["text"], tip   # the key phrase is the control's own label
    assert label in PAGE or label in EXTENSION, f"no control named {label!r}: {tip['text']}"


def test_most_usage_tips_quote_a_control():
    quoting = [t for t in USAGE if "control" in t]
    assert len(quoting) >= len(USAGE) - 4, [t["text"] for t in USAGE if t not in quoting]


def test_the_guide_says_the_panel_mixes_in_usage_tips():
    guide, development = ((ROOT / "docs" / "guide" / name).read_text(encoding="utf-8")
                          for name in ("the-page.md", "development.md"))
    assert "usage tip" in guide and "WAIT_LINES" in development
