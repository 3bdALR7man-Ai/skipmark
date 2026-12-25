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
#define ModelSha "9b486f3c3eee77b4c8cc91a83892c37026cca7d29b79bf3b93772ccd2db58454"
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
ar.Restart=باقي خطوة: أعد تشغيل Emby أو Jellyfin عشان تطلع الإضافة، وبعدها فعّلها من إعداداتها.
en.Restart=One step left: restart Emby or Jellyfin so the plugin appears, then turn it on in its settings.

[Tasks]
Name: "endfirst"; Description: "{cm:EndFirst}"; GroupDescription: "{cm:EndGroup}"; Flags: exclusive
Name: "endplex"; Description: "{cm:EndPlex}"; GroupDescription: "{cm:EndGroup}"; Flags: exclusive unchecked
Name: "emby"; Description: "{cm:Emby}"; GroupDescription: "{cm:PluginGroup}"; Check: HasEmby
Name: "jellyfin"; Description: "{cm:Jellyfin}"; GroupDescription: "{cm:PluginGroup}"; Check: CanAddJellyfin
Name: "autostart"; Description: "{cm:AutoStart}"; GroupDescription: "{cm:StartGroup}"

[Files]
Source: "{#Payload}\app\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "{tmp}\east_public.pb"; DestDir: "{app}\engine"; Flags: external skipifsourcedoesntexist ignoreversion
Source: "{#Payload}\SkipMark.Emby.dll"; DestDir: "{code:EmbyData}\plugins"; Tasks: emby; Flags: ignoreversion
Source: "{#Payload}\SkipMark.Jellyfin.dll"; DestDir: "{code:JellyfinData}\plugins\SkipMark"; Tasks: jellyfin; Flags: ignoreversion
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
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\engine"

[Code]
var
  Download: TDownloadWizardPage;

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

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code, Attempt: Integer;
  Done: Boolean;
begin
  Result := '';
  { an older copy may be running from this folder }
  if FileExists(ExpandConstant('{app}\python\python.exe')) then
    Exec(ExpandConstant('{app}\python\python.exe'), ExpandConstant('"{app}\engine\server.py" --stop'), '',
      SW_HIDE, ewWaitUntilTerminated, Code);
  if ModelReady then
    Exit;
  { the public server is sometimes busy (503): try a few times before giving up }
  Done := False;
  Attempt := 1;
  Download.Show;
  try
    while not Done and (Attempt <= 5) do
    begin
      Download.Clear;
      Download.Add('{#ModelUrl}', 'east_public.pb', '{#ModelSha}');
      try
        Download.Download;
        Done := True;
      except
        Log(Format('model, attempt %d: %s', [Attempt, GetExceptionMessage]));
        if Download.AbortedByUser then
          Attempt := 5
        else if Attempt < 5 then
          Sleep(Attempt * 3000);
      end;
      Attempt := Attempt + 1;
    end;
  finally
    Download.Hide;
  end;
  if not Done then
    Result := CustomMessage('ModelFailed');
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID <> wpFinished then
    Exit;
  if WizardIsTaskSelected('emby') or WizardIsTaskSelected('jellyfin') then
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 + CustomMessage('Restart');
  if HasJellyfin and not CanAddJellyfin then
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 + CustomMessage('JellyfinAdmin');
  WizardForm.FinishedLabel.AutoSize := True;
end;
