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

EACH PAID CALL'S TIME IS KEPT, as in FA-Bench. Beside each answer,
``cache/timing/<key>.json`` holds when the call started, its wall time, and how
much of that was retry backoff and the sleep between polls of a batch job. The
answer itself is the vendor's JSON as returned, untouched.
"""

from __future__ import annotations

import base64
import contextlib
import datetime
import hashlib
import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from sdbench.diarizers.base import DiarizerAdapter, DiarizerError, DiarizerOutput, turns_from_words
from sdbench.schema import Turn

#: Worth another try. 408 request timeout, 429 rate limit, 5xx server side.
RETRY_STATUS = frozenset({408, 429, 500, 502, 503, 504})

#: What one paid call did, reset before it and saved beside its answer.
# ponytail: one module-level dict, right while a recipe sends its meetings one at a time.
# Make it thread-local, as FA-Bench's is, if calls ever run in parallel within a process.
STATS: dict = {}


def bump(key: str, by: float = 1) -> None:
    STATS[key] = STATS.get(key, 0) + by


def post(url: str, data: bytes | None, headers: dict[str, str], timeout_s: float, retries: int,
         method: str = "POST") -> dict:
    """One request, POST unless told otherwise, JSON back, with a wait that doubles on the retryable statuses.

    A 400 or a 401 is never retried. Retrying those burns money for nothing.
    """
    # ponytail: bare retry, no Retry-After, no jitter. Port the rest of
    # fabench/timestamp_asrs/cloud/http.py if a vendor starts sending Retry-After.
    for attempt in range(retries + 1):
        bump("http_requests")
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=timeout_s) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code not in RETRY_STATUS or attempt == retries:
                raise DiarizerError(f"HTTP {e.code}: {e.read()[:300]!r}") from e
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == retries:
                raise DiarizerError(f"{type(e).__name__}: {e}") from e
        bump("retries")
        bump("backoff_s", min(60, 2 ** attempt))
        time.sleep(min(60, 2 ** attempt))
    raise DiarizerError("no attempt made")


def multipart(fields: dict[str, str], file_field: str, audio: bytes,
              content_type: str = "audio/wav") -> tuple[bytes, str]:
    """A multipart/form-data body with text fields and one audio file, and its Content-Type."""
    b = os.urandom(16).hex()
    head = "".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
                   for k, v in fields.items())
    head += (f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; filename="audio"\r\n'
             f"Content-Type: {content_type}\r\n\r\n")
    return head.encode() + audio + f"\r\n--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"


def wait(fetch, state, done: str, failed: tuple[str, ...], timeout_s: float, every_s: float = 10.0) -> dict:
    """Fetch a batch job until ``state(r)`` is ``done``. A failed state or the deadline raises."""
    deadline = time.monotonic() + timeout_s
    while True:
        r = fetch()
        s = state(r)
        if s == done:
            return r
        if s in failed:
            raise DiarizerError(f"job {s}: {json.dumps(r)[:300]}")
        if time.monotonic() > deadline:
            raise DiarizerError(f"job still {s!r} after {timeout_s} s")
        bump("polls")
        bump("poll_sleep_s", every_s)
        time.sleep(every_s)


def aws(params: dict, *args: str) -> dict:
    """One ``aws`` CLI call, JSON back. The CLI reads the AWS keys from the environment."""
    region = params.get("region") or os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
    if not region:
        raise DiarizerError("no region. Set AWS_REGION in .sdbench.env")
    bump("aws_cli_calls")
    r = subprocess.run(["aws", "--region", region, "--output", "json", *args], capture_output=True, text=True,
                       check=False)
    if r.returncode:
        raise DiarizerError(f"aws {args[0]} {args[1]}: {r.stderr.strip()[:300]}")
    out = r.stdout.strip()
    return {} if not out else json.loads(out) if out[0] in "{[" else {"text": out}


def spread(speaker, start: float, end: float, text: str) -> list[Turn]:
    """The words of a segment that has no word times, spaced evenly over it, so tcpWER can place them."""
    words = text.split()
    step = (end - start) / max(1, len(words))
    return [Turn(str(speaker), start + i * step, start + (i + 1) * step, w) for i, w in enumerate(words)]


@contextlib.contextmanager
def s3_link(params: dict, name: str, audio: bytes, expires_s: int = 3600):
    """A link to the WAV in the recipe's S3 bucket, for an API that reads audio from a URL. Deleted on the way out."""
    bucket = params.get("bucket") or os.environ.get("AWS_S3_BUCKET")
    if not bucket:
        raise DiarizerError("no bucket. Set AWS_S3_BUCKET in .sdbench.env")
    uri = f"s3://{bucket}/sdbench/{name}/{hashlib.sha256(audio).hexdigest()[:24]}.wav"
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        f.write(audio)
        f.flush()
        aws(params, "s3", "cp", "--only-show-errors", f.name, uri)
    try:
        yield aws(params, "s3", "presign", uri, "--expires-in", str(expires_s))["text"]
    finally:  # the audio is not left in the bucket
        with contextlib.suppress(DiarizerError):
            aws(params, "s3", "rm", "--only-show-errors", uri)


