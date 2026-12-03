; Inno Setup script: Windows installer for the one-folder build in dist\SimpleDesign.
; Build with:  uv run --group build python tools/build_app.py --installer
; (needs Inno Setup 6, https://jrsoftware.org/isinfo.php)
; tools/build_app.py passes AppVersion; the default is only for a manual compile.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "SimpleDesign"
#define AppExe "SimpleDesign.exe"
#define Root ".."

[Setup]
; Never change the AppId: it is how updates and the uninstaller find the installation.
AppId={{6E1C2B7A-4F3D-4C8E-9B5A-2D7F1E0A9C31}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Wolfram Petersen
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Installs for the current user without admin rights; the setup offers
; "for all users" (needs admin) as well.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile={#Root}\src\simpledesign\resources\simpledesign.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
OutputDir={#Root}\dist
OutputBaseFilename={#AppName}-{#AppVersion}-Setup
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4
WizardStyle=modern
ChangesAssociations=yes
CloseApplications=yes

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "association"; Description: "SimpleDesign-Dateien (.sdz) mit {#AppName} öffnen"; GroupDescription: "Dateizuordnung:"

[InstallDelete]
; An update replaces the whole program folder: no files of an older version stay behind.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Root}\dist\SimpleDesign\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; HKA = HKCU for a per-user, HKLM for an all-users installation
Root: HKA; Subkey: "Software\Classes\.sdz\OpenWithProgids"; ValueType: string; ValueName: "SimpleDesign.Project"; ValueData: ""; Flags: uninsdeletevalue; Tasks: association
Root: HKA; Subkey: "Software\Classes\SimpleDesign.Project"; ValueType: string; ValueName: ""; ValueData: "SimpleDesign-Projekt"; Flags: uninsdeletekey; Tasks: association
Root: HKA; Subkey: "Software\Classes\SimpleDesign.Project\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExe},0"; Tasks: association
Root: HKA; Subkey: "Software\Classes\SimpleDesign.Project\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: association

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
