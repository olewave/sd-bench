# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

"""Diarizer registry. Maps the ``adapter`` a recipe names to its class."""

from __future__ import annotations

import importlib
from pathlib import Path

from sdbench.diarizers.base import DiarizerAdapter

_REGISTRY = {
    # OPEN MODELS. One generic adapter serves every one of them. It runs the
    # worker.py beside the recipe inside the recipe's own venv, so adding an
    # open model is a folder under evals/diarizers/ and no line here.
    "subprocess": "sdbench.diarizers.subprocess_diarizer:SubprocessDiarizer",
    # COMMERCIAL ENDPOINTS. Plain HTTPS, no vendor SDK and no venv. Each recipe
    # declares `access: commercial`, because the model behind an endpoint can
    # change without a version, and its row records what the service returned
    # on the date of the run.
    "deepgram": "sdbench.diarizers.cloud:Deepgram",
    "gemini": "sdbench.diarizers.cloud:Gemini",
    "mai_transcribe": "sdbench.diarizers.cloud:MaiTranscribe",
    "elevenlabs": "sdbench.diarizers.cloud:ElevenLabs",
    "speechmatics": "sdbench.diarizers.cloud:Speechmatics",
    "assemblyai": "sdbench.diarizers.cloud:AssemblyAI",
    "azure_speech": "sdbench.diarizers.cloud:AzureSpeech",
    "aws_transcribe": "sdbench.diarizers.cloud:AwsTranscribe",
    "zoom_scribe": "sdbench.diarizers.cloud:ZoomScribe",
    "voxtral": "sdbench.diarizers.cloud:Voxtral",
    "grok": "sdbench.diarizers.cloud:Grok",
    "soniox": "sdbench.diarizers.cloud:Soniox",
    "gladia": "sdbench.diarizers.cloud:Gladia",
    "qwen_audio": "sdbench.diarizers.cloud:QwenAudio",
    "precision": "sdbench.diarizers.cloud:Precision",
    "rev_ai": "sdbench.diarizers.cloud:RevAI",
    "google_chirp": "sdbench.diarizers.cloud:GoogleChirp",
    "ibm": "sdbench.diarizers.cloud:IBMWatson",
}


def get_adapter(recipe: dict, recipe_dir: Path) -> DiarizerAdapter:
    """The adapter a recipe's config.yaml asks for."""
    key = recipe.get("adapter")
    if key not in _REGISTRY:
        raise KeyError(f"no adapter {key!r}; known: {sorted(_REGISTRY)}")
    module_path, cls_name = _REGISTRY[key].split(":")
    cls = getattr(importlib.import_module(module_path), cls_name)
    return cls(recipe["name"], recipe.get("params"), recipe_dir)
