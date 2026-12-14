# Installs the built Windows app as a person would, starts it, checks the page answers, and uninstalls it, checking
# the person's data stays. Run by .github/workflows/windows-app.yml after scripts/build_windows.py --test-sign;
# by hand on a Windows PC (as administrator, for the test certificate) with the files that built:
#   pwsh scripts/windows_app_check.ps1 -Msix dist\windows\jobwatch-0.16.0.0-x64-testsigned.msix -Installer dist\windows\jobwatch-setup-0.16.0.exe
#
# What it cannot show: a sign-in (the startup task and the installer's Startup shortcut are checked as registered
# and by running their program, not by signing in), what a browser shows (the page is checked over HTTP), the
# Store's own install and signing, and SmartScreen's prompt on the unsigned installer.
param([string]$Msix = '', [string]$Installer = '', [int]$Port = 8765)

$ErrorActionPreference = 'Continue'
$Url = "http://127.0.0.1:$Port/"
$Failures = New-Object System.Collections.Generic.List[string]
$tmp = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { $env:TEMP }
$Summary = if ($env:GITHUB_STEP_SUMMARY) { $env:GITHUB_STEP_SUMMARY } else { Join-Path $tmp 'jobwatch-app-summary.md' }
Add-Content -Path $Summary -Value "## jobwatch Windows app ($([System.Environment]::OSVersion.VersionString))`n" -Encoding utf8

function Say([string]$text) { Write-Host $text; Add-Content -Path $Summary -Value $text -Encoding utf8 }
function Block([string]$title, $body) {
    $text = ($body | Out-String).TrimEnd()
    Write-Host "--- $title`n$text"
    Add-Content -Path $Summary -Encoding utf8 -Value "<details><summary>$title</summary>`n`n``````text`n$text`n```````n`n</details>`n"
}
function Check([string]$name, [bool]$ok, [string]$detail = '') {
    if ($ok) { Say "- PASS $name" } else { Say "- FAIL $name $detail"; $Failures.Add($name) }
}
function Page-Server {
    try { (Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5).Headers['Server'] } catch { '' }
}
function Wait-Page([int]$seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) { if ("$(Page-Server)" -like 'jobwatch/*') { return $true }; Start-Sleep -Seconds 2 }
    return $false
}
function Wait-NoPage([int]$seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) { if (-not "$(Page-Server)") { return $true }; Start-Sleep -Seconds 2 }
    return $false
}
# The page's processes: pythonw running jobwatch.winapp from the given folder
function App-Processes([string]$folder) {
    @(Get-CimInstance Win32_Process | Where-Object {
        $_.Name -eq 'pythonw.exe' -and $_.ExecutablePath -and $_.ExecutablePath.StartsWith($folder, 'OrdinalIgnoreCase')
    })
}
function Stop-App([string]$folder) { App-Processes $folder | ForEach-Object { Stop-Process -Id $_.ProcessId -Force } }

