# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""Runs inside evals/diarizers/nemotron/venv, never in SD-Bench's own process.

The worker contract is in sdbench/diarizers/subprocess_diarizer.py. The model is
handed the audio and nothing else, and it finds the speakers itself (board rule 4).
"""

import argparse
import json
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--params", default="{}")
    args = ap.parse_args()
    params = json.loads(args.params)

    from huggingface_hub import model_info
    from nemo.collections.asr.models import SortformerEncLabelModel

    # ponytail: NeMo downloads the newest files and cannot pin a commit. The check
    # fails the run when the model moved since the recipe was written. Download the
    # pinned .nemo file and use restore_from if the model moves often.
    live = model_info(params["model"]).sha
    if params.get("revision") and live != params["revision"]:
        raise SystemExit(f"{params['model']} is at {live}, the recipe pins {params['revision']}")

    model = SortformerEncLabelModel.from_pretrained(params["model"])
    model.eval()
    for k in ("chunk_len", "chunk_right_context", "fifo_len", "spkcache_update_period"):
        setattr(model.sortformer_modules, k, params[k])
    model._check_streaming_parameters()

    for line in Path(args.manifest).read_text().splitlines():
        rec, audio = line.split("\t")
        try:
            segments = model.diarize(audio=[audio], batch_size=1)[0]
            lines = []
            for seg in segments:
                # Each segment reads "<start> <end> <speaker>", in seconds.
                start, end, speaker = (seg.split() if isinstance(seg, str) else seg)[:3]
                start, end = float(start), float(end)
                lines.append(f"SPEAKER {rec} 1 {start:.3f} {end - start:.3f} <NA> <NA> {speaker} <NA> <NA>\n")
            (Path(args.out) / f"{rec}.rttm").write_text("".join(lines))
        except Exception as e:  # one bad meeting must not end the cell
            print(f"[nemotron] {rec} failed: {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
