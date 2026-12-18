@echo off
rem Uninstaller of the client kit: removes the two shortcuts and the installed folder
rem %LOCALAPPDATA%\Programs\EditeurPDF-Python. Keeps %APPDATA%\EditeurPDF (preferences)
rem and every PDF of the user. The folder holds this file: the last line is read whole
rem by cmd before it runs, and "(goto) 2>nul" first leaves the batch context, so cmd
rem never looks for the deleted file again ("chemin introuvable" otherwise).
setlocal EnableExtensions
chcp 65001 >nul
set "DEST=%LOCALAPPDATA%\Programs\EditeurPDF-Python"
set "EP_NAME=PurePDF (Python).lnk"
set "EP_OLD=Éditeur PDF (Python).lnk"

echo.
echo  Retrait de PurePDF (Python), dossier %DEST%
echo  Vos PDF et vos préférences ne sont pas touchés.
echo.
choice /c ON /m " Continuer"
if errorlevel 2 exit /b 0

tasklist /fi "imagename eq pythonw.exe" /fo csv /nh | find /i "pythonw.exe" >nul && (
  echo Fermez d'abord PurePDF s'il est ouvert, puis appuyez sur une touche.
  pause >nul
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "foreach ($d in [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) { Remove-Item -LiteralPath (Join-Path $d $env:EP_NAME), (Join-Path $d $env:EP_OLD) -ErrorAction SilentlyContinue }"
(goto) 2>nul & cd /d "%TEMP%" & rmdir /s /q "%DEST%" & (if exist "%DEST%" (echo Le dossier n'a pas pu être retiré en entier : %DEST%) else (echo PurePDF retiré.)) & pause
