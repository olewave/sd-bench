# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

"""Diarization error rate, Jaccard error rate and speaker-labelled boundary F1, the numbers of Track 1.
score_cell adds the speaker count errors and the word scores of words.py, WDER, cpWER and tcpWER, to the same row.

One setting holds for every row. There is no collar around a reference
boundary, and speech where two people talk at once is scored for both of them,
as in the DIHARD challenges. Two rules come from NIST's Rich Transcription
evaluations.

- A speaker's own pause of 0.3 s or less is speech. NIST's rttmSmooth.pl
  joined such pauses in the reference, and so does this scorer. A system's
  output is scored as it is given, as md-eval scores it.
- A vocal sound the reference marks (an RTTM NON-LEX line, such as a laugh or a
  cough) is not scored, as md-eval does by default. Its zone widens by up to
  0.5 s on each side, never past the nearest edge of a reference turn or word
  (a LEXEME line), and not at all on a side that falls inside a word.

The recording is cut at every turn start and end of the reference and of the
system, so inside each stretch the set of people speaking never changes. The
time is exact to the float. No 10 ms frame grid rounds a boundary. A speaker
whose own turns overlap is speaking once.

DER follows NIST md-eval. System speakers are mapped one to one onto reference
speakers so that the mapped pairs share the most speech time. Then, for a
stretch with ``r`` reference speakers and ``h`` system speakers,

    missed speech      max(0, r - h)
    false alarm        max(0, h - r)
    speaker confusion  min(r, h) - (mapped pairs that both speak)

each times the stretch's length, over the total reference speech time.

JER follows DIHARD II. Each reference speaker is paired with the system
speaker that gives the best total Jaccard index, one to one, and its error is
one minus that index. A reference speaker left without a partner has error 1.

The speaker count error of a recording is the system's number of speakers minus
the reference's. A system speaker counts however little it says.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right

import numpy as np
from scipy.optimize import linear_sum_assignment

from sdbench.schema import Turn
from sdbench.score.words import cp_errors, wder_counts

PAUSE_S = 0.3  # NIST rttmSmooth.pl -s 0.3. A speaker's own pause up to this, inclusive, is speech
WIDEN_S = 0.5  # md-eval's $default_extend. A vocal sound's zone widens up to this on each side
TOL_S = 0.25   # a system boundary this close to a reference boundary of the same speaker is a hit
EPS = 1e-9     # RTTM keeps milliseconds, so 1.6 - 1.3 must still count as 0.3


def join_pauses(turns: list[Turn], pause: float = PAUSE_S) -> list[Turn]:
    """Each speaker's turns, with own overlaps merged and own pauses up to ``pause`` bridged.

    ``pause=0`` only merges turns that overlap or touch, which changes no second of DER.
    """
    out: list[Turn] = []
    for t in sorted((t for t in turns if t.end > t.start), key=lambda t: (t.speaker, t.start)):
        if out and out[-1].speaker == t.speaker and t.start - out[-1].end <= pause + EPS:
            out[-1] = Turn(t.speaker, out[-1].start, max(out[-1].end, t.end))
        else:
            out.append(t)
    return out


def noscore_zones(ref: list[Turn], vocal: list[Turn], words: list[Turn] = ()) -> list[tuple[float, float]]:
    """md-eval's no-score zones. Each vocal sound with a length, widened by up to WIDEN_S on each
    side, but never past the nearest edge of a reference turn or word, and not at all on a side
    that falls inside a word. Without ``words`` only turn edges bound a zone."""
    spans = join_pauses([Turn("", w.start, w.end) for w in words], pause=0)  # every speaker's words, merged
    starts = [w.start for w in spans]
    edges = sorted({x for t in ref for x in (t.start, t.end)} | {x for w in spans for x in (w.start, w.end)})

    def inside(x: float) -> bool:
        k = bisect_right(starts, x) - 1
        return k >= 0 and spans[k].end > x

    zones = []
    for v in vocal:
        if v.end <= v.start:
            continue  # md-eval skips a record with no length
        i, j = bisect_right(edges, v.start), bisect_left(edges, v.end)
        # ponytail: with no edge after it, md-eval leaves the rest of the recording
        # unscored. Here the zone stops at WIDEN_S, which only matters after the last turn.
        zones.append((v.start if inside(v.start) else max(v.start - WIDEN_S, edges[i - 1] if i else -np.inf),
                      v.end if inside(v.end) else min(v.end + WIDEN_S, edges[j] if j < len(edges) else np.inf)))
    return zones


def _bounds(turns: list[Turn], zones) -> dict[str, tuple[list[float], list[float]]]:
    """``{speaker: (onsets, offsets)}``, leaving out every one inside a no-score zone."""
    out: dict[str, tuple[list[float], list[float]]] = {}
    for t in turns:
        for kind, x in ((0, t.start), (1, t.end)):
            if not any(a <= x <= b for a, b in zones):
                out.setdefault(t.speaker, ([], []))[kind].append(x)
    return out


def _hits(ref: list[float], hyp: list[float]) -> int:
    """The most one-to-one pairs within TOL_S. On two sorted lists the greedy walk is optimal."""
    ref, hyp = sorted(ref), sorted(hyp)
    i = j = n = 0
    while i < len(ref) and j < len(hyp):
        if hyp[j] < ref[i] - TOL_S - EPS:
            j += 1
        elif hyp[j] > ref[i] + TOL_S + EPS:
            i += 1
        else:
            n, i, j = n + 1, i + 1, j + 1
    return n


def _activity(turns: list[Turn], speakers: list[str], edges: np.ndarray) -> np.ndarray:
    """One row per speaker, one column per stretch between two edges. True where the speaker talks."""
    act = np.zeros((len(speakers), len(edges) - 1), dtype=bool)
    row = {s: i for i, s in enumerate(speakers)}
    for t in turns:
        a, b = np.searchsorted(edges, [t.start, t.end])
        act[row[t.speaker], a:b] = True  # a turn with end <= start marks nothing
    return act


def score_recording(ref: list[Turn], hyp: list[Turn], zones=()) -> dict:
    """Error seconds and boundary counts of one recording, outside ``zones``. Rates come later,
    pooled over the cell. The pause rule is applied before, in score_cell."""
    # ponytail: no UEM, the whole recording is scored. AMI and VoxConverse annotate
    # whole recordings. Add a scored-regions mask when a partly annotated corpus
    # (DIHARD, CALLHOME) joins.
    rspk = sorted({t.speaker for t in ref})
    hspk = sorted({t.speaker for t in hyp})
    edges = np.unique([x for t in ref + hyp for x in (t.start, t.end)] + [x for z in zones for x in z])
    if len(edges) < 2:
        return {"ref_s": 0.0, "miss_s": 0.0, "fa_s": 0.0, "conf_s": 0.0,
                "n_ref_spk": len(rspk), "n_hyp_spk": len(hspk), "jer_sum": float(len(rspk)),
                "bnd_hit": 0, "bnd_ref": 0, "bnd_hyp": 0}
    every = np.diff(edges)
    mid = (edges[:-1] + edges[1:]) / 2
    unscored = np.zeros(len(mid), dtype=bool)
    for a, b in zones:
        unscored |= (mid >= a) & (mid <= b)
    dur = every * ~unscored
    r_act, h_act = _activity(ref, rspk, edges), _activity(hyp, hspk, edges)
    nref, nhyp = r_act.sum(0), h_act.sum(0)

    # Speakers are paired on all the time, as md-eval pairs them before it cuts the zones.
    shared = (r_act * every) @ h_act.T.astype(float)
    ri, hi = linear_sum_assignment(shared, maximize=True)
    correct = (r_act[ri] & h_act[hi]).sum(0)

    rb, hb = _bounds(ref, zones), _bounds(hyp, zones)
    hit = sum(_hits(rb[rspk[i]][k], hb[hspk[j]][k])
              for i, j in zip(ri, hi) if shared[i, j] > 0 and rspk[i] in rb and hspk[j] in hb
              for k in (0, 1))

    both = (r_act * dur) @ h_act.T.astype(float)  # the shared seconds that are scored

    rdur, hdur = r_act @ dur, h_act @ dur
    union = rdur[:, None] + hdur[None, :] - both
    jaccard = np.divide(both, union, out=np.zeros_like(both), where=union > 0)
    ji, jj = linear_sum_assignment(jaccard, maximize=True)

    return {
        "ref_s": float(dur @ nref),
        "miss_s": float(dur @ np.maximum(nref - nhyp, 0)),
        "fa_s": float(dur @ np.maximum(nhyp - nref, 0)),
        "conf_s": float(dur @ (np.minimum(nref, nhyp) - correct)),
        "n_ref_spk": len(rspk),
        "n_hyp_spk": len(hspk),
        "jer_sum": max(0.0, float(len(rspk) - jaccard[ji, jj].sum())),  # float rounding can dip below 0
        "bnd_hit": hit,
        "bnd_ref": sum(len(a) + len(b) for a, b in rb.values()),
        "bnd_hyp": sum(len(a) + len(b) for a, b in hb.values()),
    }


def score_cell(ref: dict[str, list[Turn]], hyp: dict[str, list[Turn]],
               vocal: dict[str, list[Turn]] | None = None,
               words: dict[str, list[Turn]] | None = None,
               hyp_words: dict[str, list[Turn]] | None = None) -> tuple[dict, list[dict]]:
    """The cell's row and its per-recording rows.

    Every reference recording is in the denominator. One the system returned
    nothing for is all missed speech, so skipping a hard recording costs the
    row instead of flattering it. DER pools seconds over the cell, and JER is
    the mean over every reference speaker of every recording. ``vocal`` holds the
    reference's NON-LEX records of each recording, and ``words`` its LEXEME records.
    ``hyp_words`` holds the system's LEXEME records. Without them there is no cpWER.
    The word scores of words.py pool words over the cell. A rate with nothing to
    count is None.
    """
    vocal, words, hyp_words = vocal or {}, words or {}, hyp_words or {}
    unknown = sorted((set(hyp) | set(hyp_words)) - set(ref))
    if unknown:
        raise ValueError(f"the hypothesis names {len(unknown)} recording(s) the reference "
                         f"does not hold, the first is {unknown[0]!r}")
    per = []
    for rec in sorted(ref):
        r, h, w = join_pauses(ref[rec]), join_pauses(hyp.get(rec, []), pause=0), words.get(rec, [])
        per.append({"recording": rec, **score_recording(r, h, noscore_zones(r, vocal.get(rec, []), w)),
                    **wder_counts(r, h, w), **(cp_errors(w, hyp_words.get(rec, [])) if hyp_words else {})})
    tot = {k: sum(r[k] for r in per) for k in ("ref_s", "miss_s", "fa_s", "conf_s", "n_ref_spk", "jer_sum",
                                               "bnd_hit", "bnd_ref", "bnd_hyp", "w_right", "w_wrong",
                                               "w_missed", *(("cp_chime_err", "cp_aa_err", "tcp_chime_err",
                                                              "tcp_aa_err", "w_chime8") if hyp_words else ()))}
    if tot["ref_s"] <= 0:
        raise ValueError("the reference holds no speech")

    def pct(x: float, over: float) -> float | None:
        return round(100.0 * x / over, 4) if over else None

    off = [r["n_hyp_spk"] - r["n_ref_spk"] for r in per]
    heard = tot["w_right"] + tot["w_wrong"]
    n_words = heard + tot["w_missed"]
    row = {
        "der_pct": pct(tot["miss_s"] + tot["fa_s"] + tot["conf_s"], tot["ref_s"]),
        "miss_pct": pct(tot["miss_s"], tot["ref_s"]),
        "fa_pct": pct(tot["fa_s"], tot["ref_s"]),
        "conf_pct": pct(tot["conf_s"], tot["ref_s"]),
        "jer_pct": pct(tot["jer_sum"], tot["n_ref_spk"]),
        "bf1_pct": pct(2 * tot["bnd_hit"], tot["bnd_ref"] + tot["bnd_hyp"]),
        "spk_mae": round(sum(map(abs, off)) / len(off), 4),
        "spk_bias": round(sum(off) / len(off), 4),
        "spk_exact_pct": pct(off.count(0), len(off)),
        "wder_aa_pct": pct(tot["w_wrong"] + tot["w_missed"], n_words),
        "wder_google_pct": pct(tot["w_wrong"], heard),
        "cpwer_chime_pct": pct(tot["cp_chime_err"], tot["w_chime8"]) if hyp_words else None,
        "cpwer_aa_pct": pct(tot["cp_aa_err"], n_words) if hyp_words else None,
        "tcpwer_chime_pct": pct(tot["tcp_chime_err"], tot["w_chime8"]) if hyp_words else None,
        "tcpwer_aa_pct": pct(tot["tcp_aa_err"], n_words) if hyp_words else None,
        "ref_speech_s": round(tot["ref_s"], 3),
        "ref_words": n_words,
        "ref_words_chime8": tot["w_chime8"] if hyp_words else None,
        "n_recordings": len(per),
        "n_absent": sum(1 for rec in ref if not hyp.get(rec)),
    }
    for r in per:
        for k in ("ref_s", "miss_s", "fa_s", "conf_s", "jer_sum"):
            r[k] = round(r[k], 6)
    return row, per
