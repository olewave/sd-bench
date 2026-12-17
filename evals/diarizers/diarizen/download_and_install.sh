#!/usr/bin/env bash
# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

# One-shot environment for the DiariZen recipe, after the install steps of its
# README, with uv in place of conda. The code is pinned to the commit in config.yaml.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
COMMIT=844f5555b0a98acd0931511fc641a8c5b8ba92c7

[ -d repo ] || git clone https://github.com/BUTSpeechFIT/DiariZen repo
git -C repo checkout "$COMMIT"
git -C repo submodule update --init --recursive

uv venv --python 3.10 venv
PY=venv/bin/python
uv pip install --python $PY torch==2.1.1 torchvision==0.16.1 torchaudio==2.1.1 \
  --index-url https://download.pytorch.org/whl/cu121
uv pip install --python $PY -r repo/requirements.txt
uv pip install --python $PY -e repo
uv pip install --python $PY -e "repo/pyannote-audio[dev,testing]" -c repo/constraints.txt
uv pip install --python $PY huggingface_hub
# The two editable installs are written relative to this folder, not as this machine's path.
uv pip freeze --python $PY | sed "s#file://$PWD/#./#" > requirements.lock
