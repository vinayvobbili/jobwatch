#!/usr/bin/env python3
"""Build the Windows app: an MSIX package for the Microsoft Store, and a plain installer (setup .exe), from this
checkout. Runs on Windows (CI's windows-app workflow); the pure parts (manifest, version, ._pth) are tested anywhere.

    python scripts/build_windows.py                        # stage, MSIX (placeholder identity), installer
    python scripts/build_windows.py --identity-name 12345Example.jobwatch --publisher CN=ABCD-1234 \\
        --publisher-name "Example Name"                    # the Store's identity, from Partner Center
    python scripts/build_windows.py --test-sign            # also a copy signed with a throwaway certificate,
                                                           # trusted on this machine only, to install and test

What goes in (dist/windows/stage): python.org's embeddable Python of this Python's exact version (x64), jobwatch
and its locked dependencies (uv.lock, with the score extra: the package is read-only, nothing can be added
later), compiled ahead (unchecked-hash .pyc: the package's files keep no reliable times), and jobwatch.exe plus
jobwatch-background.exe, built from packaging/windows/launcher.c (they run `pythonw -m jobwatch.winapp`).

The MSIX is unsigned: the Store signs what it publishes. Its Start menu entry is jobwatch.exe; its startup task
(on after the first launch, off in Settings > Apps > Startup) is jobwatch-background.exe. The person's data lives
outside the package (~/.config/jobwatch, ~/.local/share/jobwatch), so removing the app keeps it.

Needs: Windows, the Windows SDK (makeappx, signtool), Visual C++ build tools (cl, rc), uv, Pillow, and Inno
Setup 6 (iscc) for the installer.
"""

from __future__ import annotations

import argparse
import glob
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "packaging" / "windows"
OUT = ROOT / "dist" / "windows"
ARCH = "x64"  # the Store runs x64 packages on Arm PCs too (emulated)
EMBED = "https://www.python.org/ftp/python/{v}/python-{v}-embed-amd64.zip"
# The CI's stand-in identity; the Store's comes from Partner Center (Product identity), see store.md
TEST_IDENTITY = ("jobwatch.test", "CN=jobwatch-test", "jobwatch test build")
MIN_WINDOWS = "10.0.17763.0"     # Windows 10 1809: the oldest the Store still takes desktop packages for
TESTED_WINDOWS = "10.0.26100.0"  # Windows 11 24H2
DESCRIPTION = ("Watch company job boards, get a ranked daily digest of new matches, and track every application. "
               "Runs on your PC. You review and submit!")
ASSETS = {"Square44x44Logo.png": 44, "Square150x150Logo.png": 150, "StoreLogo.png": 50, "Wide310x150Logo.png": None}
ICON = ROOT / "jobwatch" / "static" / "icon-512.png"
LAUNCHERS = {"jobwatch.exe": "open", "jobwatch-background.exe": "background"}


def msix_version(version: str) -> str:
    """pyproject's version as the four numbers MSIX wants, the last 0 (the Store reserves it): 0.16.0 -> 0.16.0.0.
    A local or pre-release tail is dropped (0.16.1rc1+abc -> 0.16.1.0)."""
    m = re.match(r"(\d+)\.(\d+)(?:\.(\d+))?", version)
    if not m:
        raise ValueError(f"not a version: {version!r}")
    parts = [int(p or 0) for p in m.groups()]
    if any(p > 65535 for p in parts):
        raise ValueError(f"{version!r}: MSIX allows at most 65535 in each part")
    return ".".join(map(str, parts)) + ".0"


def project_version(pyproject: Path = ROOT / "pyproject.toml") -> str:
    m = re.search(r'^version\s*=\s*"([^"]+)"', pyproject.read_text(encoding="utf-8"), re.M)
    if not m:
        raise SystemExit(f"build_windows: no version in {pyproject}")
    return m.group(1)


