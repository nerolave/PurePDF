"""Step 61: the survey of tools/style_fr.py finds no finding of the families F2, F3, F4, F5, F8 and F9 in the
interface and the guide, but the ones set aside with their reason in .claude/conv/editeur-pdf/dossiers/61/ecartes.md.

F3 reads the table of terms of the charter, chosen by the human on 2026-12-03. Each kept finding is named by its
file, its motif and a piece of its text, never by its line, which moves with every edit.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAMILIES = ("F2", "F3", "F4", "F5", "F8", "F9")

# (file, motif, piece of the whole text): the findings set aside, one line each, reason in ecartes.md
KEPT = [
    ("app/static/overlay.js", "F2.rien_fait", "rien n'a été annulé dans le document"),
    ("app/static/scanedit.js", "F2.rien_fait", "Rien n'a été converti."),
    ("app/static/structure.js", "F2.rien_fait", "Rien n'a été appliqué"),
    ("app/static/formjson.js", "F5.mot_dev", "JSON"),
    ("app/static/cocher.js", "F9.casse_titre", "Outil Cocher"),
    ("app/static/ocr.js", "F3.reconnaissance du texte", "Reconnaissance Textuelle du document (OCR)"),
    ("docs/guide.md", "F5.mot_dev", "le serveur interne"),
    ("docs/guide.md", "F5.mot_dev", "le moteur WebView2"),
    ("docs/guide.md", "F5.mot_dev", "le serveur local"),
    ("docs/guide.md", "F5.mot_dev", "PyMuPDF, le moteur"),
    ("docs/guide.md", "F5.pronominale", "512 Mo de copies"),
    ("app/static/index.html", "F8.espace_simple", "100 %"),
    ("app/static/options.js", "F8.espace_simple", "100 %"),
    ("docs/guide.md", "F8.espace_simple", "Réinitialiser le zoom (100 %)"),
    ("docs/guide.md", "F8.espace_simple", "[Page 3 : aucun texte"),
    ("docs/guide.md", "F5.mot_dev", "JSON"),
]


def _kept(c):
    return any(c["fichier"] == f and c["motif"] == m and piece in c["texte"] for f, m, piece in KEPT)


def _survey():
    args = [sys.executable, str(ROOT / "tools" / "style_fr.py"), "--racine", str(ROOT), "--perimetre", "tous", "--json"]
    for family in FAMILIES:
        args += ["--famille", family]
    out = subprocess.run(args, capture_output=True, check=False, cwd=ROOT)
    assert out.returncode in (0, 1), out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))["constats"]


def test_no_finding_of_the_rewritten_families_but_the_ones_set_aside():
    left = [c for c in _survey() if not _kept(c)]
    shown = "\n".join(f'{c["fichier"]}:{c["ligne"]} {c["motif"]} {c["extrait"]!r}' for c in left[:40])
    assert not left, f"{len(left)} findings neither rewritten nor set aside:\n{shown}"


def test_every_finding_set_aside_still_exists():
    found = _survey()
    stale = [k for k in KEPT if not any(c["fichier"] == k[0] and c["motif"] == k[1] and k[2] in c["texte"]
                                        for c in found)]
    assert not stale, f"set aside but no longer found, drop them from KEPT and ecartes.md: {stale}"
