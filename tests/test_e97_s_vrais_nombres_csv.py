"""Step 97, security pass: true negative numbers of a table that the CSV no longer writes as numbers: an
apostrophe goes before them, so the spreadsheet reads a text (point 1 of the recipe: a true negative or
positive number stays a number). On main they came out as they are."""

from __future__ import annotations

import csv
import io

import pytest

from app.engine import tableaux


@pytest.mark.parametrize("text", [
    "-1,5E-3", "-1.5e3", "+2,1E+05",              # scientific notation
    "-$1,200.00", "-€12,50", "-£3",               # the sign of the currency before the amount
    "-1'200.00", "-1'200.00 CHF", "-1\u2019200.00 CHF",  # thousands of Switzerland, CHF is a unit of the rule
])
def test_a_true_number_stays_a_number(text):
    data = tableaux.csv_bytes([[{"text": text, "cs": 1, "rs": 1}]])
    assert next(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), delimiter=";")) == [text]
