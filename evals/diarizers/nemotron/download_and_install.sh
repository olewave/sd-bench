#!/usr/bin/env bash
# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

# One-shot environment for the Nemotron 3 Diarization recipe, in its own interpreter.
# The model card asks for Python 3.12 or later.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

# The card says pip install nemo-toolkit, but its newest release, 3.0.0 of August
# 2026, has no rope attention in TransformerEncoder, so the November model fails
# to load. NeMo is installed from its source at the commit read on 10 December 2026.
NEMO_COMMIT=dff4ec85a0bc99956448da1c2978077fe6999ee1

uv venv --clear --python 3.12 venv
uv pip install --python venv/bin/python Cython packaging
uv pip install --python venv/bin/python \
  "nemo-toolkit[asr] @ git+https://github.com/NVIDIA-NeMo/Speech@$NEMO_COMMIT" huggingface_hub
uv pip freeze --python venv/bin/python > requirements.lock
