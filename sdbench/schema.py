# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

"""The one record every stage shares, a speaker turn, and RTTM in and out.

RTTM is the format the field already exchanges, so a reference from a corpus
setup and a hypothesis from any toolkit load here without a converter. Only
SPEAKER lines are read, or NON-LEX or LEXEME lines when asked, and of those only the
recording, the onset, the duration and the name, and the word of a LEXEME line.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Turn:
    """One speaker's speech from ``start`` to ``end``, in seconds. A LEXEME line keeps its ``word``."""

    speaker: str
    start: float
    end: float
    word: str = ""


def load_rttm(path: str | Path, kind: str = "SPEAKER") -> dict[str, list[Turn]]:
    """``{recording: turns}`` from one RTTM file, or from every ``*.rttm`` in a folder.

    ``kind="NON-LEX"`` reads the vocal sounds a reference marks instead of its turns, and
    ``kind="LEXEME"`` its words.
    """
    path = Path(path)
    files = sorted(path.glob("*.rttm")) if path.is_dir() else [path]
    out: dict[str, list[Turn]] = {}
    for f in files:
        for n, line in enumerate(f.read_text().splitlines(), 1):
            p = line.split()
            if not p or p[0] != kind:
                continue
            if len(p) < 8:
                raise ValueError(f"{f}:{n}: a {kind} line has at least 8 fields, got {len(p)}")
            start, dur = float(p[3]), float(p[4])
            out.setdefault(p[1], []).append(Turn(p[7], start, start + dur, p[5] if kind == "LEXEME" else ""))
    return out


def dump_rttm(recordings: dict[str, list[Turn]], path: str | Path) -> None:
    """Write ``{recording: turns}`` as one RTTM file, sorted so the bytes are deterministic.

    Written to a sibling and renamed, never truncated in place. A rescore can
    run while a sweep is writing, and it must see the previous file or the new
    one, never a prefix of one. A turn that carries a word is written as a
    LEXEME line, the way the reference holds its words.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    f = lambda s: "_".join(str(s).split())  # RTTM fields split on whitespace, so a space would cut a label
    lines = [
        f"LEXEME {rec} 1 {t.start:.3f} {t.end - t.start:.3f} {f(t.word)} lex {f(t.speaker)} <NA> <NA>\n" if t.word else
        f"SPEAKER {rec} 1 {t.start:.3f} {t.end - t.start:.3f} <NA> <NA> {f(t.speaker)} <NA> <NA>\n"
        for rec in sorted(recordings)
        for t in sorted(recordings[rec], key=lambda t: (t.start, t.end, t.speaker))
    ]
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text("".join(lines))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
