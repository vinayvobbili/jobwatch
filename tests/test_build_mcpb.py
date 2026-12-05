"""scripts/build_mcpb.py: only the bundle's own files go in, with no secret among them, and what is packed starts.
No uv, npx or network here: CI's desktop-extension jobs build it for real and install it on each system."""

import importlib.util
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("build_mcpb", ROOT / "scripts" / "build_mcpb.py")
mcpb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mcpb)
clean = mcpb._load("clean_install")


def staged(tmp_path: Path, desktop: Path = ROOT / "desktop", **more) -> Path:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    mcpb.stage(desktop, bundle, **more)
    return bundle


def wheel(tmp_path: Path, **members) -> Path:
    path = tmp_path / "jobwatch-1.0.0-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as z:
        for name, text in ({"jobwatch/__init__.py": ""} | members).items():
            z.writestr(name, text)
    return path


def test_the_packed_extension_starts_and_takes_a_first_search(tmp_path):
    """The bundle as Claude Desktop runs it: unpacked, its entry point, the manifest's watchlist setting, a new
    home. (This Python stands in for the one uv would install.)"""
    out = tmp_path / "x.mcpb"
    mcpb.pack(staged(tmp_path), out, 0)
    ext, home = tmp_path / "extension", tmp_path / "home"
    with zipfile.ZipFile(out) as z:
        z.extractall(ext)
    manifest = json.loads((ext / "manifest.json").read_text())
    default = manifest["user_config"]["watchlist"]["default"].replace("${HOME}", str(home))
    env = clean.clean_env(home, tmp_path) | {"JOBWATCH_CONFIG": default}
    replies = clean.session([sys.executable, str(ext / manifest["server"]["entry_point"])], env,
                            [("list_boards", {}), ("set_search", clean.SEARCH), ("list_boards", {})])
    assert "set_search: a first search saved and read back" in clean.first_run(replies)
    assert Path(default).is_file()


def test_only_the_bundles_own_files_go_in_and_equal_inputs_pack_to_equal_bytes(tmp_path):
    desktop = tmp_path / "desktop"
    desktop.mkdir()
    for name in mcpb.FILES:
        (desktop / name).write_bytes((ROOT / "desktop" / name).read_bytes())
    (desktop / ".env").write_text("TOKEN=made-up")
    (desktop / "uv.lock").write_text("stale")
    bundle = staged(tmp_path, desktop)
    for out in ("one.mcpb", "two.mcpb"):
        mcpb.pack(bundle, tmp_path / out, 1_800_000_000)
    assert (tmp_path / "one.mcpb").read_bytes() == (tmp_path / "two.mcpb").read_bytes()
    with zipfile.ZipFile(tmp_path / "one.mcpb") as z:
        assert z.namelist() == sorted(mcpb.FILES)
    assert mcpb.audit(bundle) == []


def test_a_checkout_bundle_carries_its_wheel_and_names_the_commit(tmp_path):
    bundle = staged(tmp_path, wheel=wheel(tmp_path), label="1a2b3c4")
    manifest = json.loads((bundle / "manifest.json").read_text())
    version = json.loads((ROOT / "desktop" / "manifest.json").read_text())["version"]
    assert manifest["version"] == f"{version}+1a2b3c4"
    assert 'jobwatch = { path = "wheels/jobwatch-1.0.0-py3-none-any.whl" }' in (bundle / "pyproject.toml").read_text()
    assert mcpb.audit(bundle) == []


def test_a_secret_a_private_file_or_this_machines_paths_stop_the_build(tmp_path):
    home = Path("/home/marisol")
    leak = wheel(tmp_path, **{"jobwatch/keys.py": "KEY = 'sk-ant-" + "a1" * 20 + "'",
                              "jobwatch/jobwatch.yaml": "resume: /home/marisol/resume.pdf"})
    bundle = staged(tmp_path, wheel=leak, label="1a2b3c4")
    (bundle / "notes.txt").write_text("stray")
    (bundle / "uv.lock").write_text('source = { registry = "https://user:pw@packages.initech.example/simple" }')
    found = "\n".join(mcpb.audit(bundle, home))
    for why in ("keys.py: looks like an Anthropic key", "jobwatch.yaml: a private kind of file",
                "jobwatch.yaml: names this machine's home folder", "notes.txt: not a file of the bundle",
                "uv.lock: names an index other than PyPI"):
        assert why in found
    assert "user:pw" not in found and "a1a1" not in found  # saying why never repeats the secret


def test_this_machines_uv_settings_never_reach_the_lock():
    env = mcpb.uv_env({"PATH": "/usr/bin", "UV_INDEX_URL": "https://u:p@packages.initech.example", "UV_NO_CACHE": "1",
                       "UV_EXTRA_INDEX_URL": "x"})
    assert env == {"PATH": "/usr/bin", "UV_NO_CACHE": "1"}


def test_the_wheel_is_built_from_tracked_files_only(tmp_path):
    repo, out = tmp_path / "repo", tmp_path / "out"
    (repo / "jobwatch").mkdir(parents=True)
    (repo / "jobwatch" / "app.py").write_text("committed")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "jobwatch/app.py"], check=True)
    (repo / "jobwatch" / "app.py").write_text("changed since")
    (repo / "jobwatch" / "mine.yaml").write_text("never added")
    assert mcpb.export_tracked(repo, out, "jobwatch") == ["jobwatch/mine.yaml"]
    assert (out / "jobwatch" / "app.py").read_text() == "changed since"
    assert not (out / "jobwatch" / "mine.yaml").exists()


def test_a_bundle_some_computer_could_not_install_is_not_left_behind(tmp_path, monkeypatch):
    fake = type("Clean", (), {"install": staticmethod(lambda *a: []), "gaps": staticmethod(clean.gaps),
                              "check_platforms": staticmethod(lambda *a: ["x86_64-apple-darwin: needs a build: x"])})
    monkeypatch.setattr(mcpb, "_load", lambda name: fake)
    bundle = tmp_path / "x.mcpb"
    bundle.write_bytes(b"")
    with pytest.raises(SystemExit, match="couldn't install"):
        mcpb.trial(bundle, "uv", False)
    assert not bundle.exists()
