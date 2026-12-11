"""Build the skills-only plugin the Claude directory lists from the full plugin.

The directory takes a local MCP server, and any file other than Markdown, text, JSON, YAML or an image, only from
Verified organizations. So its copy is the full plugin without the server: the skills, the license, the icon, the
manifest without the server's options, and plugin-skill/README.md. The directory also refuses, even in a README or a
skill, a command that downloads and runs a package (a launcher such as npx or uvx) and any text that tells Claude or
the person to add an MCP server the plugin doesn't declare (DP_TAG_BOUNCE): the copy only names the full plugin, and
the skill's "## Setup" section is replaced by setup.md, which sits beside that README. It refuses commands and web
addresses anywhere in the copy's text too (directory_text.py), so the skill's own are reworded
(directory_rewrites.py). On the `directory` branch,
scripts/directory-branch moves the full plugin to plugin-full/ (the marketplace installs it from there) and writes
this copy to plugin/, the folder the directory submission follows.

    python3 scripts/skill_plugin.py SRC README DEST    # e.g. plugin-full plugin-skill/README.md plugin
    python3 scripts/skill_plugin.py --check FOLDER     # what the directory would refuse in a built copy
    python3 scripts/skill_plugin.py --verify           # build this checkout's copy and check it (scripts/check)
"""

import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests load this file by its path

from directory_rewrites import rewrite
from directory_text import findings

IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico"}
ALLOWED = {".md", ".txt", ".json", ".yaml", ".yml"} | IMAGES
NAMED = {"LICENSE"}  # no extension, but plain text the directory lets through
SERVER_ONLY = ("userConfig",)  # manifest fields that only configure the MCP server
# Commands that download a package and run it, wherever they are written: prose, code blocks and JSON alike
LAUNCHERS = re.compile(r"\b(?:npx|bunx|uvx)\b|\b(?:pnpm|yarn)\s+dlx\b|\bnpm\s+exec\b|\bpipx\s+run\b"
                       r"|\buv\s+(?:tool\s+)?run\b")
# Steps that add a server of the person's own, which the directory can't review: the commands that install or
# register one, a desktop bundle, a server's command name, or saying so in words
SERVER_STEPS = re.compile(r"\bmcp\s+add(?:-json)?\b|\b(?:uv\s+tool|pipx|pip3?)\s+(?:install|upgrade)\b"
                          r"|/plugin\s+(?:marketplace\s+add|install)\b|\.(?:mcpb|dxt)\b|\b[a-z0-9]+-mcp\b"
                          r"|\badd(?:s|ing)?\s+(?:the|its|a|jobwatch's)\s+(?:installed\s+)?(?:MCP\s+)?server\b",
                          re.IGNORECASE)
SETUP = re.compile(r"^## Setup\b.*?(?=^## )", re.MULTILINE | re.DOTALL)


def build(src: Path, readme: Path, dest: Path) -> Path:
    """Write DEST (replacing it) from the full plugin SRC, with README as its README.md; returns DEST."""
    text = readme.read_text(encoding="utf-8")
    shutil.rmtree(dest, ignore_errors=True)
    (dest / ".claude-plugin").mkdir(parents=True)
    (dest / "README.md").write_text(text, encoding="utf-8")
    shutil.copytree(src / "skills", dest / "skills")
    setup = (readme.parent / "setup.md").read_text(encoding="utf-8")
    replaced = 0
    for skill in (dest / "skills").glob("*/SKILL.md"):
        body, n = SETUP.subn(lambda _: setup, skill.read_text(encoding="utf-8"))
        skill.write_text(rewrite(body) if n else body, encoding="utf-8")
        replaced += n
    if not replaced:
        raise SystemExit(f"no '## Setup' section in {src / 'skills'} to replace with {readme.parent / 'setup.md'}")
    manifest = json.loads((src / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    for name in ("LICENSE", manifest["icon"]):  # the directory looks for the icon at .claude-plugin/icon.png
        shutil.copy2(src / name, dest / name)
    for key in SERVER_ONLY:
        manifest.pop(key, None)
    (dest / ".claude-plugin" / "plugin.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                                         encoding="utf-8")
    if bad := refused(dest):
        raise SystemExit(f"{dest} would be refused by the directory: {', '.join(bad)}")
    return dest


def refused(folder: Path) -> list[str]:
    """Files the directory refuses from an organization that isn't Verified: a type outside the allowed ones, a
    script (#!), text that isn't UTF-8 or has a NUL byte, a package launcher, a step that adds a server, a command or
    web address (directory_text.py), and an MCP server."""
    bad = []
    for p in sorted(x for x in folder.rglob("*") if x.is_file()):
        name = str(p.relative_to(folder))
        if p.suffix.lower() not in ALLOWED and p.name not in NAMED:
            bad.append(f"{name} (file type)")
        elif p.suffix.lower() not in IMAGES:
            data = p.read_bytes()
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                bad.append(f"{name} (not UTF-8)")
                continue
            if data.startswith(b"#!") or b"\0" in data:
                bad.append(f"{name} (script or NUL byte)")
            for pattern, what in ((LAUNCHERS, "runs a package"), (SERVER_STEPS, "adds an undeclared server")):
                if found := pattern.search(text):
                    line = text.count("\n", 0, found.start()) + 1
                    bad.append(f"{name} ({what}: {' '.join(found.group().split())!r} on line {line})")
            bad += findings(p.relative_to(folder).as_posix(), text)
    manifest = folder / ".claude-plugin" / "plugin.json"
    if (folder / ".mcp.json").exists() or (manifest.is_file() and "mcpServers" in manifest.read_text()):
        bad.append("an MCP server")
    return bad


def verify(root: Path) -> None:
    """Build the directory's copy of the checkout at `root` in a temporary folder; build() exits with what's wrong."""
    full = root / "plugin-full" if (root / "plugin-full").is_dir() else root / "plugin"
    with tempfile.TemporaryDirectory() as tmp:
        build(full, root / "plugin-skill" / "README.md", Path(tmp) / "plugin")
    print("the Claude directory's copy of the plugin: nothing it would refuse")


if __name__ == "__main__":
    if sys.argv[1] == "--verify":
        verify(Path(__file__).resolve().parents[1])
        sys.exit(0)
    if sys.argv[1] == "--check":
        found = refused(Path(sys.argv[2]))
        print("\n".join(found) or "nothing the directory would refuse")
        sys.exit(1 if found else 0)
    print(build(*(Path(a) for a in sys.argv[1:4])))
