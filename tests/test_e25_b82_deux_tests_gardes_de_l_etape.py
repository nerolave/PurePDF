"""Step 25, B82: the two timed tests of step 23 on the list of signature fields.

Defect: ``test_e23_b68`` and ``test_e23_b75`` bound ``overlay.other_widgets`` at 1.5 s while it takes
0.7 to 1.3 s alone on this PC and 1.8 s in the whole suite: both fell in the filet of round 1 of step
25 with no change of the code (main measures the same). Commit e423e6f widens the bounds by measure,
the negative control (the walk field by letter put back) still failing them. This module runs those
kept tests under the name of the defect, loaded from the files next to it.
"""

from __future__ import annotations

import importlib.util
import pathlib


def _load(name: str):
    spec = importlib.util.spec_from_file_location("e25_b82_" + name[:8], pathlib.Path(__file__).with_name(name))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_B68 = _load("test_e23_b68_regression_de_b52_la_liste_des.py")
_B75 = _load("test_e23_b75_regression_de_b68_par_le_correctif.py")


def test_the_signature_fields_over_handwriting_text_stay_within_the_bound_of_b68(tmp_path):
    _B68.test_signature_fields_over_handwriting_text_are_listed_without_walking_it_per_field(tmp_path)


def test_the_letters_in_one_band_stay_within_the_bound_of_b75(tmp_path):
    _B75.test_handwriting_letters_in_one_band_cost_no_fields_times_letters(tmp_path)
