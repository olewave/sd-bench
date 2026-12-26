# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""Runs inside evals/diarizers/fun_asr/venv, never in SD-Bench's own process.

The worker contract is in sdbench/diarizers/subprocess_diarizer.py. The pipeline is
handed the audio path and nothing else. No preset_spk_num and no hotwords (board
rule 4). Set RAW_DIR to keep the pipeline's answer for each meeting as JSON.
"""

import argparse
import json
import os
from pathlib import Path


def words_of(text: str, tokens: list, start: float, end: float) -> tuple[list, bool]:
    """``[(word, start, end)]`` of one piece, and whether the times are the model's own."""
    words = []
    for t in tokens:
        tok, spoken = t["token"], any(c.isalnum() for c in t["token"])
        if not words or tok[:1].isspace():
            words.append(["", t["start_time"], t["end_time"]])
        words[-1][0] += tok.strip()
        if spoken:  # a punctuation mark's time isn't speech
            words[-1][2] = t["end_time"]
    words = [w for w in words if w[0]]
    if [w[0] for w in words] == text.split():
        return words, True
    spread = text.split()
    step = (end - start) / max(len(spread), 1)
    return [[w, start + i * step, start + (i + 1) * step] for i, w in enumerate(spread)], False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--params", default="{}")
    args = ap.parse_args()
    p = json.loads(args.params)

    from funasr import AutoModel
    from huggingface_hub import snapshot_download

    local = lambda name, rev: snapshot_download(p[name], revision=p[rev])
    model = AutoModel(model=local("model", "revision"),
                      vad_model=local("vad_model", "vad_revision"),
                      vad_kwargs={"max_single_segment_time": p["max_single_segment_time"]},
                      spk_model=local("spk_model", "spk_revision"),
                      device=p["device"], hub="hf", disable_update=True, disable_pbar=True)

    raw = os.environ.get("RAW_DIR")
    for line in Path(args.manifest).read_text().splitlines():
        rec, audio = line.split("\t")
        try:
            res = model.generate(input=[audio], cache={}, batch_size=1, language=p["language"], itn=True,
                                 llm_kwargs={"do_sample": False})[0]
            res = {k: v for k, v in res.items() if k in ("text", "ctc_text", "timestamps", "sentence_info")}
            pieces, tokens = res.get("sentence_info", []), res.get("timestamps", [])
            if sum(len(s["timestamp"]) for s in pieces) != len(tokens):
                raise ValueError("the pieces and the tokens don't match")
            lines, at, spread = [], 0, 0
            for s in pieces:  # the tokens come in the order of the pieces
                n = len(s["timestamp"])
                start, end = s["start"] / 1000, s["end"] / 1000
                words, timed = words_of(s["text"], tokens[at:at + n], start, end)
                at, spread = at + n, spread + (not timed)
                lines.append(f"SPEAKER {rec} 1 {start:.3f} {end - start:.3f} <NA> <NA> spk{s['spk']} <NA> <NA>\n")
                lines += [f"LEXEME {rec} 1 {a:.3f} {b - a:.3f} {w} lex spk{s['spk']} <NA> <NA>\n" for w, a, b in words]
            if raw:
                Path(raw).mkdir(parents=True, exist_ok=True)
                (Path(raw) / f"{rec}.json").write_text(json.dumps(res, ensure_ascii=False))
            (Path(args.out) / f"{rec}.rttm").write_text("".join(lines))
            print(f"[fun_asr] {rec} {len(pieces)} pieces, {spread} with spread word times", flush=True)
        except Exception as e:  # one bad meeting must not end the cell
            print(f"[fun_asr] {rec} failed: {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
