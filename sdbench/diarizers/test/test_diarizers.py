# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""The adapter contract, the runner around it and the paid-call guards, with no model and no network."""

import argparse
import csv
import io
import json
import sys

import pytest

import sdbench.diarizers as registry
from sdbench import runner
from sdbench.diarizers import cloud
from sdbench.diarizers.base import DiarizerAdapter, DiarizerError, DiarizerOutput, turns_from_words
from sdbench.diarizers.subprocess_diarizer import SubprocessDiarizer
from sdbench.schema import Turn, dump_rttm, load_rttm

REF = {"m1": [Turn("A", 0, 10), Turn("B", 10, 20)], "m2": [Turn("A", 0, 20)]}


class Oracle(DiarizerAdapter):
    """Returns the reference for m1 and fails on m2."""

    def diarize(self, audio_path: str) -> DiarizerOutput:
        if "m2" in audio_path:
            raise DiarizerError("boom")
        return DiarizerOutput(REF["m1"])


def test_words_join_into_turns_by_one_rule():
    words = [("A", 0.0, 0.4), ("A", 0.5, 1.0),   # a 0.1 s pause joins
             ("A", 2.0, 2.5),                    # a 1 s pause starts a new turn
             ("B", 2.6, 3.0), ("A", 3.05, 3.5)]  # another speaker always ends the turn
    assert turns_from_words(words, max_gap_s=0.25) == [
        Turn("A", 0.0, 1.0), Turn("A", 2.0, 2.5), Turn("B", 2.6, 3.0), Turn("A", 3.05, 3.5)]


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    """A toy checkout with one corpus, two recordings and one recipe."""
    corpus = tmp_path / "datasets/languages/en/toy"
    (corpus / "split").mkdir(parents=True)
    (corpus / "config.yaml").write_text(
        'subset: test\naudio: {near: "{rec}.wav"}\nreference: "{subset}/{rec}.rttm"\n')
    (corpus / "split/test.list").write_text("m1\nm2\n")
    recipe = tmp_path / "evals/diarizers/oracle"
    recipe.mkdir(parents=True)
    (recipe / "config.yaml").write_text("name: oracle\nadapter: oracle\n")
    for rec, turns in REF.items():
        (tmp_path / "audio").mkdir(exist_ok=True)
        (tmp_path / "audio" / f"{rec}.wav").write_bytes(b"")
        dump_rttm({rec: turns}, tmp_path / "ref/test" / f"{rec}.rttm")
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setitem(registry._REGISTRY, "oracle", f"{__name__}:Oracle")
    monkeypatch.setenv("SDBENCH_TOY_ROOT", str(tmp_path / "audio"))
    monkeypatch.setenv("SDBENCH_TOY_REF", str(tmp_path / "ref"))
    return recipe


def _run(**kw):
    args = {"system": "oracle", "corpus": "toy", "subset": None, "condition": None,
            "limit": None, "score_only": False, **kw}
    return runner.cmd_run(argparse.Namespace(**args))


def test_a_failed_recording_fails_the_run_and_costs_the_row(checkout):
    assert _run() == 1                           # m2 failed, so the run can't finish green
    cell = checkout / "en/toy/test/near"
    row = next(csv.DictReader((cell / "scores.csv").read_text().splitlines()))
    assert (row["system"], row["cell"], row["n_absent"]) == ("oracle", "en/toy/test/near", "1")
    assert float(row["der_pct"]) == 50.0         # m2's 20 s stay in the denominator, all missed
    assert _run(score_only=True) == 0            # a rescore calls no system
    assert next(csv.DictReader((cell / "scores.csv").read_text().splitlines())) == row


def test_a_limited_run_never_lands_in_the_published_cell(checkout):
    assert _run(limit=1) == 0
    assert (checkout / "en/toy/test/near.limit1/scores.csv").exists()
    assert not (checkout / "en/toy/test/near").exists()


def test_an_unstaged_corpus_fails_loudly(checkout, monkeypatch):
    monkeypatch.delenv("SDBENCH_TOY_ROOT")
    with pytest.raises(SystemExit, match="SDBENCH_TOY_ROOT is not set"):
        _run()


