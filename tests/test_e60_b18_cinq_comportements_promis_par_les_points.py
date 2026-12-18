"""Defect of step 60 (validator, closing pass): five behaviours that points 6 and 8 of the recipe ask for can be taken
out of the tools while the 100 tests of the step stay green, the proof and the defect files alike:
  S_english_read          an English text of a script ("The file could not be opened") is read as shown French
  R_percent_not_a_marker  a new sentence that loses %d or %s is written (docstring: refused)
  R_brace_not_a_marker    a new sentence that loses {x} is written (docstring: refused)
  R_md_start_true         a sentence of the guide that only ends with the old one ("Pour finir, fermez le volet de
                          droite.") is replaced instead of listed
  R_split_not_listed      a test citing the old sentence over two adjacent literals, whose pieces the new sentence
                          keeps, is no longer listed (the test falls after the run)
Each mutant was checked to change the answer of the tool (tmp/boucle/editeur-pdf-60/t1-cloture/sondes/
sonde_mutants_vivants.out). Each case lays in tmp_path a copy of the two tools with one mutation and the test files
that the line "preuve:" of the recipe names, then runs them: the proof must fall. No browser, no window.
"""
# reecrire_textes: samples
# e60: a test of the proof itself (never run inside the copy it lays)
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
RECIPE = Path(".claude/conv/editeur-pdf/recettes/60.md")
DEFAULT_PROOF = ["test_e60_style_fr.py", "test_e60_reecrire.py"]
S, R = "style_fr.py", "reecrire_textes.py"
MARK = "# e60: a test of the proof " + "itself"

MUTATIONS = {
    "S_english_read": (S, "    en = sum(1 for w in words if w in _EN_WORDS)\n", "    en = 0\n",
                       "point 6: an English message is not read"),
    "R_percent_not_a_marker": (R, '    r"|%\\([^)]*\\)[-#0 +]*\\d*(?:\\.\\d+)?[sdifr]|%[-#0 +]*\\d*(?:\\.\\d+)?[sdifr]"',
                               '    r"|(?!x)x"', "point 8: a new sentence that loses %s or %d is refused"),
    "R_brace_not_a_marker": (R, '    r"|\\{[\\w.]*\\}"                       # {x}\n', "",
                             "point 8: a new sentence that loses {x} is refused"),
    "R_md_start_true": (R, "    line_start, _ = _line_bounds(text, start)\n    head = text[line_start:start]\n",
                        "    return True\n",
                        "point 8: a sentence of the guide that only ends with the old one is listed, never replaced"),
    "R_split_not_listed": (R, "            for start in _py_split_citations(file.text, old, spans):\n",
                           "            for start in []:\n",
                           "point 8: a citation split over adjacent literals is listed even when the new sentence "
                           "keeps its pieces"),
}


def proof_files():
    """The test files that the line "preuve:" of the recipe names, as names under tests/."""
    for base in (ROOT, *ROOT.parents):
        recipe = base / RECIPE
        if recipe.is_file():
            break
    else:
        return DEFAULT_PROOF
    line = next((l for l in recipe.read_bytes().decode("utf-8").splitlines() if l.startswith("preuve:")), "")
    names = []
    for token in line.replace("\\", "/").split():
        m = re.search(r"(?:^|/)tests(?:/(.*))?$", token)
        if not m:
            continue
        pattern = m.group(1) or ""
        if not pattern or pattern.endswith("/"):
            pattern = "test_e60_*.py"           # a folder: the tests of this step are the ones that run these tools
        names += sorted(p.name for p in (ROOT / "tests").glob(pattern)
                        if p.is_file() and MARK not in p.read_bytes().decode("utf-8", "replace"))
    return names or DEFAULT_PROOF


def lay(tmp_path, name):
    tool, old, new, _ = MUTATIONS[name]
    root = tmp_path / "copie"
    (root / "tools").mkdir(parents=True)
    (root / "tests" / "fixtures").mkdir(parents=True)
    for rel in (S, R):
        shutil.copyfile(ROOT / "tools" / rel, root / "tools" / rel)
    files = proof_files()
    for rel in files:
        shutil.copyfile(ROOT / "tests" / rel, root / "tests" / rel)
    shutil.copyfile(ROOT / "tests" / "fixtures" / "e60_textes.py", root / "tests" / "fixtures" / "e60_textes.py")
    (root / "tests" / "fixtures" / "__init__.py").write_bytes(b"")
    path = root / "tools" / tool
    text = path.read_bytes().decode("utf-8")
    if "\r\n" in text:
        old, new = old.replace("\n", "\r\n"), new.replace("\n", "\r\n")
    if text.count(old) != 1:
        pytest.fail("precondition: the text to mutate is found %d times in tools/%s" % (text.count(old), tool))
    path.write_bytes(text.replace(old, new).encode("utf-8"))
    return root, files


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_the_proof_falls_when_a_behaviour_goes(tmp_path, name):
    root, files = lay(tmp_path, name)
    proc = subprocess.run([sys.executable, "-m", "pytest", *["tests/" + f for f in files], "-p", "no:cacheprovider",
                           "-q", "--rootdir", str(root), "--confcutdir", str(root)], cwd=str(root),
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    counted = re.findall(r"\d+ (?:passed|failed)", proc.stdout)
    assert counted, "precondition: the proof did not run (exit %d)" % proc.returncode
    assert proc.returncode != 0, "%s, and the proof (%s) stays green: %s" % (
        MUTATIONS[name][3], ", ".join(files), counted[-1])
