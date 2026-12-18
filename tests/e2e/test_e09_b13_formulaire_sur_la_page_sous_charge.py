"""B13 of step 09: the second click on a checked box of the form on the page is lost under load.

Recette point 17 (the end-to-end tests of 01 to 08 stay green): under load,
`test_e08_formulaire_page.py::test_every_kind_saved_then_opened_again_reads_back_values_and_appearances`
fell 3 times in 12, the box « optin » clicked twice keeping the value True.

Cause: once a write of a field ends, the page image is drawn again; its `load`
event drew the form layer from the fields read *before* the write, so the box
showed unchecked again until the fields read after it arrived. A click in that
window checked it again instead of unchecking it.

Made deterministic without load: the reads of the fields by the page are held
back 2.5 s (the image load always comes first), the reads of this test are not.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f

SLOW_FIELDS = """() => {
  if (window.__e09SlowFields) return;
  window.__e09SlowFields = true;
  const real = window.fetch;
  window.fetch = async (input, init) => {
    const url = typeof input === "string" ? input : input.url;
    const probe = init && init.headers && init.headers["X-E09-Probe"];
    const reply = await real(input, init);
    if (!probe && url.startsWith("/api/overlay/fields")) {
      await new Promise((r) => setTimeout(r, 2500));
    }
    return reply;
  };
}"""

# A read of the fields by the test itself, never held back.
READ_OPTIN = """async () => {
  const token = new URLSearchParams(location.hash.slice(1)).get("token");
  const reply = await fetch("/api/overlay/fields", {headers: {"X-Editor-Token": token, "X-E09-Probe": "1"}});
  const fields = (await reply.json()).fields;
  return fields.find((x) => x.name === "optin").value;
}"""


def _wait_optin(page, value, timeout_ms=10000):
    waited = 0
    while page.evaluate(READ_OPTIN) is not value:
        assert waited < timeout_ms, f"optin never read {value} in {timeout_ms} ms"
        page.wait_for_timeout(50)
        waited += 50


def test_second_click_on_a_checked_box_unchecks_it_when_the_fields_come_late(page, ui):
    ui.open_bytes(page, "formulaire.pdf", f.kinds_pdf())
    ui.wait_open(page, "formulaire.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 0")
    page.evaluate(SLOW_FIELDS)
    optin = page.locator("#form-layer").get_by_label("optin")
    before = page.locator("#page-image").get_attribute("src")
    optin.click()
    _wait_optin(page, True)
    # the page image drawn again after the write, its bitmap loaded
    page.wait_for_function(
        "(old) => { const i = document.getElementById('page-image'); return i.src && !i.src.endsWith(old) && i.complete; }",
        arg=before.split("/")[-1])
    page.wait_for_timeout(200)
    assert optin.is_checked(), "the box shows unchecked again while its value is True"
    optin.click()  # checked then unchecked: written Off
    _wait_optin(page, False)
    expect(optin).not_to_be_checked()
