; Inno Setup script: the Windows installer of SimpleDesign.
;
; Build it with  uv run --group build python tools/build_installer.py
; (builds the app with PyInstaller first, then calls ISCC with the version).
; By hand:       ISCC /DAppVersion=0.2.0 packaging\simpledesign.iss
;
; Installs for the current user without admin rights, or for all users
; (the setup asks). Start menu entry, optional desktop icon, .sdz files open
; with SimpleDesign, an update over an older version replaces its files, the
; uninstaller keeps the user's settings and projects.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "SimpleDesign"
#define AppExe "SimpleDesign.exe"
#define ProgId "SimpleDesign.Project"

[Setup]
; never change the AppId: Windows recognises updates by it
AppId={{E1DEAFA9-C1E7-4394-A9E6-6FD2F638229C}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppName}
VersionInfoVersion={#AppVersion}
VersionInfoDescription={#AppName} Setup
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
SetupIconFile=simpledesign.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
ChangesAssociations=yes
CloseApplications=yes
OutputDir=..\dist
OutputBaseFilename={#AppName}-{#AppVersion}-Setup
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
german.AssociateFiles=.sdz-Dateien mit {#AppName} öffnen
english.AssociateFiles=Open .sdz files with {#AppName}
german.ProjectFile={#AppName}-Projekt
english.ProjectFile={#AppName} project

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "associate"; Description: "{cm:AssociateFiles}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; the files of an older version: libraries it had and this one has not
; must not be picked up
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\SimpleDesign\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; .sdz -> SimpleDesign (HKA: the current user's or all users' classes,
; as installed)
Root: HKA; Subkey: "Software\Classes\.sdz\OpenWithProgids"; ValueType: string; ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associate
Root: HKA; Subkey: "Software\Classes\.sdz"; ValueType: string; ValueName: ""; ValueData: "{#ProgId}"; Flags: uninsdeletevalue; Tasks: associate
Root: HKA; Subkey: "Software\Classes\{#ProgId}"; ValueType: string; ValueName: ""; ValueData: "{cm:ProjectFile}"; Flags: uninsdeletekey; Tasks: associate
Root: HKA; Subkey: "Software\Classes\{#ProgId}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExe},0"; Tasks: associate
Root: HKA; Subkey: "Software\Classes\{#ProgId}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: associate
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".sdz"; ValueData: ""; Flags: uninsdeletekey

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
