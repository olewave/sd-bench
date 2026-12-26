# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""The speaker count errors of a cell, by hand."""

from sdbench.schema import Turn
from sdbench.score.der import score_cell


def _talk(n):
    return [Turn(f"s{k}", k, k + 1) for k in range(n)]


def test_count_errors_keep_absent_recordings_and_cancel_only_in_the_bias():
    ref = {rec: _talk(4) for rec in "abcd"}
    row, _ = score_cell(ref, {"a": _talk(4), "b": _talk(6), "c": _talk(3)})  # d came back with nothing
    assert (row["spk_mae"], row["spk_bias"], row["spk_exact_pct"]) == (1.75, -0.75, 25.0)