def manifest(version: str, identity_name: str, publisher: str, publisher_name: str) -> str:
    """AppxManifest.xml: a full-trust desktop app with a Start menu entry and a startup task."""
    for what, value in (("identity name", identity_name), ("publisher", publisher)):
        if not value or value != value.strip():
            raise ValueError(f"the {what} is empty or has spaces around it: {value!r}")
    if not publisher.startswith("CN="):
        raise ValueError(f"the publisher is a certificate subject like CN=..., not {publisher!r}")
    q = quoteattr
    return f"""<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
  xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
  xmlns:desktop="http://schemas.microsoft.com/appx/manifest/desktop/windows10"
  xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
  IgnorableNamespaces="uap desktop rescap">
  <Identity Name={q(identity_name)} Publisher={q(publisher)} Version={q(msix_version(version))}
    ProcessorArchitecture="{ARCH}"/>
  <Properties>
    <DisplayName>jobwatch</DisplayName>
    <PublisherDisplayName>{escape(publisher_name)}</PublisherDisplayName>
    <Logo>Assets\\StoreLogo.png</Logo>
    <Description>{escape(DESCRIPTION)}</Description>
  </Properties>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="{MIN_WINDOWS}" MaxVersionTested="{TESTED_WINDOWS}"/>
  </Dependencies>
  <Resources>
    <Resource Language="en-us"/>
  </Resources>
  <Applications>
    <Application Id="App" Executable="jobwatch.exe" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName="jobwatch" Description={q(DESCRIPTION)} BackgroundColor="transparent"
        Square150x150Logo="Assets\\Square150x150Logo.png" Square44x44Logo="Assets\\Square44x44Logo.png">
        <uap:DefaultTile Wide310x150Logo="Assets\\Wide310x150Logo.png"/>
      </uap:VisualElements>
      <Extensions>
        <desktop:Extension Category="windows.startupTask" Executable="jobwatch-background.exe"
          EntryPoint="Windows.FullTrustApplication">
          <desktop:StartupTask TaskId="jobwatchPage" Enabled="true" DisplayName="jobwatch"/>
        </desktop:Extension>
      </Extensions>
    </Application>
  </Applications>
  <Capabilities>
    <Capability Name="internetClient"/>
    <rescap:Capability Name="runFullTrust"/>
  </Capabilities>
</Package>
"""


def with_site_packages(pth: str) -> str:
    """The embeddable Python's ._pth with Lib\\site-packages added (where jobwatch is installed). A ._pth makes
    Python ignore PYTHONPATH and the user's site folder, so nothing else on the PC leaks in."""
    lines = pth.splitlines()
    if "Lib\\site-packages" not in lines:
        at = next((i for i, line in enumerate(lines) if line.strip() == "."), len(lines))
        lines.insert(at + 1, "Lib\\site-packages")
    return "\n".join(lines) + "\n"


# ---- the Windows-only steps ----

