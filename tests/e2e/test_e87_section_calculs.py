"""Step 87: the section « Calculs » of the task « Formulaire » (recette points 1 and 3 to 6)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from playwright.sync_api import expect

from fixtures import e68_pdfs, e87_pdfs as f
import options_fenetre as options

NB = "\u00a0"
SUM = 'AFSimple_Calculate("SUM", new Array ("Prix", "Prix"));'


def _open(page, ui, data, name="devis.pdf", pages=1, task="Formulaire"):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)
    if task:
        ui.open_task(page, task)
    return page.locator("#section-calculs")


def _marked(page, css):
    """The names of the fields of the layer that carry the class ``css``."""
    return page.evaluate("""(css) => [...document.querySelectorAll('#form-layer .e08f-field')]
      .filter((c) => (c.e08Box || c).classList.contains(css)).map((c) => c.e08Field.name).sort()""", css)


def _expect_marked(page, css, names):
    page.wait_for_function("""([css, names]) => JSON.stringify([...document.querySelectorAll('#form-layer .e08f-field')]
      .filter((c) => (c.e08Box || c).classList.contains(css)).map((c) => c.e08Field.name).sort()) === names""",
      arg=[css, json.dumps(sorted(names), ensure_ascii=False, separators=(",", ":"))])


def test_no_section_without_calculations(page, ui):
    box = _open(page, ui, f.form([[("Prix", None), ("Quantité", None)]], document_script="var a = 1;"))
    expect(page.locator("#js-banner .js-where")).to_have_text(
        f"Le détail se retrouve à tout moment dans «{NB}Protection{NB}», section «{NB}JavaScript{NB}».")
    expect(box).to_be_hidden()
    ui.open_task(page, "Protection")
    expect(page.locator("#protection-javascript")).to_be_visible()
    expect(page.locator("#protection-voir-calculs")).to_be_hidden()


def test_number_state_and_button(page, ui):
    box = _open(page, ui, f.quote(), pages=2)
    count, change = box.locator(".e87-count"), box.locator("#calculs-choix")
    expect(count).to_have_text("3 calculs, en partie bloqués")
    expect(change).to_have_text("Activer")
    expect(box.locator(".e87-text")).to_have_text(
        ["Total = Prix × Quantité", f"TVA = Total × 20{NB}%", f"Remise{NB}: calcul personnalisé"])
    change.click()
    expect(count).to_have_text("3 calculs, actifs")
    expect(page.locator("#js-banner")).to_be_hidden()
    ui.open_task(page, "Protection")
    expect(page.locator("#protection-javascript")).to_contain_text("JavaScript autorisé")
    page.locator("#protection-javascript").click()   # the same choice, from the lock
    ui.open_task(page, "Formulaire")
    expect(count).to_have_text("3 calculs, en partie bloqués")
    change.click()
    expect(change).to_have_text("Bloquer")
    change.click()
    expect(count).to_have_text("3 calculs, en partie bloqués")


def test_the_usual_calculations_done_by_the_editor_are_never_said_blocked(page, ui):
    box = _open(page, ui, e68_pdfs.simple_calculate_pdf())
    expect(box.locator(".e87-count")).to_have_text("8 calculs, faits par PurePDF")
    expect(box.locator("#calculs-etat")).to_contain_text("Le code du PDF reste bloqué")


@pytest.mark.parametrize("make", [e68_pdfs.output_pdf, e68_pdfs.suspect_pdf])
def test_a_red_file_is_never_activated_from_the_section(page, ui, make):
    posts = []
    page.on("request", lambda r: posts.append(r.url) if r.method == "POST" and "javascript" in r.url else None)
    box = _open(page, ui, make())
    expect(box.locator("#calculs-choix")).to_have_text("Détails")
    box.locator("#calculs-choix").click()
    expect(page.locator(".js-list")).to_be_visible()
    assert posts == []


def test_the_code_unfolds_under_its_line(page, ui):
    box = _open(page, ui, f.quote(), pages=2)
    more = box.get_by_role("button", name=re.compile("Voir le code du PDF.*Remise"))
    expect(more).to_have_attribute("aria-expanded", "false")
    more.click()
    expect(more).to_have_attribute("aria-expanded", "true")
    row = box.locator(".e87-row").nth(2)
    assert row.locator("pre").text_content() == f.DISCOUNT
    expect(row.locator("small")).to_have_text("page 2")
    more.click()
    expect(row.locator("pre")).to_be_hidden()
    expect(row.locator("small")).to_have_text("page 2, code à déplier")


def test_a_click_leads_to_the_field_and_lights_what_it_reads(page, ui):
    box = _open(page, ui, f.quote(), pages=2)
    go = box.locator(".e87-go")
    go.nth(0).click()
    _expect_marked(page, "e87-lit", ["Prix", "Quantité"])
    assert _marked(page, "e87-result") == ["Total"]
    expect(go.nth(0)).to_have_attribute("aria-pressed", "true")
    go.nth(2).click()
    _expect_marked(page, "e87-result", ["Remise"])          # page 2 comes on screen
    expect(page.locator("#viewer")).to_be_visible()
    seen = page.evaluate("""() => { const v = document.getElementById('viewer').getBoundingClientRect();
      const c = [...document.querySelectorAll('#form-layer .e08f-field')].find((x) => x.e08Field.name === 'Remise');
      const r = (c.e08Box || c).getBoundingClientRect(); return r.top >= v.top && r.bottom <= v.bottom; }""")
    assert seen
    expect(go.nth(0)).to_have_attribute("aria-pressed", "false")
    go.nth(2).click()                                       # a second click puts them out
    _expect_marked(page, "e87-result", [])
    expect(go.nth(2)).to_have_attribute("aria-pressed", "false")


def _outline(page, name):
    return page.evaluate("""(name) => { const c = [...document.querySelectorAll('#form-layer .e08f-field')]
      .find((x) => x.e08Field.name === name); const s = getComputedStyle(c.e08Box || c);
      return s.outlineStyle + ' ' + s.outlineWidth; }""", name)


def test_the_click_shows_with_the_frames_and_the_aids_off(page, ui):
    box = _open(page, ui, f.quote(), pages=2)
    box.locator("#calculs-cadres").uncheck()
    _expect_marked(page, "e69-input", [])
    go = box.locator(".e87-go").nth(0)
    go.click()
    _expect_marked(page, "e87-lit", ["Prix", "Quantité"])
    assert (_outline(page, "Prix"), _outline(page, "Total")) == ("dashed 2px", "solid 3px")
    go.click()
    _expect_marked(page, "e87-lit", [])
    box.locator("#calculs-cadres").check()
    expect(box.locator(".e87-aides")).to_be_hidden()
    page.get_by_role("button", name="Aides visuelles").click()
    expect(page.locator("html")).to_have_attribute("data-aides", "off")
    expect(box.locator(".e87-aides")).to_be_visible()
    go.click()
    assert (_outline(page, "Prix"), _outline(page, "Total")) == ("dashed 2px", "solid 3px")


def test_the_switch_and_the_options_agree(page, ui):
    box = _open(page, ui, f.quote(), pages=2)
    here = box.locator("#calculs-cadres")
    expect(here).to_be_checked()
    here.uncheck()
    _expect_marked(page, "e69-result", [])
    there = options.ouvrir(page, "Sur la page").get_by_label("Encadrer les champs de calcul")
    expect(there).not_to_be_checked()
    there.check(force=True)
    options.fermer(page)
    expect(here).to_be_checked()
    _expect_marked(page, "e69-result", ["Remise", "TVA", "Total"])


def test_the_banner_and_protection_lead_to_the_section(page, ui):
    box = _open(page, ui, f.quote(), pages=2, task="Protection")
    expect(page.locator("#js-banner .js-where")).to_have_text(
        f"Le détail se retrouve à tout moment dans «{NB}Formulaire{NB}», section «{NB}Calculs{NB}».")
    ui.open_task(page, "Formulaire")
    page.get_by_role("radio", name="Préparer").or_(page.get_by_role("tab", name="Préparer")).or_(
        page.get_by_role("button", name="Préparer", exact=True)).first.click()
    expect(box).to_be_hidden()
    ui.open_task(page, "Protection")
    page.locator("#protection-voir-calculs").click()
    expect(box).to_be_visible()
    expect(page.locator("#calculs-titre")).to_be_focused()


def test_the_banner_sends_to_protection_for_the_other_scripts(page, ui):
    _open(page, ui, f.quote(document_script="app.alert('bonjour');"), pages=2)
    expect(page.locator("#js-banner .js-where")).to_have_text(
        f"Les calculs se retrouvent à tout moment dans «{NB}Formulaire{NB}», section «{NB}Calculs{NB}», "
        f"et les autres scripts dans «{NB}Protection{NB}», section «{NB}JavaScript{NB}».")


def test_a_name_and_a_script_are_text_never_html(page, ui):
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    name = "<img src=x onerror=alert(1)>"
    code = "event.value = 1; // </pre><script>alert(2)</script><img src=x onerror=alert(3)>\u202e"
    box = _open(page, ui, f.form([[("Prix", None), (name, code), ("Total", SUM)]]))
    expect(box.locator(".e87-text").first).to_contain_text(name)
    box.locator(".e87-more").first.click()
    expect(box.locator("pre").first).to_contain_text("<script>alert(2)</script>")
    expect(box.locator("pre").first).to_contain_text("[U+202E]")
    assert box.locator("img, script").count() == 0
    page.wait_for_timeout(200)
    assert dialogs == []


def test_another_document_never_keeps_the_lines_of_the_first(page, ui):
    box = _open(page, ui, f.quote(), pages=2)
    box.locator(".e87-go").first.click()
    page.reload()
    ui.open_bytes(page, "sans.pdf", f.form([[("Prix", None)]]))
    ui.wait_open(page, "sans.pdf", 1)
    ui.open_task(page, "Formulaire")
    expect(page.locator("#section-calculs")).to_be_hidden()


@pytest.mark.parametrize("door", ["#calculs-choix", "#js-banner .js-activate, #js-activate"])
def test_what_is_shown_of_a_document_never_activates_the_next_one(page, ui, door):
    """The reading of a red document is slow: the page still shows the calm one before it."""
    _open(page, ui, f.quote(), pages=2)
    held = []
    page.route("**/api/javascript", lambda r: held.append(r) if r.request.method == "GET" and not held else r.continue_())
    ui.open_bytes(page, "rouge.pdf", e68_pdfs.output_pdf())
    ui.wait_open(page, "rouge.pdf", 1)
    page.wait_for_timeout(200)
    assert held
    page.locator(door).first.click()
    expect(page.locator("#js-banner")).to_have_class(re.compile("js-danger"))   # read again
    assert page.evaluate("Editor.api('/api/javascript').then((r) => [r.allowed, r.dangerous])") == [False, True]


def test_the_details_of_a_calm_file_confirm_nothing(page, ui):
    """Pages inserted made the file red since: « Activer les calculs » of the old details is refused."""
    box = _open(page, ui, f.quote(), pages=2)
    page.get_by_role("button", name="Détails", exact=True).first.click()
    sent = []
    page.on("request", lambda r: sent.append(r.post_data_json) if r.method == "POST" and r.url.endswith("/api/javascript") else None)
    page.locator("#js-details-activate").click()
    expect(box.locator(".e87-count")).to_have_text("3 calculs, actifs")
    assert sent[0]["confirm"] is False and sent[0]["open_id"]


def test_a_broken_character_never_hides_the_banner(page, ui):
    _open(page, ui, f.form([[("Prix", None), ("Total", "event.value = 1; // \ud800")]]))
    expect(page.locator("#js-banner")).to_be_visible()
    expect(page.locator("#section-calculs")).to_be_visible()


def test_a_line_lit_from_the_page_leads_to_its_field(page, ui):
    box = _open(page, ui, f.form([[("Prix", None), ("Total", SUM)], [("X", None)], [("Y", None)]]), pages=3)
    page.locator("#form-layer").get_by_label("Total", exact=True).click(force=True)
    expect(box.locator(".e87-go")).to_have_attribute("aria-pressed", "true")
    page.evaluate("Editor.showAt(2, document.getElementById('viewer').scrollHeight)")
    page.wait_for_function("document.getElementById('viewer').scrollTop > 800")
    box.locator(".e87-go").click()
    page.wait_for_function("document.getElementById('viewer').scrollTop < 400")
    expect(box.locator(".e87-go")).to_have_attribute("aria-pressed", "true")


def test_the_banner_counts_the_calculations_as_the_section(page, ui):
    import pymupdf
    doc = pymupdf.open("pdf", f.quote())
    for w in doc[0].widgets():
        doc.xref_set_key(w.xref, "AA/F", f"<< /S /JavaScript /JS {f.pdf_text('AFNumber_Format(2, 2, 0, 0, \"\", true);')} >>")
    box = _open(page, ui, doc.tobytes(), pages=2)
    expect(page.locator("#js-banner-text")).to_have_text(
        "Ce PDF contient 3 calculs automatiques et 4 scripts de mise en forme ou de contrôle, rien qui sorte du fichier.")
    expect(box.locator(".e87-count")).to_have_text("3 calculs, en partie bloqués")
    expect(box.locator(".e87-text").first).to_have_text("Total = Prix × Quantité")


def test_a_long_list_shows_its_line_and_stays_short(page, ui):
    fields = [("Prix", None)] + [(f"T{i}", SUM) for i in range(18)]
    box = _open(page, ui, f.form([fields]))
    page.locator("#form-layer").get_by_label("T17", exact=True).click(force=True)
    row = box.locator(".e87-row").nth(17)
    expect(row).to_have_class(re.compile("e87-on"))
    assert page.evaluate("""() => { const l = document.querySelector('.e87-list').getBoundingClientRect();
      const r = document.querySelectorAll('.e87-row')[17].getBoundingClientRect(); return r.top >= l.top - 1 && r.bottom <= l.bottom + 1; }""")


def test_the_guide_describes_the_section():
    text = " ".join((Path(__file__).resolve().parents[2] / "docs" / "guide.md").read_text(encoding="utf-8").split())
    said = text[text.index("### Lire les calculs d'un PDF"):text.index("### Remplir et préparer un formulaire")]
    for phrase in ("section « Calculs »", "« Total = Prix × Quantité »", "« calcul personnalisé »",
                   "« Encadrer les champs de calcul »", "« faits par PurePDF »", "« en partie bloqués »"):
        assert phrase in said, phrase
