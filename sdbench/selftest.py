# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

"""Known-answer self-test of the scoring chain. No corpus, no model, no audio.

It builds a two-recording reference with known turns and five oracle systems
whose errors are prescribed, so every headline number has one answer fixed in
advance. A broken chain then fails loudly instead of reporting plausible
numbers. Every pair goes out to RTTM and back before it is scored, so the file
format is inside the test.

The reference. ``meeting`` has three speakers and 50 s of speech, with 3 s
where A and B talk at once. ``monologue`` is one speaker for 50 s.

    meeting    A 0-10   B 11-21   C 22-32   A 33-43   B 40-50
    monologue  C 0-50

The oracles and what each must score over the 100 s of reference speech.

* ``perfect``  the reference under other speaker names. DER 0, JER 0, so
  names carry no meaning and only the mapping does.
* ``shift``    every turn 0.5 s late. Each of the 6 turns misses 0.5 s at its
  start and adds 0.5 s at its end. Missed 3 s, false alarm 3 s, DER 6%.
* ``merged``   one speaker for everything. In ``meeting`` the 3 s of overlap
  lose one of two speakers and 27 s go to the wrong speaker. DER 30%, and JER
  is (3 - 20/47) / 4 over the four reference speakers.
* ``silent``   nothing at all. Every second is missed. DER 100%, JER 100%.
* ``absent``   perfect on ``meeting`` and no answer for ``monologue``. Its 50 s
  stay in the denominator. DER 50%, one recording absent.
"""

from __future__ import annotations

from pathlib import Path

from sdbench.schema import Turn, dump_rttm, load_rttm
from sdbench.score.der import score_cell

REF = {
    "meeting": [Turn("A", 0, 10), Turn("B", 11, 21), Turn("C", 22, 32),
                Turn("A", 33, 43), Turn("B", 40, 50)],
    "monologue": [Turn("C", 0, 50)],
}


def _oracles() -> dict[str, dict[str, list[Turn]]]:
    rename = {"A": "spk7", "B": "spk3", "C": "spk9"}
    return {
        "perfect": {r: [Turn(rename[t.speaker], t.start, t.end) for t in ts] for r, ts in REF.items()},
        "shift": {r: [Turn(t.speaker, t.start + 0.5, t.end + 0.5) for t in ts] for r, ts in REF.items()},
        "merged": {"meeting": [Turn("S", 0, 10), Turn("S", 11, 21), Turn("S", 22, 32), Turn("S", 33, 50)],
                   "monologue": [Turn("S", 0, 50)]},
        "silent": {},
        "absent": {"meeting": REF["meeting"]},
    }


#: oracle -> the answers fixed in advance
EXPECTED = {
    "perfect": {"der_pct": 0.0, "miss_pct": 0.0, "fa_pct": 0.0, "conf_pct": 0.0, "jer_pct": 0.0,
                "bf1_pct": 100.0, "n_absent": 0},
    "shift": {"der_pct": 6.0, "miss_pct": 3.0, "fa_pct": 3.0, "conf_pct": 0.0,
              "jer_pct": 100 * (1 - (3 * 19 / 21 + 99 / 101) / 4), "bf1_pct": 0.0, "n_absent": 0},
    "merged": {"der_pct": 30.0, "miss_pct": 3.0, "fa_pct": 0.0, "conf_pct": 27.0,
               "jer_pct": 100 * (3 - 20 / 47) / 4, "n_absent": 0},
    "silent": {"der_pct": 100.0, "miss_pct": 100.0, "fa_pct": 0.0, "conf_pct": 0.0, "jer_pct": 100.0,
               "bf1_pct": 0.0, "n_absent": 2},
    # 10 of the 12 reference boundaries are returned, each one exact
    "absent": {"der_pct": 50.0, "miss_pct": 50.0, "fa_pct": 0.0, "conf_pct": 0.0, "jer_pct": 25.0,
               "bf1_pct": 100 * 2 * 10 / (12 + 10), "n_absent": 1},
}


def run_selftest(out: Path) -> list[tuple[str, bool, str]]:
    """``(check, passed, detail)`` for every oracle."""
    dump_rttm(REF, out / "ref.rttm")
    ref = load_rttm(out / "ref.rttm")
    results = []
    for name, hyp in _oracles().items():
        dump_rttm(hyp, out / f"{name}.rttm")
        row, _ = score_cell(ref, load_rttm(out / f"{name}.rttm"))
        want = EXPECTED[name]
        # RTTM keeps milliseconds and rates keep 4 decimals, so 0.001 of a percent is exact here
        bad = {k: (row[k], round(v, 4)) for k, v in want.items() if abs(row[k] - v) > 1e-3}
        detail = f"DER {row['der_pct']:.2f}% JER {row['jer_pct']:.2f}%"
        results.append((f"oracle {name}", not bad, f"got, expected {bad}" if bad else detail))
    return results


def cmd_selftest(args) -> int:
    results = run_selftest(Path(args.out))
    print("=== sdbench selftest ===")
    for name, ok, detail in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:16s} {detail}")
    ok = all(r[1] for r in results)
    print(f"  {'ALL PASS' if ok else 'FAILURES PRESENT'}")
    return 0 if ok else 1
