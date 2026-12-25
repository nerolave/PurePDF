"""Step 99-ecrans, ergonomics pass: a PDF dropped on the window « Relire le tableau »."""

from __future__ import annotations

import base64

from playwright.sync_api import expect

from test_ia_ecrans import cell, dialog, read, readers, scan  # noqa: F401 (readers is a fixture)

DROP = """(data) => { const bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0)), carried = new DataTransfer();
  carried.items.add(new File([bytes], 'autre.pdf', { type: 'application/pdf' }));
  for (const kind of ['dragenter', 'dragover', 'drop'])
    document.querySelector('#ia-dialog .ia-scroll').dispatchEvent(new DragEvent(kind, { dataTransfer: carried, bubbles: true, cancelable: true })); }"""


def test_a_file_dropped_does_not_throw_the_corrections_away(page, server, readers):  # noqa: F811
    """Défaut : un PDF déposé sur la fenêtre « Relire le tableau » s'ouvre à la place du document ; la fenêtre se
    ferme et les corrections sont perdues sans question, alors que « Fermer » demande d'abord.
    Attendu : la question des corrections, ou un dépôt sans effet tant que la fenêtre est ouverte."""
    read(page, server)
    cell(page, 1, 0).click()
    page.keyboard.type("Corrigée")
    page.keyboard.press("Enter")
    expect(cell(page, 1, 0)).to_have_text("Corrigée")
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    page.keyboard.press("Escape")   # precondition: closing with these corrections is asked
    page.wait_for_timeout(300)
    assert len(asked) == 1 and asked[0].startswith("Fermer sans garder vos corrections")
    page.evaluate(DROP, base64.b64encode(scan()).decode())
    page.wait_for_timeout(2500)
    assert len(asked) == 2 or dialog(page).count() == 1, "the corrections are lost, nothing was asked"


def test_the_question_accepted_is_asked_once_and_the_file_opens(page, server, readers):  # noqa: F811
    """« OK » : une seule question, puis l'autre PDF s'ouvre et la fenêtre se ferme."""
    read(page, server)
    cell(page, 1, 0).click()
    page.keyboard.type("Corrigée")
    page.keyboard.press("Enter")
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
    page.evaluate(DROP, base64.b64encode(scan()).decode())
    expect(dialog(page)).to_have_count(0)
    page.wait_for_function("Editor.state.doc && Editor.state.doc.name === 'autre.pdf'")
    assert len(asked) == 1 and asked[0].startswith("Fermer sans garder vos corrections")
