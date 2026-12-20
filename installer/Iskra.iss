; Inno Setup 6+ — необязательный вариант: соберёт единый IskraSetup.exe
; Требует установленного Inno Setup (iscc.exe). Payload готовится через build.ps1.

#define AppName "Искра"
#define AppVersion "1.0.0"
#define AppPublisher "Iskra"
#define AppExe "Iskra.exe"

[Setup]
AppId={{9A3C1E7A-1B7E-4C1D-9A64-3E7B0C2E51A1}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\Iskra
DefaultGroupName=Искра
DisableProgramGroupPage=yes
OutputBaseFilename=IskraSetup
OutputDir=out
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile=..\assets\iskra.ico
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Ярлыки:"
Name: "startmenu"; Description: "Создать ярлык в меню «Пуск»"; GroupDescription: "Ярлыки:"

[Files]
Source: "payload\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autodesktop}\Искра"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon
Name: "{group}\Искра"; Filename: "{app}\{#AppExe}"; Tasks: startmenu
Name: "{userprograms}\Games\Искра"; Filename: "{app}\{#AppExe}"; Tasks: startmenu

[Run]
Filename: "{app}\{#AppExe}"; Description: "Запустить Искру"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
