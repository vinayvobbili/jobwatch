"""The extension's packaging and icon tools (chrome-extension/tools)."""

import json
import re
import struct
import sys
import zipfile
import zlib
from pathlib import Path

import pytest

from tests.ext_files import names as ext_names
from tests.ext_files import text as ext_text

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
sys.path.insert(0, str(EXT / "tools"))
import make_icons  # noqa: E402
import make_pip  # noqa: E402
import package  # noqa: E402
import store_assets  # noqa: E402

live_check = pytest.importorskip("live_check")  # imports the harness, which needs nothing installed to import


def test_the_dropdown_probe_asks_for_a_link_and_a_box(capsys):
    combo_probe = pytest.importorskip("combo_probe")
    with pytest.raises(SystemExit):
        combo_probe.main([])
    assert "url, box" in capsys.readouterr().err


def test_the_store_zip_holds_only_what_the_browser_loads(tmp_path):
    target = package.build(tmp_path, expected_version=package.package_version())
    manifest = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))["version"]
    assert target.name == f"jobwatch-extension-{manifest}.zip"  # the manifest's version: may be the next release's
    names = set(zipfile.ZipFile(target).namelist())
    assert {"manifest.json", "background.js", "logic.js", "page.js", "sidepanel.js", "sidepanel.html",
            "options.html", "job-lists.js", "look.js",
            "icons/icon128.png", "THIRD_PARTY_NOTICES"} <= names
    assert not any(n.startswith(("demo/", "tools/")) or n.endswith(".md") for n in names)


def test_the_zip_holds_every_script_the_manifest_runs_and_the_panels_load(tmp_path):
    manifest = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))
    names = set(zipfile.ZipFile(package.build(tmp_path)).namelist())
    scripts = {js for script in manifest["content_scripts"] for js in script["js"]}
    shown = {"page-bridge.js", "read-posting.js", "passive.js", "job-lists.js", *ext_names("logic.js")}
    assert shown <= scripts <= names
    # injected or loaded by a page, not named in the manifest
    assert {"reply.js", "lib.js", *ext_names("page.js", "sidepanel.js")} <= names


def test_the_zip_refuses_a_manifest_missing_a_content_script(tmp_path):
    root = tmp_path / "ext"
    root.mkdir()
    for name in ("background.js", "sidepanel.html", "options.html", "icons/icon128.png"):
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_bytes(b"x")
    (root / "manifest.json").write_text(json.dumps({
        "version": "1.0.0", "background": {"service_worker": "background.js"},
        "side_panel": {"default_path": "sidepanel.html"}, "options_page": "options.html",
        "icons": {"128": "icons/icon128.png"},
        "content_scripts": [{"matches": ["https://example.com/*"], "js": ["gone.js"]}]}))
    with pytest.raises(SystemExit, match=r"gone\.js"):
        package.check_manifest(root)


def test_the_zip_refuses_a_manifest_that_is_behind_the_package(tmp_path):
    with pytest.raises(SystemExit, match="bump them together"):
        package.build(tmp_path, expected_version="9.9.9")


def test_the_zip_may_be_ahead_of_the_package_it_is_submitted_before_the_release(tmp_path):
    """The store's review takes days: the extension carries the next release's version while the package is behind."""
    manifest = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))["version"]
    assert package.build(tmp_path, expected_version="0.1.0").name == f"jobwatch-extension-{manifest}.zip"
    assert package.version_tuple("0.9.0") < package.version_tuple("0.10.0")  # numbers, not text


def test_the_manifest_version_is_not_behind_the_package():
    manifest = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))["version"]
    assert package.version_tuple(manifest) >= package.version_tuple(package.package_version())