def flac(audio: bytes) -> bytes:
    """WAV to FLAC, lossless and about half the size, for endpoints with a size cap."""
    return subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-f", "flac", "pipe:1"],
                          input=audio, capture_output=True, check=True).stdout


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
            STATS.clear()
            started, t0 = datetime.datetime.now(datetime.UTC), time.monotonic()
            response = self.request(audio, options)
            timing = {"started_utc": started.isoformat(timespec="seconds"),
                      "wall_s": round(time.monotonic() - t0, 3), "audio_bytes": len(audio), **STATS}
            for path, body in ((cached, response), (cached.parent / "timing" / cached.name, timing)):
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
                tmp.write_text(json.dumps(body))
                os.replace(tmp, path)  # a paid answer is never left half written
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


class Gemini(CloudDiarizer):
    """Gemini Transcribe over the Interactions API, in verbatim mode with a speaker on each word.

    The audio goes inline. A request holds at most 100 MB, and an AMI meeting of 50
    minutes is 95 MB of WAV before base64, so it is sent as FLAC, lossless and about half
    the size. ffmpeg does the conversion, and the cache key is still the WAV's bytes.
    """

    key_envs = ("GEMINI_STT_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY")
    url = "https://generativelanguage.googleapis.com/v1beta/interactions"

    def options(self) -> dict:
        p = self.params
        return {"model": p.get("model", "gemini-transcribe-1"), "language": p.get("language", "en-US"),
                "mode": {"type": "verbatim", "diarization_mode": "speaker",
                         "timestamp_granularities": ["word"]}}

    def request(self, audio: bytes, options: dict) -> dict:
        flac = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-f", "flac", "pipe:1"],
                              input=audio, capture_output=True, check=True).stdout
        body = {"model": options["model"],
                "input": [{"type": "audio", "mime_type": "audio/flac",
                           "data": base64.b64encode(flac).decode()}],
                "generation_config": {"transcription_config": {
                    "mode": options["mode"], "language_codes": [options["language"]]}},
                "store": False}  # the interaction is not kept on Google's side
        headers = {"x-goog-api-key": self.key(), "Content-Type": "application/json"}
        timeout_s, retries = self.params.get("timeout_s", 1800), self.params.get("retries", 5)
        r = post(self.url, json.dumps(body).encode(), headers, timeout_s=timeout_s, retries=retries)
        deadline = time.monotonic() + timeout_s
        while r.get("status") in ("queued", "in_progress") and r.get("id"):
            if time.monotonic() > deadline:
                raise DiarizerError(f"still {r['status']} after {timeout_s} s")
            bump("polls")
            bump("poll_sleep_s", 5)
            time.sleep(5)
            r = post(f"{self.url}/{r['id']}", None, headers, timeout_s=timeout_s, retries=retries,
                     method="GET")
        if r.get("status") not in (None, "completed"):
            raise DiarizerError(f"status {r.get('status')!r}: {json.dumps(r)[:300]}")
        return r

    def words(self, response: dict) -> list[Turn]:
        out = []
        for step in response.get("steps") or []:
            for c in step.get("content") or []:
                for a in c.get("annotations") or []:
                    if a.get("type") == "word_info" and a.get("speaker") is not None \
                            and "start_offset" in a:
                        start = float(a["start_offset"].rstrip("s"))
                        end = float(a.get("end_offset", a["start_offset"]).rstrip("s"))
                        out.append(Turn(str(a["speaker"]), start, end, "".join(str(a.get("text", "")).split())))
        return out

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))


