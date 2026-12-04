; CamAlert for Windows (#144): the installer of the GitHub release (Inno Setup 6). Per user, no administrator
; rights: installs into %LOCALAPPDATA%\Programs\CamAlert, a Start menu entry, starts CamAlert at the end; the
; uninstaller removes the app and its "start with Windows" entry (the settings in %LOCALAPPDATA%\CamAlert stay).
; Built by the release job: iscc /DVersion=X.Y.Z /DSource=<published win-x64 folder> /DOutput=<dir> installer.iss
#ifndef Version
  #define Version "0.0.0"
#endif
#ifndef Source
  #define Source "..\..\..\dist\publish-win-x64"
#endif
#ifndef Output
  #define Output "..\..\..\dist"
#endif

[Setup]
AppId={{6F1B7A52-3C1E-4E8B-9A57-0C2D5E4F8B31}
AppName=CamAlert
AppVersion={#Version}
AppPublisher=CamAlert developers
AppPublisherURL=https://github.com/kevinrossnl/camalert
AppSupportURL=https://github.com/kevinrossnl/camalert/issues
DefaultDirName={localappdata}\Programs\CamAlert
DefaultGroupName=CamAlert
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
OutputDir={#Output}
OutputBaseFilename=camalert-desktop-{#Version}-win-x64-setup
SetupIconFile=..\src\CamAlert.Desktop\Assets\camalert.ico
UninstallDisplayIcon={app}\CamAlert.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
LicenseFile=..\..\..\LICENSE

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "pl"; MessagesFile: "compiler:Languages\Polish.isl"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\CamAlert"; Filename: "{app}\CamAlert.exe"
Name: "{group}\{cm:UninstallProgram,CamAlert}"; Filename: "{uninstallexe}"

[Registry]
; the app writes this value itself (Start with Windows); the uninstaller removes it
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "CamAlert"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\CamAlert.exe"; Description: "{cm:LaunchProgram,CamAlert}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{cmd}"; Parameters: "/C taskkill /IM CamAlert.exe /F"; Flags: runhidden; RunOnceId: "StopCamAlert"
