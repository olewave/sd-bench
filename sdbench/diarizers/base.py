# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

"""The diarizer adapter contract, Track 1.

An adapter is handed audio and nothing else, and it returns speaker turns. It
is never told how many people speak, where they speak, or anything else the
reference holds. A recipe that needs such a hint is a recipe off the board
(docs/rules/board_rules.md, rule 4).

Two kinds of adapter fill this contract.

* An open model runs in its own interpreter through the worker beside its
  recipe (``subprocess_diarizer.py``), so one tool's dependencies can never
  move another tool's numbers.
* A commercial endpoint is called over plain HTTPS with no vendor SDK
  (``cloud.py``). Most of them return words with a speaker on each, and
  ``turns_from_words`` below turns those into turns by one stated rule.
"""

from __future__ import annotations

import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from sdbench.schema import Turn


class DiarizerError(Exception):
    """The adapter failed on one recording. It is logged, the recording counts
    as absent, and the run goes on."""


@dataclass
class DiarizerOutput:
    turns: list[Turn] = field(default_factory=list)
    #: facts about the call worth keeping beside the turns, such as the cache key
    meta: dict = field(default_factory=dict)
    #: the words, each with its speaker, for cpWER and tcpWER. Empty for a
    #: system that returns only turns
    words: list[Turn] = field(default_factory=list)


class DiarizerAdapter(ABC):
    def __init__(self, name: str, params: dict | None = None, recipe_dir: Path | None = None):
        self.name = name
        self.params = params or {}
        #: evals/diarizers/<tool>/, where the recipe's venv, worker and cache live
        self.recipe_dir = Path(recipe_dir) if recipe_dir else None

    @abstractmethod
    def diarize(self, audio_path: str) -> DiarizerOutput:
        """Audio in, speaker turns out."""

    def diarize_corpus(self, items: dict[str, str]) -> dict[str, DiarizerOutput]:
        """``{recording: output}`` for ``{recording: audio path}``.

        A recording that fails is absent from the result. One bad recording
        must not end a sweep, and carrying on is not reporting success. The
        runner exits non-zero for every absent recording, and the scorer
        counts all of its speech as missed.
        """
        out = {}
        for rec, audio in items.items():
            try:
                out[rec] = self.diarize(audio)
            except Exception as e:
                print(f"[{self.name}] {rec} failed: {type(e).__name__}: {e}", file=sys.stderr)
        return out


def turns_from_words(words: list[tuple[str, float, float]], max_gap_s: float) -> list[Turn]:
    """Speaker turns from ``(speaker, start, end)`` words.

    Consecutive words of one speaker join into one turn when the pause between
    them is at most ``max_gap_s``. A word of another speaker always ends the
    turn, so a turn never bridges someone else's speech. ``max_gap_s`` is a
    setting of the row, chosen on the dev set and the same on every cell.
    """
    spans: list[list] = []
    for spk, start, end in sorted(words, key=lambda w: (w[1], w[2])):
        last = spans[-1] if spans else None
        if last and last[0] == spk and start - last[2] <= max_gap_s:
            last[2] = max(last[2], end)
        else:
            spans.append([spk, start, end])
    return [Turn(str(s), a, b) for s, a, b in spans]
