# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""Runs inside evals/diarizers/pandemonium/venv, never in SD-Bench's own process.

The worker contract is in sdbench/diarizers/subprocess_diarizer.py. The pipeline is
handed the audio and nothing else, and it finds the speakers itself (board rule 4).
Set RAW_DIR to keep the words and the diarizer's output of each meeting as JSON.
"""

import argparse
import functools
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
    os.environ["DIARIZATION_MODEL"] = params["diarizer"]
    os.environ["PANDEMONIUM_REPO"] = params["model"]

    import librosa
    import torch
    from huggingface_hub import hf_hub_download, model_info

    # ponytail: the same check as the nemotron recipe. NeMo downloads the newest files.
    live = model_info(params["diarizer"]).sha
    if live != params["diarizer_revision"]:
        raise SystemExit(f"{params['diarizer']} is at {live}, the recipe pins {params['diarizer_revision']}")

    sys.path.insert(0, str(Path(__file__).resolve().parent / "repo" / "demo"))
    import pandemonium.model

    pandemonium.model.hf_hub_download = functools.partial(hf_hub_download, revision=params["revision"])
    from pipeline import DemoPipeline, utterances

    pipe = DemoPipeline()
    raw = os.environ.get("RAW_DIR")
    for line in Path(args.manifest).read_text().splitlines():
        rec, path = line.split("\t")
        try:
            audio, _ = librosa.load(path, sr=16000, mono=True)
            diar = pipe.diarize(audio)
            words = pipe.transcribe(audio, diar)
            turns = utterances(words)
            if raw:
                Path(raw).mkdir(parents=True, exist_ok=True)
                (Path(raw) / f"{rec}.json").write_text(json.dumps({
                    "audio_seconds": len(audio) / 16000, "diarizer_segments": diar.segments, "utterances": turns,
                    "words": [[(w.text, w.start, w.end) for w in row] for row in words]}))
            lines = [f"SPEAKER {rec} 1 {t['start']:.3f} {t['end'] - t['start']:.3f} <NA> <NA> "
                     f"speaker_{t['speaker']} <NA> <NA>\n" for t in turns]
            lines += [f"LEXEME {rec} 1 {w.start:.3f} {w.end - w.start:.3f} {w.text} lex speaker_{s} <NA> <NA>\n"
                      for s, row in enumerate(words) for w in row]
            (Path(args.out) / f"{rec}.rttm").write_text("".join(lines))
        except Exception as e:  # one bad meeting must not end the cell
            print(f"[pandemonium] {rec} failed: {type(e).__name__}: {e}", flush=True)
            torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