class MaiTranscribe(CloudDiarizer):
    """Microsoft AI's MAI-Transcribe on Azure Speech's fast transcription endpoint, with diarization on.

    The model is picked by ``enhancedMode`` and answers in one synchronous request. Speakers
    come on phrases, not on words, so each word takes its phrase's speaker. A request holds
    at most 2 hours and 250 MB, and an AMI meeting of 50 minutes is 95 MB of WAV.
    """

    key_envs = ("AZURE_SPEECH_STT_API_KEY", "AZURE_SPEECH_API_KEY", "AZURE_SPEECH_KEY")

    def options(self) -> dict:
        p = self.params
        o = {"model": p.get("model", "MAI-Transcribe-2.5"), "language": p.get("language", "en-US"),
             "api_version": p.get("api_version", "2025-10-15"),
             "transcribe_style": p.get("transcribe_style", "verbatim")}
        if p.get("max_speakers"):
            o["max_speakers"] = int(p["max_speakers"])
        return o

    def request(self, audio: bytes, options: dict) -> dict:
        ep = self.params.get("endpoint") or os.environ.get("AZURE_SPEECH_ENDPOINT", "")
        # The portal's endpoint comes with or without a scheme and a path. Only the host is kept.
        host = urllib.parse.urlsplit(ep if "://" in ep else "https://" + ep).netloc
        if not host:
            raise DiarizerError("no endpoint. Set AZURE_SPEECH_ENDPOINT to the Speech resource's host")
        diarization = {"enabled": True}
        if "max_speakers" in options:
            diarization["maxSpeakers"] = options["max_speakers"]
        definition = {"locales": [options["language"]], "diarization": diarization}
        if options.get("model"):
            definition["enhancedMode"] = {"enabled": True, "model": options["model"],
                                          "modelOptions": {"timestamps": "word",
                                                           "transcribeStyle": options["transcribe_style"]}}
        b = os.urandom(16).hex()
        body = (f'--{b}\r\nContent-Disposition: form-data; name="definition"\r\n'
                f'Content-Type: application/json\r\n\r\n{json.dumps(definition)}\r\n'
                f'--{b}\r\nContent-Disposition: form-data; name="audio"; filename="audio.wav"\r\n'
                f'Content-Type: audio/wav\r\n\r\n').encode() + audio + f"\r\n--{b}--\r\n".encode()
        return post(f"https://{host}/speechtotext/transcriptions:transcribe?api-version={options['api_version']}",
                    body, {"Ocp-Apim-Subscription-Key": self.key(),
                           "Content-Type": f"multipart/form-data; boundary={b}"},
                    timeout_s=self.params.get("timeout_s", 900), retries=self.params.get("retries", 5))

    def words(self, response: dict) -> list[Turn]:
        out = []
        for ph in response.get("phrases") or []:
            if ph.get("speaker") is None:
                continue
            for w in ph.get("words") or []:
                start = w["offsetMilliseconds"] / 1000
                out.append(Turn(f"spk{ph['speaker']}", start, start + w["durationMilliseconds"] / 1000,
                                "".join(str(w.get("text", "")).split())))
        return sorted(out, key=lambda t: t.start)

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))


class ElevenLabs(CloudDiarizer):
    """ElevenLabs Scribe with ``diarize=true``. Each word carries a ``speaker_id``.

    The word list also holds spacing and audio events, which are dropped. No speaker count
    is sent, so the model decides it. A request holds up to 5 GB and 15 hours.
    """

    key_envs = ("ELEVENLABS_STT_API_KEY", "ELEVENLABS_API_KEY")

    def options(self) -> dict:
        p = self.params
        return {"model": p.get("model", "scribe_v3"), "language": p.get("language", "en"),
                "diarize": "true", "timestamps_granularity": "word", "tag_audio_events": "false"}

    def request(self, audio: bytes, options: dict) -> dict:
        fields = {"model_id": options["model"], "language_code": options["language"],
                  **{k: options[k] for k in ("diarize", "timestamps_granularity", "tag_audio_events")}}
        body, ctype = multipart(fields, "file", audio)
        return post("https://api.elevenlabs.io/v1/speech-to-text", body,
                    {"xi-api-key": self.key(), "Content-Type": ctype},
                    timeout_s=self.params.get("timeout_s", 1800), retries=self.params.get("retries", 5))

    def words(self, response: dict) -> list[Turn]:
        return [Turn(w["speaker_id"], w["start"], w["end"], "".join(str(w.get("text", "")).split()))
                for w in response.get("words") or []
                if (w.get("type") or "word") == "word" and w.get("speaker_id") is not None]

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))


class Speechmatics(CloudDiarizer):
    """Speechmatics batch jobs with ``diarization: speaker``. Each word carries S1, S2 and so on.

    Words labelled UU, speaker unknown, are dropped, so they count as missed speech.
    """

    key_envs = ("SPEECHMATICS_STT_API_KEY", "SPEECHMATICS_API_KEY")
    base = "https://asr.api.speechmatics.com/v2"

    def options(self) -> dict:
        p = self.params
        return {"operating_point": p.get("operating_point", "enhanced"), "language": p.get("language", "en"),
                "diarization": "speaker"}

    def request(self, audio: bytes, options: dict) -> dict:
        auth = {"Authorization": f"Bearer {self.key()}"}
        timeout_s, retries = self.params.get("timeout_s", 7200), self.params.get("retries", 5)
        config = {"type": "transcription", "transcription_config": {
            "language": options["language"], "operating_point": options["operating_point"],
            "diarization": options["diarization"]}}
        body, ctype = multipart({"config": json.dumps(config)}, "data_file", audio)
        job = post(f"{self.base}/jobs", body, {**auth, "Content-Type": ctype}, timeout_s=900, retries=retries)
        get = lambda path: post(f"{self.base}/jobs/{job['id']}{path}", None, auth, timeout_s=300,
                                retries=retries, method="GET")
        wait(lambda: get(""), lambda r: (r.get("job") or {}).get("status"), "done",
             ("rejected", "expired", "deleted"), timeout_s)
        return get("/transcript?format=json-v2")

    def words(self, response: dict) -> list[Turn]:
        out = []
        for item in response.get("results") or []:
            alt = (item.get("alternatives") or [{}])[0]
            if item.get("type") == "word" and alt.get("speaker") not in (None, "UU"):
                out.append(Turn(alt["speaker"], float(item["start_time"]), float(item["end_time"]),
                                "".join(str(alt.get("content", "")).split())))
        return out

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))


