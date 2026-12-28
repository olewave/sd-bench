# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

"""The word scores, WDER, cpWER and tcpWER, each in two versions named metric (institute). AA
is Artificial Analysis.

All read the reference's words, its LEXEME lines, under one of two word rules.

    WDER and the AA versions    lower case, with the punctuation at a word's ends taken off.
                                Fillers (``FILLERS``) are not scored and backchannels such as
                                mm-hmm are, as Artificial Analysis scores them.
    cpWER and tcpWER            CHiME-8's text normalizer (sdbench/score/chime8). It writes out
                                contractions and numbers, uses American spelling and leaves out
                                fillers and sounds such as hmm and mm-hmm.

The normalizer runs on each word by itself, so every word keeps its time. A word it splits, such
as it's, gives its time in equal parts to the new words. The two rules leave a different number of
reference words, and each score is divided by its own.

WDER, the word diarization error rate, asks who said each reference word and needs no words from
the system. Each word goes to the system speaker that covers most of its time, and a word no
system speaker covers is missed. When two or more cover it equally, the word is right only if one
of them is the person who said it and each of them is talking during it, inside a reference turn
(Artificial Analysis Diarization Index v1.1). System speakers are paired one to one with
reference speakers so that the most words are right.

    WDER (AA)       wder_aa_pct      (wrong + missed) / scored words, as Artificial Analysis ranks
    WDER            wder_google_pct  wrong / (right + wrong), as El Shafey et al. (2019) define it

The 2019 formula counts only the words aligned between two transcripts. A diarizer returns no
words, so each reference word stands in for the system's own, and a missed word is a deletion,
left out of both sides. A system that stays silent where it is unsure lowers this version, which
is why Artificial Analysis counts missed words.

cpWER and tcpWER need the system's own words, as LEXEME lines in its RTTM. Each speaker's words
are joined in time order on both sides, and speakers are paired one to one with the fewest
errors. Besides the word rule the four versions differ in two things, whether two words may align
at any distance in time, and what a right word under the wrong speaker costs.

    cpWER              cpwer_chime_pct    times ignored, a wrong-speaker word costs 2
    cpWER (AA)         cpwer_aa_pct       times ignored, a wrong-speaker word costs 1
    tcpWER             tcpwer_chime_pct   words align only within 5 s, it costs 2
    tcpWER (AA)        tcpwer_aa_pct      words align only within 5 s, it costs 1

cpWER is the challenge's own (Watanabe et al., 2020). tcpWER adds the 5 s
collar of von Neumann et al. (2023), the setting CHiME-8 ranks on. In both, a right word under
the wrong speaker is a deletion and an insertion. Each AA version aligns the words that pass
leaves over a second time, across all speakers in time order, and within the same 5 s
for tcpWER. A right word under another speaker then costs one, as does a different word.
tcpWER (AA) is what Artificial Analysis publishes as cpWER.
"""

from __future__ import annotations

import re

import numpy as np
from scipy.optimize import linear_sum_assignment

from sdbench.schema import Turn
from sdbench.score.chime8 import normalize

FILLERS = {"uh", "um", "er", "erm"}
COLLAR_S = 5.0  # Artificial Analysis's cpWER aligns two words only this close in time


def scored(words: list[Turn]) -> list[Turn]:
    """The words WDER and the AA versions score, in time order."""
    out = [Turn(w.speaker, w.start, w.end, re.sub(r"^\W+|\W+$", "", w.word.lower())) for w in words]
    return sorted((w for w in out if w.word and w.word not in FILLERS), key=lambda w: (w.start, w.end))


def scored_chime8(words: list[Turn]) -> list[Turn]:
    """The words cpWER and tcpWER score, in time order."""
    out = []
    for w in words:
        parts = normalize(w.word).split()
        t = np.linspace(w.start, w.end, len(parts) + 1).tolist()
        out += [Turn(w.speaker, a, b, p) for a, b, p in zip(t, t[1:], parts)]
    return sorted(out, key=lambda w: (w.start, w.end))


