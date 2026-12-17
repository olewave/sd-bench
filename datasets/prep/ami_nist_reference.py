# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""Write an AMI reference in the form NIST scored. Each speaker's own pauses of
0.3 s or less are joined, as NIST's rttmSmooth.pl did. Every vocal sound AMI
marks becomes a NON-LEX line, which the scorer leaves unscored, as md-eval does.
Every timed word becomes a LEXEME line, and the zone around a vocal sound stops
at the nearest word edge, as md-eval stops it.

    python datasets/prep/ami_nist_reference.py REF_DIR WORDS_DIR OUT_DIR

REF_DIR holds <subset>/<meeting>.rttm. WORDS_DIR is words/ of the AMI manual
annotations 1.6.2, with corpusResources/ beside it. The scorer joins the pauses anyway, so joining them here
only keeps the staged file equal to what is scored.

AMI gives more than half of its vocal sounds a time but no length. md-eval
skips a record with no length, so each of those gets 0.01 s and then the
usual zone of up to 0.5 s on each side.
"""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from sdbench.schema import dump_rttm, load_rttm
from sdbench.score.der import join_pauses

NIST_KINDS = {"laugh", "breath", "lipsmack", "cough", "sneeze"}  # md-eval's NON-LEX kinds, the rest is "other"


def vocal_lines(words: Path, meeting: str) -> list[str]:
    out = []
    for f in sorted(words.glob(f"{meeting}.*.words.xml")):
        for v in ET.parse(f).iter("vocalsound"):
            if "starttime" not in v.attrib or "endtime" not in v.attrib:
                continue
            s, e = float(v.attrib["starttime"]), float(v.attrib["endtime"])
            kind = v.attrib.get("type", "other")
            kind = kind if kind in NIST_KINDS else "other"
            out.append(f"NON-LEX {meeting} 1 {s:.3f} {max(e - s, 0.01):.3f} <NA> {kind} <NA> <NA> <NA>\n")
    return sorted(out, key=lambda x: float(x.split()[3]))


def word_lines(words: Path, meeting: str, name: dict) -> list[str]:
    out = []
    for f in sorted(words.glob(f"{meeting}.*.words.xml")):
        who = name.get((meeting, f.name.split(".")[1]), "<NA>")  # five files of an empty seat have no name
        for w in ET.parse(f).iter("w"):
            a = w.attrib
            if a.get("punc") == "true" or "starttime" not in a or "endtime" not in a:
                continue
            s, e = float(a["starttime"]), float(a["endtime"])
            if e > s:  # md-eval skips a word with no length too
                text = (w.text or "").split() or ["<NA>"]
                out.append(f"LEXEME {meeting} 1 {s:.3f} {e - s:.3f} {text[0]} lex {who} <NA> <NA>\n")
    return sorted(out, key=lambda x: float(x.split()[3]))


def main(ref_dir: Path, words: Path, out: Path) -> None:
    files = sorted(ref_dir.glob("*/*.rttm"))
    if not files:
        raise SystemExit(f"no <subset>/<meeting>.rttm under {ref_dir}")
    name = {(m.get("observation"), s.get("nxt_agent")): s.get("global_name")
            for m in ET.parse(words.parent / "corpusResources" / "meetings.xml").iter("meeting")
            for s in m.iter("speaker")}
    n_sounds = n_words = 0
    for f in files:
        dst = out / f.parent.name / f.name
        dump_rttm({rec: join_pauses(ts) for rec, ts in load_rttm(f).items()}, dst)
        sounds, said = vocal_lines(words, f.stem), word_lines(words, f.stem, name)
        n_sounds, n_words = n_sounds + len(sounds), n_words + len(said)
        with dst.open("a") as fh:
            fh.writelines(sounds + said)
    print(f"{len(files)} meetings, {n_sounds} vocal sounds, {n_words} words, written under {out}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*map(Path, sys.argv[1:]))
