"""Step 60: tools/reecrire_textes.py, the rewriting of a shown sentence everywhere it lives, on made-up texts only
(tests/fixtures/e60_textes.py) laid in tmp_path. No browser, no server, no window.
"""
import json
import subprocess
import sys
from pathlib import Path

from fixtures import e60_textes as fx

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "reecrire_textes.py"

OLD = "Aucun essai ouvert pour le moment."
NEW = "Aucun essai ouvert."


def table(tmp_path, entries):
    path = tmp_path / "table.json"
    path.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    return path


def run(table_path, root, *extra):
    proc = subprocess.run([sys.executable, str(TOOL), str(table_path), "--racine", str(root), *extra],
                          capture_output=True, text=True, encoding="utf-8")
    return proc.returncode, proc.stdout + proc.stderr


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in Path(root).rglob("*") if p.is_file()}


def tree(tmp_path, **kw):
    root = tmp_path / "depot"
    fx.lay_out_rewrite(root, **kw)
    return root


def text(root, rel):
    return (root / rel).read_bytes().decode("utf-8-sig")


def test_replaces_bounded_occurrences_and_cited_test(tmp_path):
    root = tree(tmp_path)
    code, out = run(table(tmp_path, [{"ancienne": OLD, "nouvelle": NEW, "ou": "accueil", "famille": "F5"}]), root)
    assert code == 0, out
    js, page, test = text(root, "app/static/a.js"), text(root, "app/static/index.html"), text(root, "tests/test_essai.py")
    assert 'el.textContent = "Aucun essai ouvert.";' in js
    assert "<p>\n  Aucun essai ouvert.\n</p>" in page
    assert 'assert page.text == "Aucun essai ouvert."' in test
    assert 'assert "Aucun essai ouvert." in page.text' in test
    assert "table:1 replaced app/static/a.js:2" in out
    assert "table:1 replaced app/static/index.html:6" in out
    assert "table:1 test changed tests/test_essai.py:5" in out


def test_ambiguous_citations_are_listed_and_never_replaced(tmp_path):
    root = tree(tmp_path)
    code, out = run(table(tmp_path, [{"ancienne": OLD, "nouvelle": NEW}]), root)
    assert code == 0, out
    js, page, test = text(root, "app/static/a.js"), text(root, "app/static/index.html"), text(root, "tests/test_essai.py")
    assert '"Avant : Aucun essai ouvert pour le moment."' in js          # a piece of a longer literal
    assert "Texte long : Aucun essai ouvert pour le moment. Et la suite." in page
    assert 're.search(r"Aucun essai ouvert pour le moment.", page.text)' in test     # a regular expression
    assert 're.search("Aucun essai ouvert pour le moment.", page.text)' in test
    assert '"Etat : Aucun essai ouvert pour le moment. Fin."' in test
    assert "table:1 ambiguous app/static/a.js:7 (piece of a string, or outside a string)" in out
    assert "table:1 ambiguous app/static/index.html:8 (piece of a text node or of an attribute)" in out
    assert "table:1 ambiguous tests/test_essai.py:10 (citation in a regular expression)" in out
    assert "table:1 ambiguous tests/test_essai.py:11 (citation in a regular expression)" in out
    assert "table:1 ambiguous tests/test_essai.py:15 (piece of a longer string)" in out


def test_escaped_form_is_listed_as_ambiguous(tmp_path):
    root = tree(tmp_path)
    entries = [{"ancienne": "Un paragraphe d'essai", "nouvelle": "Un paragraphe"},
               {"ancienne": "Fermer la fenêtre d'essai", "nouvelle": "Fermer l'essai"}]
    code, out = run(table(tmp_path, entries), root)
    # the first sentence lives only as "d&#39;essai": no bounded occurrence, the whole table is refused
    assert code == 1, out
    assert "table:1 ambiguous app/static/a.js:6 (another escaped form)" in out
    assert "table:1: no bounded occurrence" in out
    assert "table refused: no file written" in out


def test_dry_run_writes_nothing(tmp_path):
    root = tree(tmp_path)
    before = snapshot(root)
    code, out = run(table(tmp_path, [{"ancienne": OLD, "nouvelle": NEW}]), root, "--a-sec")
    assert code == 0, out
    assert snapshot(root) == before
    assert "dry run: table:1 replaced app/static/a.js:2" in out
    assert "dry run: 3 files to write, nothing written" in out