DEEPGRAM_RESPONSE = {"results": {"channels": [{"alternatives": [{"words": [
    {"word": "hi", "start": 0.0, "end": 0.4, "speaker": 0},
    {"word": "there", "start": 0.5, "end": 0.9, "speaker": 0},
    {"word": "hello", "start": 1.0, "end": 1.5, "speaker": 1},
]}]}]}}


WORKER = """\
import argparse, json, pathlib, sys
ap = argparse.ArgumentParser()
for a in ("--manifest", "--out", "--params"):
    ap.add_argument(a)
args = ap.parse_args()
rec, audio = pathlib.Path(args.manifest).read_text().splitlines()[0].split("\\t")
speaker = json.loads(args.params)["speaker"]
(pathlib.Path(args.out) / f"{rec}.rttm").write_text(
    f"SPEAKER {rec} 1 0.000 2.500 <NA> <NA> {speaker} <NA> <NA>\\n")
sys.exit(3)  # dies before the second recording
"""


def test_an_open_model_runs_through_its_worker(tmp_path):
    """The worker contract, with a stub worker in place of a model and of its venv."""
    python = tmp_path / "venv/bin/python"
    python.parent.mkdir(parents=True)
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    python.chmod(0o755)
    (tmp_path / "worker.py").write_text(WORKER)
    out = SubprocessDiarizer("stub", {"speaker": "s1"}, tmp_path).diarize_corpus(
        {"m1": "/audio/m1.wav", "m2": "/audio/m2.wav"})
    assert list(out) == ["m1"]                   # m1 survives the crash, and m2 is absent
    assert out["m1"].turns == [Turn("s1", 0.0, 2.5)]
    with pytest.raises(DiarizerError, match="download_and_install.sh"):  # no environment, no run
        SubprocessDiarizer("stub", {"venv": "nowhere"}, tmp_path).diarize_corpus({"m1": "/audio/m1.wav"})


def test_a_paid_call_is_made_once_and_the_cap_holds(tmp_path, monkeypatch):
    calls = []

    def fake_post(url, data, headers, **kw):
        calls.append((url, headers))
        return DEEPGRAM_RESPONSE

    monkeypatch.setattr(cloud, "post", fake_post)
    monkeypatch.setenv("DEEPGRAM_API_KEY", "secret-key")
    monkeypatch.delenv("DEEPGRAM_STT_API_KEY", raising=False)
    (tmp_path / "a.wav").write_bytes(b"audio a")
    (tmp_path / "b.wav").write_bytes(b"audio b")
    dg = cloud.Deepgram("deepgram", {"max_calls": 1}, tmp_path)

    first = dg.diarize(str(tmp_path / "a.wav"))
    assert first.turns == [Turn("spk0", 0.0, 0.9), Turn("spk1", 1.0, 1.5)]
    assert [(w.speaker, w.word) for w in first.words] == [("spk0", "hi"), ("spk0", "there"), ("spk1", "hello")]
    dump_rttm({"m1": first.turns + first.words}, tmp_path / "hyp.rttm")  # the words reach cpWER
    assert load_rttm(tmp_path / "hyp.rttm", "LEXEME")["m1"] == first.words
    assert load_rttm(tmp_path / "hyp.rttm")["m1"] == first.turns
    assert dg.diarize(str(tmp_path / "a.wav")).turns == first.turns
    assert len(calls) == 1                                   # the second answer came from the cache
    url, headers = calls[0]
    assert "diarize=true" in url and "mip_opt_out=true" in url
    assert headers["Authorization"] == "Token secret-key"
    cached = list((tmp_path / "cache").glob("*.json"))
    assert len(cached) == 1 and "secret-key" not in cached[0].read_text()
    with pytest.raises(DiarizerError, match="max_calls"):
        dg.diarize(str(tmp_path / "b.wav"))                  # new audio would be a second paid call
    assert len(calls) == 1


def test_no_key_means_no_call(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)
    monkeypatch.delenv("DEEPGRAM_STT_API_KEY", raising=False)
    (tmp_path / "a.wav").write_bytes(b"audio a")
    with pytest.raises(DiarizerError, match="no credential"):
        cloud.Deepgram("deepgram", {}, tmp_path).diarize(str(tmp_path / "a.wav"))


