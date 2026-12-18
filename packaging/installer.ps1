<#
Installs the editor for the current user only, without administrator rights, as
the Python launcher of the repository (B04: Windows blocks the unsigned
PurePDF_v<version>.exe on this PC; pythonw.exe of the .venv is signed by the Python
Software Foundation):

  powershell -NoProfile -ExecutionPolicy Bypass -File packaging\installer.ps1
      [-Racine <root of the repository>] [-Python <path of pythonw.exe>]
      [-Bureau <folder of the shortcut>] [-RacineRegistre <PowerShell registry path>]

Defaults: the folder above packaging\, <Racine>\.venv\Scripts\pythonw.exe, the
desktop of the current user and HKCU:\Software\Classes.

* shortcut "PurePDF" in -Bureau: target <Python>, arguments "-m app",
  working folder <Racine>, icon <Racine>\packaging\EditeurPDF.ico when it exists. The shortcut
  "Éditeur PDF" of a version up to 1.41 goes when it starts the same Python with "-m app".
* "Open with" entry of .pdf files. The registry fixes no working folder, so the
  command goes through packaging\launcher.py, which makes <Racine> the working
  folder and the first entry of sys.path. Registry keys written under the root
  (and nothing else):
    EditeurPDF.Document                        (default) = "PurePDF"
    EditeurPDF.Document\shell\open             FriendlyAppName = "PurePDF"
    EditeurPDF.Document\shell\open\command     (default) = "<Python>" "<Racine>\packaging\launcher.py" "%1"
    .pdf\OpenWithProgids                       EditeurPDF.Document = ""
  A ProgID of our own is used: a key Applications\pythonw.exe would name every
  Python. The default value of .pdf and UserChoice (the default application of
  PDF files) are never touched.
* step 54, two entries of the menu of Windows on every PDF, whatever program opens
  PDF files by default, under -RacineMenus (default, when -RacineRegistre is the one
  of Windows: <RacineRegistre>\SystemFileAssociations\.pdf\shell; with another
  -RacineRegistre and no -RacineMenus, no entry of the menu is written):
    EditeurPDF.Assembler            MUIVerb = "Assembler avec PurePDF", Icon, MultiSelectModel = Document
    EditeurPDF.Assembler\command    (default) = "<Python>" "<Racine>\packaging\launcher.py" --assembler "%1"
    EditeurPDF.Cherchable           MUIVerb = "Rendre cherchable avec PurePDF", Icon, MultiSelectModel = Single
    EditeurPDF.Cherchable\command   (default) = "<Python>" "<Racine>\packaging\launcher.py" --cherchable "%1"
* the shortcut carries the identity of the application (System.AppUserModel.ID =
  EditeurPDF.Editeur, as the window and the list of its icon, app/icone_recents.py);
  a failure to set it is only a warning.
desinstaller.ps1 removes exactly these entries.
PowerShell 5.1 compatible (the one of Windows). This file is UTF-8 with a BOM.
#>
param(
    [string]$Racine = (Split-Path -Parent $PSScriptRoot),
    [string]$Python = '',
    [string]$Bureau = [Environment]::GetFolderPath('Desktop'),
    [string]$RacineRegistre = 'HKCU:\Software\Classes',
    [string]$RacineMenus = ''
)
$ErrorActionPreference = 'Stop'

$ShortcutName = 'PurePDF.lnk'
$OldShortcutName = 'Éditeur PDF.lnk'
$ProgId = 'EditeurPDF.Document'
$DisplayName = 'PurePDF'
$AppId = 'EditeurPDF.Editeur'
$Menus = @(
    @{ Key = 'EditeurPDF.Assembler'; Label = "Assembler avec PurePDF"; Option = '--assembler'; Select = 'Document' },
    @{ Key = 'EditeurPDF.Cherchable'; Label = "Rendre cherchable avec PurePDF"; Option = '--cherchable'; Select = 'Single' }
)
if ($RacineMenus -eq '' -and $RacineRegistre -eq 'HKCU:\Software\Classes') {
    $RacineMenus = Join-Path $RacineRegistre 'SystemFileAssociations\.pdf\shell'
}

if (-not (Test-Path -LiteralPath (Join-Path $Racine 'app\__main__.py') -PathType Leaf) -or
    -not (Test-Path -LiteralPath (Join-Path $Racine 'packaging\launcher.py') -PathType Leaf)) {
    Write-Error "Racine du dépôt introuvable (app\__main__.py et packaging\launcher.py attendus) : $Racine"
    exit 1
}
$Racine = (Resolve-Path -LiteralPath $Racine).ProviderPath.TrimEnd('\')
if ($Python -eq '') {
    $Python = Join-Path $Racine '.venv\Scripts\pythonw.exe'
}
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    Write-Error "Python introuvable (pythonw.exe du .venv attendu) : $Python"
    exit 1
}
$Python = (Resolve-Path -LiteralPath $Python).ProviderPath
if (-not (Test-Path -LiteralPath $Bureau -PathType Container)) {
    Write-Error "Dossier du raccourci introuvable : $Bureau"
    exit 1
}
$Launcher = Join-Path $Racine 'packaging\launcher.py'

