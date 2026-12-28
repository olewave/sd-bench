#!/usr/bin/env bash
# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

# One-shot environment for the Pandemonium recipe, in its own interpreter, after
# demo/requirements.txt of its repository. The web page's own packages, gradio and
# imageio-ffmpeg, are left out.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

# The inference code, demo/pipeline.py and demo/pandemonium, at the commit read
# on 25 December 2026.
COMMIT=1905ceb7fc0d6516278fcd30addba29bcaeb8083
# The NeMo commit the authors name. Nemotron 3 Diarization needs it.
NEMO_COMMIT=16b0ff2584c6355c53cbd6c28f0f431a76b24956

[ -d repo ] || git clone https://github.com/BUTSpeechFIT/Pandemonium repo
git -C repo checkout -q "$COMMIT"

[ -e venv/bin/python ] || uv venv --python 3.12 venv
uv pip install --python venv/bin/python Cython packaging
uv pip install --python venv/bin/python \
  "nemo_toolkit[asr] @ git+https://github.com/NVIDIA/NeMo.git@$NEMO_COMMIT" \
  torch==2.14.1 sentencepiece==0.2.2 librosa==1.0.0 soundfile==0.14.0 huggingface_hub==2.2.0
uv pip freeze --python venv/bin/python > requirements.lock