# The person's data, made up, where every jobwatch looks: a watchlist of fictional companies that checks no boards
$cfgDir = Join-Path $HOME '.config\jobwatch'
$cfg = Join-Path $cfgDir 'config.yaml'
$state = Join-Path $HOME '.local\share\jobwatch\state.db'
New-Item -ItemType Directory -Force -Path $cfgDir | Out-Null
# UTF-8 without a byte-order mark (Windows PowerShell's -Encoding utf8 adds one)
[System.IO.File]::WriteAllText($cfg, @'
companies:
  - greenhouse:globex
  - ashby:initech
fetch_every: off
filters:
  titles: ["engineer"]
'@, (New-Object System.Text.UTF8Encoding $false))
$cfgHash = (Get-FileHash $cfg).Hash

function Data-Kept([string]$when) {
    Check "$when`: the watchlist is still there, unchanged" ((Test-Path $cfg) -and (Get-FileHash $cfg).Hash -eq $cfgHash)
    Check "$when`: the job store (state.db) is still there" (Test-Path $state) $state
}

# ---------------- the Store package (MSIX) ----------------
if ($Msix) {
    Say "### MSIX: $(Split-Path $Msix -Leaf) ($([math]::Round((Get-Item $Msix).Length / 1MB, 1)) MB)"
    $added = $true
    try { Add-AppxPackage -Path $Msix -ErrorAction Stop } catch { $added = $false; Block 'Add-AppxPackage' $_ }
    Check 'the package installs (Add-AppxPackage)' $added
    $pkg = Get-AppxPackage | Where-Object { $_.Name -like '*jobwatch*' } | Select-Object -First 1
    Check 'Windows lists the package' ($null -ne $pkg)
    if ($pkg) {
        $pfn = $pkg.PackageFamilyName
        $loc = $pkg.InstallLocation
        Block 'Get-AppxPackage' ($pkg | Format-List Name, Version, Architecture, PackageFamilyName, InstallLocation, SignatureKind)
        $start = @(Get-StartApps | Where-Object { $_.AppID -eq "$pfn!App" })
        Block 'Get-StartApps (the Start menu entry)' $start
        Check 'the Start menu has a jobwatch entry' ($start.Count -eq 1 -and $start[0].Name -eq 'jobwatch')
        $m = [xml](Get-Content (Join-Path $loc 'AppxManifest.xml') -Raw)
        $ns = New-Object System.Xml.XmlNamespaceManager($m.NameTable)
        $ns.AddNamespace('d', 'http://schemas.microsoft.com/appx/manifest/desktop/windows10')
        Check 'the package declares its startup task' ($null -ne $m.SelectSingleNode('//d:StartupTask[@TaskId="jobwatchPage"]', $ns))

        # the Start menu icon: what a click runs
        Start-Process "shell:AppsFolder\$pfn!App"
        $up = Wait-Page 120
        Check 'clicking the Start menu entry starts the page (it answers on 8765)' $up
        $procs = @(App-Processes $loc)  # @(): a function's one result comes back as itself, with no Count
        Block 'the page processes' ($procs | Format-List ProcessId, ExecutablePath, CommandLine)
        Check 'the page runs from the package, as pythonw (no console)' ($procs.Count -eq 1)
        Check 'the page writes the person''s data outside the package' (Test-Path $state) $state
        $log = Join-Path $env:LOCALAPPDATA "Packages\$pfn\LocalCache\Local\jobwatch\app.log"
        if (Test-Path $log) { Block 'app.log (in the package''s own folder)' (Get-Content $log -Tail 20) }

        # a second click while it runs: a tab, not a second page
        Start-Process "shell:AppsFolder\$pfn!App"
        Start-Sleep -Seconds 15
        Check 'a second click leaves one page running' (@(App-Processes $loc).Count -eq 1)

        # the startup task's program, in the package, with no page running: starts it (no tab)
        Stop-App $loc
        Check 'the page stopped' (Wait-NoPage 30)
        $bg = Join-Path $loc 'jobwatch-background.exe'
        $ran = $true
        try { Invoke-CommandInDesktopPackage -PackageFamilyName $pfn -AppId App -Command $bg -ErrorAction Stop }
        catch { $ran = $false; Block 'Invoke-CommandInDesktopPackage' $_ }
        Check 'the startup task''s program starts the page' ($ran -and (Wait-Page 120))

        # uninstall: the app and its running page go, the person's data stays
        $removed = $true
        try { Remove-AppxPackage -Package $pkg.PackageFullName -ErrorAction Stop } catch { $removed = $false; Block 'Remove-AppxPackage' $_ }
        Check 'the package uninstalls (Remove-AppxPackage)' $removed
        $left = @(App-Processes $loc)
        if ($left.Count) { Say "- NOTE the page was still running after Remove-AppxPackage: stopping it"; Stop-App $loc }
        Check 'after uninstall, the page no longer answers' (Wait-NoPage 60)
        Check 'after uninstall, Windows no longer lists the package' ($null -eq (Get-AppxPackage | Where-Object { $_.PackageFamilyName -eq $pfn }))
        Check 'after uninstall, its files are gone' (-not (Test-Path (Join-Path $loc 'jobwatch.exe')))
        Data-Kept 'MSIX'
    }
}

# ---------------- the downloadable installer (Inno Setup) ----------------
if ($Installer) {
    Say "### Installer: $(Split-Path $Installer -Leaf) ($([math]::Round((Get-Item $Installer).Length / 1MB, 1)) MB)"
    $logFile = Join-Path $tmp 'jobwatch-setup.log'
    $p = Start-Process -FilePath $Installer -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/TASKS=startup', "/LOG=$logFile" -Wait -PassThru
    Check 'the installer exits 0' ($p.ExitCode -eq 0) "exit $($p.ExitCode)"
    $app = Join-Path $env:LOCALAPPDATA 'Programs\jobwatch'
    Check 'it installs for the user, without admin rights (in their own Programs folder)' (Test-Path (Join-Path $app 'jobwatch.exe')) $app
    $menu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\jobwatch.lnk'
    $startup = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup\jobwatch.lnk'
    Check 'the Start menu has a jobwatch shortcut' (Test-Path $menu) $menu
    Check 'a sign-in shortcut starts it in the background' (Test-Path $startup) $startup

    Start-Process (Join-Path $app 'jobwatch.exe')
    Check 'the shortcut''s program starts the page (it answers on 8765)' (Wait-Page 120)
    Check 'the page runs from the installed folder, as pythonw' (@(App-Processes $app).Count -eq 1)

    $un = Join-Path $app 'unins000.exe'
    $u = Start-Process -FilePath $un -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru
    # it hands over to a copy of itself in TEMP and exits, so its code says little: what it removed is checked below
    Say "- NOTE the uninstaller's first process exited $($u.ExitCode)"
    # the uninstaller finishes from a copy of itself in TEMP: wait for its folder to go
    $deadline = (Get-Date).AddSeconds(90)
    while ((Test-Path $app) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 2 }
    Check 'after uninstall, the page no longer answers' (Wait-NoPage 30)
    Check 'after uninstall, the app folder is gone' (-not (Test-Path $app)) $app
    Check 'after uninstall, the shortcuts are gone' (-not (Test-Path $menu) -and -not (Test-Path $startup))
    Data-Kept 'installer'
    if (Test-Path $logFile) { Block 'setup log (tail)' (Get-Content $logFile -Tail 15) }
}

if (-not $Msix -and -not $Installer) { Check 'something to check (-Msix or -Installer)' $false }
if ($Failures.Count) { Say "`n**$($Failures.Count) failed:** $($Failures -join '; ')"; exit 1 }
Say "`nAll checks passed."
