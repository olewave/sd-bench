#!/usr/bin/env bash
# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

# One-shot environment for the 3D-Speaker recipe, after the speaker-diarization
# README of its repository. The code is pinned to the commit in config.yaml.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
COMMIT=065629c313eaf1a01c65c640c46d77e61e9607b4

[ -d repo ] || git clone https://github.com/modelscope/3D-Speaker repo
git -C repo checkout "$COMMIT"

uv venv --clear --python 3.10 venv
PY=venv/bin/python
uv pip install --python $PY torch==2.2.2 torchaudio==2.2.2 --index-url https://download.pytorch.org/whl/cu121
# Its infer_diarization.py calls pyannote with use_auth_token, which pyannote 4 renamed, and Inference needs receptive_field, new in 3.3.
uv pip install --python $PY -r repo/egs/3dspeaker/speaker-diarization/requirements.txt "pyannote.audio==3.3.2" "numpy<1.24" \
  "transformers<4.46" torch==2.2.2 torchaudio==2.2.2 --extra-index-url https://download.pytorch.org/whl/cu121 \
  --index-strategy unsafe-best-match
uv pip freeze --python $PY > requirements.lock
