# PyInstaller spec of PurePDF_v<version>.exe, run by packaging/build.py (not by hand).
#
# One folder, no console. The modules of app.routes and app.engine are found by
# importlib at run time, so PyInstaller cannot see them: each is a hidden import.
# app/static goes to app/static inside the bundle, next to the frozen
# app/server.py (STATIC_DIR). After COLLECT, the licence file of the embedded
# distributions is written in the folder, from their installed metadata.
#
# The build is deterministic: the archive of the code (PKG) is not appended to the
# exe but written beside it (append_pkg=False, PurePDF_v<version>.pkg), and build.py fixes
# the PE time stamp (SOURCE_DATE_EPOCH), so the hash of the exe does not depend on
# the code (B04).
# ruff: noqa  (globals Analysis, PYZ, EXE, COLLECT, SPECPATH come from PyInstaller)

import re
import sys
import tempfile
from pathlib import Path

from PyInstaller.utils.win32 import versioninfo as vinfo

PACKAGING = Path(SPECPATH)
ROOT = PACKAGING.parent
ICON = ROOT / "app" / "EditeurPDF.ico"
sys.path.insert(0, str(PACKAGING))
import licences  # noqa: E402  (packaging/licences.py)
import names  # noqa: E402  (packaging/names.py)

# PurePDF_v<version>.exe (and PurePDF_v<version>.pkg beside it) inside the folder
# PurePDF: the name carries __version__ of app/__init__.py.
EXE_STEM = names.exe_stem(ROOT)

# Windows version resource of the exe, read from the single source of truth
# app/__init__.py (__version__ = "1.00", then "1.01"...). major.minor, minor on
# two digits, so 1.01 is file version 1.0.1.0 and shows as "1.01" in Properties.
_mver = re.search(r'__version__\s*=\s*"(\d+)\.(\d+)"',
                  (ROOT / "app" / "__init__.py").read_text(encoding="utf-8"))
VERSION = "%d.%02d" % (int(_mver.group(1)), int(_mver.group(2)))
FILEVERS = (int(_mver.group(1)), int(_mver.group(2)), 0, 0)
VERSION_INFO = vinfo.VSVersionInfo(
    ffi=vinfo.FixedFileInfo(filevers=FILEVERS, prodvers=FILEVERS),
    kids=[
        vinfo.StringFileInfo([vinfo.StringTable("040c04b0", [
            vinfo.StringStruct("CompanyName", ""),
            vinfo.StringStruct("FileDescription", "PurePDF"),
            vinfo.StringStruct("FileVersion", VERSION),
            vinfo.StringStruct("InternalName", "PurePDF"),
            vinfo.StringStruct("OriginalFilename", EXE_STEM + ".exe"),
            vinfo.StringStruct("ProductName", "PurePDF"),
            vinfo.StringStruct("ProductVersion", VERSION),
        ])]),
        vinfo.VarFileInfo([vinfo.VarStruct("Translation", [0x040C, 1200])]),
    ],
)
VERSION_FILE = Path(tempfile.gettempdir()) / "EditeurPDF.version.txt"
VERSION_FILE.write_text(str(VERSION_INFO), encoding="utf-8")

hidden = [f"app.{package}.{path.stem}"
          for package in ("routes", "engine")
          for path in sorted((ROOT / "app" / package).glob("*.py"))]

# Installed in the .venv for the tests or by a dependency of a dependency,
# never imported by app: kept out of the bundle.
EXCLUDED = ["pymupdf4llm", "pymupdf_layout", "onnxruntime", "pytest", "_pytest",
            "playwright", "greenlet", "pyee", "pluggy", "iniconfig", "pygments",
            "PyInstaller", "tkinter",
            # pulled in by cffi (pythonnet): its run time hook pyi_rth_setuptools imported
            # setuptools in both processes at every start (step 32). Never "distutils":
            # PyInstaller stops on it ("already imported as ExcludedModule").
            "setuptools", "pkg_resources", "_distutils_hack"]

a = Analysis(
    [str(PACKAGING / "launcher.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "app" / "static"), "app/static")],
    hiddenimports=hidden,
    excludes=EXCLUDED,
    noarchive=False,
)


def kept_in_bundle(dest):
    """Whether a collected file goes in the bundle (step 40), by its name inside the bundle.

    Two sets of files collected with their package are never loaded by app: the video
    reading of OpenCV (cv2/opencv_videoio_ffmpeg*.dll, 30.9 MB) and what PyMuPDF ships to
    compile C against MuPDF (pymupdf/mupdf-devel, 6.8 MB). Any case, either slash.
    """
    name = str(dest).replace("\\", "/").lower()
    if re.fullmatch(r"cv2/opencv_videoio_ffmpeg[^/]*\.dll", name):
        return False
    return not (name == "pymupdf/mupdf-devel" or name.startswith("pymupdf/mupdf-devel/"))


# Filtered before COLLECT and before the licences: OpenCV and PyMuPDF stay known to them by
# their modules (a.pure) and their other binaries (cv2/cv2.pyd, pymupdf/_mupdf.pyd).
a.binaries = [entry for entry in a.binaries if kept_in_bundle(entry[0])]
a.datas = [entry for entry in a.datas if kept_in_bundle(entry[0])]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=EXE_STEM,
    console=False,
    upx=False,
    append_pkg=False,
    icon=str(ICON),
    version=str(VERSION_FILE),
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="PurePDF")

licences.write(Path(coll.name), [entry[0] for entry in [*a.pure, *a.binaries, *a.datas]])
