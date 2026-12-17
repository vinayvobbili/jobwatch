"""The plugin as other coding agents install it (Codex, GitHub Copilot CLI, Gemini CLI, Antigravity) and the ZIP
for the ChatGPT directory: each runs the release it pins, and names files that exist."""

import importlib.util
import json
import re
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(), re.M).group(1)
# Each agent's server settings, from the repository's root
SERVERS = ("plugin/mcp.json", "plugin/mcp_config.json", "gemini-extension.json", "mcp_config.json")
# The directory branch keeps the full plugin in plugin-full/ and a skills-only copy in plugin/
FULL = ROOT / "plugin-full" if (ROOT / "plugin-full").is_dir() else ROOT / "plugin"


def read(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def at(path: str) -> Path:
    return FULL / path.removeprefix("plugin/") if path.startswith("plugin/") else ROOT / path


@pytest.mark.parametrize("path", SERVERS)
def test_each_agents_server_runs_this_release_with_nothing_to_fill_in(path):
    text = at(path).read_text()
    server = json.loads(text)["mcpServers"]["jobwatch"]
    assert [server["command"], *server["args"]] == ["uvx", "--from", f"jobwatch=={VERSION}", "jobwatch-mcp"]
    # only Claude fills in ${user_config.*}: the others pass it to the server as written
    assert "${" not in text


def test_the_manifests_and_marketplaces_agree():
    portable = json.loads((FULL / "plugin.json").read_text())
    assert portable["name"] == "jobwatch" and portable["version"] == VERSION
    assert read("gemini-extension.json")["version"] == VERSION
    antigravity = read(".antigravity-plugin/plugin.json")
    assert antigravity["version"] == VERSION and (ROOT / antigravity["logo"]).is_file()
    interface = portable["extensions"]["com.openai"]["interface"]
    assert (FULL / interface["logo"]).is_file()
    codex = read(".agents/plugins/marketplace.json")["plugins"][0]
    copilot = read(".github/plugin/marketplace.json")["plugins"][0]
    assert codex["source"] == {"source": "local", "path": "./plugin"} and copilot["source"] == "./plugin"


def test_geminis_copy_of_the_skill_is_the_plugins():
    # Gemini CLI loads skills/ at the repository's root only; a symlink would break a Windows checkout
    skill = "skills/jobwatch/SKILL.md"
    assert (ROOT / skill).read_text() == (FULL / skill).read_text(), f"copy plugin/{skill} over {skill}"


def test_the_server_ignores_a_placeholder_the_agent_left_unfilled(monkeypatch):
    mcp_server = pytest.importorskip("jobwatch.mcp_server")
    ran = []
    monkeypatch.setattr(mcp_server.server, "run", lambda: ran.append(True))
    monkeypatch.setattr(mcp_server, "use_system_trust", lambda: None)
    monkeypatch.setenv("JOBWATCH_CONFIG", "${user_config.watchlist}")
    mcp_server.main()
    assert ran and "JOBWATCH_CONFIG" not in mcp_server.os.environ


@pytest.mark.skipif(FULL.name != "plugin", reason="built from main's layout")
def test_the_chatgpt_directory_zip_is_the_skill_alone(tmp_path):
    spec = importlib.util.spec_from_file_location("openai_plugin", ROOT / "scripts" / "openai_plugin.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    with zipfile.ZipFile(builder.build(ROOT, tmp_path)) as z:
        assert set(z.namelist()) == {"plugin.json", "skills/jobwatch/SKILL.md", "LICENSE", "assets/logo.png"}
        manifest = json.loads(z.read("plugin.json"))
        skill = z.read("skills/jobwatch/SKILL.md").decode()
    assert manifest["version"] == VERSION and "mcpServers" not in manifest
    interface = manifest["extensions"]["com.openai"]["interface"]
    assert len(interface["displayName"]) <= 30 and len(interface["shortDescription"]) <= 30
    assert all(len(p) <= 128 for p in interface["defaultPrompt"]) and len(interface["defaultPrompt"]) <= 3
    assert "claude mcp add" not in skill and "## The daily loop" in skill
