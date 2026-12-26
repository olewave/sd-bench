#!/usr/bin/env bash
# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

# One-shot environment for the WeSpeaker recipe. The code is pinned to the
# commit in config.yaml, and installed with the requirements of its repository.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
COMMIT=9fecd6cb4f47475d01761d87c826298dff4ef18c

[ -d repo ] || git clone https://github.com/wenet-e2e/wespeaker repo
git -C repo checkout "$COMMIT"

uv venv --clear --python 3.10 venv
PY=venv/bin/python
uv pip install --python $PY torch==2.1.1 torchaudio==2.1.1 --index-url https://download.pytorch.org/whl/cu121
# The repository's own requirements, with torch held at the CUDA 12.1 build.
uv pip install --python $PY -r repo/requirements.txt "transformers<4.46" torch==2.1.1 torchaudio==2.1.1 \
  --extra-index-url https://download.pytorch.org/whl/cu121 --index-strategy unsafe-best-match
uv pip install --python $PY --no-deps -e repo
uv pip freeze --python $PY | sed "s#file://$PWD/#./#" > requirements.lock
