#!/usr/bin/env bash
# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

# One-shot environment for the VibeVoice-ASR recipe, in its own interpreter. The
# model's code is Microsoft's own repository, at the commit read on 25 December 2026.
# ffmpeg has to be on the PATH, the maker's code reads audio with it.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

VIBEVOICE_COMMIT=16fb2cb1217c9934a886e1948ffb06120caa2df5

uv venv --python 3.12 venv
uv pip install --python venv/bin/python --torch-backend=cu128 \
  "vibevoice @ git+https://github.com/microsoft/VibeVoice@$VIBEVOICE_COMMIT" soundfile
uv pip freeze --python venv/bin/python > requirements.lock
