"""Point 25 (step 07): the executable rebuilt by the script of step 06 carries step 07.

The build of tests/fixtures/e06_exe_aides.py (``built``) is made from this copy: its
EditeurPDF.pkg must hold app.engine.richtext and app.routes.richtext, and its folder
the script richtext.js beside the other scripts of app/static.
"""

from __future__ import annotations

from PyInstaller.archive.readers import CArchiveReader

from fixtures import e06_exe_aides as aides
from fixtures.e06_exe_aides import built  # noqa: F401  (fixture)

pytestmark = aides.exe_only


def _modules(pkg) -> set[str]:
    archive = CArchiveReader(str(pkg))
    pyz = [name for name, entry in archive.toc.items() if entry[-1] == "z"]
    assert pyz, list(archive.toc)
    return set(archive.open_embedded_archive(pyz[0]).toc)


def test_built_folder_holds_the_rich_text_engine_route_and_script(built):  # noqa: F811
    modules = _modules(built / aides.build.names.pkg_name())
    assert {"app.engine.richtext", "app.routes.richtext"} <= modules
    script = built / "_internal" / "app" / "static" / "richtext.js"
    assert script.is_file()
    assert script.read_bytes() == (aides.COPY / "app" / "static" / "richtext.js").read_bytes()