class AssemblyAI(CloudDiarizer):
    """AssemblyAI's async transcript with ``speaker_labels``. Each word carries a speaker letter.

    The audio is uploaded first, then a transcript is asked for and polled. Times come in
    milliseconds. No speaker count is sent.
    """

    key_envs = ("ASSEMBLYAI_STT_API_KEY", "ASSEMBLYAI_API_KEY")
    base = "https://api.assemblyai.com/v2"

    def options(self) -> dict:
        p = self.params
        return {"model": p.get("model", "assemblyai-stt-3-7"), "language": p.get("language", "en_us"),
                "speaker_labels": True, "punctuate": True, "format_text": False, "disfluencies": True}

    def request(self, audio: bytes, options: dict) -> dict:
        auth = {"authorization": self.key()}
        timeout_s, retries = self.params.get("timeout_s", 7200), self.params.get("retries", 5)
        up = post(f"{self.base}/upload", audio, {**auth, "Content-Type": "application/octet-stream"},
                  timeout_s=900, retries=retries)
        body = {"audio_url": up["upload_url"], "speech_models": [options["model"]],
                "language_code": options["language"],
                **{k: options[k] for k in ("speaker_labels", "punctuate", "format_text", "disfluencies")}}
        job = post(f"{self.base}/transcript", json.dumps(body).encode(),
                   {**auth, "Content-Type": "application/json"}, timeout_s=300, retries=retries)
        return wait(lambda: post(f"{self.base}/transcript/{job['id']}", None, auth, timeout_s=300,
                                 retries=retries, method="GET"),
                    lambda r: r.get("status"), "completed", ("error",), timeout_s)

    def words(self, response: dict) -> list[Turn]:
        return [Turn(w["speaker"], w["start"] / 1000, w["end"] / 1000, "".join(str(w.get("text", "")).split()))
                for w in response.get("words") or [] if w.get("speaker") is not None]

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))


class AzureSpeech(MaiTranscribe):
    """Azure Speech's own model on the same fast transcription endpoint, with no ``enhancedMode``."""

    def options(self) -> dict:
        p = self.params
        o = {"language": p.get("language", "en-US"), "api_version": p.get("api_version", "2025-10-15")}
        if p.get("max_speakers"):
            o["max_speakers"] = int(p["max_speakers"])
        return o


class AwsTranscribe(CloudDiarizer):
    """Amazon Transcribe batch jobs with ``ShowSpeakerLabels``, driven through the ``aws`` CLI.

    The audio goes to the recipe's S3 bucket, a job reads it, and both are deleted after the
    transcript is fetched. The service needs a maximum speaker count, so it gets its own
    limit, 30, which tells it nothing about a meeting.
    """

    key_envs = ("AWS_ACCESS_KEY_ID",)

    def options(self) -> dict:
        p = self.params
        return {"language": p.get("language", "en-US"), "show_speaker_labels": True,
                "max_speaker_labels": int(p.get("max_speaker_labels", 30))}

    def aws(self, *args: str) -> dict:
        return aws(self.params, *args)

    def request(self, audio: bytes, options: dict) -> dict:
        self.key()
        bucket = self.params.get("bucket") or os.environ.get("AWS_S3_BUCKET")
        if not bucket:
            raise DiarizerError("no bucket. Set AWS_S3_BUCKET in .sdbench.env")
        digest = hashlib.sha256(audio).hexdigest()[:24]
        # Each recipe has its own prefix, so two recipes on the same meeting never delete each other's copy.
        name, uri = f"sdbench-{digest}-{int(time.time())}", f"s3://{bucket}/sdbench/{self.name}/{digest}.wav"
        with tempfile.NamedTemporaryFile(suffix=".wav") as f:
            f.write(audio)
            f.flush()
            self.aws("s3", "cp", "--only-show-errors", f.name, uri)
        try:
            self.aws("transcribe", "start-transcription-job", "--transcription-job-name", name,
                     "--language-code", options["language"], "--media-format", "wav",
                     "--media", json.dumps({"MediaFileUri": uri}),
                     "--settings", json.dumps({"ShowSpeakerLabels": options["show_speaker_labels"],
                                               "MaxSpeakerLabels": options["max_speaker_labels"]}))
            job = wait(lambda: self.aws("transcribe", "get-transcription-job", "--transcription-job-name", name),
                       lambda r: r["TranscriptionJob"]["TranscriptionJobStatus"], "COMPLETED", ("FAILED",),
                       self.params.get("timeout_s", 7200))
            with urllib.request.urlopen(job["TranscriptionJob"]["Transcript"]["TranscriptFileUri"],
                                        timeout=300) as r:
                return json.loads(r.read())
        finally:  # the audio and the job are not left on Amazon's side
            for args in (("s3", "rm", "--only-show-errors", uri),
                         ("transcribe", "delete-transcription-job", "--transcription-job-name", name)):
                try:
                    self.aws(*args)
                except DiarizerError:
                    pass

    def words(self, response: dict) -> list[Turn]:
        res = response["results"]
        # Newer output puts the speaker on each item. Older output only lists it in speaker_labels.
        by_start = {i["start_time"]: i["speaker_label"]
                    for seg in (res.get("speaker_labels") or {}).get("segments") or []
                    for i in seg.get("items") or []}
        out = []
        for i in res.get("items") or []:
            spk = i.get("speaker_label") or by_start.get(i.get("start_time"))
            if i.get("type") == "pronunciation" and spk:
                out.append(Turn(spk, float(i["start_time"]), float(i["end_time"]),
                                "".join(str(i["alternatives"][0].get("content", "")).split())))
        return out

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))