def run(cmd: list | str, **kw) -> str:
    """Run a command (a string goes to Windows as it is, for cmd.exe's own quoting); its output, or exit."""
    shown = cmd if isinstance(cmd, str) else " ".join(map(str, cmd))
    print("+", shown, flush=True)
    done = subprocess.run(cmd if isinstance(cmd, str) else [str(c) for c in cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", **kw)
    if done.returncode:
        said = [line for line in (done.stdout + done.stderr).splitlines()
                if line.strip() and not line.startswith("Processing ")]  # MakeAppx names every file it packs
        tail = "\n".join(said[-40:])
        raise SystemExit(f"build_windows: {shown.split()[0]} failed ({done.returncode})\n{tail}")
    return done.stdout


def sdk_tool(name: str) -> Path:
    """makeappx.exe or signtool.exe from the newest Windows SDK (x64)."""
    found = shutil.which(name)
    if found:
        return Path(found)
    kits = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    hits = sorted(glob.glob(rf"{kits}\Windows Kits\10\bin\10.*\x64\{name}"))
    if not hits:
        raise SystemExit(f"build_windows: needs {name} (the Windows SDK)")
    return Path(hits[-1])


def msvc_env() -> dict[str, str]:
    """The environment vcvars64.bat sets up (cl, rc, link), found with vswhere."""
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / \
        "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.exists():
        raise SystemExit("build_windows: needs Visual Studio's C++ build tools (no vswhere.exe)")
    vs = run([vswhere, "-latest", "-products", "*", "-requires",
              "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"]).strip()
    if not vs:
        raise SystemExit("build_windows: no Visual Studio with the C++ x64 tools")
    bat = Path(vs) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
    out = run(f'cmd /d /s /c ""{bat}" >nul && set"')
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


def icons(stage: Path):
    from PIL import Image

    src = Image.open(ICON).convert("RGBA")
    assets = stage / "Assets"
    assets.mkdir(parents=True, exist_ok=True)
    for name, size in ASSETS.items():
        if size:
            src.resize((size, size), Image.LANCZOS).save(assets / name)
        else:  # the wide tile: the icon centred on a clear 310x150
            wide = Image.new("RGBA", (310, 150), (0, 0, 0, 0))
            wide.alpha_composite(src.resize((120, 120), Image.LANCZOS), (95, 15))
            wide.save(assets / name)
    src.save(stage / "jobwatch.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128),
                                            (256, 256)])


def launchers(stage: Path):
    env = msvc_env()
    path = next((v for k, v in env.items() if k.upper() == "PATH"), None)
    rc, cl = (shutil.which(name, path=path) for name in ("rc", "cl"))  # found on vcvars' PATH, not this one's
    if not (rc and cl):
        raise SystemExit("build_windows: vcvars64.bat gave no cl.exe or rc.exe")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copy(HERE / "launcher.c", work)
        shutil.copy(HERE / "launcher.rc", work)
        shutil.copy(stage / "jobwatch.ico", work)
        run([rc, "/nologo", "/fo", work / "launcher.res", work / "launcher.rc"], env=env, cwd=work)
        for exe, mode in LAUNCHERS.items():
            run([cl, "/nologo", "/O2", "/W4", "/WX", "/DUNICODE", "/D_UNICODE", f'/DMODE=L"{mode}"',
                 "launcher.c", "launcher.res", f"/Fe:{exe}", "/link", "/SUBSYSTEM:WINDOWS", "user32.lib"],
                env=env, cwd=work)
            shutil.copy(work / exe, stage / exe)


def python_and_jobwatch(stage: Path):
    """The embeddable Python of this interpreter's version, then jobwatch and its locked dependencies into it."""
    if platform.machine().lower() not in ("amd64", "x86_64"):
        raise SystemExit("build_windows: build on x64 Windows (the embeddable Python and wheels are x64)")
    version = platform.python_version()
    py = stage / "python"
    with tempfile.TemporaryDirectory() as tmp:
        zipped = Path(tmp) / "embed.zip"
        url = EMBED.format(v=version)
        print("+ download", url, flush=True)
        urllib.request.urlretrieve(url, zipped)
        with zipfile.ZipFile(zipped) as z:
            z.extractall(py)
        reqs = Path(tmp) / "requirements.txt"
        run(["uv", "export", "--frozen", "--no-dev", "--extra", "score", "--no-emit-project", "--no-hashes",
             "--format", "requirements-txt", "-o", reqs], cwd=ROOT)
        site = py / "Lib" / "site-packages"
        # the extra's packages are in the export already: jobwatch itself goes in plain, with no deps of its own
        run(["uv", "pip", "install", "--python", sys.executable, "--target", site, "-r", reqs], cwd=ROOT)
        run(["uv", "pip", "install", "--python", sys.executable, "--target", site, "--no-deps", ROOT], cwd=ROOT)
    for pth in py.glob("python3*._pth"):
        pth.write_text(with_site_packages(pth.read_text(encoding="utf-8")), encoding="utf-8")
    shutil.rmtree(site / "bin", ignore_errors=True)  # console scripts that name this build machine's Python
    run([sys.executable, "-m", "compileall", "-q", "-j", "0", "--invalidation-mode", "unchecked-hash", site])


def stage_app(stage: Path):
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    icons(stage)
    launchers(stage)
    python_and_jobwatch(stage)
    shutil.copy(ROOT / "LICENSE", stage / "LICENSE.txt")


RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}
BAD_CHARS = set('<>:"|?*%#{}^`[]')  # what an MSIX part name can't hold (OPC part names, URI-escaped)


