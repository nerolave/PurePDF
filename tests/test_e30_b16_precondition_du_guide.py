"""Step 30, B16: test_e30_nom_des_propositions_visible.py never passes without checking anything.

Defect: when docs/guide.md lost the sentence « pointillés verts avec son nom », the e2e test of B10
returned at once and passed, so it passed on the code of bac951f where no proposal exists (negative
control of the arbiter). Expected: a missing precondition raises RuntimeError, as the test of the
developer (test_e30_b10_noms_des_propositions.py) does. The guide branch returns before any use of
the page, so the test function is called here without a browser.
"""
import importlib.util
from pathlib import Path

import pytest

E2E = Path(__file__).resolve().parent / "e2e" / "test_e30_nom_des_propositions_visible.py"


def test_the_b10_test_raises_when_the_guide_lost_its_sentence(tmp_path):
    spec = importlib.util.spec_from_file_location("e30_names_visible", E2E)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    guide = tmp_path / "guide.md"
    guide.write_text("# Guide\n\nRien sur les propositions.\n", encoding="utf-8")
    module.GUIDE = guide
    with pytest.raises(RuntimeError):
        module.test_each_proposal_shows_its_name_as_the_guide_says(None, None)
