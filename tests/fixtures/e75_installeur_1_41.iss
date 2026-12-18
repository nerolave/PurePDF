; Offline installer of the editor (step 14), compiled by Inno Setup 7 (ISCC.exe).
;
; packaging/build.py compiles it once the folder is built (and signed), passing:
;   /DSourceDir=<the PyInstaller folder>   every file and subfolder of it is packed
;   /DAppVersion=<app.__version__>
; The exe and the installer carry that version in their name (packaging/names.py):
; EditeurPDF_v<version>.exe in {app}, and the installer EditeurPDF-Setup_v<version>.exe.
; It installs for the current user only, without administrator rights, under
; %LOCALAPPDATA%\Programs\EditeurPDF. No network: nothing is fetched, WebView2
; is only looked for in the registry.

#ifndef SourceDir
  #error SourceDir is not defined: compile through packaging/build.py
#endif
#ifndef AppVersion
  #error AppVersion is not defined: compile through packaging/build.py
#endif
#define AppExe "EditeurPDF_v" + AppVersion + ".exe"

[Setup]
; Fixed: a new version replaces the installed one instead of adding a second one.
AppId={{421E5A90-CD77-483C-B629-9BB67F621519}
AppName=Éditeur PDF
AppVersion={#AppVersion}
PrivilegesRequired=lowest
; In non administrative install mode, {autopf} is {userpf}: %LOCALAPPDATA%\Programs.
DefaultDirName={autopf}\EditeurPDF
DisableDirPage=no
DisableProgramGroupPage=yes
SetupIconFile=..\app\EditeurPDF.ico
UninstallDisplayIcon={app}\EditeurPDF.ico
UninstallDisplayName=Éditeur PDF
ChangesAssociations=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
OutputBaseFilename=EditeurPDF-Setup_v{#AppVersion}
; List of the packed files, beside the installer: build.py and the tests read it.
OutputManifestFile=EditeurPDF-Setup-manifest.txt

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\app\EditeurPDF.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\app\EditeurPDF-document.ico"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
; An upgrade leaves one exe: the one of an older version (EditeurPDF_v<older>.exe) or of a
; version before 1.02 (EditeurPDF.exe), with its code archive, goes before the new files
; are copied. The shortcuts and the "Open with" command are written again, to the new name.
Type: files; Name: "{app}\EditeurPDF_v*.exe"
Type: files; Name: "{app}\EditeurPDF_v*.pkg"
Type: files; Name: "{app}\EditeurPDF.exe"
Type: files; Name: "{app}\EditeurPDF.pkg"

[Icons]
; Step 54: the shortcuts carry the identity of the window and of the list of its icon
; (app/icone_recents.py, APP_ID).
Name: "{userprograms}\Éditeur PDF"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\EditeurPDF.ico"; AppUserModelID: "EditeurPDF.Editeur"
Name: "{userdesktop}\Éditeur PDF"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\EditeurPDF.ico"; AppUserModelID: "EditeurPDF.Editeur"

[Registry]
; "Open with" only: the default value of .pdf and the UserChoice of the user are never written.
Root: HKCU; Subkey: "Software\Classes\EditeurPDF.Document"; ValueType: string; ValueName: ""; ValueData: "Éditeur PDF"; Flags: uninsdeletekey
; A PDF opened by default with the editor shows the icon of a document, not the one of the application.
Root: HKCU; Subkey: "Software\Classes\EditeurPDF.Document\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\EditeurPDF-document.ico"
Root: HKCU; Subkey: "Software\Classes\EditeurPDF.Document\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "EditeurPDF.Document"; ValueData: ""; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,Éditeur PDF}"; Flags: nowait postinstall skipifsilent

[Code]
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
  Result := ExpandConstant('{sd}\EditeurPDF');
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
  AddPdfMenu('EditeurPDF.Assembler', 'Assembler avec l''Éditeur PDF', '--assembler', 'Document');
  AddPdfMenu('EditeurPDF.Cherchable', 'Rendre cherchable avec l''Éditeur PDF', '--cherchable', 'Single');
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
begin
  if CurStep = ssPostInstall then
    AddPdfMenus;
  if (CurStep = ssPostInstall) and not HasWebView2 then
    SuppressibleMsgBox('L''Éditeur PDF est installé, mais le moteur Microsoft Edge WebView2, '
      + 'qui affiche sa fenêtre, n''a pas été trouvé sur ce PC. Il est présent par défaut sur Windows 11 : '
      + 'vérifiez dans Paramètres, Applications installées, la présence de '
      + '« Microsoft Edge WebView2 Runtime ». S''il manque, installez-le par son programme '
      + 'd''installation autonome (« Evergreen Standalone Installer », x64), à télécharger chez '
      + 'Microsoft sur un PC connecté et à copier avec cet installeur ; il s''installe sans réseau. '
      + 'Sans lui, la fenêtre de l''Éditeur PDF ne s''ouvre pas.',
      mbInformation, MB_OK, IDOK);
end;
