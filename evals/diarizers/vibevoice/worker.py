# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""Runs inside evals/diarizers/vibevoice/venv, never in SD-Bench's own process.

The worker contract is in sdbench/diarizers/subprocess_diarizer.py. The calls are
those of the maker's demo/vibevoice_asr_inference_from_file.py. The model is handed
the audio and nothing else, no hotwords and no speaker count (board rule 4).

    venv/bin/python worker.py --check      reads a small made-up output, no GPU
"""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

# The model writes sounds as whole bracketed tags, [Silence], [Music], [Human Sounds].
TAG = re.compile(r"\[[^\[\]]*\]")


def records(text: str) -> list[dict]:
    """The JSON records the model wrote, in order, up to the first one that is cut off."""
    out, decoder, at = [], json.JSONDecoder(), text.find("{")
    while at != -1:
        try:
            rec, end = decoder.raw_decode(text, at)
        except json.JSONDecodeError:
            break
        out.append(rec)
        at = text.find("{", end)
    return out


def to_rttm(rec: str, segments: list[dict]) -> str:
    """One SPEAKER line per segment, its words spread evenly. A segment with no speaker is a sound."""
    lines = []
    for s in segments:
        speaker = s.get("Speaker ID", s.get("Speaker"))
        if speaker is None:
            continue
        start = float(s.get("Start time", s.get("Start")))
        dur = float(s.get("End time", s.get("End"))) - start
        if dur <= 0:
            continue
        lines.append(f"SPEAKER {rec} 1 {start:.3f} {dur:.3f} <NA> <NA> {speaker} <NA> <NA>\n")
        words = TAG.sub(" ", s.get("Content") or "").split()
        for i, w in enumerate(words):
            step = dur / len(words)
            lines.append(f"LEXEME {rec} 1 {start + i * step:.3f} {step:.3f} {w} lex {speaker} <NA> <NA>\n")
    return "".join(lines)


def check() -> None:
    text = ('assistant\n[{"Start":0,"End":1.0,"Content":"[Silence]"},'
            '{"Start":1.0,"End":3.0,"Speaker":0,"Content":"Hi } there. [Music]"},{"Start":3.0,"En')
    got = to_rttm("m", records(text)).splitlines()
    assert got == ["SPEAKER m 1 1.000 2.000 <NA> <NA> 0 <NA> <NA>",
                   "LEXEME m 1 1.000 0.667 Hi lex 0 <NA> <NA>",
                   "LEXEME m 1 1.667 0.667 } lex 0 <NA> <NA>",
                   "LEXEME m 1 2.333 0.667 there. lex 0 <NA> <NA>"], got


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--params", default="{}")
    args = ap.parse_args()
    params = json.loads(args.params)

    import torch
    from huggingface_hub import snapshot_download
    from vibevoice.modular.modeling_vibevoice_asr import VibeVoiceASRForConditionalGeneration
    from vibevoice.processor.vibevoice_asr_processor import VibeVoiceASRProcessor

    path = snapshot_download(params["model"], revision=params["revision"])
    tokenizer = snapshot_download(params["tokenizer"], revision=params["tokenizer_revision"],
                                  allow_patterns=["*.json", "*.txt"])
    processor = VibeVoiceASRProcessor.from_pretrained(path, language_model_pretrained_name=tokenizer)
    model = VibeVoiceASRForConditionalGeneration.from_pretrained(
        path, dtype=torch.bfloat16, attn_implementation="sdpa").to("cuda").eval()
    raw_dir = os.environ.get("SDBENCH_RAW_DIR")  # keeps the model's own text, so a rescore needs no rerun
    eos = processor.tokenizer.eos_token_id

    def transcribe(batch: list[tuple[str, str]]) -> None:
        # The encoder adds random noise to the speech latents, so the seed is fixed.
        torch.manual_seed(params["seed"])
        inputs = processor(audio=[a for _, a in batch], sampling_rate=None, return_tensors="pt",
                           padding=True, add_generation_prompt=True)
        inputs = {k: v.to("cuda") if isinstance(v, torch.Tensor) else v for k, v in inputs.items()}
        t0 = time.time()
        with torch.no_grad():
            ids = model.generate(**inputs, max_new_tokens=params["max_new_tokens"], do_sample=False,
                                 pad_token_id=processor.pad_id, eos_token_id=eos)
        for (rec, audio), row in zip(batch, ids[:, inputs["input_ids"].shape[1]:].tolist()):
            finished = eos in row
            row = row[:row.index(eos)] if finished else row
            text = processor.decode(row, skip_special_tokens=True)
            if raw_dir:
                Path(raw_dir).mkdir(parents=True, exist_ok=True)
                # Named after the meeting and the audio, so no two answers share a file.
                (Path(raw_dir) / f"{rec}.{Path(audio).stem}.json").write_text(json.dumps(
                    {"tokens": len(row), "finished": finished, "text": text}, ensure_ascii=False))
            segments = records(text)
            print(f"[vibevoice] {rec} {len(row)} tokens, finished={finished}, {len(segments)} segments, "
                  f"batch took {time.time() - t0:.0f} s", flush=True)
            (Path(args.out) / f"{rec}.rttm").write_text(to_rttm(rec, segments))

    items = [tuple(line.split("\t")) for line in Path(args.manifest).read_text().splitlines()]
    n = params["batch_size"]
    for i in range(0, len(items), n):
        batch = items[i:i + n]
        try:
            transcribe(batch)
        except Exception as e:  # one bad meeting must not end the cell, nor its batch
            print(f"[vibevoice] {[r for r, _ in batch]} failed: {type(e).__name__}: {e}", flush=True)
            torch.cuda.empty_cache()
            for item in batch if len(batch) > 1 else []:
                try:
                    transcribe([item])
                except Exception as e:
                    print(f"[vibevoice] {item[0]} failed: {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    check() if sys.argv[1:] == ["--check"] else main()
