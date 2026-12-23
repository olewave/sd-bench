# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

"""Commercial diarization endpoints over plain HTTPS, with no vendor SDK.

Three rules carry over from FA-Bench's commercial rows.

A CALL COSTS MONEY, SO NOTHING IS CALLED TWICE. Every response is cached under
the recipe's ``cache/``, keyed by the SHA-256 of the audio bytes plus the model
and every request option that can change the answer. A rescore, a restart after
a crash and a change to ``max_gap_s`` all hit the cache and cost nothing.
Change the model or an option and the key changes, so the cache can never
serve a stale configuration.

A KEY IS A SECRET AND THIS REPOSITORY IS PUBLIC. Credentials come from the
environment only, under the names ``.sdbench.env.example`` lists. Nothing reads
a key out of a tracked config, even if one is written there.

``max_calls`` CAPS A RECIPE WHILE A KEY IS BEING TRIED. ``max_calls: 0`` allows
no call at all, so a cached cell replays with no risk of a bill.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from sdbench.diarizers.base import DiarizerAdapter, DiarizerError, DiarizerOutput, turns_from_words
from sdbench.schema import Turn

#: Worth another try. 408 request timeout, 429 rate limit, 5xx server side.
RETRY_STATUS = frozenset({408, 429, 500, 502, 503, 504})


def post(url: str, data: bytes, headers: dict[str, str], timeout_s: float, retries: int) -> dict:
    """One POST, JSON back, with a wait that doubles on the retryable statuses.

    A 400 or a 401 is never retried. Retrying those burns money for nothing.
    """
    # ponytail: bare retry, no Retry-After, no jitter, no per-call latency. Port
    # fabench/timestamp_asrs/cloud/http.py when a second vendor lands or the
    # board reports latency.
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout_s) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code not in RETRY_STATUS or attempt == retries:
                raise DiarizerError(f"HTTP {e.code}: {e.read()[:300]!r}") from e
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == retries:
                raise DiarizerError(f"{type(e).__name__}: {e}") from e
        time.sleep(min(60, 2 ** attempt))
    raise DiarizerError("no attempt made")


class CloudDiarizer(DiarizerAdapter):
    """Cache, spend cap and credentials, shared by every endpoint."""

    #: environment variables that may hold the key, first one set wins
    key_envs: tuple[str, ...] = ()

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self._calls = 0

    def key(self) -> str:
        names = (self.params["key_env"],) if self.params.get("key_env") else self.key_envs
        for name in names:
            if os.environ.get(name):
                return os.environ[name]
        raise DiarizerError(f"no credential. Set {' or '.join(names)} in .sdbench.env, "
                            "which is gitignored")

    def options(self) -> dict:
        """Every request option that can change the answer. It is the cache key with the audio."""
        raise NotImplementedError

    def request(self, audio: bytes, options: dict) -> dict:
        """One paid call. The vendor's JSON, as returned."""
        raise NotImplementedError

    def turns(self, response: dict) -> list[Turn]:
        raise NotImplementedError

    def words(self, response: dict) -> list[Turn]:
        """The words with their speakers, if the endpoint returns them."""
        return []

    def diarize(self, audio_path: str) -> DiarizerOutput:
        with open(audio_path, "rb") as f:
            audio = f.read()
        options = self.options()
        h = hashlib.sha256(audio)
        h.update(json.dumps(options, sort_keys=True).encode())
        digest = h.hexdigest()
        cached = self.recipe_dir / "cache" / f"{digest}.json"
        if self.params.get("cache", True) and cached.exists():
            response = json.loads(cached.read_text())
        else:
            cap = self.params.get("max_calls")
            if cap is not None and self._calls >= cap:
                raise DiarizerError(f"max_calls: {cap} reached, no call made")
            self._calls += 1
            response = self.request(audio, options)
            cached.parent.mkdir(parents=True, exist_ok=True)
            tmp = cached.with_name(f".{cached.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(response))
            os.replace(tmp, cached)  # a paid answer is never left half written
        return DiarizerOutput(self.turns(response), {"cache_key": digest}, self.words(response))


class Deepgram(CloudDiarizer):
    """Deepgram's pre-recorded endpoint with ``diarize=true``.

    It returns words, each with a speaker number, and no turns of its own.
    ``max_gap_s`` joins them. It is outside the cache key, because it is applied
    after the vendor answered.
    """

    key_envs = ("DEEPGRAM_STT_API_KEY", "DEEPGRAM_API_KEY")

    def options(self) -> dict:
        p = self.params
        return {"model": p.get("model", "nova-3"), "language": p.get("language", "en"),
                "diarize": "true", "punctuate": "false", "smart_format": "false"}

    def request(self, audio: bytes, options: dict) -> dict:
        query = dict(options)
        if self.params.get("data_opt_out", True):
            # The vendor is asked not to keep the audio or train on it. It does
            # not change the answer, so it stays outside the cache key.
            query["mip_opt_out"] = "true"
        return post("https://api.deepgram.com/v1/listen?" + urllib.parse.urlencode(query), audio,
                    {"Authorization": f"Token {self.key()}", "Content-Type": "audio/wav"},
                    timeout_s=self.params.get("timeout_s", 900),
                    retries=self.params.get("retries", 5))

    def words(self, response: dict) -> list[Turn]:
        words = response["results"]["channels"][0]["alternatives"][0].get("words", [])
        return [Turn(f"spk{w['speaker']}", w["start"], w["end"], w["word"])
                for w in words if "speaker" in w]

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.25))
