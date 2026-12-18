"""Step 37, recipe point 5 (the kit built on this PC), validator t2 (security of the build): the
build of the kit runs the code of an archive it downloads.

Defect: ``packaging/build_mac.fetch_wheels`` gets the wheels by ``pip download --only-binary=:all:``
(nothing run), then, for ``SDIST_ONLY`` (``proxy-tools``, published as sources only), calls
``pip wheel --no-deps --no-build-isolation proxy-tools==0.1.0``: pip downloads the archive of
sources from PyPI and runs its build (the ``setup.py`` of the archive, through the setuptools of
the .venv), with the rights of the user of this PC, at every build that is not ``--offline``. The
archive is checked by no hash (only the Python of python-build-standalone is, ``ARCHES``), so the
code run is whatever the index serves under that name and version. Mitigation, said for the
gravity: the same archive was already built once into the .venv (its ``WHEEL`` says
« Generator: setuptools »), and PyPI never replaces a file of a given name.

The test replaces the ``subprocess`` that ``build_mac`` uses (its own name only, never the module
of the process) by a recorder, runs ``fetch_wheels`` as a build that may download, and reads the
commands. Expected: no command of pip that builds or prepares an archive of sources (``pip wheel``,
``pip install``, or ``pip download`` without ``--only-binary=:all:``); a wheel of ``proxy-tools``
kept with its hash (in the repository or the cache), or any other way that runs nothing that was
downloaded, passes.
"""

from __future__ import annotations

import importlib.util
import subprocess
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_build_mac():
    spec = importlib.util.spec_from_file_location("build_mac_e37_t2", ROOT / "packaging" / "build_mac.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_build_of_the_kit_runs_no_code_of_a_downloaded_archive(tmp_path, monkeypatch):
    bm = _load_build_mac()
    calls: list[list[str]] = []

    def run(command, *args, **kwargs):
        calls.append([str(part) for part in command])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(bm, "subprocess", types.SimpleNamespace(
        run=run, CalledProcessError=subprocess.CalledProcessError, CompletedProcess=subprocess.CompletedProcess,
        PIPE=subprocess.PIPE, DEVNULL=subprocess.DEVNULL))
    # B25: no network in the test. The sources of proxy-tools are an archive made here, pinned by
    # its hash, served in place of PyPI: pure_wheel packs them as it packs the real ones.
    import hashlib
    import io
    import tarfile

    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as tar:
        for name, data in (("proxy_tools-0.1.0/PKG-INFO", b"Metadata-Version: 1.1\nName: proxy_tools\nVersion: 0.1.0\n"),
                           ("proxy_tools-0.1.0/proxy_tools/__init__.py", b"VALUE = 1\n"),
                           ("proxy_tools-0.1.0/setup.py", b"raise SystemExit('never run')\n")):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    archive = raw.getvalue()
    monkeypatch.setattr(bm, "SDIST_ONLY", {"proxy-tools": ("https://pypi.invalid/proxy_tools-0.1.0.tar.gz",
                                                           hashlib.sha256(archive).hexdigest())})
    monkeypatch.setattr(bm.urllib.request, "urlopen", lambda url, timeout=None: io.BytesIO(archive))
    bm.fetch_wheels(tmp_path / "cache", offline=False)
    assert (tmp_path / "cache" / "wheels" / "proxy_tools-0.1.0-py3-none-any.whl").is_file()
    pip = [c for c in calls if "pip" in c and c.index("pip") + 1 < len(c)]
    assert pip, f"no command of pip recorded: {calls}"   # the build downloads through pip
    built = [c for c in pip if c[c.index("pip") + 1] in ("wheel", "install")
             or (c[c.index("pip") + 1] == "download" and "--only-binary=:all:" not in c)]
    assert not built, ("the build runs the code of an archive it downloads: "
                       + " ; ".join(" ".join(c[c.index("pip"):c.index("pip") + 6]) for c in built))
