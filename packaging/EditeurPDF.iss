; Offline installer of the editor (step 14), compiled by Inno Setup 7 (ISCC.exe).
;
; packaging/build.py compiles it once the folder is built (and signed), passing:
;   /DSourceDir=<the PyInstaller folder>   every file and subfolder of it is packed
;   /DAppVersion=<app.__version__>
; The exe and the installer carry that version in their name (packaging/names.py):
; PurePDF_v<version>.exe in {app}, and the installer PurePDF-Setup_v<version>.exe.
; It installs for the current user only, without administrator rights, under
; %LOCALAPPDATA%\Programs\PurePDF. The installer itself fetches nothing, WebView2 is
; only looked for in the registry. Step 77: the application reads its last version on
; github.com/nerolave/PurePDF once a day (switched off in « À propos ») and fetches this
; installer after a click; it then starts it silently (/SILENT /SUPPRESSMSGBOXES /NORESTART
; /MISEAJOUR=1) once its window closed, and CurStepChanged starts it again for /MISEAJOUR=1.
; Nothing under {userappdata} is ever deleted: the preferences, the signatures kept, the mentions
; and the recent files of %APPDATA%\EditeurPDF stay from one version to the next.
;
; Step 75: the editor was « Éditeur PDF » up to 1.41. What Windows or the user keeps between two
; versions holds the former name and never changes: AppId, the ProgId EditeurPDF.Document, the
; AppUserModelID EditeurPDF.Editeur, the keys of the menus. An upgrade stays in the folder of the
; installed version (UsePreviousAppDir), whatever its name.

#ifndef SourceDir
  #error SourceDir is not defined: compile through packaging/build.py
#endif
#ifndef AppVersion
  #error AppVersion is not defined: compile through packaging/build.py
#endif
#define AppExe "PurePDF_v" + AppVersion + ".exe"