class ZoomScribe(CloudDiarizer):
    """Zoom Scribe in fast mode with ``diarization`` on. Speakers come on segments, so each word takes its segment's.

    Fast mode reads the audio from a URL, up to 2 hours and 300 MB. The WAV goes to the
    recipe's S3 bucket behind a link that lasts an hour, and is deleted after the answer.
    """

    key_envs = ("ZOOM_STT_API_KEY", "ZOOM_API_KEY")
    url = "https://api.zoom.us/v2/aiservices/scribe/transcribe"

    def options(self) -> dict:
        p = self.params
        return {"model": p.get("model", "zoom-scribe-en-pro"), "language": p.get("language", "en-US"),
                "diarization": True, "word_time_offsets": True}

    def request(self, audio: bytes, options: dict) -> dict:
        key = self.key()
        with s3_link(self.params, self.name, audio) as link:
            return post(self.url, json.dumps({"file": link, "config": options}).encode(),
                        {"x-api-key": key, "Content-Type": "application/json"},
                        timeout_s=self.params.get("timeout_s", 1800), retries=self.params.get("retries", 5))

    def words(self, response: dict) -> list[Turn]:
        return [Turn(seg["speaker"], float(w["start"]), float(w["end"]), "".join(str(w.get("word", "")).split()))
                for seg in (response.get("result") or {}).get("segments") or [] if seg.get("speaker")
                for w in seg.get("words") or []]

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))


class Voxtral(CloudDiarizer):
    """Mistral's transcription endpoint with ``diarize`` on. Speakers and times come on segments."""

    key_envs = ("MISTRAL_STT_API_KEY", "MISTRAL_API_KEY")

    def options(self) -> dict:
        p = self.params
        return {"model": p.get("model", "voxtral-small-transcribe-3-1"), "language": p.get("language", "en"),
                "diarize": "true", "timestamp_granularities": "segment"}

    def request(self, audio: bytes, options: dict) -> dict:
        body, ctype = multipart(options, "file", audio)
        return post("https://api.mistral.ai/v1/audio/transcriptions", body,
                    {"Authorization": f"Bearer {self.key()}", "Content-Type": ctype},
                    timeout_s=self.params.get("timeout_s", 1800), retries=self.params.get("retries", 5))

    def segments(self, response: dict) -> list[dict]:
        return [s for s in response.get("segments") or [] if s.get("speaker_id") is not None]

    def words(self, response: dict) -> list[Turn]:
        return [w for s in self.segments(response) for w in spread(s["speaker_id"], s["start"], s["end"], s["text"])]

    def turns(self, response: dict) -> list[Turn]:
        return [Turn(str(s["speaker_id"]), s["start"], s["end"]) for s in self.segments(response)]


class Grok(CloudDiarizer):
    """xAI's speech-to-text with ``diarize`` on. Each word carries a speaker number."""

    key_envs = ("XAI_STT_API_KEY", "XAI_API_KEY")

    def options(self) -> dict:
        p = self.params
        return {"model": p.get("model", "grok-voice-transcribe-2.0"), "language": p.get("language", "en"),
                "diarize": "true"}

    def request(self, audio: bytes, options: dict) -> dict:
        body, ctype = multipart(options, "file", audio)  # the file goes last, as xAI asks
        return post("https://api.grok.com/v1/stt", body, {"Authorization": f"Bearer {self.key()}", "Content-Type": ctype},
                    timeout_s=self.params.get("timeout_s", 1800), retries=self.params.get("retries", 5))

    def words(self, response: dict) -> list[Turn]:
        return [Turn(str(w["speaker"]), w["start"], w["end"], "".join(w["text"].split()))
                for w in response.get("words") or [] if w.get("speaker") is not None]

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))