def test_the_store_notes_are_for_the_version_in_the_manifest_and_fit_the_dashboards_host_box():
    """CHROMEWEBSTORE.md is what gets pasted into the dashboard: it names the zip that is built, and the one box for
    every host (a hard 1,000 characters) is not longer than that."""
    version = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))["version"]
    notes = (EXT / "CHROMEWEBSTORE.md").read_text(encoding="utf-8")
    assert f"## Paste blocks for {version}" in notes and f"dist/jobwatch-extension-{version}.zip" in notes
    section = notes.split("### Host permission justification", 1)[1].split("\n### ", 1)[0]
    paste = "\n\n".join(section.split("\n\n")[2:]).strip()  # after the heading line and the one intro paragraph
    assert paste.startswith("Local app (") and "Ladders" in paste
    assert len(paste) <= 1000, f"the host permission box takes 1,000 characters, this is {len(paste)}"


def test_the_live_check_prints_a_line_per_field():
    reply = {"ok": True, "info": {"title": "Platform Engineer", "company": "Initech"}, "items": [
        {"question": "First name", "kind": "text", "source": "details", "value": "Jordan", "checked": True},
        {"question": "What are your salary expectations?", "kind": "text", "source": "details", "value": "180K"},
        {"question": "Gender", "kind": "select", "source": "details", "value": "Decline to answer",
         "options": ["Male", "Female", "Decline"], "filled": True},
        {"question": "How did you hear about us? " * 5, "kind": "textarea", "source": "none", "value": ""},
    ]}
    out = live_check.report("https://jobs.example.com/apply", reply).splitlines()
    assert out[1] == "  Platform Engineer at Initech: 4 fields (3 details, 1 none)"
    assert out[2].startswith("  [x] details  text") and out[2].endswith("Jordan")
    assert out[3].startswith("  [ ] details")
    assert out[4].endswith("Decline to answer [3 options] (already filled)")
    assert "…" in out[5]
    assert live_check.report("u", {"ok": False, "error": "No form fields"}) == "u\n  could not scan: No form fields"


def test_the_store_composition_makes_screenshots_of_the_size_the_store_requires(tmp_path):
    """The compose step on blank images, in a plain Chromium (no extension); skips without Playwright."""
    sync_api = pytest.importorskip("playwright.sync_api")
    blank = tmp_path / "blank.png"
    blank.write_bytes((EXT / "icons" / "icon128.png").read_bytes())
    with sync_api.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:  # no Chromium installed
            pytest.skip(f"Chromium unavailable: {exc}")
        try:
            context = browser.new_context()
            two = store_assets.compose(context, "Title", "Subtitle", [blank, blank], tmp_path / "two.png")
            one = store_assets.compose(context, "Title", "Subtitle", [blank], tmp_path / "one.png")
            small = store_assets.render(context, store_assets.promo_small_html(blank), store_assets.PROMO,
                                        tmp_path / "small.png")
            marquee = store_assets.render(context, store_assets.promo_marquee_html(blank, blank),
                                          store_assets.MARQUEE, tmp_path / "marquee.png")
        finally:
            browser.close()
    for path, size in [(two, store_assets.SCREEN), (one, store_assets.SCREEN), (small, store_assets.PROMO),
                       (marquee, store_assets.MARQUEE)]:
        assert struct.unpack(">II", path.read_bytes()[16:24]) == size


def test_the_caption_band_leaves_the_rest_of_the_screenshot_to_the_capture():
    assert store_assets.FORM_W + store_assets.PANEL_W == store_assets.SCREEN[0]
    assert store_assets.CAPTION_H + store_assets.BODY_H == store_assets.SCREEN[1]
    assert "split" in store_assets.stage_html("t", "s", [EXT / "icons" / "icon16.png"] * 2)


