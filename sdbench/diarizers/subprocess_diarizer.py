# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

"""Runs an open model in its own interpreter.

No adapter imports its tool into SD-Bench's process. Packages that share a
process share a dependency resolution, and in FA-Bench one tool's install once
moved torch and transformers under two other tools, so their published numbers
were set by a neighbour's install. Here every open model lives in
``evals/diarizers/<tool>/venv`` and is driven through the worker beside it.

THE WORKER CONTRACT. The worker is called once for the whole cell, because a
process per recording would pay the model load every time.

    <venv>/bin/python worker.py --manifest FILE --out DIR --params JSON

Each manifest line is ``<recording>\\t<audio path>``. The worker writes
``DIR/<recording>.rttm``, its turns as SPEAKER lines and, for a model that also
transcribes, its words as LEXEME lines. A recording it writes no file for is absent.
``--params`` is the recipe's ``params`` block as JSON.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from sdbench.diarizers.base import DiarizerAdapter, DiarizerError, DiarizerOutput
from sdbench.schema import load_rttm


class SubprocessDiarizer(DiarizerAdapter):
    def diarize(self, audio_path: str) -> DiarizerOutput:
        out = self.diarize_corpus({"audio": audio_path})
        if "audio" not in out:
            raise DiarizerError(f"the worker wrote nothing for {audio_path}")
        return out["audio"]

    def diarize_corpus(self, items: dict[str, str]) -> dict[str, DiarizerOutput]:
        python = self.recipe_dir / self.params.get("venv", "venv") / "bin" / "python"
        if not python.exists():
            raise DiarizerError(f"{python} is missing. Run "
                                f"{self.recipe_dir / 'download_and_install.sh'} first")
        with tempfile.TemporaryDirectory(prefix="sdbench-") as tmp:
            manifest, out_dir = Path(tmp) / "manifest.tsv", Path(tmp) / "out"
            manifest.write_text("".join(f"{rec}\t{audio}\n" for rec, audio in items.items()))
            out_dir.mkdir()
            done = subprocess.run([str(python), str(self.recipe_dir / "worker.py"),
                                   "--manifest", str(manifest), "--out", str(out_dir),
                                   "--params", json.dumps(self.params)],
                                  check=False)  # a crash keeps what was written, see below
            if done.returncode:
                print(f"[{self.name}] the worker exited {done.returncode}. Recordings it "
                      "had already written are kept", file=sys.stderr)
            # Keyed by file name. The recording column inside the file is the worker's own.
            read = lambda f, kind: [t for ts in load_rttm(f, kind).values() for t in ts]
            return {rec: DiarizerOutput(read(f, "SPEAKER"), {}, read(f, "LEXEME"))
                    for rec in items if (f := out_dir / f"{rec}.rttm").exists()}
