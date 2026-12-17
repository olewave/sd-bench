# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""Runs inside evals/diarizers/diarizen/venv, never in SD-Bench's own process.

The worker contract is in sdbench/diarizers/subprocess_diarizer.py. The pipeline
is handed the audio path and nothing else (board rule 4).
"""

import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--params", default="{}")
    args = ap.parse_args()
    params = json.loads(args.params)

    # cuDNN 8 opens its parts by name at run time. A system cuDNN 8 built for
    # CUDA 11 then wins over torch's own and aborts on libcublasLt.so.11, so the
    # worker restarts itself with torch's library folder first.
    torch_lib = os.path.join(importlib.util.find_spec("torch").submodule_search_locations[0], "lib")
    if not os.environ.get("LD_LIBRARY_PATH", "").startswith(torch_lib):
        env = dict(os.environ, LD_LIBRARY_PATH=torch_lib + os.pathsep + os.environ.get("LD_LIBRARY_PATH", ""))
        os.execve(sys.executable, [sys.executable, *sys.argv], env)

    from diarizen.pipelines.inference import DiariZenPipeline
    from huggingface_hub import model_info

    # ponytail: from_pretrained takes no revision, so a moved model fails the run
    # instead of changing the row in silence.
    live = model_info(params["model"]).sha
    if params.get("revision") and live != params["revision"]:
        raise SystemExit(f"{params['model']} is at {live}, the recipe pins {params['revision']}")

    pipeline = DiariZenPipeline.from_pretrained(params["model"])
    # The model's config.toml asks for 32, too many for a shared 4090. It sets
    # memory and speed only, never the turns.
    if "batch_size" in params:
        pipeline.segmentation_batch_size = pipeline.embedding_batch_size = params["batch_size"]
    for line in Path(args.manifest).read_text().splitlines():
        rec, audio = line.split("\t")
        try:
            annotation = pipeline(audio)
            lines = [f"SPEAKER {rec} 1 {turn.start:.3f} {turn.duration:.3f} <NA> <NA> {speaker} <NA> <NA>\n"
                     for turn, _, speaker in annotation.itertracks(yield_label=True)]
            (Path(args.out) / f"{rec}.rttm").write_text("".join(lines))
        except Exception as e:  # one bad meeting must not end the cell
            print(f"[diarizen] {rec} failed: {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
