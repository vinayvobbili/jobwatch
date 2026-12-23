"""The extension's scripts that come in parts, in load order, for tests that put them in a page themselves.

logic.js and page.js are each loaded with their parts (background.js LOGIC_SCRIPTS and FORM_SCRIPTS);
test_extension_logic.py checks that these lists say what background.js and sidepanel.html say.
"""

from __future__ import annotations

from pathlib import Path

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"

LOGIC_FILES = ("logic.js", "logic-entries.js", "logic-match.js", "logic-rows.js", "logic-plan.js", "logic-pages.js")
FORM_FILES = ("page-see.js", "page-sites.js", "page-labels.js", "page-combo.js", "page-write.js", "page-marks.js",
              "page-submit.js", "page.js")
PANEL_FILES = ("panel-base.js", "panel-home.js", "panel-rows.js", "panel-resume.js", "panel-cover.js",
               "panel-summary.js", "panel-drafts.js", "panel-import.js", "panel-fill.js", "sidepanel.js")
PARTS = {"logic.js": LOGIC_FILES, "page.js": FORM_FILES, "sidepanel.js": PANEL_FILES}


def names(*files: str) -> list[str]:
    """The files, logic.js, page.js and sidepanel.js each standing for itself and its parts."""
    return [part for name in files for part in PARTS.get(name, (name,))]


def scripts(*files: str) -> list[str]:
    """The text of each file (see names), in order."""
    return [(EXT / n).read_text(encoding="utf-8") for n in names(*files)]


def text(*files: str) -> str:
    """Every file's text joined, for a test that reads what a script says."""
    return "\n".join(scripts(*files))
