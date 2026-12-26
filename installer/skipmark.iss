; SkipMark installer for Windows. Built by installer/build.py, which prepares the payload folder:
;   app\python  private Python with numpy and OpenCV
;   app\engine  the engine
;   SkipMark.Emby.dll, SkipMark.Jellyfin.dll
; The text-detection model (97 MB) is downloaded during setup and checked by its fingerprint.
#ifndef AppVer
  #define AppVer "0.0.0"
#endif
#ifndef Payload
  #define Payload "..\out\payload"
#endif
#ifndef ModelUrl
  #define ModelUrl "https://raw.githubusercontent.com/oyyd/frozen_east_text_detection.pb/master/frozen_east_text_detection.pb"
#endif
; the same file on a second server, for when the first one is busy
#define ModelUrl2 "https://huggingface.co/aglaia-models/east-text-detection/resolve/cff903006557e88b3b556217b95ef31726015557/frozen_east_text_detection.pb"
#define ModelSha "9b486f3c3eee77b4c8cc91a83892c37026cca7d29b79bf3b93772ccd2db58454"
#define UninstallKey "Software\Microsoft\Windows\CurrentVersion\Uninstall\{6F1E3B0C-52B7-4C0E-9C39-7A4B1D0E8F25}_is1"
#define Site "https://github.com/3bdALR7man-Ai/skipmark"

