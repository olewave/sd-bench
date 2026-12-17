# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""The DER here against pyannote.metrics, the scorer the field compares on.

Skipped unless pyannote.metrics is installed, which the core install never
needs. On 300 random recordings the missed, false alarm and confusion seconds
agree to the float, with no collar and overlap scored.

JER is left out on purpose. pyannote.metrics pairs speakers by shared time and
DIHARD's own dscore pairs them by Jaccard index, which is what der.py does, so
the two differ on about one recording in five.
"""

import random

import pytest

from sdbench.schema import Turn
from sdbench.score.der import score_recording

pytest.importorskip("pyannote.metrics")


def _turns(rng, n_spk, n_turns, length, prefix):
    """Each speaker's own turns never overlap each other. Different speakers overlap freely."""
    out = []
    for k in range(n_spk):
        t = rng.uniform(0, length / 4)
        for _ in range(max(1, n_turns // n_spk)):
            d = round(rng.uniform(0.05, 12), 3)
            t = round(t, 3)
            out.append(Turn(f"{prefix}{k}", t, round(t + d, 3)))
            t += d + rng.choice([0.0, rng.uniform(0.01, 8)])  # sometimes back to back
    return out


def _annotation(turns):
    from pyannote.core import Annotation, Segment

    a = Annotation()
    for i, t in enumerate(turns):
        a[Segment(t.start, t.end), i] = t.speaker
    return a


@pytest.mark.filterwarnings("ignore")
def test_der_parts_equal_pyannote_metrics():
    from pyannote.metrics.diarization import DiarizationErrorRate

    rng = random.Random(20261209)
    for _ in range(300):
        ref = _turns(rng, rng.randint(1, 6), rng.randint(1, 60), rng.choice([30, 120, 600]), "r")
        hyp = _turns(rng, rng.randint(1, 8), rng.randint(1, 60), rng.choice([30, 120, 600]), "h")
        mine = score_recording(ref, hyp)
        theirs = DiarizationErrorRate(collar=0.0, skip_overlap=False)(
            _annotation(ref), _annotation(hyp), detailed=True)
        for ours, name in (("ref_s", "total"), ("miss_s", "missed detection"),
                           ("fa_s", "false alarm"), ("conf_s", "confusion")):
            assert mine[ours] == pytest.approx(theirs[name], abs=1e-9), name
