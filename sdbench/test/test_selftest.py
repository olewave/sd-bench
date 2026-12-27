# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""The scoring chain against answers fixed in advance, and the two ways it must fail loudly."""

import pytest

from sdbench.runner import ROOT
from sdbench.schema import Turn, load_rttm
from sdbench.score.der import join_pauses, noscore_zones, score_cell
from sdbench.score.words import cp_errors, scored_chime8
from sdbench.selftest import run_selftest


def test_selftest_passes(tmp_path):
    for name, ok, detail in run_selftest(tmp_path):
        assert ok, f"{name}: {detail}"


def test_a_recording_the_reference_does_not_hold_fails_loudly():
    with pytest.raises(ValueError, match="does not hold"):
        score_cell({"a": [Turn("A", 0, 1)]}, {"b": [Turn("X", 0, 1)]})


def test_a_reference_without_speech_fails_loudly():
    with pytest.raises(ValueError, match="no speech"):
        score_cell({"a": []}, {})


def test_an_extra_system_speaker_is_false_alarm_not_confusion():
    # Two people in the reference, and the system hears a third talking over the first.
    ref = {"r": [Turn("A", 0, 10), Turn("B", 10, 20)]}
    hyp = {"r": [Turn("x", 0, 10), Turn("y", 10, 20), Turn("z", 0, 5)]}
    row, per = score_cell(ref, hyp)
    assert (row["der_pct"], row["fa_pct"], row["conf_pct"], row["miss_pct"]) == (25.0, 25.0, 0.0, 0.0)
    assert (per[0]["n_ref_spk"], per[0]["n_hyp_spk"]) == (2, 3)


def test_a_pause_of_0_3_s_is_speech_and_0_31_s_is_not():
    turns = [Turn("A", 0, 1), Turn("A", 1.3, 2), Turn("A", 2.31, 3)]
    assert join_pauses(turns) == [Turn("A", 0, 2), Turn("A", 2.31, 3)]
    # in the reference only, so a system that hears the 0.3 s pause misses it
    row, _ = score_cell({"r": turns}, {"r": turns})
    assert row["miss_pct"] == round(100 * 0.3 / 2.69, 4)


def test_a_laugh_is_not_scored_and_its_zone_stops_at_the_next_turn():
    ref = [Turn("A", 0, 10), Turn("B", 10.6, 20)]
    laugh = [Turn("A", 10.2, 10.4), Turn("A", 5, 5)]  # the second has no length, md-eval skips it
    assert noscore_zones(ref, laugh) == [(10, 10.6)]
    # the system talks through the laugh, and only its talk past the zone is false alarm
    row, _ = score_cell({"r": ref}, {"r": [Turn("x", 0, 10.5), Turn("y", 10.6, 20)]}, {"r": laugh})
    assert (row["fa_pct"], row["ref_speech_s"]) == (0.0, 19.4)


def test_a_zone_stops_at_word_edges_and_does_not_widen_inside_a_word():
    ref = [Turn("A", 0, 10)]
    words = [Turn("A", 4, 5), Turn("A", 5.2, 6), Turn("B", 6, 7)]
    sounds = [Turn("C", 5.05, 5.1), Turn("C", 6.5, 8)]
    # the first sits in the gap between two words, the second starts inside one
    assert noscore_zones(ref, sounds, words) == [(5, 5.2), (6.5, 8.5)]
    assert noscore_zones(ref, sounds) == [(4.55, 5.6), (6, 8.5)]  # turn edges only


def test_a_boundary_counts_only_near_its_time_and_with_its_speaker():
    ref = {"r": [Turn("A", 0, 2), Turn("B", 2.5, 4), Turn("A", 5, 7)]}
    near = {"r": [Turn("x", 0.25, 2), Turn("y", 2.5, 4), Turn("x", 5, 7.3)]}  # one off by 0.25 s, one by 0.3 s
    wrong = {"r": [Turn("x", 0, 2), Turn("y", 2.5, 4), Turn("y", 5, 7)]}       # the last turn given to B
    assert score_cell(ref, near)[0]["bf1_pct"] == round(100 * 5 / 6, 4)
    assert score_cell(ref, wrong)[0]["bf1_pct"] == round(100 * 2 * 4 / 12, 4)


