"""Every released version kept in versions/{executable,installeur,python}
(packaging/archive_versions.py), asked by the human on 2026-11-17."""

import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

import app

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packaging"))
import archive_versions as av  # noqa: E402

V = app.__version__


def fake_dist(dist: Path, exe_bytes: bytes = b"exe") -> Path:
    folder = dist / "PurePDF"
    (folder / "_internal").mkdir(parents=True)
    (folder / f"PurePDF_v{V}.exe").write_bytes(exe_bytes)
    (folder / "_internal" / "python312.dll").write_bytes(b"dll")
    (dist / f"PurePDF-Setup_v{V}.exe").write_bytes(b"setup")
    (dist / f"PurePDF-Python_v{V}.zip").write_bytes(b"kit")
    return dist


def test_three_folders_one_file_each(tmp_path):
    dist = fake_dist(tmp_path / "dist")
    archive = tmp_path / "versions"
    av.archive(dist, archive)
    assert sorted(p.name for p in archive.iterdir()) == ["executable", "installeur", "python"]
    exe_zip = archive / "executable" / f"PurePDF_v{V}.zip"
    with zipfile.ZipFile(exe_zip) as z:
        assert sorted(z.namelist()) == [f"PurePDF/PurePDF_v{V}.exe",
                                        "PurePDF/_internal/python312.dll"]
    assert (archive / "installeur" / f"PurePDF-Setup_v{V}.exe").read_bytes() == b"setup"
    assert (archive / "python" / f"PurePDF-Python_v{V}.zip").read_bytes() == b"kit"
    for folder in av.FOLDERS:
        sums = (archive / folder / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
        assert len(sums) == 1 and sums[0].endswith(f"_v{V}" + (".exe" if folder == "installeur"
                                                                 else ".zip"))


def test_older_versions_stay(tmp_path):
    archive = tmp_path / "versions"
    old = archive / "installeur" / "PurePDF-Setup_v0.99.exe"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"old")
    av.archive(fake_dist(tmp_path / "dist"), archive)
    assert old.read_bytes() == b"old"
    names = [line.split()[1] for line in
             (archive / "installeur" / "SHA256SUMS.txt").read_text().splitlines()]
    assert names == ["PurePDF-Setup_v0.99.exe", f"PurePDF-Setup_v{V}.exe"]


def test_an_archived_version_is_not_replaced_unless_asked(tmp_path):
    archive = tmp_path / "versions"
    av.archive(fake_dist(tmp_path / "a"), archive)
    target = archive / "installeur" / f"PurePDF-Setup_v{V}.exe"
    target.write_bytes(b"first")
    report = av.archive(fake_dist(tmp_path / "b"), archive)
    assert target.read_bytes() == b"first"
    assert any("déjà archivé" in line for line in report)
    av.archive(fake_dist(tmp_path / "c"), archive, replace=True)
    assert target.read_bytes() == b"setup"


def test_missing_deliverable_is_named_and_nothing_written(tmp_path):
    dist = fake_dist(tmp_path / "dist")
    (dist / f"PurePDF-Python_v{V}.zip").unlink()
    with pytest.raises(av.ArchiveError, match="build_client.py"):
        av.archive(dist, tmp_path / "versions")
    assert not (tmp_path / "versions").exists()


def test_versions_folder_is_ignored_by_git():
    out = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "versions/x.zip"])
    assert out.returncode == 0
