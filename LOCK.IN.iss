#ifndef SourceRoot
#define SourceRoot "dist\LOCK.IN"
#endif
[Setup]
AppId={{40AE438F-4649-4896-8253-8FC34DF302C4}
AppName=LOCK.IN
AppVersion=1.6
VersionInfoVersion=1.6.0.0
DefaultDirName={localappdata}\Programs\LOCK.IN
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0
SetupIconFile=app.ico
UninstallDisplayIcon={app}\LOCK.IN.exe
OutputDir=dist
OutputBaseFilename=Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
AllowNoIcons=yes
ChangesAssociations=no

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
ru.DesktopShortcut=Создать ярлык на рабочем столе
en.DesktopShortcut=Create a desktop shortcut
ru.LaunchLockIn=Запустить LOCK.IN
en.LaunchLockIn=Launch LOCK.IN
ru.WebViewMissing=Для LOCK.IN нужен Microsoft Edge WebView2 Runtime. Установите его и снова запустите Setup.exe. Открыть страницу Microsoft?
en.WebViewMissing=LOCK.IN requires Microsoft Edge WebView2 Runtime. Install it and run Setup.exe again. Open the Microsoft download page?

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopShortcut}"; Flags: unchecked

[Files]
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "THIRD-PARTY-NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceRoot}\LOCK.IN.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceRoot}\_internal\*"; DestDir: "{app}\_internal"; Excludes: "pywebview-android.jar"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\LOCK.IN"; Filename: "{app}\LOCK.IN.exe"; WorkingDir: "{app}"; Check: not WizardNoIcons
Name: "{userdesktop}\LOCK.IN"; Filename: "{app}\LOCK.IN.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\LOCK.IN.exe"; Description: "{cm:LaunchLockIn}"; Flags: nowait postinstall skipifsilent

[Code]
function InitializeSetup(): Boolean;
var
  Key, Version: String;
  ResultCode: Integer;
begin
  Key := 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  Result := (RegQueryStringValue(HKLM32, Key, 'pv', Version) or
             RegQueryStringValue(HKCU, Key, 'pv', Version)) and
             (Version <> '') and (Version <> '0.0.0.0');
  if not Result and not WizardSilent then
    if MsgBox(CustomMessage('WebViewMissing'), mbConfirmation, MB_YESNO) = IDYES then
      ShellExec('open', 'https://developer.microsoft.com/microsoft-edge/webview2/', '', '', SW_SHOW, ewNoWait, ResultCode);
end;