class Soniox(CloudDiarizer):
    """Soniox's async transcription with speaker diarization on. Tokens are pieces of words, each with a speaker."""

    key_envs = ("SONIOX_STT_API_KEY", "SONIOX_API_KEY")
    base = "https://api.soniox.com/v1"

    def options(self) -> dict:
        p = self.params
        return {"model": p.get("model", "stt-async-v6"), "language_hints": [p.get("language", "en")],
                "enable_speaker_diarization": True}

    def request(self, audio: bytes, options: dict) -> dict:
        auth, retries = {"Authorization": f"Bearer {self.key()}"}, self.params.get("retries", 5)
        call = lambda path, data=None, ctype=None, method="GET": post(
            f"{self.base}/{path}", data, {**auth, **({"Content-Type": ctype} if ctype else {})},
            timeout_s=900, retries=retries, method=method)
        made = []
        try:
            made.append("files/" + call("files", *multipart({}, "file", audio), "POST")["id"])
            body = json.dumps({**options, "file_id": made[0].split("/")[1]}).encode()
            made.append("transcriptions/" + call("transcriptions", body, "application/json", "POST")["id"])
            wait(lambda: call(made[1]), lambda r: r.get("status"), "completed", ("error",),
                 self.params.get("timeout_s", 7200))
            return call(made[1] + "/transcript")
        finally:  # the audio is not left with the vendor
            for path in reversed(made):
                try:
                    call(path, method="DELETE")
                except (DiarizerError, ValueError):  # a delete answers with an empty body
                    pass

    def words(self, response: dict) -> list[Turn]:
        out: list[Turn] = []
        for t in response.get("tokens") or []:
            if t.get("speaker") is None or not t["text"].strip():
                continue
            spk, start, end, text = str(t["speaker"]), t["start_ms"] / 1000, t["end_ms"] / 1000, t["text"]
            if out and not text[0].isspace() and out[-1].speaker == spk:
                out[-1] = Turn(spk, out[-1].start, end, out[-1].word + text.strip())
            else:
                out.append(Turn(spk, start, end, text.strip()))
        return out

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))


class Gladia(CloudDiarizer):
    """Gladia's pre-recorded job with ``diarization`` on. Each word takes its utterance's speaker."""

    key_envs = ("GLADIA_STT_API_KEY", "GLADIA_API_KEY")
    base = "https://api.gladia.io/v2"

    def options(self) -> dict:
        p = self.params
        return {"model": p.get("model", "solaria-3"), "language_config": {"languages": [p.get("language", "en")]},
                "diarization": True}

    def request(self, audio: bytes, options: dict) -> dict:
        auth, retries = {"x-gladia-key": self.key()}, self.params.get("retries", 5)
        body, ctype = multipart({}, "audio", audio)
        up = post(f"{self.base}/upload", body, {**auth, "Content-Type": ctype}, timeout_s=900, retries=retries)
        job = post(f"{self.base}/pre-recorded", json.dumps({"audio_url": up["audio_url"], **options}).encode(),
                   {**auth, "Content-Type": "application/json"}, timeout_s=300, retries=retries)
        return wait(lambda: post(f"{self.base}/pre-recorded/{job['id']}", None, auth, timeout_s=300,
                                 retries=retries, method="GET"),
                    lambda r: r.get("status"), "done", ("error",), self.params.get("timeout_s", 7200))

    def words(self, response: dict) -> list[Turn]:
        found = ((response.get("result") or {}).get("transcription") or {}).get("utterances") or []
        return [Turn(str(u["speaker"]), w["start"], w["end"], "".join(w["word"].split()))
                for u in found if u.get("speaker") is not None for w in u.get("words") or []]

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))


class QwenAudio(CloudDiarizer):
    """Alibaba Model Studio's file transcription with diarization on. Each word takes its sentence's speaker."""

    key_envs = ("ALIBABA_STT_API_KEY", "DASHSCOPE_API_KEY")

    def options(self) -> dict:
        # by default the service masks the words on its own list with asterisks
        return {"model": self.params.get("model", "qwen-audio-3.1-asr-flash-filetrans"),
                "parameters": {"diarization_enabled": True, "language_hints": [self.params.get("language", "en")],
                               "special_word_filter": json.dumps({"system_reserved_filter": False})}}

    def request(self, audio: bytes, options: dict) -> dict:
        base = os.environ.get("ALIBABA_STT_BASE_URL", "").rstrip("/")
        if not base:
            raise DiarizerError("no address. Set ALIBABA_STT_BASE_URL in .sdbench.env, "
                                "https://dashscope-intl.aliyuncs.com for a Singapore key")
        auth, retries = {"Authorization": f"Bearer {self.key()}"}, self.params.get("retries", 5)
        timeout_s = self.params.get("timeout_s", 7200)
        with s3_link(self.params, self.name, audio, timeout_s) as link:
            job = post(f"{base}/api/v1/services/audio/asr/transcription",
                       json.dumps({**options, "input": {"file_urls": [link]}}).encode(),
                       {**auth, "Content-Type": "application/json", "X-DashScope-Async": "enable"},
                       timeout_s=300, retries=retries)
            done = wait(lambda: post(f"{base}/api/v1/tasks/{job['output']['task_id']}", None, auth, timeout_s=300,
                                     retries=retries, method="GET"),
                        lambda r: r["output"].get("task_status"), "SUCCEEDED", ("FAILED", "CANCELED", "UNKNOWN"),
                        timeout_s)
        result = done["output"]["results"][0]
        if result.get("subtask_status") != "SUCCEEDED":
            raise DiarizerError(f"the file failed: {json.dumps(result)[:300]}")
        # the transcript waits behind a signed link, which takes no key
        out = post(result["transcription_url"], None, {}, timeout_s=300, retries=retries, method="GET")
        out.pop("file_url", None)  # our own signed link
        return {**out, "usage": done.get("usage")}  # the tokens it bills

    def words(self, response: dict) -> list[Turn]:
        """A piece with no space before it carries on the word before, so " We", "'" and "re" are one word."""
        out = []
        for t in response.get("transcripts") or []:
            for s in t.get("sentences") or []:
                if s.get("speaker_id") is None:
                    continue
                new = True
                for w in s.get("words") or []:
                    text = "".join(w["text"].split())
                    if text and (new or w["text"][0].isspace()):
                        out.append(Turn(str(s["speaker_id"]), w["begin_time"] / 1000, w["end_time"] / 1000, text))
                    elif text:
                        out[-1] = Turn(out[-1].speaker, out[-1].start, w["end_time"] / 1000, out[-1].word + text)
                    new = (new and not text) or (w.get("punctuation") or "")[-1:].isspace()
        return out

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))


