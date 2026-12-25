"""A former version half erased must never be offered, nor put back in place of the good one."""

from __future__ import annotations

import pytest

from test_e37_kit import needs_bash
from test_maj_mac import NEXT
from test_maj_mac_sec_outils import Waiting, faults, in_place


@needs_bash
@pytest.mark.parametrize("then", [{"STUB_ANSWER": "Revenir"}, {"STUB_EDITOR_FAILS": NEXT}],
                         ids=["the user goes back", "the new version stops at once"])
def test_a_stop_during_the_erasing_of_the_former_version_never_puts_its_rest_back(tmp_path, then):
    """The new version ran and was closed normally; while ``rm -rf`` erases the former one, the
    Terminal is closed (« fermez-la après l'éditeur ») or the Mac is cut. At a later start, going back
    puts the half erased version in place, and the whole new one is erased: nothing starts any more."""
    waiting = Waiting(tmp_path)
    kit = waiting.copy("k")
    code, out, short, tools = waiting.launch(kit, STUB_WHAT="half")
    assert code != 0 and tools and tools[-1].startswith("half "), f"precondition, stopped in the rm: {code} {out}"
    assert short == [f"{NEXT} lancer"], "precondition: the new version ran, and ended normally"
    assert in_place(kit) == NEXT and not faults(kit, root=False), "precondition: the new version is whole"

    code, out, short, _ = waiting.launch(kit, **then)
    assert not faults(kit, root=False), f"the version {in_place(kit)} left in place is not whole: {faults(kit, root=False)}"