def test_the_live_check_samples_one_form_per_kind_of_board():
    from jobwatch.models import Job

    jobs = [Job("greenhouse", "initech", "1", "SRE", "https://job-boards.greenhouse.io/initech/jobs/1"),
            Job("greenhouse", "globex", "2", "SRE", "https://careers.globex.example/jobs?gh_jid=2"),
            Job("greenhouse", "initech", "3", "Older", "https://job-boards.greenhouse.io/initech/jobs/3"),
            Job("lever", "umbrella", "4", "SRE", "https://jobs.lever.co/umbrella/4"),
            Job("ashby", "hooli", "5", "SRE", "https://jobs.ashbyhq.com/hooli/5"),
            Job("workday", "acme", "6", "SRE", "https://acme.wd5.myworkdayjobs.com/x/job/6")]
    assert live_check.samples(jobs) == {
        "greenhouse": "https://job-boards.greenhouse.io/initech/jobs/1",
        "greenhouse embedded": "https://careers.globex.example/jobs?gh_jid=2",
        "lever": "https://jobs.lever.co/umbrella/4/apply",
        "ashby": "https://jobs.ashbyhq.com/hooli/5/application",
    }


def test_the_committed_icons_are_the_ones_the_tool_draws():
    for size in make_icons.SIZES:
        png = (EXT / "icons" / f"icon{size}.png").read_bytes()
        assert struct.unpack(">II", png[16:24]) == (size, size)
        committed, drawn = _pixels(png), _pixels(make_icons.render_png(size))
        # one level of a channel apart is the platform's float maths (macOS drew them, CI is Linux), not another icon
        assert len(committed) == len(drawn) and max(abs(a - b) for a, b in zip(committed, drawn, strict=True)) <= 1


def _pixels(png: bytes) -> bytes:
    """The rows inside one of the tool's PNGs (one IDAT chunk): zlib builds differ in how they compress them."""
    at = png.index(b"IDAT")
    return zlib.decompress(png[at + 4:at + 4 + struct.unpack(">I", png[at - 4:at])[0]])


def test_pip_can_be_copied_from_the_page_and_has_every_pose_the_extension_asks_for():
    fresh = make_pip.build()  # fails if the page moved the drawing from where the tool looks
    shipped = (EXT / "pip.js").read_text(encoding="utf-8")
    asked = set()
    for name in ("sidepanel.js", "options.js"):
        source = ext_text(name)
        for call in re.findall(r"(?:\bpip|pipNote|JWPip\.mascot)\(([^()]*?'[a-z]+'[^()]*)", source):
            asked |= set(re.findall(r"'([a-z]+)'", call.split(",")[0]))
    assert {"waving", "dozing", "celebrating", "worried", "reading"} <= asked
    for mood in asked:
        assert f"\n  {mood}: {{" in shipped and f"\n  {mood}: {{" in fresh["pip.js"], mood


def test_the_e2e_tests_wait_with_functions_not_expression_strings():
    # An extension page's CSP forbids eval, which Playwright uses to poll an expression string: it passes only when the
    # first look already holds (the theme test failed on CI's Chromium for that). A "() => ..." function always works.
    source = (EXT.parent / "tests" / "test_extension_e2e.py").read_text(encoding="utf-8")
    calls = re.findall(r"wait_for_function\(\s*(.{0,8})", source)
    assert calls and not [c for c in calls if not c.startswith(('"() =>', "f\"() =>"))], calls


def test_prod_check_reads_the_token_file_without_its_newline(tmp_path):
    import prod_check

    (tmp_path / "extension-token").write_text("abc123\n", encoding="utf-8")
    assert prod_check.served_token(tmp_path) == "abc123"


def test_the_first_run_walk_gives_jobwatch_nothing_of_the_person_running_it(tmp_path):
    import first_run

    env = first_run.fresh_env(tmp_path, {"ANTHROPIC_API_KEY": "x", "PATH": "/opt/mine", "JOBWATCH_CACHE": "/mine"})
    assert env["PATH"] == "/usr/bin:/bin" and env["JOBWATCH_CONFIG"].startswith(str(tmp_path))
    assert "ANTHROPIC_API_KEY" not in env and "JOBWATCH_CACHE" not in env


def test_the_form_audit_presses_only_what_opens_a_form():
    import form_audit

    assert all(form_audit.OPENS.match(t) for t in ("Apply", "Apply for This Job", "Apply Manually", "I'm interested"))
    assert not any(form_audit.OPENS.match(t) for t in ("Submit application", "Submit", "Apply with LinkedIn", "Next"))
