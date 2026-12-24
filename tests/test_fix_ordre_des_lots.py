"""A command that alternates files of tests/ and of tests/e2e/ keeps the fixtures of both."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIRST = "tests/e2e/test_e63_donnees_formulaire_page.py"
BETWEEN = "tests/test_fix_noms_de_tests.py"
LAST = "tests/e2e/test_e63_b01_une_case_a_deux_valeurs_d.py"


def _pytest(*options) -> str:
    done = subprocess.run(
        [sys.executable, "-m", "pytest", *options, "-q", "-p", "no:cacheprovider", FIRST, BETWEEN, LAST],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]
    return done.stdout


def test_an_alternated_command_finds_the_fixtures_of_the_page():
    # --setup-plan binds the fixtures of every test and launches neither a server nor a browser
    assert "fixture 'page' not found" not in _pytest("--setup-plan")


def test_the_end_to_end_files_go_last_and_keep_their_order():
    files = [line.split("::")[0] for line in _pytest("--collect-only").splitlines() if "::" in line]
    assert list(dict.fromkeys(files)) == [BETWEEN, FIRST, LAST]