class Precision(CloudDiarizer):
    """pyannoteAI's diarization job. It returns turns and no words."""

    key_envs = ("PYANNOTE_STT_API_KEY", "PYANNOTEAI_API_KEY")
    base = "https://api.pyannote.ai/v1"

    def options(self) -> dict:
        return {"model": self.params.get("model", "precision-3")}

    def request(self, audio: bytes, options: dict) -> dict:
        auth, retries = {"Authorization": f"Bearer {self.key()}"}, self.params.get("retries", 5)
        timeout_s = self.params.get("timeout_s", 7200)
        with s3_link(self.params, self.name, audio, timeout_s) as link:
            job = post(f"{self.base}/diarize", json.dumps({**options, "url": link}).encode(),
                       {**auth, "Content-Type": "application/json"}, timeout_s=300, retries=retries)
            return wait(lambda: post(f"{self.base}/jobs/{job['jobId']}", None, auth, timeout_s=300,
                                     retries=retries, method="GET"),
                        lambda r: r.get("status"), "succeeded", ("failed", "canceled"), timeout_s)

    def turns(self, response: dict) -> list[Turn]:
        return [Turn(t["speaker"], t["start"], t["end"]) for t in response["output"]["diarization"]]


class RevAI(CloudDiarizer):
    """Rev AI's async job. Words come in monologues, one speaker each."""

    key_envs = ("REVAI_STT_API_KEY", "REVAI_ACCESS_TOKEN")
    base = "https://api.rev.ai/speechtotext/v1/jobs"

    def options(self) -> dict:
        return {"language": self.params.get("language", "en")}

    def request(self, audio: bytes, options: dict) -> dict:
        auth, retries = {"Authorization": f"Bearer {self.key()}"}, self.params.get("retries", 5)
        timeout_s = self.params.get("timeout_s", 7200)
        get = lambda path, accept: post(f"{self.base}/{path}", None, {**auth, "Accept": accept}, timeout_s=300,
                                        retries=retries, method="GET")
        with s3_link(self.params, self.name, audio, timeout_s) as link:
            job = post(self.base, json.dumps({**options, "source_config": {"url": link}}).encode(),
                       {**auth, "Content-Type": "application/json"}, timeout_s=300, retries=retries)
            wait(lambda: get(job["id"], "application/json"), lambda r: r.get("status"), "transcribed", ("failed",),
                 timeout_s)
        return get(f"{job['id']}/transcript", "application/vnd.rev.transcript.v1.0+json")

    def words(self, response: dict) -> list[Turn]:
        return [Turn(str(m["speaker"]), e["ts"], e["end_ts"], "".join(e["value"].split()))
                for m in response.get("monologues") or [] for e in m.get("elements") or []
                if e.get("type") == "text" and e.get("ts") is not None]

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))


