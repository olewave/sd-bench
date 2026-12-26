# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""Runs inside evals/diarizers/wespeaker/venv, never in SD-Bench's own process.

The worker contract is in sdbench/diarizers/subprocess_diarizer.py. The model
is handed the audio path and nothing else (board rule 4).
"""

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--params", default="{}")
    args = ap.parse_args()
    params = json.loads(args.params)

    # ponytail: one process per meeting. In one process, Silero VAD stalls for
    # over 30 minutes on the second meeting after the GPU embedding step, and
    # neither thread limits nor TorchScript settings fixed it. A fresh process
    # runs each meeting in under a minute.
    lines = Path(args.manifest).read_text().splitlines()
    if len(lines) > 1:
        for line in lines:
            with tempfile.NamedTemporaryFile("w", suffix=".tsv") as one:
                one.write(line + "\n")
                one.flush()
                subprocess.run([sys.executable, __file__, "--manifest", one.name,
                                "--out", args.out, "--params", args.params], check=False)
        return

    # As in the 3D-Speaker worker. A system cuDNN 8 built for CUDA 11 would win
    # over the venv's own and abort on libcublasLt.so.11, so the venv's go first.
    site = os.path.dirname(importlib.util.find_spec("torch").submodule_search_locations[0])
    libs = os.pathsep.join(d for d in (os.path.join(site, *k) for k in
                           (("torch", "lib"), ("nvidia", "cudnn", "lib"), ("nvidia", "cublas", "lib")))
                           if os.path.isdir(d))
    if not os.environ.get("LD_LIBRARY_PATH", "").startswith(libs):
        env = dict(os.environ, LD_LIBRARY_PATH=libs + os.pathsep + os.environ.get("LD_LIBRARY_PATH", ""))
        os.execve(sys.executable, [sys.executable, *sys.argv], env)

    import wespeaker
    from huggingface_hub import hf_hub_download

    # WeSpeaker's own "english" download reads a ModelScope listing that is now
    # empty. The same model is on Hugging Face, pinned here by revision, and
    # load_model wants it as avg_model.pt and config.yaml in one folder.
    d = Path(__file__).parent / "model"
    d.mkdir(exist_ok=True)
    stem = params["file"]
    for src, dst in ((f"{stem}.pt", "avg_model.pt"), (f"{stem}.yaml", "config.yaml")):
        f = hf_hub_download(params["model"], src, revision=params["revision"])
        (d / dst).unlink(missing_ok=True)
        (d / dst).symlink_to(f)
    model = wespeaker.load_model(str(d))
    model.set_device(params.get("device", "cuda"))
    # Speaker() turns on cudnn.benchmark, which picks convolution algorithms by
    # timing, so the embeddings differ in the last bits from run to run and
    # UMAP can move a cluster boundary. Fixed algorithms make a run repeat.
    import torch
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    for line in Path(args.manifest).read_text().splitlines():
        rec, audio = line.split("\t")
        try:
            segs = model.diarize(audio, rec)
            lines = [f"SPEAKER {rec} 1 {float(s):.3f} {float(e) - float(s):.3f} <NA> <NA> spk{k} <NA> <NA>\n"
                     for _, s, e, k in segs]
            (Path(args.out) / f"{rec}.rttm").write_text("".join(lines))
        except Exception as e:  # one bad meeting must not end the cell
            print(f"[wespeaker] {rec} failed: {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
