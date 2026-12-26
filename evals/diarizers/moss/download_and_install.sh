#!/usr/bin/env bash
# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

# One-shot environment for the MOSS-Transcribe-Diarize recipe, in its own interpreter.
#
# It writes requirements.lock beside this file, the versions the row ran with.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

# The maker's package has no release, so it is installed at the commit read on
# 25 December 2026.
MOSS_COMMIT=79c675f0670cc2f824bcbcdd98263704f40f1f7e

uv venv --python 3.12 venv
uv pip install --python venv/bin/python --torch-backend=cu128 \
  "moss-transcribe-diarize[torch-runtime] @ git+https://github.com/OpenMOSS/MOSS-Transcribe-Diarize@$MOSS_COMMIT"
uv pip freeze --python venv/bin/python > requirements.lock