def test_line_endings_and_bom_are_kept(tmp_path):
    root = tree(tmp_path, crlf_js=True, crlf_guide=False, bom_html=True)
    entries = [{"ancienne": OLD, "nouvelle": NEW},
               {"ancienne": "Une phrase d'essai assez longue pour passer à la ligne.",
                "nouvelle": "Une phrase d'essai courte."}]
    code, out = run(table(tmp_path, entries), root)
    assert code == 0, out
    js = (root / "app/static/a.js").read_bytes()
    assert b'"Aucun essai ouvert.";\r\n' in js and js.count(b"\r\n") == js.count(b"\n")
    guide = (root / "docs/guide.md").read_bytes()
    assert b"\r\n" not in guide
    assert "Première phrase du paragraphe. Une phrase d'essai courte. Dernière phrase.\n".encode() in guide
    assert "```\nUne phrase d'essai assez longue pour passer à la ligne.\n```".encode() in guide  # code kept
    page = (root / "app/static/index.html").read_bytes()
    assert page.startswith(b"\xef\xbb\xbf") and b"\r\n" not in page


def test_crlf_guide_is_kept(tmp_path):
    root = tree(tmp_path, crlf_guide=True)
    entries = [{"ancienne": "Première phrase du paragraphe.", "nouvelle": "Première phrase."}]
    code, out = run(table(tmp_path, entries), root)
    assert code == 0, out
    guide = (root / "docs/guide.md").read_bytes()
    assert guide.count(b"\r\n") == guide.count(b"\n")
    assert "Première phrase. Une phrase d'essai\r\n".encode() in guide


def test_lost_marker_refuses_the_whole_table_without_writing(tmp_path):
    root = tree(tmp_path)
    before = snapshot(root)
    cases = [
        ("Les ${n} pages d'essai sont prêtes.", "Les pages d'essai sont prêtes.", "${n}"),
        ("Le fichier d\\'essai est introuvable.", "Le fichier d'essai manque.", "\\'"),
        ("Ligne une\\nLigne deux d'essai.", "Ligne une, ligne deux.", "\\n"),
        ('<p class="x">Un paragraphe d&#39;essai</p>', "<p>Un paragraphe</p>", '<p class="x">'),
    ]
    for old, new, marker in cases:
        entries = [{"ancienne": OLD, "nouvelle": NEW}, {"ancienne": old, "nouvelle": new}]
        code, out = run(table(tmp_path, entries), root)
        assert code == 1, out
        assert "table:2: the new sentence loses" in out and marker in out
        assert "table refused: no file written" in out
        assert snapshot(root) == before


def test_kept_marker_is_accepted(tmp_path):
    root = tree(tmp_path)
    entries = [{"ancienne": "Les ${n} pages d'essai sont prêtes.", "nouvelle": "${n} pages prêtes."},
               {"ancienne": "Le fichier d\\'essai est introuvable.", "nouvelle": "Fichier d\\'essai introuvable."}]
    code, out = run(table(tmp_path, entries), root)
    assert code == 0, out
    js = text(root, "app/static/a.js")
    assert "`${n} pages prêtes.`" in js and "'Fichier d\\'essai introuvable.'" in js


def test_fichier_restricts_the_sources(tmp_path):
    root = tree(tmp_path, autre=True)
    entries = [{"ancienne": OLD, "nouvelle": NEW, "fichier": "app/static/b.js"}]
    code, out = run(table(tmp_path, entries), root)
    assert code == 0, out
    assert '"Aucun essai ouvert.";' in text(root, "app/static/b.js")
    assert 'el.textContent = "Aucun essai ouvert pour le moment.";' in text(root, "app/static/a.js")
    assert "<p>\n  Aucun essai ouvert pour le moment.\n</p>" in text(root, "app/static/index.html")
    # the phrase also lives outside the file aimed at: the test that cites it is listed, not changed
    assert 'assert page.text == "Aucun essai ouvert pour le moment."' in text(root, "tests/test_essai.py")
    assert "table:1 ambiguous tests/test_essai.py:5 (the sentence also lives outside the file aimed at)" in out


def test_without_fichier_every_source_changes(tmp_path):
    root = tree(tmp_path, autre=True)
    code, out = run(table(tmp_path, [{"ancienne": OLD, "nouvelle": NEW}]), root)
    assert code == 0, out
    assert '"Aucun essai ouvert.";' in text(root, "app/static/b.js")
    assert 'el.textContent = "Aucun essai ouvert.";' in text(root, "app/static/a.js")


def test_sentence_not_found_refuses_the_table(tmp_path):
    root = tree(tmp_path)
    before = snapshot(root)
    entries = [{"ancienne": OLD, "nouvelle": NEW}, {"ancienne": "Une phrase absente.", "nouvelle": "Absente."}]
    code, out = run(table(tmp_path, entries), root)
    assert code == 1 and "table:2: no bounded occurrence" in out
    assert snapshot(root) == before