def unpackable(stage: Path) -> list[str]:
    """The files under stage whose path MakeAppx refuses ("the filename ... syntax is incorrect"): a reserved device
    name, a character a package part name can't hold, a part starting with a dot or ending in a dot or space.
    Relative, with /."""
    bad = []
    for path in sorted(stage.rglob("*")):
        rel = path.relative_to(stage).as_posix()
        for part in rel.split("/"):
            # a name that is all extension (uv's --target leaves .lock) is refused too, and so is a _rels folder
            # anywhere (the package format keeps that name for its own relationships)
            if (part.split(".")[0].lower() in RESERVED or BAD_CHARS & set(part) or part.endswith((".", " "))
                    or part.startswith(".") or part.lower() == "_rels" or any(ord(c) < 32 for c in part)):
                bad.append(rel)
                break
    return bad


def drop_unpackable(stage: Path):
    """Remove what MakeAppx would refuse, only from the bundled packages (test data, mostly), saying what went."""
    for rel in unpackable(stage):
        if not rel.startswith("python/Lib/site-packages/"):
            raise SystemExit(f"build_windows: MakeAppx can't package {rel}")
        target = stage / rel
        if target.exists():
            print(f"- left out (MakeAppx can't hold its name): {rel}", flush=True)
            shutil.rmtree(target) if target.is_dir() else target.unlink()


def mapping_file(stage: Path, files: list[Path] | None = None) -> str:
    """MakeAppx's mapping file: every file under stage (or these of them), by its full path, to its place in the
    package."""
    lines = ["[Files]"]
    for path in files if files is not None else sorted(p for p in stage.rglob("*") if p.is_file()):
        lines.append(f'"{path}" "{path.relative_to(stage).as_posix().replace("/", chr(92))}"')
    return "\n".join(lines) + "\n"


def first_refused(items: list, packs) -> object | None:
    """The item that makes `packs(subset)` fail, by halving (MakeAppx says only that a name is wrong, not which):
    None when all of them pack. Assumes one culprit, or finds the first of several."""
    if packs(items):
        return None
    while len(items) > 1:
        half = items[: len(items) // 2]
        items = items[len(items) // 2:] if packs(half) else half
    return items[0]


def makeappx(mapping: Path, msix: Path) -> subprocess.CompletedProcess:
    return subprocess.run([str(sdk_tool("makeappx.exe")), "pack", "/o", "/h", "SHA256", "/f", str(mapping),
                           "/p", str(msix)], capture_output=True, text=True, encoding="utf-8", errors="replace")


def name_the_refused(stage: Path, out: Path) -> str:
    """After a failed pack: which of the bundled files MakeAppx refuses, found by packing halves of them, each time
    with the app's own files (the manifest names them)."""
    everything = sorted(p for p in stage.rglob("*") if p.is_file())
    site = stage / "python" / "Lib" / "site-packages"
    own = [p for p in everything if site not in p.parents]
    trial, probe = out / "probe-files.txt", out / "probe.msix"

    def packs(subset):
        trial.write_text(mapping_file(stage, own + subset), encoding="utf-8")
        ok = makeappx(trial, probe).returncode == 0
        probe.unlink(missing_ok=True)
        return ok

    if not packs([]):
        return "the app's own files (outside site-packages) already fail"
    bad = first_refused([p for p in everything if site in p.parents], packs)
    return f"MakeAppx refuses {bad.relative_to(stage)}" if bad else "every half packs alone"


def pack_msix(stage: Path, out: Path, version: str, identity: tuple[str, str, str]) -> Path:
    drop_unpackable(stage)
    (stage / "AppxManifest.xml").write_text(manifest(version, *identity), encoding="utf-8")
    msix = out / f"jobwatch-{msix_version(version)}-{ARCH}.msix"
    msix.unlink(missing_ok=True)
    # A mapping file, not /d: MakeAppx then names the line it refuses. Its whole output is kept beside the package.
    mapping = out / "makeappx-files.txt"
    mapping.write_text(mapping_file(stage), encoding="utf-8")
    log = out / "makeappx.log"
    done = makeappx(mapping, msix)
    log.write_text(done.stdout + done.stderr, encoding="utf-8")
    if done.returncode:
        said = [line for line in (done.stdout + done.stderr).splitlines() if "error" in line.lower()]
        raise SystemExit(f"build_windows: makeappx failed (all of it in {log})\n" + "\n".join(said[-20:])
                         + f"\n{name_the_refused(stage, out)}")
    (stage / "AppxManifest.xml").unlink()  # the installer's copy of the folder doesn't need it
    return msix


def test_sign(msix: Path, publisher: str) -> Path:
    """A copy signed with a new self-signed certificate whose subject is the publisher, trusted (TrustedPeople,
    this machine) so Add-AppxPackage takes it. For CI and a tester's own PC: never for the Store."""
    signed = msix.with_name(msix.stem + "-testsigned.msix")
    shutil.copy(msix, signed)
    pfx = msix.with_name("test-cert.pfx")
    script = (
        "Import-Module Microsoft.PowerShell.Security; Import-Module PKI; "
        f"$c = New-SelfSignedCertificate -Type Custom -Subject '{publisher}' -KeyUsage DigitalSignature "
        "-FriendlyName 'jobwatch test signing' -CertStoreLocation Cert:\\CurrentUser\\My "
        "-TextExtension @('2.5.29.37={text}1.3.6.1.5.5.7.3.3', '2.5.29.19={text}'); "
        "$p = ConvertTo-SecureString -String 'jobwatch-test' -Force -AsPlainText; "
        f"Export-PfxCertificate -Cert $c -FilePath '{pfx}' -Password $p | Out-Null; "
        f"Import-PfxCertificate -FilePath '{pfx}' -Password $p -CertStoreLocation Cert:\\LocalMachine\\TrustedPeople "
        "| Out-Null")
    # Windows PowerShell started from pwsh inherits pwsh's PSModulePath and then can't load its own PKI module
    # (no Cert: drive): start it with its own
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], env=env)
    run([sdk_tool("signtool.exe"), "sign", "/fd", "SHA256", "/f", pfx, "/p", "jobwatch-test", signed])
    pfx.unlink()
    return signed


