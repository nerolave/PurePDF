"""Check of an installed client kit: can the editor run with this Python on this PC?

Run by ``installer.cmd`` (with ``python.exe -E -s``) once the packages are installed,
and by hand again at will. It imports every package the editor uses, then does the
heavy work of the editor for real (save a PDF, OCR it, convert it to Word) on a
scratch file in %TEMP%, and writes ``rapport-diagnostic.txt`` next to this file.
``--complet`` also loads one by one every x64 native module (.pyd, .dll) of the
packages and lists those Smart App Control blocks; most of them are side modules
that nothing imports (test modules of numpy, video of OpenCV...). Read only, no
network. Exit code 0 when the editor can run, 1 otherwise.
"""

import ctypes
import importlib
import os
import platform
import sys
import sysconfig
import tempfile
import traceback
import warnings
import winreg
from ctypes import wintypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = Path(sysconfig.get_paths()["purelib"])
REPORT = HERE / "rapport-diagnostic.txt"
WORK = Path(tempfile.gettempdir()) / "editeurpdf-diagnostic.pdf"

# Packages the editor imports (see app/), the heavy ones first.
PACKAGES = ["pymupdf", "numpy", "cv2", "lxml.etree", "pydantic_core", "pydantic",
            "fastapi", "uvicorn", "multipart", "pdf2docx", "docx", "fontTools",
            "cffi", "clr_loader", "pythonnet", "webview", "app.server"]

# Win32 errors raised by code integrity (Smart App Control, App Control for Business).
POLICY_ERRORS = set(range(4550, 4600)) | {1260, 225}
LOAD_FLAGS = 0x00000100 | 0x00001000  # SEARCH_DLL_LOAD_DIR | SEARCH_DEFAULT_DIRS
SAC_STATES = {0: "désactivé", 1: "activé (blocage)", 2: "en évaluation"}


def sac_state() -> str:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SYSTEM\CurrentControlSet\Control\CI\Policy") as key:
            value, _ = winreg.QueryValueEx(key, "VerifiedAndReputablePolicyState")
        return (f"{SAC_STATES.get(value, 'inconnu')} (valeur {value} du registre, qui peut "
                "retarder jusqu'au redémarrage après un changement)")
    except OSError as exc:
        return f"illisible ({exc})"


def is_x64(path: Path) -> bool:
    """True when the PE file targets x64 (a wheel also ships x86 and arm64 copies)."""
    try:
        with path.open("rb") as f:
            head = f.read(4096)
        offset = int.from_bytes(head[0x3C:0x40], "little")
        return head[offset:offset + 4] == b"PE\0\0" and \
            int.from_bytes(head[offset + 4:offset + 6], "little") == 0x8664
    except OSError:
        return True


def scan_native(lines: list) -> None:
    for folder in [*SITE.glob("*.libs"), *SITE.glob("*/.libs")]:
        if folder.is_dir():
            os.add_dll_directory(str(folder))
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
    kernel32.LoadLibraryExW.restype = wintypes.HMODULE
    kernel32.FreeLibrary.argtypes = [wintypes.HMODULE]
    modules = sorted(p for p in SITE.rglob("*")
                     if p.suffix.lower() in (".pyd", ".dll") and is_x64(p))
    blocked, other = [], []
    for path in modules:
        handle = kernel32.LoadLibraryExW(str(path), None, LOAD_FLAGS)
        if handle:
            kernel32.FreeLibrary(handle)
            continue
        code = ctypes.get_last_error()
        (blocked if code in POLICY_ERRORS else other).append(f"{path.relative_to(SITE)} ({code})")
    lines.append(f"Modules natifs chargés un par un : {len(modules)}, "
                 f"dont {len(blocked)} bloqués par le contrôle des applications "
                 f"et {len(other)} refusés pour une autre raison")
    lines += [f"  bloqué  {name}" for name in blocked]
    lines += [f"  autre   {name}" for name in other]
    lines.append("")


def work_save() -> str:
    import pymupdf
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "Bonjour le monde, essai OCR 2026", fontsize=24)
    doc.save(WORK)
    return f"{WORK.stat().st_size} octets"


def work_ocr() -> str:
    import pymupdf
    pix = pymupdf.open(WORK)[0].get_pixmap(dpi=200)
    png = pymupdf.open("png", pix.tobytes("png"))
    scan = pymupdf.open("pdf", png.convert_to_pdf())
    page = scan[0]
    tp = page.get_textpage_ocr(language="fra", dpi=200, full=True, tessdata=str(HERE / "tessdata"))
    text = page.get_text(textpage=tp).strip()
    if "Bonjour" not in text:
        raise RuntimeError(f"texte reconnu inattendu : {text[:60]!r}")
    return f"« {text[:40]} »"


def work_word() -> str:
    import logging
    logging.disable(logging.INFO)
    from pdf2docx import Converter
    docx = WORK.with_suffix(".docx")
    conv = Converter(str(WORK))
    conv.convert(str(docx))
    conv.close()
    return f"{docx.stat().st_size} octets"


def run(label: str, fn, lines: list) -> bool:
    try:
        detail = fn()
        lines.append(f"  OK      {label}" + (f" : {detail}" if detail else ""))
        return True
    except Exception as exc:  # every failure is reported, whatever its kind
        last = traceback.format_exception_only(type(exc), exc)[-1].strip()
        lines.append(f"  ÉCHEC   {label}  ({last})")
        return False


def main(argv: list) -> int:
    lines = ["Diagnostic de PurePDF installé", ""]
    lines.append(f"Dossier : {HERE}")
    lines.append(f"Windows : {platform.platform()}")
    lines.append(f"Python : {sys.version.split()[0]} ({sys.executable})")
    lines.append(f"Contrôle intelligent des applications : {sac_state()}")
    lines.append("")
    if "--complet" in argv:
        scan_native(lines)

    sys.path.insert(0, str(HERE))
    failed = 0
    lines.append("Paquets de l'éditeur :")
    for name in PACKAGES:
        failed += not run(name, lambda n=name: importlib.import_module(n) and "", lines)
    lines.append("")
    lines.append("Travaux réels de l'éditeur :")
    for label, fn in [("créer et enregistrer un PDF", work_save), ("OCR d'un scan", work_ocr),
                      ("conversion en Word", work_word)]:
        failed += not run(label, fn, lines)
    lines.append("")
    if failed:
        lines.append(f"VERDICT : {failed} échec(s) ci-dessus, l'éditeur ne tournera pas en entier "
                     "sur ce PC. Envoyez ce rapport.")
    else:
        lines.append("VERDICT : l'éditeur peut tourner sur ce PC.")

    text = "\n".join(lines) + "\n"
    REPORT.write_text(text, encoding="utf-8")
    print(text)
    print(f"Rapport écrit dans {REPORT}")
    return 1 if failed else 0


if __name__ == "__main__":
    warnings.simplefilter("ignore", FutureWarning)  # pdf2docx imports the old fitz name
    os.chdir(HERE)
    sys.exit(main(sys.argv[1:]))