GEMINI_RESPONSE = {"status": "completed", "model": "gemini-transcribe-1", "steps": [{"content": [{
    "type": "text", "text": "hi there hello", "annotations": [
        {"type": "word_info", "text": "hi", "speaker": "spk:0", "start_offset": "0s", "end_offset": "0.400s"},
        {"type": "word_info", "text": "there", "speaker": "spk:0", "start_offset": "0.500s", "end_offset": "0.900s"},
        {"type": "word_info", "text": "hello", "speaker": "spk:1", "start_offset": "1s", "end_offset": "1.500s"},
    ]}]}]}


def test_gemini_asks_for_a_speaker_on_each_word(tmp_path, monkeypatch):
    sent = []

    def fake_post(url, data, headers, **kw):
        sent.append(json.loads(data))
        return GEMINI_RESPONSE

    monkeypatch.setattr(cloud, "post", fake_post)
    monkeypatch.setattr(cloud.subprocess, "run", lambda *a, **kw: type("P", (), {"stdout": b"flac"})())
    monkeypatch.setenv("GEMINI_API_KEY", "secret-key")
    (tmp_path / "a.wav").write_bytes(b"audio a")
    out = cloud.Gemini("gemini", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    mode = sent[0]["generation_config"]["transcription_config"]["mode"]
    assert mode == {"type": "verbatim", "diarization_mode": "speaker", "timestamp_granularities": ["word"]}
    assert sent[0]["store"] is False and sent[0]["input"][0]["mime_type"] == "audio/flac"
    assert out.turns == [Turn("spk:0", 0.0, 0.9), Turn("spk:1", 1.0, 1.5)]
    assert [w.word for w in out.words] == ["hi", "there", "hello"]


MAI_RESPONSE = {"phrases": [
    {"speaker": 1, "words": [{"text": "hello", "offsetMilliseconds": 1000, "durationMilliseconds": 500}]},
    {"speaker": 0, "words": [{"text": "hi", "offsetMilliseconds": 0, "durationMilliseconds": 400},
                             {"text": "there.", "offsetMilliseconds": 500, "durationMilliseconds": 400}]},
]}


def test_mai_transcribe_gives_each_word_its_phrase_speaker(tmp_path, monkeypatch):
    sent = []

    def fake_post(url, data, headers, **kw):
        sent.append((url, data))
        return MAI_RESPONSE

    monkeypatch.setattr(cloud, "post", fake_post)
    monkeypatch.setenv("AZURE_SPEECH_API_KEY", "secret-key")
    monkeypatch.setenv("AZURE_SPEECH_ENDPOINT", "res.cognitiveservices.azure.com/sts/v1.0/issuetoken")
    (tmp_path / "a.wav").write_bytes(b"audio a")
    out = cloud.MaiTranscribe("mai_transcribe", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    url, body = sent[0]
    assert url == ("https://res.cognitiveservices.azure.com/speechtotext/transcriptions:transcribe"
                   "?api-version=2025-10-15")
    assert b'"diarization": {"enabled": true}' in body and b'"model": "MAI-Transcribe-2.5"' in body
    assert b"audio a" in body
    assert out.turns == [Turn("spk0", 0.0, 0.9), Turn("spk1", 1.0, 1.5)]
    assert [w.word for w in out.words] == ["hi", "there.", "hello"]


def _stub(monkeypatch, tmp_path, env, replies):
    """Fake the network. Each call takes the next reply. Returns the list of (url, data, method) sent."""
    sent, replies = [], list(replies)

    def fake_post(url, data, headers, method="POST", **kw):
        sent.append((url, data, method))
        return replies.pop(0)

    monkeypatch.setattr(cloud, "post", fake_post)
    monkeypatch.setattr(cloud.time, "sleep", lambda s: None)
    monkeypatch.setattr(cloud, "flac", lambda audio: b"flac " + audio, raising=False)  # from the IBM step on
    monkeypatch.setenv(env, "secret-key")
    (tmp_path / "a.wav").write_bytes(b"audio a")
    return sent


def test_elevenlabs_keeps_words_and_drops_spacing(tmp_path, monkeypatch):
    sent = _stub(monkeypatch, tmp_path, "ELEVENLABS_API_KEY", [{"words": [
        {"text": "hi", "type": "word", "start": 0.0, "end": 0.4, "speaker_id": "speaker_0"},
        {"text": " ", "type": "spacing", "start": 0.4, "end": 0.5, "speaker_id": "speaker_0"},
        {"text": "there", "type": "word", "start": 0.5, "end": 0.9, "speaker_id": "speaker_0"},
        {"text": "(laughs)", "type": "audio_event", "start": 0.9, "end": 1.0, "speaker_id": "speaker_1"},
        {"text": "hello", "type": "word", "start": 1.0, "end": 1.5, "speaker_id": "speaker_1"}]}])
    out = cloud.ElevenLabs("elevenlabs", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    assert b'name="diarize"\r\n\r\ntrue' in sent[0][1] and b"audio a" in sent[0][1]
    assert out.turns == [Turn("speaker_0", 0.0, 0.9), Turn("speaker_1", 1.0, 1.5)]
    assert [w.word for w in out.words] == ["hi", "there", "hello"]


def test_speechmatics_polls_the_job_and_drops_unknown_speakers(tmp_path, monkeypatch):
    word = lambda c, s, e, spk: {"type": "word", "start_time": s, "end_time": e,
                                 "alternatives": [{"content": c, "speaker": spk}]}
    sent = _stub(monkeypatch, tmp_path, "SPEECHMATICS_API_KEY", [
        {"id": "j1"}, {"job": {"status": "running"}}, {"job": {"status": "done"}},
        {"results": [word("hi", 0.0, 0.4, "S1"), word("there", 0.5, 0.9, "S1"), word("um", 0.9, 1.0, "UU"),
                     {"type": "punctuation", "start_time": 0.9, "end_time": 0.9, "alternatives": [{"content": "."}]},
                     word("hello", 1.0, 1.5, "S2")]}])
    out = cloud.Speechmatics("speechmatics", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    assert b'"diarization": "speaker"' in sent[0][1]
    assert [u for u, _, m in sent[1:]] == [cloud.Speechmatics.base + "/jobs/j1"] * 2 + \
        [cloud.Speechmatics.base + "/jobs/j1/transcript?format=json-v2"]
    assert out.turns == [Turn("S1", 0.0, 0.9), Turn("S2", 1.0, 1.5)]


def test_assemblyai_uploads_then_polls_and_reads_milliseconds(tmp_path, monkeypatch):
    sent = _stub(monkeypatch, tmp_path, "ASSEMBLYAI_API_KEY", [
        {"upload_url": "https://cdn/u1"}, {"id": "t1", "status": "queued"}, {"status": "processing"},
        {"status": "completed", "words": [{"text": "hi", "start": 0, "end": 400, "speaker": "A"},
                                          {"text": "there", "start": 500, "end": 900, "speaker": "A"},
                                          {"text": "hello", "start": 1000, "end": 1500, "speaker": "B"}]}])
    out = cloud.AssemblyAI("assemblyai", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    body = json.loads(sent[1][1])
    assert sent[0][1] == b"audio a" and body["audio_url"] == "https://cdn/u1" and body["speaker_labels"] is True
    assert out.turns == [Turn("A", 0.0, 0.9), Turn("B", 1.0, 1.5)]


def test_azure_speech_sends_no_enhanced_mode(tmp_path, monkeypatch):
    sent = _stub(monkeypatch, tmp_path, "AZURE_SPEECH_API_KEY", [MAI_RESPONSE])
    monkeypatch.setenv("AZURE_SPEECH_ENDPOINT", "https://res.cognitiveservices.azure.com/")
    out = cloud.AzureSpeech("azure_speech", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    assert b'"diarization": {"enabled": true}' in sent[0][1] and b"enhancedMode" not in sent[0][1]
    assert out.turns == [Turn("spk0", 0.0, 0.9), Turn("spk1", 1.0, 1.5)]


def test_aws_transcribe_cleans_up_and_reads_speaker_segments(tmp_path, monkeypatch):
    calls = []
    item = lambda c, s, e: {"type": "pronunciation", "start_time": s, "end_time": e, "alternatives": [{"content": c}]}
    transcript = {"results": {"items": [item("hi", "0.0", "0.4"), item("there", "0.5", "0.9"),
                                        {"type": "punctuation", "alternatives": [{"content": "."}]},
                                        item("hello", "1.0", "1.5")],
                              "speaker_labels": {"segments": [
                                  {"items": [{"start_time": "0.0", "speaker_label": "spk_0"},
                                             {"start_time": "0.5", "speaker_label": "spk_0"}]},
                                  {"items": [{"start_time": "1.0", "speaker_label": "spk_1"}]}]}}}

    def fake_aws(self, *args):
        calls.append(args[:2])
        if args[1] == "get-transcription-job":
            return {"TranscriptionJob": {"TranscriptionJobStatus": "COMPLETED",
                                         "Transcript": {"TranscriptFileUri": "https://s3/t.json"}}}
        return {}

    monkeypatch.setattr(cloud.AwsTranscribe, "aws", fake_aws)
    monkeypatch.setattr(cloud.urllib.request, "urlopen",
                        lambda url, timeout: io.BytesIO(json.dumps(transcript).encode()))
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "secret-key")
    monkeypatch.setenv("AWS_S3_BUCKET", "bucket")
    (tmp_path / "a.wav").write_bytes(b"audio a")
    out = cloud.AwsTranscribe("aws_transcribe", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    assert calls == [("s3", "cp"), ("transcribe", "start-transcription-job"),
                     ("transcribe", "get-transcription-job"), ("s3", "rm"),
                     ("transcribe", "delete-transcription-job")]
    assert out.turns == [Turn("spk_0", 0.0, 0.9), Turn("spk_1", 1.0, 1.5)]


def test_zoom_sends_a_presigned_link_and_gives_words_their_segment_speaker(tmp_path, monkeypatch):
    calls = []

    def fake_aws(params, *args):
        calls.append(args[:2])
        return {"text": "https://bucket.s3/x.wav?sig"} if args[1] == "presign" else {}

    monkeypatch.setattr(cloud, "aws", fake_aws)
    monkeypatch.setenv("AWS_S3_BUCKET", "bucket")
    seg = lambda spk, words: {"speaker": spk, "words": [{"word": w, "start": s, "end": e} for w, s, e in words]}
    sent = _stub(monkeypatch, tmp_path, "ZOOM_API_KEY", [{"result": {"segments": [
        seg("Speaker 1", [("hi", 0.0, 0.4), ("there", 0.5, 0.9)]), seg("", [("uh", 0.9, 1.0)]),
        seg("Speaker 2", [("hello", 1.0, 1.5)])]}}])
    out = cloud.ZoomScribe("zoom_scribe", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    body = json.loads(sent[0][1])
    assert body["file"] == "https://bucket.s3/x.wav?sig" and body["config"]["diarization"] is True
    assert calls == [("s3", "cp"), ("s3", "presign"), ("s3", "rm")]
    assert out.turns == [Turn("Speaker 1", 0.0, 0.9), Turn("Speaker 2", 1.0, 1.5)]


def test_voxtral_spaces_a_segments_words_evenly(tmp_path, monkeypatch):
    seg = lambda spk, s, e, t: {"speaker_id": spk, "start": s, "end": e, "text": t}
    sent = _stub(monkeypatch, tmp_path, "MISTRAL_API_KEY", [{"segments": [
        seg("speaker_1", 0.0, 1.0, " hi there"), seg(None, 1.0, 1.1, "uh"), seg("speaker_2", 1.0, 1.5, "hello")]}])
    out = cloud.Voxtral("voxtral", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    assert b'name="diarize"\r\n\r\ntrue' in sent[0][1]
    assert out.turns == [Turn("speaker_1", 0.0, 1.0), Turn("speaker_2", 1.0, 1.5)]
    assert out.words[:2] == [Turn("speaker_1", 0.0, 0.5, "hi"), Turn("speaker_1", 0.5, 1.0, "there")]


def test_grok_reads_a_speaker_on_each_word(tmp_path, monkeypatch):
    word = lambda t, s, e, spk: {"text": t, "start": s, "end": e, "speaker": spk}
    sent = _stub(monkeypatch, tmp_path, "XAI_API_KEY", [{"words": [
        word("hi", 0.0, 0.4, 0), word("there", 0.5, 0.9, 0), word("hello", 1.0, 1.5, 1)]}])
    out = cloud.Grok("grok", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    assert sent[0][1].index(b'name="diarize"') < sent[0][1].index(b'name="file"')
    assert out.turns == [Turn("0", 0.0, 0.9), Turn("1", 1.0, 1.5)]


def test_soniox_joins_word_pieces_and_deletes_the_audio(tmp_path, monkeypatch):
    tok = lambda t, s, e, spk: {"text": t, "start_ms": s, "end_ms": e, "speaker": spk}
    sent = _stub(monkeypatch, tmp_path, "SONIOX_API_KEY", [
        {"id": "f1"}, {"id": "t1", "status": "queued"}, {"status": "processing"}, {"status": "completed"},
        {"tokens": [tok("Hel", 0, 200, "1"), tok("lo", 200, 400, "1"), tok(" there", 500, 900, "1"),
                    tok(" hi", 1000, 1500, "2")]}, {}, {}])
    out = cloud.Soniox("soniox", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    assert json.loads(sent[1][1])["file_id"] == "f1"
    assert [(u.split("/v1/")[1], m) for u, _, m in sent[-2:]] == [("transcriptions/t1", "DELETE"), ("files/f1", "DELETE")]
    assert [w.word for w in out.words] == ["Hello", "there", "hi"]
    assert out.turns == [Turn("1", 0.0, 0.9), Turn("2", 1.0, 1.5)]


def test_gladia_uploads_then_polls_and_keeps_speaker_zero(tmp_path, monkeypatch):
    word = lambda t, s, e: {"word": t, "start": s, "end": e}
    sent = _stub(monkeypatch, tmp_path, "GLADIA_API_KEY", [
        {"audio_url": "https://up/1"}, {"id": "j1"}, {"status": "processing"},
        {"status": "done", "result": {"transcription": {"utterances": [
            {"speaker": 0, "words": [word(" hi", 0.0, 0.4), word(" there", 0.5, 0.9)]},
            {"speaker": 1, "words": [word(" hello", 1.0, 1.5)]}]}}}])
    out = cloud.Gladia("gladia", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    body = json.loads(sent[1][1])
    assert body["audio_url"] == "https://up/1" and body["diarization"] is True
    assert out.turns == [Turn("0", 0.0, 0.9), Turn("1", 1.0, 1.5)]
    assert [w.word for w in out.words] == ["hi", "there", "hello"]


def test_qwen_audio_reads_the_signed_result_without_the_key(tmp_path, monkeypatch):
    monkeypatch.setattr(cloud, "aws", lambda params, *args: {"text": "https://s3/x"})
    monkeypatch.setenv("AWS_S3_BUCKET", "bucket")
    monkeypatch.setenv("ALIBABA_STT_BASE_URL", "https://ws.example.com/")
    word = lambda t, s, e: {"text": t, "begin_time": s, "end_time": e}
    sent = _stub(monkeypatch, tmp_path, "DASHSCOPE_API_KEY", [
        {"output": {"task_id": "t1", "task_status": "PENDING"}}, {"output": {"task_status": "RUNNING"}},
        {"output": {"task_status": "SUCCEEDED", "results": [
            {"subtask_status": "SUCCEEDED", "transcription_url": "https://oss/r.json"}]}, "usage": {"input_tokens": 47}},
        {"file_url": "https://s3/x", "transcripts": [{"sentences": [{"speaker_id": 0, "words": [word("We", 0, 200), word("'", 200, 220), word("re", 220, 400), word(" here", 500, 900)]},
                                        {"speaker_id": 1, "words": [word("hello", 1000, 1500)]}]}]}])
    qwen = cloud.QwenAudio("qwen_audio", {"max_calls": 1}, tmp_path)
    out = qwen.diarize(str(tmp_path / "a.wav"))
    body = json.loads(sent[0][1])
    assert body["input"]["file_urls"] == ["https://s3/x"] and body["parameters"]["diarization_enabled"] is True
    assert json.loads(body["parameters"]["special_word_filter"]) == {"system_reserved_filter": False}
    kept = "".join(p.read_text() for p in tmp_path.rglob("*.json"))
    assert "input_tokens" in kept and "https://s3/x" not in kept
    assert sent[-1][0] == "https://oss/r.json"
    assert out.turns == [Turn("0", 0.0, 0.9), Turn("1", 1.0, 1.5)]
    # a piece with no space before it belongs to the word before
    assert out.words == [Turn("0", 0.0, 0.4, "We're"), Turn("0", 0.5, 0.9, "here"), Turn("1", 1.0, 1.5, "hello")]


def test_precision_returns_overlapping_turns_as_they_come(tmp_path, monkeypatch):
    monkeypatch.setattr(cloud, "aws", lambda params, *args: {"text": "https://s3/x"})
    monkeypatch.setenv("AWS_S3_BUCKET", "bucket")
    turn = lambda spk, s, e: {"speaker": spk, "start": s, "end": e}
    sent = _stub(monkeypatch, tmp_path, "PYANNOTEAI_API_KEY", [
        {"jobId": "j1", "status": "created"}, {"status": "running"},
        {"status": "succeeded", "output": {"diarization": [turn("SPEAKER_00", 0, 2), turn("SPEAKER_01", 1.5, 3)]}}])
    out = cloud.Precision("precision", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    assert json.loads(sent[0][1]) == {"model": "precision-3", "url": "https://s3/x"}
    assert out.turns == [Turn("SPEAKER_00", 0, 2), Turn("SPEAKER_01", 1.5, 3)] and not out.words


def test_rev_ai_reads_words_from_monologues(tmp_path, monkeypatch):
    monkeypatch.setattr(cloud, "aws", lambda params, *args: {"text": "https://s3/x"})
    monkeypatch.setenv("AWS_S3_BUCKET", "bucket")
    word = lambda t, s, e: {"type": "text", "value": t, "ts": s, "end_ts": e}
    sent = _stub(monkeypatch, tmp_path, "REVAI_ACCESS_TOKEN", [
        {"id": "j1", "status": "in_progress"}, {"status": "in_progress"}, {"status": "transcribed"},
        {"monologues": [{"speaker": 0, "elements": [word("hi", 0.0, 0.4), {"type": "punct", "value": " "},
                                                    word("there", 0.5, 0.9)]},
                        {"speaker": 1, "elements": [word("hello", 1.0, 1.5)]}]}])
    out = cloud.RevAI("rev_ai", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    assert json.loads(sent[0][1])["source_config"] == {"url": "https://s3/x"} and sent[-1][0].endswith("j1/transcript")
    assert out.turns == [Turn("0", 0.0, 0.9), Turn("1", 1.0, 1.5)]


def test_google_chirp_uploads_runs_a_batch_job_and_deletes_the_audio(tmp_path, monkeypatch):
    monkeypatch.setenv("GOOGLE_STT_PROJECT_ID", "proj")
    monkeypatch.setenv("GOOGLE_STT_BUCKET", "bkt")
    words = [{"word": "hi", "startOffset": "0s", "endOffset": "0.400s", "speakerLabel": "1"},
             {"word": "there", "startOffset": "0.500s", "endOffset": "0.900s", "speakerLabel": "1"},
             {"word": "hello", "startOffset": "1s", "endOffset": "1.500s", "speakerLabel": "2"}]
    sent = _stub(monkeypatch, tmp_path, "GOOGLE_STT_ACCESS_TOKEN", [
        {}, {"name": "projects/proj/locations/us/operations/op1"}, {"done": False},
        {"done": True, "response": {"results": {"gs://bkt/sdbench/google_chirp/" + cloud.hashlib.sha256(b"audio a").hexdigest()[:24]
                                                + ".wav": {"transcript": {"results": [{"alternatives": [{"words": words}]}]}}}}},
        {}])
    out = cloud.GoogleChirp("google_chirp", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    assert json.loads(sent[1][1])["config"]["features"]["diarizationConfig"] == {}
    assert sent[2][0].endswith("/v2/projects/proj/locations/us/operations/op1") and sent[-1][2] == "DELETE"
    assert out.turns == [Turn("1", 0.0, 0.9), Turn("2", 1.0, 1.5)]


def test_google_chirp_raises_on_a_failed_file_and_caches_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("GOOGLE_STT_PROJECT_ID", "proj")
    monkeypatch.setenv("GOOGLE_STT_BUCKET", "bkt")
    uri = "gs://bkt/sdbench/google_chirp/" + cloud.hashlib.sha256(b"audio a").hexdigest()[:24] + ".wav"
    sent = _stub(monkeypatch, tmp_path, "GOOGLE_STT_ACCESS_TOKEN", [
        {}, {"name": "op1"}, {"done": True, "response": {"results": {uri: {"error": {"code": 3, "message": "too long"}}}}}, {}])
    with pytest.raises(DiarizerError, match="too long"):
        cloud.GoogleChirp("google_chirp", {}, tmp_path).diarize(str(tmp_path / "a.wav"))
    assert sent[-1][2] == "DELETE" and not list(tmp_path.glob("cache/*.json"))


def test_google_chirp_asks_gcloud_for_a_token_when_none_is_set(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_STT_ACCESS_TOKEN", raising=False)
    fake = tmp_path / "gcloud"
    fake.write_text("#!/bin/sh\necho tok-$1-$2\n")
    fake.chmod(0o755)
    monkeypatch.setenv("GCLOUD", str(fake))
    chirp = cloud.GoogleChirp("google_chirp", {}, tmp_path)
    assert chirp.key() == "tok-auth-print-access-token"
    monkeypatch.setenv("GCLOUD", str(tmp_path / "missing"))
    with pytest.raises(DiarizerError, match="no credential"):
        chirp.key()


def test_ibm_matches_speaker_labels_to_words_by_start(tmp_path, monkeypatch):
    monkeypatch.setenv("IBM_STT_URL", "https://api.example.watson.cloud.ibm.com/instances/x/")
    result = {"results": [{"alternatives": [{"timestamps": [["hi", 0.0, 0.4], ["there", 0.5, 0.9]]}]},
                          {"alternatives": [{"timestamps": [["hello", 1.0, 1.5]]}]}],
              "speaker_labels": [{"from": 0.0, "to": 0.4, "speaker": 0}, {"from": 0.5, "to": 0.9, "speaker": 0},
                                 {"from": 1.0, "to": 1.5, "speaker": 1}]}
    sent = _stub(monkeypatch, tmp_path, "IBM_STT_API_KEY", [
        {"id": "r1", "status": "waiting"}, {"status": "processing"},
        {"status": "completed", "results": [result]}, {}])
    out = cloud.IBMWatson("ibm", {"max_calls": 1}, tmp_path).diarize(str(tmp_path / "a.wav"))
    assert "speaker_labels=true" in sent[0][0] and sent[0][1] == b"flac audio a"
    assert sent[-1][2] == "DELETE"
    assert out.turns == [Turn("0", 0.0, 0.9), Turn("1", 1.0, 1.5)]

def test_a_speaker_label_with_a_space_stays_one_rttm_field(tmp_path):
    dump_rttm({"m1": [Turn("Speaker 1", 0.0, 0.9), Turn("Speaker 2", 1.0, 1.5, "hello there")]}, tmp_path / "h.rttm")
    assert load_rttm(tmp_path / "h.rttm")["m1"] == [Turn("Speaker_1", 0.0, 0.9)]
    assert load_rttm(tmp_path / "h.rttm", "LEXEME")["m1"] == [Turn("Speaker_2", 1.0, 1.5, "hello_there")]


def test_a_paid_call_keeps_its_time_and_a_cached_one_adds_none(tmp_path, monkeypatch):
    _stub(monkeypatch, tmp_path, "SPEECHMATICS_API_KEY", [
        {"id": "j1"}, {"job": {"status": "running"}}, {"job": {"status": "done"}}, {"results": []}])
    sm = cloud.Speechmatics("speechmatics", {}, tmp_path)
    out = sm.diarize(str(tmp_path / "a.wav"))
    timing = json.loads((tmp_path / "cache" / "timing" / f"{out.meta['cache_key']}.json").read_text())
    assert timing["audio_bytes"] == 7 and timing["polls"] == 1 and timing["poll_sleep_s"] == 10
    assert timing["wall_s"] >= 0 and timing["started_utc"].endswith("+00:00")
    assert sorted(p.name for p in (tmp_path / "cache").iterdir()) == [f"{out.meta['cache_key']}.json", "timing"]
    sm.diarize(str(tmp_path / "a.wav"))  # cached, no reply left in the stub, so a call would fail
