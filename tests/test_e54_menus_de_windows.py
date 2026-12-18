"""Step 54, points 1 and 9: the two entries of the menu of Windows, posed and removed by both installs.

Read as text, never run: no test writes the registry of this PC (point 10). The installer of Inno
Setup (packaging/EditeurPDF.iss) writes them in [Code] at the end of the install and removes them at
the end of the uninstall; the Python copy (packaging/installer.ps1, packaging/desinstaller.ps1) writes
and removes them under -RacineMenus, by default the key of Windows of HKCU. Both put them under
SystemFileAssociations\\.pdf\\shell, which holds whatever program opens PDF files by default: the
double click and « Ouvrir avec » (EditeurPDF.Document) stay as they were. The frozen check of the
step: this file fails as soon as the entries leave an install script.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
ISS = PACKAGING / "EditeurPDF.iss"
INSTALL = PACKAGING / "installer.ps1"
UNINSTALL = PACKAGING / "desinstaller.ps1"
MENUS_KEY = r"Software\Classes\SystemFileAssociations\.pdf\shell"

VERBS = {
    "EditeurPDF.Assembler": ("Assembler avec PurePDF", "--assembler", "Document"),
    "EditeurPDF.Cherchable": ("Rendre cherchable avec PurePDF", "--cherchable", "Single"),
}


DEFAULT_MENUS = ("if ($RacineMenus -eq '' -and $RacineRegistre -eq 'HKCU:\\Software\\Classes') {\n"
                 "    $RacineMenus = Join-Path $RacineRegistre 'SystemFileAssociations\\.pdf\\shell'")


def text(path: Path) -> str:
    """The text, its ends of line read as \\n whatever the checkout wrote."""
    return path.read_text(encoding="utf-8-sig")


def code_of_iss() -> str:
    found = re.search(r"^\[Code\]\r?\n(.*)", text(ISS), re.S | re.M)
    assert found
    return found.group(1)


def pascal(name: str) -> str:
    found = re.search(rf"^(?:function|procedure) {name}\b.*?^end;", code_of_iss(), re.S | re.M)
    assert found, f"no {name} in [Code]"
    return found.group(0)


# ---- Inno Setup ---------------------------------------------------------------------------------------

def test_inno_writes_both_entries_under_hkcu_at_the_end_of_the_install():
    code = code_of_iss()
    assert re.search(r"MenusKey\s*=\s*'" + re.escape(MENUS_KEY) + "';", code)
    one = pascal("AddPdfMenu")
    assert "RegWriteStringValue(HKCU, Key, 'MUIVerb', Caption)" in one
    assert "RegWriteStringValue(HKCU, Key, 'MultiSelectModel', Select)" in one
    assert ("RegWriteStringValue(HKCU, Key + '\\command', '',\n"
            "    '\"' + ExpandConstant('{app}\\{#AppExe}') + '\" ' + Option + ' \"%1\"')") in one
    both = pascal("AddPdfMenus")
    for key, (label, option, select) in VERBS.items():
        caption = label.replace("'", "''")
        assert f"AddPdfMenu('{key}', '{caption}', '{option}', '{select}');" in both, key
    step = pascal("CurStepChanged")
    assert re.search(r"if CurStep = ssPostInstall then\s+AddPdfMenus;", step)
    assert "HKLM" not in one and "HKLM" not in both


def test_inno_removes_both_entries_and_leaves_no_empty_key():
    remove = pascal("RemovePdfMenus")
    for key in VERBS:
        assert f"RegDeleteKeyIncludingSubkeys(HKCU, MenusKey + '\\{key}');" in remove, key
    for left in ("MenusKey", r"'Software\Classes\SystemFileAssociations\.pdf'", r"'Software\Classes\SystemFileAssociations'"):
        assert f"RegDeleteKeyIfEmpty(HKCU, {left});" in remove, left
    assert re.search(r"if CurUninstallStep = usPostUninstall then\s+RemovePdfMenus;", pascal("CurUninstallStepChanged"))


def test_inno_keeps_the_double_click_and_open_with_as_they_were():
    iss = text(ISS)
    assert ('Root: HKCU; Subkey: "Software\\Classes\\EditeurPDF.Document\\shell\\open\\command"; ValueType: string; '
            'ValueName: ""; ValueData: """{app}\\{#AppExe}"" ""%1"""') in iss
    registry = re.search(r"^\[Registry\]\r?\n(.*?)(?=^\[)", iss, re.S | re.M).group(1)
    assert "SystemFileAssociations" not in registry and "--assembler" not in registry


# ---- the Python copy -----------------------------------------------------------------------------------

def menus_of_installer() -> dict:
    found = {}
    for key, label, option, select in re.findall(
            r"@\{ Key = '([^']+)'; Label = \"([^\"]+)\"; Option = '([^']+)'; Select = '([^']+)' \}", text(INSTALL)):
        found[key] = (label, option, select)
    return found


def test_installer_ps1_writes_both_entries_with_the_launcher():
    script = text(INSTALL)
    assert menus_of_installer() == VERBS
    assert "[string]$RacineMenus = ''" in script
    # the key of Windows by default; another registry root (the tests of step 06) writes no entry
    assert DEFAULT_MENUS in script
    block = script.split("# Step 54: the menu of Windows on PDF files", 1)[1]
    assert "foreach ($menu in $Menus)" in block
    assert "Set-ItemProperty -LiteralPath $verb -Name 'MUIVerb' -Value $menu.Label" in block
    assert "Set-ItemProperty -LiteralPath $verb -Name 'MultiSelectModel' -Value $menu.Select" in block
    assert "-Value ('\"' + $Python + '\" \"' + $Launcher + '\" ' + $menu.Option + ' \"%1\"')" in block
    assert "HKLM" not in script


def test_desinstaller_ps1_removes_both_entries_and_leaves_no_empty_key():
    script = text(UNINSTALL)
    keys = re.search(r"\$MenuKeys = @\(([^)]*)\)", script).group(1)
    assert sorted(re.findall(r"'([^']+)'", keys)) == sorted(VERBS)
    assert DEFAULT_MENUS in script
    block = script.split("# Step 54: the menu of Windows on PDF files", 1)[1]
    assert "Remove-Item -LiteralPath $verb -Recurse" in block
    for left in ("Remove-IfEmpty $RacineMenus", "Remove-IfEmpty $menuParent",
                 "Remove-IfEmpty (Split-Path -Parent $menuParent)"):
        assert left in block, left


def test_installer_ps1_keeps_open_with_as_it_was():
    script = text(INSTALL)
    assert ("Set-ItemProperty -LiteralPath \"$key\\shell\\open\\command\" -Name '(default)' `\n"
            "    -Value ('\"' + $Python + '\" \"' + $Launcher + '\" \"%1\"')") in script


def test_the_options_of_the_menus_are_those_of_the_command_line():
    from app import __main__ as entry

    assert {option for _l, option, _s in VERBS.values()} == {entry.ASSEMBLE, entry.SEARCHABLE}


# ---- one identity for the window, the shortcuts and the list of the icon --------------------------------

def test_shortcuts_carry_the_identity_of_the_window_and_of_the_list():
    from app import icone_recents

    icons = re.search(r"^\[Icons\]\r?\n(.*?)(?=^\[)", text(ISS), re.S | re.M).group(1)
    shortcuts = [line for line in icons.splitlines() if line.startswith("Name:")]
    assert len(shortcuts) == 2
    assert all(f'AppUserModelID: "{icone_recents.APP_ID}"' in line for line in shortcuts)
    assert f"$AppId = '{icone_recents.APP_ID}'" in text(INSTALL)
    assert "[EditeurPdfAppId]::Set($link, $AppId)" in text(INSTALL)
