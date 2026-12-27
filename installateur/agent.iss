; Installateur Windows d'Agent Vinted (Inno Setup). Pour l'utilisateur seulement : pas de droits administrateur.
#ifndef Version
  #define Version "0.0.0"
#endif
[Setup]
AppId={{6B0C5E0B-5C0A-4C6E-9D5B-3E1B7A2F4D11}
AppName=Agent Vinted
AppVersion={#Version}
AppPublisher=Vinted Auto
DefaultDirName={localappdata}\Programs\AgentVinted
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\sortie
OutputBaseFilename=AgentVinted-Installation
SetupIconFile=..\web\icone.ico
UninstallDisplayIcon={app}\AgentVinted.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\AgentVinted\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Agent Vinted"; Filename: "{app}\AgentVinted.exe"
Name: "{autodesktop}\Agent Vinted"; Filename: "{app}\AgentVinted.exe"

[Run]
Filename: "{app}\AgentVinted.exe"; Description: "Ouvrir Agent Vinted"; Flags: nowait postinstall skipifsilent
