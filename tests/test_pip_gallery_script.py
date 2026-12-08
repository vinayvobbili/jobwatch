"""scripts/pip_gallery.py: one page of every Pip pose, drawn from the page's own drawing, that loads nothing."""

import importlib.util
import re
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "pip_gallery.py"
spec = importlib.util.spec_from_file_location("pip_gallery", SCRIPT)
pip_gallery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pip_gallery)


def test_the_gallery_is_written_whole_and_loads_nothing(tmp_path):
    out = tmp_path / "pip" / "gallery.html"
    assert pip_gallery.main(["--out", str(out)]) == 0
    page = out.read_text(encoding="utf-8")
    assert "const PIP_STAND_INS" in page and "function mascot(" in page    # the page's drawing and its turns
    assert ".light {" in page and ".dark {" in page and "@keyframes mascot-" in page
    assert not re.search(r"""\b(?:src|href)=["']?(?:https?:)?//""", page)  # nothing fetched from anywhere
