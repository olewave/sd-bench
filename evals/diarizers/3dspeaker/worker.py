# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""Runs inside evals/diarizers/3dspeaker/venv, never in SD-Bench's own process.

The worker contract is in sdbench/diarizers/subprocess_diarizer.py. The pipeline
is handed the audio path and nothing else. No speaker_num (board rule 4).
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

    # As in the DiariZen worker. A system cuDNN 8 built for CUDA 11 would win over
    # the venv's own and abort on libcublasLt.so.11, so the venv's go first.
    site = os.path.dirname(importlib.util.find_spec("torch").submodule_search_locations[0])
    libs = os.pathsep.join(d for d in (os.path.join(site, *k) for k in
                           (("torch", "lib"), ("nvidia", "cudnn", "lib"), ("nvidia", "cublas", "lib")))
                           if os.path.isdir(d))
    if not os.environ.get("LD_LIBRARY_PATH", "").startswith(libs):
        env = dict(os.environ, LD_LIBRARY_PATH=libs + os.pathsep + os.environ.get("LD_LIBRARY_PATH", ""))
        os.execve(sys.executable, [sys.executable, *sys.argv], env)

    sys.path.insert(0, str(Path(__file__).parent / "repo"))
    from speakerlab.bin.infer_diarization import Diarization3Dspeaker

    # The ModelScope models are pinned inside infer_diarization.py, by revision.
    pipeline = Diarization3Dspeaker(device=params.get("device", "cuda"),
                                    include_overlap=params.get("include_overlap", False),
                                    hf_access_token=os.environ.get("HF_TOKEN"))
    for line in Path(args.manifest).read_text().splitlines():
        rec, audio = line.split("\t")
        try:
            segs = pipeline(audio)
            lines = [f"SPEAKER {rec} 1 {s:.3f} {e - s:.3f} <NA> <NA> spk{int(k)} <NA> <NA>\n" for s, e, k in segs]
            (Path(args.out) / f"{rec}.rttm").write_text("".join(lines))
        except Exception as e:  # one bad meeting must not end the cell
            print(f"[3dspeaker] {rec} failed: {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
