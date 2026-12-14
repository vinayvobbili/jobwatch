"""scripts/build_windows.py's pure parts: the MSIX version, the manifest the Store reads, and the embeddable
Python's ._pth. CI's windows-app workflow builds, installs and runs the real thing."""

import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("build_windows", ROOT / "scripts" / "build_windows.py")
bw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bw)

NS = {"m": "http://schemas.microsoft.com/appx/manifest/foundation/windows10",
      "desktop": "http://schemas.microsoft.com/appx/manifest/desktop/windows10",
      "rescap": "http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"}


@pytest.mark.parametrize("version, want", [("0.16.0", "0.16.0.0"), ("1.2", "1.2.0.0"), ("0.16.1rc1+abc", "0.16.1.0")])
def test_msix_version_has_four_parts_ending_in_zero(version, want):
    assert bw.msix_version(version) == want


def test_msix_version_refuses_what_msix_cannot_hold():
    with pytest.raises(ValueError):
        bw.msix_version("1.70000.0")


def test_manifest_names_the_store_identity_the_start_entry_and_the_startup_task():
    root = ET.fromstring(bw.manifest("0.16.0", "12345Globex.jobwatch", "CN=ABCD-1234", "Globex & Sons"))
    ident = root.find("m:Identity", NS)
    assert (ident.get("Name"), ident.get("Publisher"), ident.get("Version")) == \
        ("12345Globex.jobwatch", "CN=ABCD-1234", "0.16.0.0")
    assert root.find("m:Properties/m:PublisherDisplayName", NS).text == "Globex & Sons"
    app = root.find("m:Applications/m:Application", NS)
    assert (app.get("Executable"), app.get("EntryPoint")) == ("jobwatch.exe", "Windows.FullTrustApplication")
    ext = app.find("m:Extensions/desktop:Extension", NS)
    assert ext.get("Executable") == "jobwatch-background.exe"
    assert ext.find("desktop:StartupTask", NS).get("Enabled") == "true"
    assert root.find("m:Capabilities/rescap:Capability", NS).get("Name") == "runFullTrust"
    for name in bw.ASSETS:  # every asset the manifest names is one the build makes
        assert name in bw.manifest("0.16.0", *bw.TEST_IDENTITY)


@pytest.mark.parametrize("publisher", ["Globex", "", " CN=ABCD"])
def test_manifest_refuses_a_publisher_that_is_not_a_certificate_subject(publisher):
    with pytest.raises(ValueError):
        bw.manifest("0.16.0", "12345Globex.jobwatch", publisher, "Globex")


def test_unpackable_names_what_makeappx_refuses(tmp_path):
    site = tmp_path / "python" / "Lib" / "site-packages"
    for rel in ("pkg/ok_file.py", "pkg/data/aux.py", "pkg/tests/[case].txt", "pkg/a%20b.txt", "pkg/~ok.txt", ".lock",
                "pkg/tpl/_rels/item1.xml.rels"):
        (site / rel).parent.mkdir(parents=True, exist_ok=True)
        (site / rel).write_text("x")
    names = {p.rsplit("/", 1)[-1] for p in bw.unpackable(tmp_path)}
    assert names == {"aux.py", "[case].txt", "a%20b.txt", ".lock", "_rels", "item1.xml.rels"}
    bw.drop_unpackable(tmp_path)
    assert bw.unpackable(tmp_path) == [] and (site / "pkg" / "ok_file.py").exists()


@pytest.mark.parametrize("bad", [0, 6, 12])
def test_first_refused_halves_down_to_the_one_file_that_fails(bad):
    items = list(range(13))
    assert bw.first_refused(items, lambda subset: bad not in subset) == bad
    assert bw.first_refused(items, lambda subset: True) is None


def test_pth_gains_site_packages_once_and_keeps_the_rest():
    embedded = "python313.zip\n.\n\n# Uncomment to run site.main() automatically\n#import site\n"
    once = bw.with_site_packages(embedded)
    assert once.splitlines()[:3] == ["python313.zip", ".", "Lib\\site-packages"]
    assert "#import site" in once
    assert bw.with_site_packages(once) == once
