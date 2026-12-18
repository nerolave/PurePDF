"""Editor.notify(level, text) with a level that is a name of Object.prototype (« constructor »,
« toString », « __proto__ ») takes it for a level, where any other unknown level is shown as an
information: the line gets none of the classes info, success, warning, error, the icon of no
level (href « #i-function Object() { [native code] } »), and its accessible name, new in step 11,
starts with the source text of a JavaScript function or « [object Object] »
(« function Object() { [native code] } : texte du script, 10:52 »).

Expected (recipe 11 point 3, and the contract of notify: a level outside the four is shown as
info): the line carries a level class among the four, the icon of that level, and an accessible
name that starts with the name of that level, whatever the level the script gave.
"""

from __future__ import annotations

import pytest

LEVEL_NAMES = ("Information\u00a0: ", "Réussite\u00a0: ", "Avertissement\u00a0: ", "Erreur\u00a0: ")
ICONS = ("#i-info", "#i-okc", "#i-alert")

_NOTIFY = """(lv) => {
  const l = Editor.notify(lv, 'texte du script');
  return {cls: [...l.classList], label: l.getAttribute('aria-label'),
          use: l.querySelector('use').getAttribute('href')};
}"""


class Precondition(Exception):
    """A precondition of the test failed: not the expected failure of B01."""


@pytest.mark.parametrize("level", ["constructor", "toString", "__proto__"])
def test_a_level_named_after_object_prototype_is_shown_as_an_information(page, level):
    # precondition: an unknown level of another name is shown as an information
    known = page.evaluate(_NOTIFY, "niveau-inconnu")
    if not ("info" in known["cls"] and known["label"].startswith("Information\u00a0: texte du script")):
        raise Precondition(known)
    line = page.evaluate(_NOTIFY, level)
    assert set(line["cls"]) & {"info", "success", "warning", "error"}, line
    assert line["use"] in ICONS, line
    assert line["label"].startswith(LEVEL_NAMES), line
