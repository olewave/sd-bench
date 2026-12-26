# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""Runs inside evals/diarizers/nemotron_transcribe/venv, never in SD-Bench's own process.

The worker contract is in sdbench/diarizers/subprocess_diarizer.py. The model is
handed the audio and nothing else, and it finds the speakers itself (board rule 4).
"""

import argparse
import base64
import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


def loops(text: str) -> bool:
    """The card's test for a generation loop, a block of up to 4096 characters 20 times in a row.

    Used to warn, never to edit a transcript. The card's regular expression finds the
    same loops but takes up to a minute on a clean one-hour transcript.
    """
    import numpy as np

    chars = np.frombuffer(text.encode("utf-32-le"), np.uint32)
    for p in range(1, min(4096, len(chars) // 20) + 1):
        breaks = np.flatnonzero(chars[p:] != chars[:-p])
        if np.diff(np.r_[-1, breaks, len(chars) - p]).max() - 1 >= 19 * p:
            return True
    return False


def rttm(rec: str, align: dict) -> str:
    """The response's ctc_timestamps as SPEAKER and LEXEME lines."""
    column = align["speaker_tag_to_diarization_speaker"]
    lines = [f"SPEAKER {rec} 1 {s['start']:.3f} {s['end'] - s['start']:.3f} <NA> <NA> spk{s['speaker']} <NA> <NA>\n"
             for s in align["diarization"]]
    for w in align["words"]:
        if re.fullmatch(r"<[^<>\s]+>", w["word"]):  # an event tag, not a word
            continue
        # A tag that matches no diarization speaker keeps a label of its own.
        col = column.get(w["speaker"])
        speaker = f"tag{w['speaker']}" if col is None else f"spk{col}"
        lines.append(f"LEXEME {rec} 1 {w['start']:.3f} {w['end'] - w['start']:.3f} {w['word']} lex {speaker} <NA> <NA>\n")
    return "".join(lines)


def start_server(params: dict, log) -> tuple[subprocess.Popen, str]:
    from huggingface_hub import snapshot_download

    weights = snapshot_download(params["model"], revision=params["revision"])
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "VLLM_PLUGINS": "nemo_speechlm", "VLLM_MAX_AUDIO_DECODE_DURATION_S": "3600",
           "VLLM_MAX_AUDIO_CLIP_FILESIZE_MB": "180", "VLLM_USE_V2_MODEL_RUNNER": "0",
           "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}"}
    server = subprocess.Popen([str(Path(sys.executable).parent / "vllm"), "serve", weights,
                               "--served-model-name", params["model"], "--host", "127.0.0.1",
                               "--port", str(port), *params["server_args"]],
                              env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    url = f"http://127.0.0.1:{port}"
    for _ in range(1080):  # 90 minutes, a slow disk alone can take 30
        if server.poll() is not None:
            raise SystemExit(f"the vLLM server exited {server.returncode}, see {log.name}")
        try:
            urllib.request.urlopen(f"{url}/health", timeout=5)
            return server, url
        except OSError:
            time.sleep(5)
    stop(server)
    raise SystemExit(f"the vLLM server did not start in 90 minutes, see {log.name}")


def stop(server: subprocess.Popen) -> None:
    """Stops the server and the engine processes it started, which share its session."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(server.pid, sig)
        except ProcessLookupError:
            return
        try:
            server.wait(60)
        except subprocess.TimeoutExpired:
            pass


def ask(url: str, params: dict, audio: str) -> dict:
    data = base64.b64encode(Path(audio).read_bytes()).decode()
    body = {"model": params["model"], "temperature": 0, "top_p": 1.0, "seed": 0,
            # No max_tokens. The card says to leave it out for long recordings.
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": params["prompt"]},
                {"type": "audio_url", "audio_url": {"url": f"data:audio/wav;base64,{data}"}}]}],
            "chat_template_kwargs": {"enable_thinking": False},
            "skip_special_tokens": False, "spaces_between_special_tokens": False,
            "mm_processor_kwargs": {"capture_ctc_timestamps": True}}
    req = urllib.request.Request(f"{url}/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=3600))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read()[:500]!r}") from None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--params", default="{}")
    args = ap.parse_args()
    params = json.loads(args.params)
    raw = Path(os.environ.get("SDBENCH_RAW_DIR") or tempfile.mkdtemp(prefix="sdbench-raw-"))
    raw.mkdir(parents=True, exist_ok=True)

    with open(raw / "server.log", "a") as log:
        server, url = start_server(params, log)
        try:
            for line in Path(args.manifest).read_text().splitlines():
                rec, audio = line.split("\t")
                try:
                    t0 = time.time()
                    reply = ask(url, params, audio)
                    took = time.time() - t0
                    # Named after the audio, so the two microphones never share a file.
                    (raw / f"{Path(audio).stem}.json").write_text(json.dumps(reply))
                    align, choice = reply["ctc_timestamps"], reply["choices"][0]
                    text = choice["message"]["content"] or ""
                    for bad, why in ((align["error"], f"no word times, {align['error']}"),
                                     (choice["finish_reason"] != "stop", f"ended on {choice['finish_reason']}"),
                                     (loops(text), "a generation loop")):
                        if bad:
                            print(f"[nemotron_transcribe] WARNING {rec}: {why}", flush=True)
                    print(f"[nemotron_transcribe] {rec} {took:.0f} s, {len(align['words'])} words, "
                          f"{reply['usage']['completion_tokens']} tokens", flush=True)
                    (Path(args.out) / f"{rec}.rttm").write_text(rttm(rec, align))
                except Exception as e:  # one bad meeting must not end the cell
                    print(f"[nemotron_transcribe] {rec} failed: {type(e).__name__}: {e}", flush=True)
        finally:
            stop(server)


if __name__ == "__main__":
    main()
