@echo off
rem Installer of the client kit (packaging/build_client.py): the editor run by a Python
rem signed by the Python Software Foundation, which Smart App Control accepts, instead
rem of the self signed PurePDF_v<version>.exe, which it blocks.
rem For the current user only, no administrator rights, no network:
rem   1. copies python\, app\ and tessdata\ of the kit to %LOCALAPPDATA%\Programs\EditeurPDF-Python
rem      (robocopy /MIR: a new version replaces the old one entirely);
rem   2. installs the packages of roues\ in that private Python (pip --no-index);
rem   3. runs diagnostic.py, which writes rapport-diagnostic.txt in the installed folder;
rem   4. puts the shortcut "PurePDF (Python)" on the desktop and in the Start menu.
rem The folder and the preferences keep the former name of the editor (« Éditeur PDF », up to
rem 1.41), so that a new version replaces the old one; the shortcuts of that name are removed.
rem The preferences of the editor live in %APPDATA%\EditeurPDF and are kept.
setlocal EnableExtensions
chcp 65001 >nul
set "SRC=%~dp0"
set "DEST=%LOCALAPPDATA%\Programs\EditeurPDF-Python"
set /p VERSION=<"%SRC%version.txt"

echo.
echo  Installation de PurePDF %VERSION%, par Python
echo  Dossier : %DEST%
echo.

if not exist "%SRC%python\python.exe" (
  echo Le dossier python manque dans l'archive : décompressez-la en entier, puis relancez installer.cmd.
  goto :fail
)

echo [1/4] Copie des fichiers ...
for %%D in (python app tessdata) do (
  robocopy "%SRC%%%D" "%DEST%\%%D" /MIR /R:2 /W:1 /NFL /NDL /NJH /NJS /NP >nul
  if errorlevel 8 (
    echo La copie de %%D a échoué. Fermez PurePDF s'il est ouvert, puis relancez.
    goto :fail
  )
)
for %%F in (diagnostic.py desinstaller.cmd LISEZMOI.txt LICENSE.txt version.txt) do (
  copy /y "%SRC%%%F" "%DEST%\%%F" >nul || goto :fail
)

echo [2/4] Installation des paquets, sans Internet (une à deux minutes) ...
"%DEST%\python\python.exe" -E -s -m pip install --no-index --find-links "%SRC%roues" -r "%SRC%requirements.txt" --no-warn-script-location --disable-pip-version-check -q
if errorlevel 1 (
  echo L'installation des paquets a échoué.
  goto :fail
)

echo [3/4] Vérification : import des paquets, OCR et conversion Word ...
"%DEST%\python\python.exe" -E -s "%DEST%\diagnostic.py" >nul
if errorlevel 1 (
  type "%DEST%\rapport-diagnostic.txt"
  echo L'éditeur ne peut pas tourner sur ce PC : envoyez le fichier
  echo %DEST%\rapport-diagnostic.txt
  goto :fail
)

echo [4/4] Raccourcis sur le bureau et dans le menu Démarrer ...
set "EP_TARGET=%DEST%\python\pythonw.exe"
set "EP_DIR=%DEST%"
set "EP_ICON=%DEST%\app\EditeurPDF.ico"
set "EP_NAME=PurePDF (Python).lnk"
set "EP_OLD=Éditeur PDF (Python).lnk"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$w = New-Object -ComObject WScript.Shell; foreach ($d in [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) { $s = $w.CreateShortcut((Join-Path $d $env:EP_NAME)); $s.TargetPath = $env:EP_TARGET; $s.Arguments = '-E -s -m app'; $s.WorkingDirectory = $env:EP_DIR; $s.IconLocation = $env:EP_ICON + ',0'; $s.Description = 'PurePDF'; $s.Save() }"
if errorlevel 1 (
  echo Les raccourcis n'ont pas pu être créés. L'éditeur se lance quand même par :
  echo "%EP_TARGET%" -E -s -m app   ^(dans le dossier %DEST%^)
  goto :fail
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "foreach ($d in [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) { Remove-Item -LiteralPath (Join-Path $d $env:EP_OLD) -ErrorAction SilentlyContinue }"

echo.
echo  Installation finie. Lancez l'éditeur par le raccourci « PurePDF (Python) » du bureau.
echo  Pour le retirer : %DEST%\desinstaller.cmd
echo.
pause
exit /b 0

:fail
echo.
echo  L'installation n'est pas finie. Copiez le texte ci-dessus et envoyez-le.
echo.
pause
exit /b 1