[Setup]
; Fixed: a new version replaces the installed one instead of adding a second one.
AppId={{421E5A90-CD77-483C-B629-9BB67F621519}
AppName=PurePDF
AppVersion={#AppVersion}
PrivilegesRequired=lowest
; In non administrative install mode, {autopf} is {userpf}: %LOCALAPPDATA%\Programs.
DefaultDirName={autopf}\PurePDF
UsePreviousAppDir=yes
DisableDirPage=no
DisableProgramGroupPage=yes
; Step 76: made by packaging/make_icons.py and packaging/make_brand.py; the installer shows the
; image made for the scale of the screen.
SetupIconFile=marque\installeur.ico
WizardImageFile=marque\assistant\bandeau-*.png
WizardSmallImageFile=marque\assistant\logo-*.png
UninstallDisplayIcon={app}\EditeurPDF.ico
UninstallDisplayName=PurePDF
ChangesAssociations=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
OutputBaseFilename=PurePDF-Setup_v{#AppVersion}
; List of the packed files, beside the installer: build.py and the tests read it.
OutputManifestFile=PurePDF-Setup-manifest.txt

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\app\EditeurPDF.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\app\EditeurPDF-document.ico"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
; An upgrade leaves one exe: the one of an older version (PurePDF_v<older>.exe, or
; EditeurPDF_v<older>.exe up to 1.41) or of a
; version before 1.02 (EditeurPDF.exe), with its code archive, goes before the new files
; are copied. The shortcuts and the "Open with" command are written again, to the new name;
; those of the former name go, only when they start an exe of the editor (B04).
Type: files; Name: "{userprograms}\Éditeur PDF.lnk"; Check: StartsTheFormerExe('{userprograms}\Éditeur PDF.lnk')
Type: files; Name: "{userdesktop}\Éditeur PDF.lnk"; Check: StartsTheFormerExe('{userdesktop}\Éditeur PDF.lnk')
Type: files; Name: "{app}\EditeurPDF_v*.exe"
Type: files; Name: "{app}\EditeurPDF_v*.pkg"
Type: files; Name: "{app}\PurePDF_v*.exe"
Type: files; Name: "{app}\PurePDF_v*.pkg"
Type: files; Name: "{app}\EditeurPDF.exe"
Type: files; Name: "{app}\EditeurPDF.pkg"

[UninstallDelete]
; Step 99-moteur: the optional readers of tables, up to 1.4 GB, added by the application after a click. This
; folder alone, never its parent. Only the uninstaller reads this section: an upgrade keeps them.
Type: filesandordirs; Name: "{localappdata}\EditeurPDF\ia"

[Icons]
; Step 54: the shortcuts carry the identity of the window and of the list of its icon
; (app/icone_recents.py, APP_ID).
Name: "{userprograms}\PurePDF"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\EditeurPDF.ico"; AppUserModelID: "EditeurPDF.Editeur"
Name: "{userdesktop}\PurePDF"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\EditeurPDF.ico"; AppUserModelID: "EditeurPDF.Editeur"

[Registry]
; "Open with" only: the default value of .pdf and the UserChoice of the user are never written.
Root: HKCU; Subkey: "Software\Classes\EditeurPDF.Document"; ValueType: string; ValueName: ""; ValueData: "PurePDF"; Flags: uninsdeletekey
; A PDF opened by default with the editor shows the icon of a document, not the one of the application.
Root: HKCU; Subkey: "Software\Classes\EditeurPDF.Document\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\EditeurPDF-document.ico"
Root: HKCU; Subkey: "Software\Classes\EditeurPDF.Document\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "EditeurPDF.Document"; ValueData: ""; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,PurePDF}"; Flags: nowait postinstall skipifsilent

[Code]
{ Step 77: the installation started by the application after its closing (/MISEAJOUR=1). }
function UpdateRelaunch: Boolean;
begin
  Result := ExpandConstant('{param:MISEAJOUR|0}') = '1';
end;

{ A shortcut of the user may hold the former name and start another program: only the one that
  starts an exe of the former name is ours. One that cannot be read stays. }
function StartsTheFormerExe(const Shortcut: String): Boolean;
var
  Link, Shell, Found: Variant;
  Target: String;
begin
  Result := False;
  Link := ExpandConstant(Shortcut);
  if not FileExists(Link) then
    Exit;
  try
    Shell := CreateOleObject('WScript.Shell');
    Found := Shell.CreateShortcut(Link);
    Target := Lowercase(ExtractFileName(Found.TargetPath));
    Result := (Target = 'editeurpdf.exe')
      or ((Copy(Target, 1, 12) = 'editeurpdf_v') and (ExtractFileExt(Target) = '.exe'));
  except
    Log('The shortcut ' + Shortcut + ' could not be read, it stays: ' + GetExceptionMessage);
  end;
end;

const
  WebView2Key = 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

{ The OCR fails when the folder of the application has a non ASCII character in its path. }
function HasNonAscii(const S: String): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to Length(S) do
    if Ord(S[I]) > 127 then
    begin
      Result := True;
      Exit;
    end;
end;

function AsciiFolder: String;
begin
  Result := ExpandConstant('{sd}\PurePDF');
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = wpSelectDir) and HasNonAscii(WizardDirValue) then
  begin
    SuppressibleMsgBox('Le dossier « ' + WizardDirValue + ' » contient un accent ou un autre caractère '
      + 'non ASCII : la reconnaissance du texte des PDF scannés (OCR) y échouerait.' + #13#10#13#10
      + 'Le dossier « ' + AsciiFolder + ' », sans accent, est proposé à sa place. '
      + 'Vous pouvez aussi en choisir un autre, dont le chemin n''a pas d''accent.',
      mbError, MB_OK, IDOK);
    WizardForm.DirEdit.Text := AsciiFolder;
    Result := False;
  end;
end;

{ Called in every mode, /SILENT and /VERYSILENT included, where NextButtonClick of the folder
  page may not be: a folder with an accent stops the install before any file is copied. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if HasNonAscii(WizardDirValue) then
    Result := 'Le dossier « ' + WizardDirValue + ' » contient un accent ou un autre caractère '
      + 'non ASCII : la reconnaissance du texte des PDF scannés (OCR) y échouerait. Rien n''est '
      + 'installé. Relancez l''installation avec un dossier sans accent, par exemple '
      + '/DIR="' + AsciiFolder + '".';
end;

function WebView2Under(const RootKey: Integer): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(RootKey, WebView2Key, 'pv', Version)
    and (Version <> '') and (Version <> '0.0.0.0');
end;

function HasWebView2: Boolean;
begin
  Result := WebView2Under(HKLM32) or WebView2Under(HKCU);
  if not Result and IsWin64 then
    Result := WebView2Under(HKLM64);
end;

{ Step 54: two entries of the menu of Windows on every PDF, whatever program opens PDF files by
  default (SystemFileAssociations), under HKCU only. Written here and removed by
  CurUninstallStepChanged, so that the entries of [Registry] stay those of "Open with". }
const
  MenusKey = 'Software\Classes\SystemFileAssociations\.pdf\shell';

procedure AddPdfMenu(const Name, Caption, Option, Select: String);
var
  Key: String;
begin
  Key := MenusKey + '\' + Name;
  RegWriteStringValue(HKCU, Key, 'MUIVerb', Caption);
  RegWriteStringValue(HKCU, Key, 'Icon', ExpandConstant('{app}\EditeurPDF.ico'));
  RegWriteStringValue(HKCU, Key, 'MultiSelectModel', Select);
  RegWriteStringValue(HKCU, Key + '\command', '',
    '"' + ExpandConstant('{app}\{#AppExe}') + '" ' + Option + ' "%1"');
end;

procedure AddPdfMenus;
begin
  AddPdfMenu('EditeurPDF.Assembler', 'Assembler avec PurePDF', '--assembler', 'Document');
  AddPdfMenu('EditeurPDF.Cherchable', 'Rendre cherchable avec PurePDF', '--cherchable', 'Single');
end;

procedure RemovePdfMenus;
begin
  RegDeleteKeyIncludingSubkeys(HKCU, MenusKey + '\EditeurPDF.Assembler');
  RegDeleteKeyIncludingSubkeys(HKCU, MenusKey + '\EditeurPDF.Cherchable');
  RegDeleteKeyIfEmpty(HKCU, MenusKey);
  RegDeleteKeyIfEmpty(HKCU, 'Software\Classes\SystemFileAssociations\.pdf');
  RegDeleteKeyIfEmpty(HKCU, 'Software\Classes\SystemFileAssociations');
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemovePdfMenus;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
begin
  if CurStep = ssPostInstall then
    AddPdfMenus;
  { Step 77: the update started by the application itself, silent, starts PurePDF again, which
    opens again the documents it had open (app/mise_a_jour.py). Only for /MISEAJOUR=1. }
  if (CurStep = ssDone) and UpdateRelaunch then
    ExecAsOriginalUser(ExpandConstant('{app}\{#AppExe}'), '', ExpandConstant('{app}'), SW_SHOWNORMAL,
      ewNoWait, ResultCode);
  if (CurStep = ssPostInstall) and not HasWebView2 then
    SuppressibleMsgBox('PurePDF est installé, mais le moteur Microsoft Edge WebView2, '
      + 'qui affiche sa fenêtre, n''a pas été trouvé sur ce PC. Il est présent par défaut sur Windows 11 : '
      + 'vérifiez dans Paramètres, Applications installées, la présence de '
      + '« Microsoft Edge WebView2 Runtime ». S''il manque, installez-le par son programme '
      + 'd''installation autonome (« Evergreen Standalone Installer », x64), à télécharger chez '
      + 'Microsoft sur un PC connecté et à copier avec cet installeur ; il s''installe sans réseau. '
      + 'Sans lui, la fenêtre de PurePDF ne s''ouvre pas.',
      mbInformation, MB_OK, IDOK);
end;
