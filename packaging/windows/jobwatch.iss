; The downloadable installer, jobwatch-setup-<version>.exe (Inno Setup 6). scripts/build_windows.py runs it with
; /DAppVersion=, /DStage= (the staged app: the launchers and python\) and /DOutputDir=.
;
; Installs for the one person (no admin) into their own Programs folder, with a Start menu icon and, unless they
; untick it, a sign-in item that starts the page without a tab. Uninstalling stops the page and removes the app's
; folder and its log; the person's watchlist and jobs (~/.config/jobwatch, ~/.local/share/jobwatch) stay.
; Not signed: Windows' SmartScreen warns about an unknown publisher. The Microsoft Store package doesn't have that.

#ifndef AppVersion
  #error AppVersion is required (/DAppVersion=0.16.0)
#endif
#ifndef Stage
  #error Stage is required (/DStage=dist\windows\stage)
#endif
#ifndef OutputDir
  #define OutputDir "."
#endif

[Setup]
AppId={{6F3C2B9A-1D47-4E8B-9C55-3A7E0F1B2D64}
AppName=jobwatch
AppVersion={#AppVersion}
AppPublisher=jobwatch
AppPublisherURL=https://github.com/vinayvobbili/jobwatch
AppSupportURL=https://github.com/vinayvobbili/jobwatch/issues
DefaultDirName={autopf}\jobwatch
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=jobwatch-setup-{#AppVersion}
SetupIconFile={#Stage}\jobwatch.ico
UninstallDisplayIcon={app}\jobwatch.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=force
RestartApplications=no
MinVersion=10.0.17763

[Tasks]
Name: "startup"; Description: "Start jobwatch when I sign in, so its scheduled checks run (no browser tab)"

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\jobwatch"; Filename: "{app}\jobwatch.exe"; Comment: "Open jobwatch in your browser"
Name: "{userstartup}\jobwatch"; Filename: "{app}\jobwatch-background.exe"; Tasks: startup

[Run]
Filename: "{app}\jobwatch.exe"; Description: "Open jobwatch now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; the page (pythonw from this folder) holds its files open: stop it first. Only processes from {app} are touched.
Filename: "powershell.exe"; Parameters: "-NoProfile -NonInteractive -Command ""Get-Process | Where-Object {{ $_.Path -and $_.Path.StartsWith('{app}\', 'OrdinalIgnoreCase') } | Stop-Process -Force"""; Flags: runhidden waituntilterminated; RunOnceId: "StopPage"

[UninstallDelete]
; what running it left in the app's folder (compiled Python files); the log is the app's, not the person's data
Type: filesandordirs; Name: "{app}"
Type: files; Name: "{localappdata}\jobwatch\app.log"