# Shortcut
$link = Join-Path $Bureau $ShortcutName
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($link)
$shortcut.TargetPath = $Python
$shortcut.Arguments = '-m app'
$shortcut.WorkingDirectory = $Racine
$icon = Join-Path $Racine 'packaging\EditeurPDF.ico'
if (Test-Path -LiteralPath $icon -PathType Leaf) {
    $shortcut.IconLocation = "$icon,0"
}
$shortcut.Description = $DisplayName
$shortcut.Save()
$oldLink = Join-Path $Bureau $OldShortcutName
if (Test-Path -LiteralPath $oldLink -PathType Leaf) {
    $old = $shell.CreateShortcut($oldLink)
    if ([string]::Equals($old.TargetPath, $Python, [System.StringComparison]::OrdinalIgnoreCase) -and
        $old.Arguments -eq '-m app') {
        Remove-Item -LiteralPath $oldLink
    }
}
try {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class EditeurPdfAppId {
    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    public struct PropertyKey { public Guid fmtid; public uint pid; }
    [StructLayout(LayoutKind.Sequential)]
    public struct PropVariant { public ushort vt; public ushort r1; public ushort r2; public ushort r3; public IntPtr p; public IntPtr p2; }
    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IPropertyStore {
        void GetCount(out uint count);
        void GetAt(uint index, out PropertyKey key);
        void GetValue(ref PropertyKey key, IntPtr value);
        void SetValue(ref PropertyKey key, ref PropVariant value);
        void Commit();
    }
    [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
    static extern void SHGetPropertyStoreFromParsingName(string path, IntPtr bindContext, int flags, ref Guid iid, out IPropertyStore store);
    public static void Set(string path, string id) {
        Guid iid = typeof(IPropertyStore).GUID;
        IPropertyStore store;
        SHGetPropertyStoreFromParsingName(path, IntPtr.Zero, 2, ref iid, out store);
        PropertyKey key = new PropertyKey();
        key.fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");
        key.pid = 5;
        PropVariant value = new PropVariant();
        value.vt = 31;
        value.p = Marshal.StringToCoTaskMemUni(id);
        try { store.SetValue(ref key, ref value); store.Commit(); }
        finally { Marshal.FreeCoTaskMem(value.p); Marshal.ReleaseComObject(store); }
    }
}
'@
    [EditeurPdfAppId]::Set($link, $AppId)
} catch {
    Write-Warning "Identité de l'application non posée sur le raccourci : $($_.Exception.Message)"
}

# "Open with" entry
$key = Join-Path $RacineRegistre $ProgId
New-Item -Path "$key\shell\open\command" -Force | Out-Null
Set-ItemProperty -LiteralPath $key -Name '(default)' -Value $DisplayName
Set-ItemProperty -LiteralPath "$key\shell\open" -Name 'FriendlyAppName' -Value $DisplayName
Set-ItemProperty -LiteralPath "$key\shell\open\command" -Name '(default)' `
    -Value ('"' + $Python + '" "' + $Launcher + '" "%1"')
$progids = Join-Path $RacineRegistre '.pdf\OpenWithProgids'
if (-not (Test-Path -LiteralPath $progids)) {
    New-Item -Path $progids -Force | Out-Null
}
Set-ItemProperty -LiteralPath $progids -Name $ProgId -Value ''

# Step 54: the menu of Windows on PDF files
if ($RacineMenus -ne '') {
    $menuIcon = Join-Path $Racine 'app\EditeurPDF.ico'
    foreach ($menu in $Menus) {
        $verb = Join-Path $RacineMenus $menu.Key
        New-Item -Path "$verb\command" -Force | Out-Null
        Set-ItemProperty -LiteralPath $verb -Name 'MUIVerb' -Value $menu.Label
        Set-ItemProperty -LiteralPath $verb -Name 'MultiSelectModel' -Value $menu.Select
        if (Test-Path -LiteralPath $menuIcon -PathType Leaf) {
            Set-ItemProperty -LiteralPath $verb -Name 'Icon' -Value $menuIcon
        }
        Set-ItemProperty -LiteralPath "$verb\command" -Name '(default)' `
            -Value ('"' + $Python + '" "' + $Launcher + '" ' + $menu.Option + ' "%1"')
    }
    Write-Output "Menu de Windows des fichiers .pdf créé sous $RacineMenus"
}

Write-Output "Raccourci créé : $link"
Write-Output "Entrée « Ouvrir avec » des fichiers .pdf créée sous $RacineRegistre"
