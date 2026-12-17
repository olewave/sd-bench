# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""cpWER and tcpWER here against MeetEval, the toolkit of the tcpWER paper.

Skipped unless meeteval is installed, which the core install never needs. On 300 random
recordings cpWER (CHiME-6) equals MeetEval's cpwer, and tcpWER (CHiME-8) equals MeetEval's tcpwer
with a 5 s collar, each word its own segment. The second pass of the AA versions has no outside
reference. It can only lower the errors of its CHiME version, and the hand-made cases in
sdbench/test/ fix what it must give.
"""

import random

import pytest

from sdbench.schema import Turn
from sdbench.score.words import cp_errors

pytest.importorskip("meeteval")


def _words(rng, prefix, n_spk):
    """Each speaker's own words never overlap. Times are not rounded, so no word ends exactly 5 s
    from another and the collar's edge is never a matter of float rounding."""
    out = []
    for k in range(n_spk):
        t = rng.uniform(0, 30)
        for _ in range(rng.randint(1, 40)):
            d = rng.uniform(0.1, 0.8)
            out.append(Turn(f"{prefix}{k}", t, t + d, rng.choice("abcdef")))
            t += d + rng.choice([0.0, rng.uniform(0, 4)])
    return out


def _seglst(words):
    return [{"session_id": "r", "speaker": w.speaker, "start_time": w.start, "end_time": w.end,
             "words": w.word} for w in words]


@pytest.mark.filterwarnings("ignore")
def test_the_chime_versions_equal_meeteval():
    from meeteval.wer import api

    rng = random.Random(20261216)
    for _ in range(300):
        ref, hyp = _words(rng, "r", rng.randint(1, 4)), _words(rng, "h", rng.randint(1, 5))
        mine = cp_errors(ref, hyp)
        cp = api.cpwer(_seglst(ref), _seglst(hyp))["r"].errors
        tc = api.tcpwer(_seglst(ref), _seglst(hyp), collar=5, hyp_pseudo_word_timing="full_segment",
                        ref_pseudo_word_timing="full_segment")["r"].errors
        assert (mine["cp_chime_err"], mine["tcp_chime_err"]) == (cp, tc)
        assert mine["cp_aa_err"] <= mine["cp_chime_err"] and mine["tcp_aa_err"] <= mine["tcp_chime_err"]