[Setup]
AppId={{6F1E3B0C-52B7-4C0E-9C39-7A4B1D0E8F25}
AppName=SkipMark
AppVersion={#AppVer}
AppPublisher=3bdALR7man
AppPublisherURL={#Site}
AppSupportURL={#Site}/issues
VersionInfoVersion={#AppVer}
DefaultDirName={autopf}\SkipMark
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
Compression=lzma2/max
SolidCompression=yes
; the model is downloaded, so the wizard cannot count it by itself
ExtraDiskSpaceRequired=96662756
WizardStyle=modern
ShowLanguageDialog=auto
CloseApplications=no
OutputBaseFilename=SkipMark-Setup
#if FileExists(AddBackslash(SourcePath) + "art\skipmark.ico")
SetupIconFile=art\skipmark.ico
UninstallDisplayIcon={app}\skipmark.ico
#endif
#if FileExists(AddBackslash(SourcePath) + "art\side.bmp")
WizardImageFile=art\side.bmp
WizardSmallImageFile=art\small.bmp
#endif

[Languages]
Name: "ar"; MessagesFile: "compiler:Languages\Arabic.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
ar.SelectTasksLabel2=اختر اللي تبيه مع تثبيت [name]، وبعدها اضغط التالي.
ar.ClickFinish=اضغط إنهاء للخروج من التثبيت.

[CustomMessages]
ar.EndGroup=وين تنحط علامة النهاية؟
en.EndGroup=Where should the end marker go?
ar.EndFirst=أول ما تخلص القصة (الأفضل)
en.EndFirst=As soon as the story ends (recommended)
ar.EndPlex=نفس توقيت Plex
en.EndPlex=Same timing as Plex
ar.PluginGroup=الإضافات
en.PluginGroup=Plugins
ar.Emby=ركّب إضافة Emby
en.Emby=Install the Emby plugin
ar.Jellyfin=ركّب إضافة Jellyfin
en.Jellyfin=Install the Jellyfin plugin
ar.StartGroup=التشغيل
en.StartGroup=Startup
ar.AutoStart=شغّل المحرك مع الجهاز (مخفي بدون نافذة)
en.AutoStart=Start the engine with Windows (hidden, no window)
ar.Status=حالة SkipMark
en.Status=SkipMark status
ar.OpenStatus=افتح صفحة حالة المحرك
en.OpenStatus=Open the engine status page
ar.ModelTitle=تنزيل نموذج كشف الكتابة
en.ModelTitle=Downloading the text-detection model
ar.ModelText=مرة وحدة بس، وحجمه 97 ميجا
en.ModelText=Only once, 97 MB
ar.ModelFailed=ما قدرنا ننزّل نموذج كشف الكتابة. تأكد من الإنترنت وجرب مرة ثانية.
en.ModelFailed=The text-detection model could not be downloaded. Check the internet connection and try again.
ar.NoFfmpeg=ما لقينا Emby أو Jellyfin أو ffmpeg على هالجهاز. المحرك يحتاج ffmpeg عشان يقرا الفيديو. تبي تكمل التثبيت؟
en.NoFfmpeg=Emby, Jellyfin and ffmpeg were not found on this computer. The engine needs ffmpeg to read video. Continue anyway?
ar.JellyfinAdmin=لقينا Jellyfin، بس مجلد إضافاته يحتاج صلاحية مسؤول. عشان تتركب إضافته، شغّل ملف التثبيت مرة ثانية واختر التثبيت لكل المستخدمين.
en.JellyfinAdmin=Jellyfin was found, but its plugin folder needs administrator rights. To add its plugin, run this setup again and choose to install for all users.
ar.OtherEngine=فيه نسخة ثانية من محرك SkipMark شغّالة على هالجهاز. سكّر نافذتها أو احذف النسخة القديمة، وبعدها اضغط إعادة المحاولة.
en.OtherEngine=Another copy of the SkipMark engine is running on this computer. Close its window or uninstall the older copy, then press Retry.
ar.OtherEngineStop=ما تركّب شي، لأن نسخة ثانية من محرك SkipMark شغّالة. سكّرها وشغّل ملف التثبيت مرة ثانية.
en.OtherEngineStop=Nothing was installed because another copy of the SkipMark engine is running. Close it and run this setup again.
ar.NotAnswering=تنبيه: المحرك ما رد للحين. إذا ما فتحت صفحة الحالة بعد دقيقة، السبب مكتوب في هالملف:
en.NotAnswering=Note: the engine has not answered yet. If the status page does not open in a minute, the reason is in this file:
ar.Restart=باقي خطوة: أعد تشغيل Emby أو Jellyfin عشان تطلع الإضافة، وبعدها فعّلها من إعداداتها.
en.Restart=One step left: restart Emby or Jellyfin so the plugin appears, then turn it on in its settings.

ar.NotOurs=هالمجلد فيه ملفات ثانية باسم python أو engine. اختر مجلد فاضي عشان ما نلمس ملفاتك.
en.NotOurs=This folder already holds other files named python or engine. Choose an empty folder so your files stay untouched.

[InstallDelete]
; an update with the option switched off must not leave the old shortcut behind
Type: files; Name: "{autostartup}\SkipMark.lnk"; Tasks: not autostart

[Tasks]
Name: "endfirst"; Description: "{cm:EndFirst}"; GroupDescription: "{cm:EndGroup}"; Flags: exclusive
Name: "endplex"; Description: "{cm:EndPlex}"; GroupDescription: "{cm:EndGroup}"; Flags: exclusive unchecked
Name: "emby"; Description: "{cm:Emby}"; GroupDescription: "{cm:PluginGroup}"; Check: HasEmby
Name: "jellyfin"; Description: "{cm:Jellyfin}"; GroupDescription: "{cm:PluginGroup}"; Check: CanAddJellyfin
Name: "autostart"; Description: "{cm:AutoStart}"; GroupDescription: "{cm:StartGroup}"

[Files]
Source: "{#Payload}\app\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "{tmp}\east_public.pb"; DestDir: "{app}\engine"; Flags: external skipifsourcedoesntexist ignoreversion
Source: "{#Payload}\SkipMark.Emby.dll"; DestDir: "{code:EmbyData}\plugins"; Tasks: emby; Flags: ignoreversion; BeforeInstall: StepAside
Source: "{#Payload}\SkipMark.Jellyfin.dll"; DestDir: "{code:JellyfinData}\plugins\SkipMark"; Tasks: jellyfin; Flags: ignoreversion; BeforeInstall: StepAside
#if FileExists(AddBackslash(SourcePath) + "art\skipmark.ico")
Source: "art\skipmark.ico"; DestDir: "{app}"; Flags: ignoreversion
#endif

[Icons]
Name: "{autostartup}\SkipMark"; Filename: "{app}\python\pythonw.exe"; Parameters: "{code:EngineArgs}"; WorkingDir: "{app}\engine"; Tasks: autostart
Name: "{autoprograms}\SkipMark\SkipMark"; Filename: "{app}\python\pythonw.exe"; Parameters: "{code:EngineArgs}"; WorkingDir: "{app}\engine"
Name: "{autoprograms}\SkipMark\{cm:Status}"; Filename: "http://127.0.0.1:8765/"

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "{code:EngineArgs}"; WorkingDir: "{app}\engine"; Flags: nowait; Check: ShouldStart
Filename: "http://127.0.0.1:8765/"; Description: "{cm:OpenStatus}"; Flags: postinstall shellexec nowait skipifsilent

[UninstallRun]
Filename: "{app}\python\python.exe"; Parameters: """{app}\engine\server.py"" --stop"; Flags: runhidden; RunOnceId: "StopEngine"

[UninstallDelete]
Type: files; Name: "{app}\engine\east_public.pb"

[Code]
var
  Download: TDownloadWizardPage;
  Before: String;

function EmbyData(Param: String): String;
begin
  Result := ExpandConstant('{userappdata}\Emby-Server\programdata');
end;

function HasEmby: Boolean;
begin
  Result := DirExists(EmbyData(''));
end;

function JellyfinData(Param: String): String;
begin
  Result := ExpandConstant('{commonappdata}\Jellyfin\Server');
  if not DirExists(Result) and DirExists(ExpandConstant('{localappdata}\jellyfin')) then
    Result := ExpandConstant('{localappdata}\jellyfin');
end;

function CanWrite(Dir: String): Boolean;
var
  Probe: String;
begin
  Probe := AddBackslash(Dir) + 'skipmark-setup.tmp';
  Result := SaveStringToFile(Probe, '', False);
  if Result then
    DeleteFile(Probe);
end;

function HasJellyfin: Boolean;
begin
  Result := DirExists(JellyfinData(''));
end;

function CanAddJellyfin: Boolean;
var
  Plugins: String;
begin
  Plugins := AddBackslash(JellyfinData('')) + 'plugins';
  if DirExists(Plugins) then
    Result := CanWrite(Plugins)
  else
    Result := HasJellyfin and CanWrite(JellyfinData(''));
end;

function HasFfmpeg: Boolean;
begin
  Result := FileExists(ExpandConstant('{userappdata}\Emby-Server\system\ffmpeg.exe')) or
    FileExists(ExpandConstant('{commonpf}\Jellyfin\Server\ffmpeg.exe')) or
    (GetEnv('FFMPEG') <> '') or (FileSearch('ffmpeg.exe', GetEnv('PATH')) <> '');
end;

function EngineArgs(Param: String): String;
begin
  { the engine fills in LOCALAPPDATA itself, so every Windows user gets an own log }
  Result := ExpandConstant('"{app}\engine\server.py"') + ' --log "%LOCALAPPDATA%\skipmark\engine.log"';
  if WizardIsTaskSelected('endfirst') then
    Result := Result + ' --refine';
end;

{ A running server holds its plugin file: it cannot be overwritten or deleted, but it can be renamed. }
procedure MoveAway(Name: String);
begin
  DeleteFile(Name + '.skipmark-old');
  if FileExists(Name) and not DeleteFile(Name) then
    if not RenameFile(Name, Name + '.skipmark-old') then
      Log('still in use: ' + Name);
end;

procedure StepAside;
begin
  MoveAway(ExpandConstant(CurrentFileName));
end;

{ Does an engine answer on the port? Any other program there does not count. }
function EngineAnswers: Boolean;
var
  Http: Variant;
  Status: Integer;
  Body: String;
begin
  Result := False;
  try
    Http := CreateOleObject('WinHttp.WinHttpRequest.5.1');
    Http.SetTimeouts(1000, 1000, 3000, 3000);
    Http.Open('GET', 'http://127.0.0.1:8765/health', False);
    Http.Send('');
    Status := Http.Status;
    Body := Http.ResponseText;
    Result := (Status = 200) and (Pos('"ok": true', Body) > 0);
  except
    Log('no engine on the port: ' + GetExceptionMessage);
  end;
end;

{ /NOSTART=1 installs without starting the engine (used by the automatic test). }
function ShouldStart: Boolean;
begin
  Result := ExpandConstant('{param:NOSTART|0}') <> '1';
end;

function InitializeSetup: Boolean;
begin
  Result := True;
  if not HasFfmpeg then
    Result := SuppressibleMsgBox(CustomMessage('NoFfmpeg'), mbConfirmation, MB_YESNO, IDYES) = IDYES;
end;

procedure InitializeWizard;
begin
  Download := CreateDownloadPage(CustomMessage('ModelTitle'), CustomMessage('ModelText'), nil);
end;

function ModelReady: Boolean;
var
  Model: String;
begin
  Result := False;
  Model := ExpandConstant('{app}\engine\east_public.pb');
  if FileExists(Model) then
    try
      Result := CompareText(GetSHA256OfFile(Model), '{#ModelSha}') = 0;
    except
      Result := False;
    end;
end;

{ Empty when the model is there, otherwise the message for the user. }
function FetchModel: String;
var
  Attempt: Integer;
  Done: Boolean;
begin
  Result := '';
  if ModelReady then
    Exit;
  { a public server is sometimes busy (503): take the two in turns, a few times, before giving up }
  Done := False;
  Attempt := 1;
  Download.Show;
  try
    while not Done and (Attempt <= 8) do
    begin
      Download.Clear;
      if Attempt mod 2 = 1 then
        Download.Add('{#ModelUrl}', 'east_public.pb', '{#ModelSha}')
      else
        Download.Add('{#ModelUrl2}', 'east_public.pb', '{#ModelSha}');
      try
        Download.Download;
        Done := True;
      except
        Log(Format('model, attempt %d: %s', [Attempt, GetExceptionMessage]));
        if Download.AbortedByUser then
          Attempt := 8
        else if Attempt < 8 then
          Sleep(Attempt * 2000);
      end;
      Attempt := Attempt + 1;
    end;
  finally
    Download.Hide;
  end;
  if not Done then
    Result := CustomMessage('ModelFailed');
end;

{ Was SkipMark itself installed in the chosen folder before? }
function OwnFolder: Boolean;
var
  Before: String;
begin
  Result := False;
  if RegQueryStringValue(HKA, '{#UninstallKey}', 'Inno Setup: App Path', Before) then
    Result := CompareText(RemoveBackslashUnlessRoot(Before), RemoveBackslashUnlessRoot(ExpandConstant('{app}'))) = 0;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  { files of the same name would be overwritten, so these two folders must be ours }
  if not OwnFolder and
    (DirExists(ExpandConstant('{app}\python')) or DirExists(ExpandConstant('{app}\engine'))) then
  begin
    Result := CustomMessage('NotOurs');
    Exit;
  end;
  { first the download, so a failed one leaves the running engine alone }
  Result := FetchModel;
  if Result <> '' then
    Exit;
  { an older copy may be running from this folder }
  if FileExists(ExpandConstant('{app}\python\python.exe')) then
    Exec(ExpandConstant('{app}\python\python.exe'), ExpandConstant('"{app}\engine\server.py" --stop'), '',
      SW_HIDE, ewWaitUntilTerminated, Code);
  { whatever still answers was started from another folder and would keep the port, so the new engine could not start }
  while ShouldStart and EngineAnswers do
    if SuppressibleMsgBox(CustomMessage('OtherEngine'), mbError, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY then
    begin
      Result := CustomMessage('OtherEngineStop');
      Exit;
    end;
end;

function TasksBefore: String;
begin
  if RegQueryStringValue(HKA, '{#UninstallKey}', 'Inno Setup: Selected Tasks', Result) then
    Result := ',' + Result + ','
  else
    Result := '';
end;

{ Only plugins an earlier setup put there, except those that stay. }
procedure RemovePlugins(Tasks: String; KeepEmby, KeepJellyfin: Boolean);
begin
  if (Pos(',emby,', Tasks) > 0) and not KeepEmby then
    MoveAway(EmbyData('') + '\plugins\SkipMark.Emby.dll');
  if (Pos(',jellyfin,', Tasks) > 0) and not KeepJellyfin then
    MoveAway(JellyfinData('') + '\plugins\SkipMark\SkipMark.Jellyfin.dll');
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    Before := TasksBefore;
  if CurStep = ssPostInstall then
    RemovePlugins(Before, WizardIsTaskSelected('emby'), WizardIsTaskSelected('jellyfin'));
end;

{ Python leaves its own __pycache__ folders behind. Everything else that setup did not put there stays. }
procedure Tidy(Dir: String);
var
  Found: TFindRec;
begin
  if FindFirst(Dir + '\*', Found) then
  begin
    try
      repeat
        { $400: a link to a folder somewhere else is never followed }
        if (Found.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0) and (Found.Attributes and $400 = 0) and (Found.Name <> '.') and (Found.Name <> '..') then
        begin
          if Found.Name = '__pycache__' then
            DelTree(Dir + '\__pycache__\*.pyc', False, True, False);
          Tidy(Dir + '\' + Found.Name);
        end;
      until not FindNext(Found);
    finally
      FindClose(Found);
    end;
  end;
  RemoveDir(Dir);                             { only when it is empty }
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    RemovePlugins(TasksBefore, False, False);
  if CurUninstallStep = usPostUninstall then
  begin
    Tidy(ExpandConstant('{app}\python'));
    Tidy(ExpandConstant('{app}\engine'));
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
var
  Waited: Integer;
begin
  if CurPageID <> wpFinished then
    Exit;
  Waited := 0;
  while ShouldStart and (Waited < 20) and not EngineAnswers do
  begin
    Sleep(1000);
    Waited := Waited + 1;
  end;
  if Waited >= 20 then
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 + CustomMessage('NotAnswering') + #13#10 +
      ExpandConstant('{localappdata}\skipmark\engine.log');
  if WizardIsTaskSelected('emby') or WizardIsTaskSelected('jellyfin') then
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 + CustomMessage('Restart');
  if HasJellyfin and not CanAddJellyfin then
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 + CustomMessage('JellyfinAdmin');
  WizardForm.FinishedLabel.AutoSize := True;
end;
