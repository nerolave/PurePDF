"""Step 40, points 13 and 15 without a build: the filter of packaging/EditeurPDF.spec.

The real function ``kept_in_bundle`` is read from the .spec by ast and run on names made here,
the way PyInstaller gives them (backslashes on Windows); the licences of packaging/licences.py
still find OpenCV and PyMuPDF in what the filter keeps.
"""

from __future__ import annotations

import ast
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "packaging" / "EditeurPDF.spec"


def _tree():
    return ast.parse(SPEC.read_text(encoding="utf-8"))


def _kept_in_bundle():
    tree = _tree()
    found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "kept_in_bundle"]
    assert len(found) == 1, "kept_in_bundle is not defined once in the .spec"
    space = {"re": re}
    exec(compile(ast.Module(body=found, type_ignores=[]), str(SPEC), "exec"), space)
    return space["kept_in_bundle"]


def _licences():
    spec = importlib.util.spec_from_file_location("e40_licences", ROOT / "packaging" / "licences.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


DROPPED = [
    "cv2\\opencv_videoio_ffmpeg500_64.dll",
    "cv2/opencv_videoio_ffmpeg500_64.dll",
    "CV2\\OpenCV_VideoIO_FFmpeg4100_64.DLL",
    "pymupdf\\mupdf-devel\\include\\mupdf\\fitz.h",
    "pymupdf/mupdf-devel/lib/mupdfcpp64.lib",
    "PyMuPDF\\MuPDF-devel\\include\\mupdf\\pdf.h",
    "pymupdf\\mupdf-devel",
]
KEPT = [
    "cv2\\cv2.pyd",
    "cv2\\opencv_world500.dll",
    "cv2\\data\\opencv_videoio_ffmpeg500_64.dll",  # not at the top of cv2: not the video library
    "cv2\\opencv_videoio_ffmpeg500_64.pdb",
    "cv2\\LICENSE.txt",
    "pymupdf\\_mupdf.pyd",
    "pymupdf\\mupdfcpp64.dll",
    "pymupdf\\mupdf-devel-notes.txt",
    "pymupdf\\table.py",
    "app\\static\\core.js",
    "pdf2docx\\__init__.py",
]


def test_the_filter_drops_the_video_library_and_mupdf_devel_only():
    kept = _kept_in_bundle()
    assert [n for n in DROPPED if kept(n)] == []
    assert [n for n in KEPT if not kept(n)] == []


def test_the_licences_still_find_opencv_and_pymupdf_in_what_is_kept():
    kept = _kept_in_bundle()
    licences = _licences()
    # what licences.write receives from the .spec: modules (a.pure), binaries and datas, filtered
    pure = ["cv2", "cv2.load_config_py3", "pymupdf", "pymupdf.table", "app.engine.document"]
    collected = [n for n in DROPPED + KEPT if kept(n)]
    names = [d.metadata["Name"].lower() for d in licences.embedded(pure + collected)]
    assert any("opencv" in n for n in names), names
    assert "pymupdf" in names, names
    # the binaries alone, without the modules, also carry both
    names = [d.metadata["Name"].lower() for d in licences.embedded(collected)]
    assert any("opencv" in n for n in names) and "pymupdf" in names, names


def _assigned(node) -> str | None:
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        t = node.targets[0]
        if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "a":
            return t.attr
    return None


def _calls(node, name: str) -> bool:
    return any(isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute))
               and (getattr(n.func, "id", None) == name or getattr(n.func, "attr", None) == name)
               for n in ast.walk(node))


def test_the_spec_filters_binaries_and_datas_before_collect_and_the_licences():
    body = _tree().body
    line = {}
    for node in body:
        what = _assigned(node)
        if what in ("binaries", "datas"):
            assert _calls(node, "kept_in_bundle"), ast.unparse(node)
            line.setdefault(what, node.lineno)
        if _calls(node, "COLLECT"):
            line.setdefault("COLLECT", node.lineno)
        if _calls(node, "write") and "licences" in ast.unparse(node):
            line.setdefault("licences", node.lineno)
    assert set(line) == {"binaries", "datas", "COLLECT", "licences"}, line
    assert max(line["binaries"], line["datas"]) < min(line["COLLECT"], line["licences"]), line
