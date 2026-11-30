; Inno Setup script for Zevo. Built by build.bat or GitHub Actions.
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{6C1E7A0B-3D7F-4C55-9B1E-5A7E2E0C2B9F}
AppName=Zevo
AppVersion={#AppVersion}
AppPublisher=Zevo
DefaultDirName={autopf}\Zevo
DefaultGroupName=Zevo
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=Zevo-Setup-{#AppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\Zevo.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\Zevo\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Zevo"; Filename: "{app}\Zevo.exe"
Name: "{group}\Uninstall Zevo"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Zevo"; Filename: "{app}\Zevo.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Zevo.exe"; Description: "Launch Zevo"; Flags: nowait postinstall
