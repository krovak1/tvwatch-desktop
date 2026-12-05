#define AppName "TV Watch"
#define AppVersion "3.4"

[Setup]
AppId={{B3C7E0A2-5D1F-4C8E-9A44-7E2D6F1A9B10}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\TVWatch
DefaultGroupName={#AppName}
OutputDir=..\installer
OutputBaseFilename=TVWatch-{#AppVersion}-setup
SetupIconFile=..\tvwatch.ico
UninstallDisplayIcon={app}\TVWatch.exe
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Ikona na ploše"; Flags: unchecked

[Files]
Source: "..\dist\TVWatch\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\TV Watch"; Filename: "{app}\TVWatch.exe"
Name: "{autodesktop}\TV Watch"; Filename: "{app}\TVWatch.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\TVWatch.exe"; Description: "Spustit TV Watch"; Flags: nowait postinstall skipifsilent
