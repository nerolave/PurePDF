<#
Removes exactly what installer.ps1 posed, with the same parameters:

  powershell -NoProfile -ExecutionPolicy Bypass -File packaging\desinstaller.ps1
      [-Racine <root of the repository>] [-Python <path of pythonw.exe>]
      [-Bureau <folder of the shortcut>] [-RacineRegistre <PowerShell registry path>]

* the shortcut "PurePDF" of the folder (and "Éditeur PDF", up to 1.41), only when it starts this Python with
  "-m app" (a shortcut of the same name to another program stays);
* the key EditeurPDF.Document and the value EditeurPDF.Document of
  .pdf\OpenWithProgids under the root;
* what the version before B04 posed, only when found: Applications\EditeurPDF.exe
  and .pdf\OpenWithList\EditeurPDF.exe;
* then OpenWithProgids and .pdf (OpenWithList and Applications when an old entry
  was removed from them) only if left empty (no value, no subkey): an existing
  .pdf key, its default value and UserChoice stay as they are.
* step 54: the keys EditeurPDF.Assembler and EditeurPDF.Cherchable of the menu of
  Windows under -RacineMenus (the same default as installer.ps1), then that key and
  its two parents (shell, .pdf of SystemFileAssociations) only if left empty.
The paths are not required to exist: an uninstall still works once the
repository or its .venv is gone. PowerShell 5.1 compatible. This file is UTF-8
with a BOM.
#>
param(
    [string]$Racine = (Split-Path -Parent $PSScriptRoot),
    [string]$Python = '',
    [string]$Bureau = [Environment]::GetFolderPath('Desktop'),
    [string]$RacineRegistre = 'HKCU:\Software\Classes',
    [string]$RacineMenus = ''
)
$ErrorActionPreference = 'Stop'

$ShortcutNames = @('PurePDF.lnk', 'Éditeur PDF.lnk')
$ProgId = 'EditeurPDF.Document'
$OldApp = 'EditeurPDF.exe'
$MenuKeys = @('EditeurPDF.Assembler', 'EditeurPDF.Cherchable')
if ($RacineMenus -eq '' -and $RacineRegistre -eq 'HKCU:\Software\Classes') {
    $RacineMenus = Join-Path $RacineRegistre 'SystemFileAssociations\.pdf\shell'
}
$Racine = [System.IO.Path]::GetFullPath($Racine).TrimEnd('\')
if ($Python -eq '') {
    $Python = Join-Path $Racine '.venv\Scripts\pythonw.exe'
}
$full = [System.IO.Path]::GetFullPath($Python)

function Remove-IfEmpty([string]$Path) {
    if (Test-Path -LiteralPath $Path) {
        $key = Get-Item -LiteralPath $Path
        if ($key.SubKeyCount -eq 0 -and $key.ValueCount -eq 0) {
            Remove-Item -LiteralPath $Path
        }
    }
}

foreach ($name in $ShortcutNames) {
    $link = Join-Path $Bureau $name
    if (Test-Path -LiteralPath $link -PathType Leaf) {
        $shell = New-Object -ComObject WScript.Shell
        $existing = $shell.CreateShortcut($link)
        if ([string]::Equals($existing.TargetPath, $full, [System.StringComparison]::OrdinalIgnoreCase) -and
            $existing.Arguments -eq '-m app') {
            Remove-Item -LiteralPath $link
            Write-Output "Raccourci retiré : $link"
        } else {
            Write-Output "Raccourci laissé en place, il ne lance pas $full -m app : $link"
        }
    }
}

$key = Join-Path $RacineRegistre $ProgId
if (Test-Path -LiteralPath $key) {
    Remove-Item -LiteralPath $key -Recurse
}
$progids = Join-Path $RacineRegistre '.pdf\OpenWithProgids'
if ((Test-Path -LiteralPath $progids) -and
    ((Get-Item -LiteralPath $progids).GetValueNames() -contains $ProgId)) {
    Remove-ItemProperty -LiteralPath $progids -Name $ProgId
}

# Entries of the version before B04, removed only when found.
$applications = Join-Path $RacineRegistre 'Applications'
if (Test-Path -LiteralPath "$applications\$OldApp") {
    Remove-Item -LiteralPath "$applications\$OldApp" -Recurse
    Remove-IfEmpty $applications
}
$list = Join-Path $RacineRegistre '.pdf\OpenWithList'
if (Test-Path -LiteralPath "$list\$OldApp") {
    Remove-Item -LiteralPath "$list\$OldApp" -Recurse
    Remove-IfEmpty $list
}

Remove-IfEmpty $progids
Remove-IfEmpty (Join-Path $RacineRegistre '.pdf')
Write-Output "Entrée « Ouvrir avec » retirée sous $RacineRegistre"

# Step 54: the menu of Windows on PDF files
if ($RacineMenus -ne '') {
    foreach ($menu in $MenuKeys) {
        $verb = Join-Path $RacineMenus $menu
        if (Test-Path -LiteralPath $verb) {
            Remove-Item -LiteralPath $verb -Recurse
        }
    }
    $menuParent = Split-Path -Parent $RacineMenus
    Remove-IfEmpty $RacineMenus
    Remove-IfEmpty $menuParent
    Remove-IfEmpty (Split-Path -Parent $menuParent)
    Write-Output "Menu de Windows des fichiers .pdf retiré sous $RacineMenus"
}
