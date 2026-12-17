# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""Runs inside evals/diarizers/pyannote/venv, never in SD-Bench's own process.

The worker contract is in sdbench/diarizers/subprocess_diarizer.py. One call
covers the whole cell, so the model loads once.

    venv/bin/python worker.py --manifest FILE --out DIR --params JSON

The pipeline is handed the audio path and nothing else. No num_speakers, no
min_speakers and no max_speakers (board rule 4).
"""

import argparse
import json
import os
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--params", default="{}")
    args = ap.parse_args()
    params = json.loads(args.params)

    import torch
    from pyannote.audio import Pipeline

    kwargs = {"token": os.environ.get("HF_TOKEN")}
    if params.get("revision"):
        kwargs["revision"] = params["revision"]
    pipeline = Pipeline.from_pretrained(params["model"], **kwargs)
    pipeline.to(torch.device(params.get("device", "cuda")))

    for line in Path(args.manifest).read_text().splitlines():
        rec, audio = line.split("\t")
        try:
            output = pipeline(audio)
            # pyannote.audio 4 returns an object that holds the annotation.
            # Version 3 returned the annotation itself.
            annotation = getattr(output, "speaker_diarization", output)
            lines = [f"SPEAKER {rec} 1 {turn.start:.3f} {turn.duration:.3f} <NA> <NA> {speaker} <NA> <NA>\n"
                     for turn, _, speaker in annotation.itertracks(yield_label=True)]
            (Path(args.out) / f"{rec}.rttm").write_text("".join(lines))
        except Exception as e:  # one bad meeting must not end the cell
            print(f"[pyannote] {rec} failed: {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
