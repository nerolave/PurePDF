"""Step 25, ergonomics pass of tour 1: the question before « PDF vers Word » shows over « Conversion en Word en cours… ».

Defect: since B69 (02/B18) « PDF vers Word » of a PDF whose copy is forbidden asks « Ce PDF
interdit la copie de son contenu : le document Word en contiendra le texte sans ces
restrictions. Continuer ? » before writing anything (pages.js writeApart). But pdfToWord shows
its status « Conversion en Word en cours… » before the first call, and keeps it while the
question waits: the page says the conversion runs while it asks whether to make it, and the
buttons of the panel stay disabled as during a conversion.

Expected (rule 4 of recipe 25: the question comes before anything is done; a label that says
the truth): while the question is asked, no status says that the conversion is in progress.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e25_m3_pdfs as f


class Precondition(Exception):
    """A step before the assertion failed: not the reported defect."""


def test_no_conversion_in_progress_while_the_question_is_asked(page, ui, tmp_path):
    ui.open_bytes(page, "r.pdf", f.restricted(f.NO_COPY))
    expect(page.locator("#doc-name")).to_have_text("r.pdf")
    # the page cannot be read while a confirm() is open (its script waits): the state of the
    # page at the moment of the question is noted by a wrapper, then the real question shows
    page.evaluate("""() => {
      const ask = window.confirm;
      window.__asked = [];
      window.confirm = function (message) {
        window.__asked.push({message: String(message), status: Array.from(document.querySelectorAll('.pages-busy'))
          .filter((b) => !b.hidden && b.getBoundingClientRect().height > 0).map((b) => b.textContent)});
        return ask.call(window, message);
      };
    }""")
    page.on("dialog", lambda dialog: dialog.dismiss())
    ui.click_command(page, "PDF vers Word")
    page.locator("#pages-word-dialog button[value=ok]").click()  # step 53: confirm the scope window
    save = page.locator("#save-dialog")
    try:
        expect(save).to_be_visible()
    except AssertionError as exc:
        raise Precondition(f"the path dialog does not show: {exc}") from None
    target = tmp_path / "sortie.docx"
    page.locator("#save-input").fill(str(target))
    save.get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator("#messages")).to_contain_text("Opération annulée.")
    seen = page.evaluate("window.__asked")
    if not seen or "interdit la copie" not in seen[0]["message"]:
        raise Precondition(f"the question of a PDF whose copy is forbidden was not asked: {seen}")
    if target.exists():
        raise Precondition("a file was written although the question was refused")

    assert not seen[0]["status"], (
        f"while the question {seen[0]['message']!r} waits, the page shows {seen[0]['status']}")


def test_no_conversion_in_progress_before_the_question(page, ui, tmp_path):
    """Review of tour 2: the status must not even flash before the question.

    writeApart showed « Conversion en Word en cours… » during the first call, the one the engine
    answers with would_remove_protection, then hid it and asked: a status shown before the
    answer of the human. An observer posed before the click notes every time the status box
    loses its ``hidden`` attribute (shown), even if it is hidden again at once.
    """
    ui.open_bytes(page, "r.pdf", f.restricted(f.NO_COPY))
    expect(page.locator("#doc-name")).to_have_text("r.pdf")
    page.evaluate("""() => {
      window.__shown = [];
      new MutationObserver((records) => {
        for (const r of records) {
          if (r.target.classList.contains('pages-busy') && r.oldValue !== null) {
            window.__shown.push(r.target.textContent);
          }
        }
      }).observe(document.body, {subtree: true, attributes: true, attributeFilter: ['hidden'],
                                 attributeOldValue: true});
      const ask = window.confirm;
      window.__asked = [];
      window.confirm = function (message) {
        window.__asked.push({message: String(message), shown: window.__shown.slice()});
        return ask.call(window, message);
      };
    }""")
    page.on("dialog", lambda dialog: dialog.dismiss())
    ui.click_command(page, "PDF vers Word")
    page.locator("#pages-word-dialog button[value=ok]").click()  # step 53: confirm the scope window
    save = page.locator("#save-dialog")
    try:
        expect(save).to_be_visible()
    except AssertionError as exc:
        raise Precondition(f"the path dialog does not show: {exc}") from None
    target = tmp_path / "sortie.docx"
    page.locator("#save-input").fill(str(target))
    save.get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator("#messages")).to_contain_text("Opération annulée.")
    seen = page.evaluate("window.__asked")
    if not seen or "interdit la copie" not in seen[0]["message"]:
        raise Precondition(f"the question of a PDF whose copy is forbidden was not asked: {seen}")
    if target.exists():
        raise Precondition("a file was written although the question was refused")

    assert not seen[0]["shown"], (
        f"before the question {seen[0]['message']!r}, the page showed the status {seen[0]['shown']}")
    assert not page.evaluate("window.__shown"), "a status showed after the refusal"