class GoogleChirp(CloudDiarizer):
    """Google Cloud Speech-to-Text v2, Chirp 3 in a batch job with ``diarizationConfig``. Each word carries a speaker label.

    A whole meeting is read from Cloud Storage, so the WAV goes to the recipe's bucket first
    and is deleted after the answer. v2 takes an OAuth bearer token, not an API key.
    """

    key_envs = ("GOOGLE_STT_ACCESS_TOKEN",)

    def key(self) -> str:
        """The token in the environment, or else one from the signed-in gcloud, which renews it before it ends."""
        if any(os.environ.get(k) for k in self.key_envs):
            return super().key()
        try:
            return subprocess.run([os.environ.get("GCLOUD", "gcloud"), "auth", "print-access-token"],
                                  capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError) as e:
            raise DiarizerError("no credential. Run `gcloud auth login`, or set GOOGLE_STT_ACCESS_TOKEN "
                                "in .sdbench.env, which is gitignored") from e

    def options(self) -> dict:
        p = self.params
        return {"model": p.get("model", "chirp_3"), "language": p.get("language", "en-US"),
                "location": p.get("location", "us"), "diarization": True}

    def request(self, audio: bytes, options: dict) -> dict:
        project = self.params.get("project_id") or os.environ.get("GOOGLE_STT_PROJECT_ID")
        bucket = self.params.get("bucket") or os.environ.get("GOOGLE_STT_BUCKET")
        if not project or not bucket:
            raise DiarizerError("Set GOOGLE_STT_PROJECT_ID and GOOGLE_STT_BUCKET in .sdbench.env")

        def auth() -> dict[str, str]:  # asked for on every request, since a token lasts an hour
            return {"Authorization": f"Bearer {self.key()}", "x-goog-user-project": project}

        retries, loc = self.params.get("retries", 5), options["location"]
        name = f"sdbench/{self.name}/{hashlib.sha256(audio).hexdigest()[:24]}.wav"
        post(f"https://storage.googleapis.com/upload/storage/v1/b/{bucket}/o?uploadType=media&name="
             + urllib.parse.quote(name, safe=""), audio, {**auth(), "Content-Type": "audio/wav"},
             timeout_s=900, retries=retries)
        uri, host = f"gs://{bucket}/{name}", f"https://{loc}-speech.googleapis.com/v2"
        try:
            body = {"config": {"autoDecodingConfig": {}, "languageCodes": [options["language"]],
                               "model": options["model"],
                               "features": {"enableWordTimeOffsets": True, "diarizationConfig": {}}},
                    "files": [{"uri": uri}], "recognitionOutputConfig": {"inlineResponseConfig": {}}}
            op = post(f"{host}/projects/{project}/locations/{loc}/recognizers/_:batchRecognize",
                      json.dumps(body).encode(), {**auth(), "Content-Type": "application/json"},
                      timeout_s=300, retries=retries)
            op = wait(lambda: post(f"{host}/{op['name']}", None, auth(), timeout_s=300, retries=retries,
                                   method="GET"),
                      lambda r: "error" if r.get("error") else "done" if r.get("done") else "running",
                      "done", ("error",), self.params.get("timeout_s", 7200))
            result = op["response"]["results"][uri]
            if result.get("error"):  # the job is done, yet its one file failed, so there is no answer to cache
                raise DiarizerError(f"batchRecognize: {json.dumps(result['error'])[:300]}")
            return result
        finally:  # the audio is not left in the bucket
            try:
                post(f"https://storage.googleapis.com/storage/v1/b/{bucket}/o/" + urllib.parse.quote(name, safe=""),
                     None, auth(), timeout_s=60, retries=1, method="DELETE")
            except (DiarizerError, json.JSONDecodeError):
                pass

    def words(self, response: dict) -> list[Turn]:
        sec = lambda t: float(str(t or "0s").rstrip("s"))
        return [Turn(w["speakerLabel"], sec(w.get("startOffset")), sec(w.get("endOffset")),
                     "".join(str(w.get("word", "")).split()))
                for res in (response.get("transcript") or {}).get("results") or []
                for w in (res.get("alternatives") or [{}])[0].get("words") or [] if w.get("speakerLabel")]

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))


class IBMWatson(CloudDiarizer):
    """IBM Watson Speech to Text, asynchronous recognitions with ``speaker_labels``.

    Speakers come in their own list, matched to the words by start time. A request holds at
    most 100 MB, so the audio goes as FLAC. IBM tunes speaker labels for two speakers and
    calls more than six undefined.
    """

    key_envs = ("IBM_STT_API_KEY", "IBM_API_KEY")

    def options(self) -> dict:
        return {"model": self.params.get("model", "en-US_Multimedia"), "speaker_labels": "true",
                "timestamps": "true"}

    def request(self, audio: bytes, options: dict) -> dict:
        base = (self.params.get("service_url") or os.environ.get("IBM_STT_URL", "")).rstrip("/")
        if not base:
            raise DiarizerError("no service URL. Set IBM_STT_URL in .sdbench.env")
        auth = {"Authorization": "Basic " + base64.b64encode(f"apikey:{self.key()}".encode()).decode()}
        timeout_s, retries = self.params.get("timeout_s", 7200), self.params.get("retries", 5)
        job = post(f"{base}/v1/recognitions?" + urllib.parse.urlencode(options), flac(audio),
                   {**auth, "Content-Type": "audio/flac"}, timeout_s=900, retries=retries)
        url = f"{base}/v1/recognitions/{job['id']}"
        r = wait(lambda: post(url, None, auth, timeout_s=300, retries=retries, method="GET"),
                 lambda r: r.get("status"), "completed", ("failed",), timeout_s)
        try:
            post(url, None, auth, timeout_s=60, retries=1, method="DELETE")
        except (DiarizerError, json.JSONDecodeError):
            pass  # IBM deletes finished jobs after a week on its own
        return r["results"][0]

    def words(self, response: dict) -> list[Turn]:
        spk = {round(s["from"], 2): s["speaker"] for s in response.get("speaker_labels") or []}
        return [Turn(str(spk[round(st, 2)]), st, en, "".join(str(w).split()))
                for res in response.get("results") or []
                for w, st, en in (res.get("alternatives") or [{}])[0].get("timestamps") or []
                if round(st, 2) in spk]

    def turns(self, response: dict) -> list[Turn]:
        return turns_from_words([(w.speaker, w.start, w.end) for w in self.words(response)],
                                self.params.get("max_gap_s", 0.2))
