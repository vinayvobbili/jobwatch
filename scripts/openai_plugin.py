"""Build the skills-only ZIP for the ChatGPT and Codex plugin directory.

    python3 scripts/openai_plugin.py                  # dist/jobwatch-openai-<version>.zip
    python3 scripts/openai_plugin.py --out FOLDER     # the same ZIP, in FOLDER

The ZIP holds openai-skill/plugin.json (the listing, stamped with the release's version), the skill with its
"## Setup" section replaced by openai-skill/setup.md (the upload takes no server, so the skill sets nothing up),
the license and the logo. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETUP = re.compile(r"^## Setup\b.*?(?=^## )", re.MULTILINE | re.DOTALL)


def files(root: Path) -> dict[str, bytes]:
    """The ZIP's files: path in the archive to contents."""
    version = re.search(r'^version = "([^"]+)"', (root / "pyproject.toml").read_text(encoding="utf-8"), re.M)[1]
    manifest = json.loads((root / "openai-skill" / "plugin.json").read_text(encoding="utf-8"))
    manifest["version"] = version
    setup = (root / "openai-skill" / "setup.md").read_text(encoding="utf-8")
    skill = (root / "plugin" / "skills" / "jobwatch" / "SKILL.md").read_text(encoding="utf-8")
    skill, replaced = SETUP.subn(lambda _: setup, skill)
    if not replaced:
        raise SystemExit("openai_plugin: the skill has no '## Setup' section to replace")
    return {
        "plugin.json": (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode(),
        "skills/jobwatch/SKILL.md": skill.encode(),
        "LICENSE": (root / "plugin" / "LICENSE").read_bytes(),
        "assets/logo.png": (root / "plugin" / ".claude-plugin" / "icon.png").read_bytes(),
    }


def build(root: Path, out: Path) -> Path:
    contents = files(root)
    version = json.loads(contents["plugin.json"])["version"]
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"jobwatch-openai-{version}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in contents.items():
            z.writestr(name, data)
    return path


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--out", type=Path, default=ROOT / "dist", help="folder for the ZIP (default: dist/)")
    print(build(ROOT, args.parse_args().out))
