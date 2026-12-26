#!/usr/bin/env bash
# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

# One-shot environment for the Fun-ASR-Nano recipe, in its own interpreter.
# FunASR carries the model's code (funasr/models/fun_asr_nano), so nothing is
# loaded from the model repository but weights and configuration.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

[ -e venv/bin/python ] || uv venv --python 3.12 venv
uv pip install --python venv/bin/python funasr==1.4.30 torch==2.14.1 torchaudio openai-whisper zhconv
uv pip freeze --python venv/bin/python > requirements.lock