def _cover(turns: list[Turn], speakers: list[str], a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Seconds each speaker talks between ``a`` and ``b``, one row per span and one column per
    speaker, to the microsecond so that equal covers are equal. A speaker's turns must be sorted
    and apart, as join_pauses leaves them."""
    out = np.zeros((len(a), len(speakers)))
    for j, s in enumerate(speakers):
        ts = [t for t in turns if t.speaker == s]
        if ts:
            xp = [x for t in ts for x in (t.start, t.end)]
            fp = np.repeat(np.cumsum([0.0] + [t.end - t.start for t in ts]), 2)[1:-1]  # talk so far
            out[:, j] = np.interp(b, xp, fp) - np.interp(a, xp, fp)
    return out.round(6)


def wder_counts(ref: list[Turn], hyp: list[Turn], words: list[Turn]) -> dict:
    """WDER's counts for one recording, the scored words the system gives to the right person, to
    the wrong one, or to no one. ``ref`` and ``hyp`` are turns as join_pauses leaves them."""
    words = scored(words)
    a, b = np.array([w.start for w in words]), np.array([w.end for w in words])
    rspk = sorted({t.speaker for t in ref} | {w.speaker for w in words})
    hspk = sorted({t.speaker for t in hyp})
    said = np.array([rspk.index(w.speaker) for w in words], dtype=int)
    talking = _cover(ref, rspk, a, b) > 0
    talking[np.arange(len(words)), said] = True  # whoever said a word is talking during it
    cov = _cover(hyp, hspk, a, b)
    top = (cov > 0) & (cov == cov.max(1, initial=0.0)[:, None])  # who covers the most of each word
    heard = top.any(1)
    # ponytail: a tied word counts as a share for each tied speaker when the speakers are paired,
    # which can miss the pairing the tie rule scores best by a few words. Search every pairing if
    # that ever matters.
    share = top / np.maximum(top.sum(1, keepdims=True), 1)
    ri, hi = linear_sum_assignment(np.eye(len(rspk))[said].T @ share, maximize=True)
    person = np.full(len(hspk), -1)
    person[hi] = ri
    talks = np.zeros_like(top)
    talks[:, hi] = talking[:, ri]  # whether each system speaker's person talks during the word
    right = (top & (person == said[:, None])).any(1) & (talks | ~top).all(1)
    return {"w_right": int(right.sum()), "w_wrong": int((heard & ~right).sum()),
            "w_missed": int((~heard).sum())}


def _edit(sub: np.ndarray, keep: bool = False):
    """Word edit distance, one numpy row at a time. ``sub[i, j]`` is what aligning reference word
    ``i`` with system word ``j`` costs, 0 or 1, or 2 where the two may not align, which a deletion
    and an insertion tie. The distance, or with ``keep`` the whole table for a backtrace."""
    ramp = np.arange(sub.shape[1] + 1)
    prev, table = ramp, [ramp]
    for i in range(sub.shape[0]):
        cur = np.concatenate(([i + 1], np.minimum(prev[1:] + 1, prev[:-1] + sub[i])))
        prev = np.minimum.accumulate(cur - ramp) + ramp  # then the insertions along the row
        if keep:
            table.append(prev)
    return np.array(table) if keep else int(prev[-1])


def _leftover(d: np.ndarray, sub: np.ndarray) -> tuple[list[int], list[int], int]:
    """The reference and system words one alignment leaves out, and its substitutions. Ties go to
    a match or a substitution, then to a deletion, so the result is the same on every run."""
    i, j = sub.shape
    lr, lh, subs = [], [], 0
    while i or j:
        if i and j and sub[i - 1, j - 1] < 2 and d[i, j] == d[i - 1, j - 1] + sub[i - 1, j - 1]:
            subs += int(sub[i - 1, j - 1])
            i, j = i - 1, j - 1
        elif i and d[i, j] == d[i - 1, j] + 1:
            lr.append(i - 1)
            i -= 1
        else:
            lh.append(j - 1)
            j -= 1
    return lr, lh, subs


def _pair(cost: np.ndarray, nr: np.ndarray, nh: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
    """The one-to-one pairing of reference and system speakers with the fewest errors, and those
    errors. An unpaired speaker's words are all deletions, or all insertions."""
    gain = cost - nr[:, None] - nh[None, :]  # never above 0, so a pair never costs more than none
    ri, hi = linear_sum_assignment(gain)
    return ri, hi, int(nr.sum() + nh.sum() + gain[ri, hi].sum())


def cp_errors(ref_words: list[Turn], hyp_words: list[Turn]) -> dict:
    """The errors of cpWER and tcpWER for one recording, each in its CHiME version and in AA's,
    and the reference words the CHiME versions score."""
    ref = scored_chime8(ref_words)
    (cp_chime, _), (tcp_chime, _) = _cp_errors(ref, scored_chime8(hyp_words))
    (_, cp_aa), (_, tcp_aa) = _cp_errors(scored(ref_words), scored(hyp_words))
    return {"cp_chime_err": cp_chime, "cp_aa_err": cp_aa, "tcp_chime_err": tcp_chime,
            "tcp_aa_err": tcp_aa, "w_chime8": len(ref)}


def _cp_errors(ref: list[Turn], hyp: list[Turn]) -> tuple[tuple[int, int], tuple[int, int]]:
    """The CHiME and the AA version's errors over the same words, with times ignored and then
    within the collar."""
    ids: dict[str, int] = {}
    rw, hw = (np.array([ids.setdefault(w.word, len(ids)) for w in ws], dtype=int) for ws in (ref, hyp))
    rs, re_, hs, he = (np.array([getattr(w, k) for w in ws]) for ws in (ref, hyp) for k in ("start", "end"))
    rspk, hspk = sorted({w.speaker for w in ref}), sorted({w.speaker for w in hyp})
    rk = np.array([rspk.index(w.speaker) for w in ref], dtype=int)
    hk = np.array([hspk.index(w.speaker) for w in hyp], dtype=int)
    R = [np.flatnonzero(rk == k) for k in range(len(rspk))]  # each speaker's words, in time order
    H = [np.flatnonzero(hk == k) for k in range(len(hspk))]
    nr, nh = np.array([len(x) for x in R], dtype=int), np.array([len(x) for x in H], dtype=int)

    def sub(r: np.ndarray, h: np.ndarray, timed: bool) -> np.ndarray:
        diff = (rw[r][:, None] != hw[h][None, :]).astype(np.int8)
        if not timed:
            return diff
        near = (hs[h][None, :] - COLLAR_S < re_[r][:, None]) & (he[h][None, :] + COLLAR_S > rs[r][:, None])
        return np.where(near, diff, 2).astype(np.int8)

    def two_passes(timed: bool) -> tuple[int, int]:
        """The CHiME version's errors, and the AA version's, which aligns the words the first pass
        leaves over a second time, across all speakers."""
        cost = np.array([[_edit(sub(r, h, timed)) for h in H] for r in R], dtype=int).reshape(len(R), len(H))
        ri, hi, chime = _pair(cost, nr, nh)
        person = np.full(len(hspk), -1)
        person[hi] = ri
        left_r = [x for k in range(len(R)) if k not in ri for x in R[k]]  # unpaired speakers
        left_h = [x for k in range(len(H)) if k not in hi for x in H[k]]
        subs = 0
        for a, b in zip(ri, hi):
            s = sub(R[a], H[b], timed)
            lr, lh, n = _leftover(_edit(s, keep=True), s)
            left_r += list(R[a][lr])
            left_h += list(H[b][lh])
            subs += n
        lr, lh = np.sort(np.array(left_r, dtype=int)), np.sort(np.array(left_h, dtype=int))  # time order
        s = sub(lr, lh, timed)
        same = (s == 0) & (person[hk[lh]][None, :] == rk[lr][:, None])  # right word, right person
        return chime, subs + _edit(np.where(s == 2, 2, np.where(same, 0, 1)).astype(np.int8))

    return two_passes(False), two_passes(True)