def test_wder_gives_each_word_to_the_system_speaker_that_covers_most_of_it():
    said = [("A", 0, 1, "Hello"), ("A", 1.2, 1.5, "uh"), ("A", 2, 3, "there"), ("B", 4, 5, "yes"),
            ("B", 6, 7, "no"), ("B", 8, 9, "maybe"), ("A", 8, 9, "sure"), ("A", 10, 11, "end"),
            ("A", 12, 13, "again"), ("A", 14, 15, "so"), ("B", 16, 17, "right")]
    words = {"r": [Turn(s, a, b, w) for s, a, b, w in said]}
    ref = {"r": [Turn(s, a, b) for s, a, b, _ in said]}
    hyp = {"r": [Turn("x", 0, 3.2), Turn("y", 4, 5), Turn("x", 8, 9), Turn("y", 8, 9), Turn("z", 10, 11),
                 Turn("x", 12, 13), Turn("z", 12, 13), Turn("x", 14, 15), Turn("y", 14, 15),
                 Turn("y", 16, 16.4), Turn("x", 16.4, 17)]}
    row, per = score_cell(ref, hyp, words=words)
    # uh is a filler. Right are hello, there, yes, and maybe and sure, said at once and covered
    # by both of their speakers. No is missed. Wrong are end, under a third system speaker, again,
    # tied with that speaker, so, tied with B who is not talking, and right, more of it under x.
    assert (per[0]["w_right"], per[0]["w_wrong"], per[0]["w_missed"]) == (5, 4, 1)
    assert (row["wder_aa_pct"], row["wder_google_pct"], row["ref_words"]) == (50.0, round(400 / 9, 4), 10)
    assert {row[k] for k in ("cpwer_chime_pct", "cpwer_aa_pct", "tcpwer_chime_pct", "tcpwer_aa_pct")} == {None}
    silent = score_cell(ref, {}, words=words)[0]
    assert (silent["wder_aa_pct"], silent["wder_google_pct"]) == (100.0, None)


def test_the_chime_versions_count_a_word_under_the_wrong_speaker_twice_and_aa_once():
    ref = [Turn("A", 0, 1, "The"), Turn("A", 1, 2, "cat"), Turn("A", 2, 3, "sat,"), Turn("A", 2.5, 2.7, "uh"),
           Turn("B", 3, 4, "on"), Turn("B", 4, 5, "the"), Turn("B", 5, 6, "mat.")]

    def hyp(*words):
        return [Turn(s, a, a + 1, w) for s, a, w in words]

    said = (("x", 0, "the"), ("x", 1, "cat"), ("x", 2, "sat"))
    moved = hyp(*said, ("x", 3, "on"), ("y", 4, "the"), ("y", 5, "mat"))
    dropped = hyp(*said, ("y", 4, "the"), ("y", 5, "mat"))
    late = hyp(*said, ("y", 13, "on"), ("y", 14, "the"), ("y", 15, "mat"))  # B's words 10 s late
    def errors(hyp):  # cpWER, cpWER (AA), tcpWER, tcpWER (AA)
        e = cp_errors(ref, hyp)
        return e["cp_chime_err"], e["cp_aa_err"], e["tcp_chime_err"], e["tcp_aa_err"]

    assert errors(moved) == (2, 1, 2, 1)
    assert errors(dropped) == (1, 1, 1, 1)  # leaving a word out never beats the wrong speaker in AA's
    assert errors(late) == (0, 0, 6, 6)     # only the time-constrained versions see the 10 s
    row = score_cell({"r": [Turn(w.speaker, w.start, w.end) for w in ref]}, {}, words={"r": ref},
                     hyp_words={"r": moved})[0]
    assert (row["cpwer_chime_pct"], row["cpwer_aa_pct"], row["tcpwer_chime_pct"], row["tcpwer_aa_pct"]) == (
        round(200 / 6, 4), round(100 / 6, 4), round(200 / 6, 4), round(100 / 6, 4))


def test_cpwer_and_tcpwer_use_the_chime8_word_rule_and_aa_does_not():
    ref = [Turn("A", 0, 1, "It's"), Turn("A", 1, 2, "twenty"), Turn("A", 2, 3, "Euros,"),
           Turn("A", 3, 4, "okay"), Turn("B", 4, 5, "Mm-hmm"), Turn("B", 5, 6, "colour")]
    hyp = [Turn("x", 0, 0.5, "it"), Turn("x", 0.5, 1, "is"), Turn("x", 1, 2, "20"), Turn("x", 2, 3, "euros"),
           Turn("x", 3, 4, "OK."), Turn("y", 5, 6, "color")]
    assert [(w.speaker, w.start, w.end, w.word) for w in scored_chime8(ref)[:3]] == [
        ("A", 0, 0.5, "it"), ("A", 0.5, 1, "is"), ("A", 1, 2, "twenty")]
    e = cp_errors(ref, hyp)
    assert (e["cp_chime_err"], e["tcp_chime_err"], e["w_chime8"]) == (0, 0, 6)
    # AA's rule has four wrong words, it's, twenty, okay and colour. The system's extra is and the
    # missed mm-hmm then pair up in the second pass and cost one more.
    assert (e["cp_aa_err"], e["tcp_aa_err"]) == (5, 5)
    row = score_cell({"r": [Turn(w.speaker, w.start, w.end) for w in ref]}, {}, words={"r": ref},
                     hyp_words={"r": hyp})[0]
    assert (row["cpwer_chime_pct"], row["cpwer_aa_pct"]) == (0.0, round(500 / 6, 4))
    assert (row["ref_words"], row["ref_words_chime8"]) == (6, 6)


def test_the_shipped_ami_reference_has_every_dev_and_test_meeting():
    ami = ROOT / "datasets/languages/en/ami"
    for subset in ("dev", "test"):
        for m in (ami / "split" / f"{subset}.list").read_text().split():
            f = ami / "reference" / subset / f"{m}.rttm"
            assert load_rttm(f).get(m) and load_rttm(f, "LEXEME").get(m), f