def test_a_write_that_fails_midway_puts_back_the_files_already_written(tmp_path, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("reecrire_textes_e60_b08", TOOL)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    root = tmp_path / "depot"
    root.mkdir()
    (root / "a.js").write_bytes(b"old a\r\n")
    (root / "b.py").write_bytes(b"old b\n")
    files = [tool.Text(root, root / "a.js"), tool.Text(root, root / "b.py")]
    for file in files:
        file.text = file.text.replace("old", "new")
    real, calls = tool.os.replace, []

    def replace(src, dst):
        calls.append(dst)
        if len(calls) == 2:
            raise PermissionError("held by another program")
        real(src, dst)

    monkeypatch.setattr(tool.os, "replace", replace)
    failure = tool.write_all(files)
    assert "cannot write b.py" in failure and "put back as before: a.js" in failure, failure
    assert (root / "a.js").read_bytes() == b"old a\r\n" and (root / "b.py").read_bytes() == b"old b\n"
    assert sorted(p.name for p in root.iterdir()) == ["a.js", "b.py"]


def test_two_entries_over_the_same_text_refuse_the_table(tmp_path):
    root = tree(tmp_path)
    before = snapshot(root)
    entries = [{"ancienne": OLD, "nouvelle": NEW}, {"ancienne": OLD, "nouvelle": "Aucun essai."}]
    code, out = run(table(tmp_path, entries), root)
    assert code == 1 and "table:1 and table:2 change the same text" in out, out
    assert snapshot(root) == before


def test_unreadable_table_exits_two(tmp_path):
    root = tree(tmp_path)
    bad = tmp_path / "bad.json"
    bad.write_text("{pas du json", encoding="utf-8")
    assert run(bad, root)[0] == 2
    assert run(table(tmp_path, [{"ancienne": OLD}]), root)[0] == 2


# ------------------------------------------------------------------------------------------------ recipe 60, point 8
# Step 64, B23 (60/B18): each behaviour that point 8 promises is held here, on a tree of its own.
def lay_files(tmp_path, files):
    root = tmp_path / "depot_b23"
    for rel, body in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body.encode("utf-8"))
    return root


def test_a_new_sentence_that_loses_a_percent_or_brace_marker_refuses_the_table(tmp_path):
    root = tree(tmp_path)
    before = snapshot(root)
    cases = [
        ("Il reste %d pages d'essai.", "Il reste des pages d'essai.", "%d"),
        ("Le fichier %s est introuvable.", "Le fichier est introuvable.", "%s"),
        ("Le fichier %(nom)s est introuvable.", "Le fichier est introuvable.", "%(nom)s"),
        ("Le fichier {nom} est prêt.", "Le fichier est prêt.", "{nom}"),
    ]
    for old, new, marker in cases:
        entries = [{"ancienne": OLD, "nouvelle": NEW}, {"ancienne": old, "nouvelle": new}]
        code, out = run(table(tmp_path, entries), root)
        assert code == 1, (marker, out)
        assert "table:2: the new sentence loses" in out and marker in out, (marker, out)
        assert snapshot(root) == before


def test_a_guide_sentence_that_only_ends_with_the_old_one_is_listed_never_replaced(tmp_path):
    old, new = "fermez le volet de droite.", "fermez le panneau de droite."
    guide = "Pour finir, fermez le volet de droite.\n"
    root = lay_files(tmp_path, {"app/static/a.js": 'el.textContent = "%s";\n' % old, "docs/guide.md": guide})
    code, out = run(table(tmp_path, [{"ancienne": old, "nouvelle": new}]), root)
    assert code == 0, out
    assert "table:1 replaced app/static/a.js:1" in out
    assert "table:1 ambiguous docs/guide.md:1 (piece of a longer sentence)" in out, out
    assert text(root, "docs/guide.md") == guide


def test_a_citation_split_over_adjacent_literals_is_listed_even_when_the_new_sentence_keeps_its_pieces(tmp_path):
    new = "Aucun essai ouvert pour le moment. Revenez plus tard."
    cited = 'def test_page(page):\n    assert page.text == ("Aucun essai "\n                         "ouvert pour le moment.")\n'
    root = lay_files(tmp_path, {"app/static/a.js": 'el.textContent = "%s";\n' % OLD, "tests/test_page.py": cited})
    code, out = run(table(tmp_path, [{"ancienne": OLD, "nouvelle": new}]), root)
    assert code == 0, out
    assert "table:1 ambiguous tests/test_page.py:2 (citation split over adjacent literals)" in out, out
    assert text(root, "tests/test_page.py") == cited
