# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""Runs inside evals/diarizers/moss/venv, never in SD-Bench's own process.

The worker contract is in sdbench/diarizers/subprocess_diarizer.py. The model is
handed the audio and its maker's default prompt, and nothing else (board rule 4).

Set SDBENCH_RAW_DIR to keep the model's own text for each recording.
"""

import argparse
import json
import os
import re
import time
from pathlib import Path

# An acoustic event the model writes inside the text, as in [laughter]. Not a word.
EVENT = re.compile(r"\[[^\[\]]*\]")


def rttm(rec: str, segments) -> str:
    """The model's segments as turns, with each segment's words spread evenly over it."""
    lines = []
    for start, end, speaker, text in segments:
        lines.append(f"SPEAKER {rec} 1 {start:.3f} {end - start:.3f} <NA> <NA> {speaker} <NA> <NA>\n")
        words = EVENT.sub(" ", text).split()
        step = (end - start) / max(len(words), 1)
        lines += [f"LEXEME {rec} 1 {start + i * step:.3f} {step:.3f} {w} lex {speaker} <NA> <NA>\n"
                  for i, w in enumerate(words)]
    return "".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--params", default="{}")
    args = ap.parse_args()
    params = json.loads(args.params)

    import torch
    from moss_transcribe_diarize import parse_transcript
    from moss_transcribe_diarize.inference_utils import (
        build_transcription_messages,
        generate_transcription,
    )
    from transformers import AutoModelForCausalLM, AutoProcessor

    pin = {"revision": params["revision"], "trust_remote_code": True}
    device, dtype = torch.device("cuda:0"), torch.bfloat16
    model = AutoModelForCausalLM.from_pretrained(
        params["model"], dtype="auto", attn_implementation=params["attn_implementation"], **pin,
    ).to(dtype=dtype).to(device).eval()
    processor = AutoProcessor.from_pretrained(params["model"], **pin)

    raw_dir = os.environ.get("SDBENCH_RAW_DIR")
    for line in Path(args.manifest).read_text().splitlines():
        rec, audio = line.split("\t")
        try:
            t0 = time.time()
            result = generate_transcription(
                model, processor, build_transcription_messages(audio),
                max_new_tokens=params["max_new_tokens"], do_sample=False, device=device, dtype=dtype)
            result["elapsed_s"] = round(time.time() - t0, 1)
            if raw_dir:
                Path(raw_dir).mkdir(parents=True, exist_ok=True)
                (Path(raw_dir) / f"{Path(audio).stem}.json").write_text(json.dumps(result, ensure_ascii=False))
            if result["generated_tokens"] >= params["max_new_tokens"]:
                print(f"[moss] {rec} stopped at the token limit, its end is missing", flush=True)
            segments = [(s.start, s.end, s.speaker, s.text) for s in parse_transcript(result["text"])]
            (Path(args.out) / f"{rec}.rttm").write_text(rttm(rec, segments))
            print(f"[moss] {rec} {result['generated_tokens']} tokens, {len(segments)} segments, "
                  f"last end {max((s[1] for s in segments), default=0):.1f} s, took {result['elapsed_s']} s", flush=True)
        except Exception as e:  # one bad meeting must not end the cell
            print(f"[moss] {rec} failed: {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