def iscc() -> Path:
    found = shutil.which("iscc")
    if found:
        return Path(found)
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                 os.environ.get("LOCALAPPDATA") and str(Path(os.environ["LOCALAPPDATA"]) / "Programs")):
        if base and (Path(base) / "Inno Setup 6" / "ISCC.exe").exists():
            return Path(base) / "Inno Setup 6" / "ISCC.exe"
    raise SystemExit("build_windows: needs Inno Setup 6 for the installer (choco install innosetup), or "
                     "pass --no-installer")


def installer(stage: Path, out: Path, version: str) -> Path:
    plain = re.match(r"[\d.]+", version).group(0).rstrip(".")
    run([iscc(), "/Q", f"/DAppVersion={plain}", f"/DStage={stage}", f"/DOutputDir={out}", HERE / "jobwatch.iss"])
    return out / f"jobwatch-setup-{plain}.exe"


def main(argv: list[str] | None = None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--identity-name", default=TEST_IDENTITY[0], help="Package/Identity/Name from Partner Center")
    ap.add_argument("--publisher", default=TEST_IDENTITY[1], help="Package/Identity/Publisher (CN=...)")
    ap.add_argument("--publisher-name", default=TEST_IDENTITY[2], help="Package/Properties/PublisherDisplayName")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--test-sign", action="store_true", help="also a test-signed copy, trusted on this PC")
    ap.add_argument("--no-installer", action="store_true", help="the MSIX only")
    args = ap.parse_args(argv)
    if sys.platform != "win32":
        raise SystemExit("build_windows: runs on Windows (CI's windows-app workflow)")
    version = project_version()
    identity = (args.identity_name, args.publisher, args.publisher_name)
    manifest(version, *identity)  # a bad identity fails before the slow part
    args.out.mkdir(parents=True, exist_ok=True)
    stage = args.out / "stage"
    stage_app(stage)
    built = [pack_msix(stage, args.out, version, identity)]
    if args.test_sign:
        built.append(test_sign(built[0], args.publisher))
    if not args.no_installer:
        built.append(installer(stage, args.out, version))
    for path in built:
        print(f"built {path} ({path.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
