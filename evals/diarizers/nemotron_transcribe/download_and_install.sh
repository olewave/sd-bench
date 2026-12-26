#!/usr/bin/env bash
# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

# One-shot environment for the Nemotron 3.5 Transcribe recipe, in its own interpreter.
# The steps are the model card's, vLLM from NeMo Speech's own lock file.
# Needs about 15 GB for the venv and 67 GB for the weights. Set VENV_DIR and
# NEMO_DIR to keep the venv and the NeMo source on a disk with room.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
HERE="$PWD"

# The card asks for vLLM 0.32.0 and the NeMo Speech main branch. Main moved to vLLM
# 0.33.0 on 23 November 2026, so this is the last commit that locks 0.32.0.
NEMO_COMMIT=51233d8afac5709a27defb7eacf4f385f0ee40da
NEMO_DIR="${NEMO_DIR:-$HERE/nemo-speech}"
VENV_DIR="${VENV_DIR:-$HERE/venv}"

[ -d "$NEMO_DIR" ] || git clone --filter=blob:none https://github.com/NVIDIA-NeMo/Speech.git "$NEMO_DIR"
git -C "$NEMO_DIR" checkout -q "$NEMO_COMMIT"

uv venv --clear --python 3.13 "$VENV_DIR"
[ "$VENV_DIR" = "$HERE/venv" ] || ln -sfn "$VENV_DIR" "$HERE/venv"
cd "$NEMO_DIR"
UV_PROJECT_ENVIRONMENT="$VENV_DIR" uv sync --extra asr --extra vllm --locked --no-install-project
uv pip install --python "$VENV_DIR/bin/python" --no-deps -e .
uv pip install --python "$VENV_DIR/bin/python" --no-deps av==19.0.2 opencv-python-headless==5.0.0.93
# The editable NeMo is recorded as its commit, not as a path on this machine.
uv pip freeze --python "$VENV_DIR/bin/python" |
  sed "s|^-e file://.*|nemo-toolkit @ git+https://github.com/NVIDIA-NeMo/Speech@$NEMO_COMMIT|" > "$HERE/requirements.lock"
