#!/usr/bin/env bash
# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

# One-shot environment for the pyannote recipe, in its own interpreter.
#
#   evals/diarizers/pyannote/download_and_install.sh
#
# It writes requirements.lock beside this file, the versions the row ran with.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

uv venv --python 3.12 venv
uv pip install --python venv/bin/python "pyannote.audio>=4,<5"
uv pip freeze --python venv/bin/python > requirements.lock

echo
echo "The model is gated. Accept its conditions at"
echo "  https://huggingface.co/pyannote/speaker-diarization-community-1"
echo "then put HF_TOKEN=<your token> in .sdbench.env."
