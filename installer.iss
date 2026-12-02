; Inno Setup 6 Script for NEXUS Remapper (--onedir deployment)
; AppGuard(%TEMP% 압축 해제 차단) 및 Program Files 쓰기 권한 문제 대응 정식 설치 패키지

#define MyAppName "NEXUS Remapper"
#define MyAppExeName "NEXUS_Remapper.exe"
#define MyAppVersion "2.1.0"
#define MyAppPublisher "NEXUS Workspace"
#define MyAppRunKey "NEXUS_Remapper"

[Setup]
AppId={{8F4C2A6E-9B13-4D7A-A521-7E4A290C11B8}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=assets\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
OutputDir=dist_installer
OutputBaseFilename=NEXUS_Remapper_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
AppMutex=Local\NEXUS_Remapper_SingleInstance
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "startupminimized"; Description: "Windows 시작 시 자동 실행 (--minimized) / Run on Windows startup (--minimized)"; GroupDescription: "시작 옵션 (Startup Options):"

[Files]
Source: "dist_release\NEXUS_Remapper\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; core/config_store.py의 WINDOWS_RUN_VALUE_NAME과 동일한 HKCU Run 키에 등록
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#MyAppRunKey}"; ValueData: """{app}\{#MyAppExeName}"" --minimized"; Flags: uninsdeletevalue; Tasks: startupminimized

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
