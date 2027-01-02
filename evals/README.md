# evals, how each system is run and what it produced

`sdbench/` is the benchmark's code. **`evals/` is the record of running it.**
For every system it holds the environment it ran in, the parameters it was
given and the output it produced. Nothing here is imported by the package. A
run can be re-read, re-scored or audited entirely from this directory.

| The question | What answers it |
|---|---|
| in what environment? | `<kind>/<tool>/download_and_install.sh` and `requirements.lock` |
| with what parameters? | `<kind>/<tool>/config.yaml`, the recipe |
| on what data? | the cell's path, `<lang>/<corpus>/<subset>/<condition>` |
| driven how? | `sdbench run --system <name>` |
| producing what? | `<cell>/hyp.rttm` **and** its scores, one cell per directory |

Every hypothesis is kept, so a metric change is a **rescore**
(`sdbench run --system <name> --score-only`) and never a re-run.

## Layout

```
evals/diarizers/pyannote/
  download_and_install.sh     one-shot environment setup
  config.yaml                 the recipe, with version pin, settings and adapter
  worker.py                   what runs inside that interpreter
  venv/                       its own interpreter
  en/ami/test/
    headset/   hyp.rttm  scores.csv  per_recording.csv
    distant/
```

Recipes are grouped by contract. `diarizers/` holds Track 1. Track 2 gets its
own folder when it opens. A system owns its subtree, so a variant and an older
version sit under the system they belong to.

```
evals/diarizers/pyannote/                 the official, current recipe
evals/diarizers/pyannote/exps/oracle_n/   a variant with its own settings, off the board
evals/diarizers/pyannote/v3.1/            a historical version, kept runnable
```

A recipe is found by the **name it declares** in `config.yaml`, never by its
directory name. Outputs, caches, logs and environments are gitignored. Tracked
here are the recipes, meaning `config.yaml`, `download_and_install.sh`,
`worker.py`, `requirements.lock` and `data_use.yaml`.

## Adding an open model

An open model needs a folder and no code in `sdbench/`. Write three files.

```yaml
# evals/diarizers/<tool>/config.yaml
name: mytool
adapter: subprocess
access: open
version: "1.0"
params:
  venv: venv
  model: org/model
```

`download_and_install.sh` builds `venv/` beside it. `worker.py` runs inside
that venv, reads a manifest of `<recording>\t<audio path>` lines and writes
one `<recording>.rttm` per meeting. Copy [`diarizers/pyannote/`](diarizers/pyannote/)
and change the model call. Then try it on two meetings.

```bash
evals/diarizers/mytool/download_and_install.sh
sdbench run --system mytool --limit 2
```

A row on the board also needs `data_use.yaml` in the same folder
([`docs/rules/data_use.md`](../docs/rules/data_use.md)).

## Every tool runs in its own interpreter

No adapter imports its tool into SD-Bench's process. Packages that share a
process share a dependency resolution, and these conflict. In FA-Bench,
installing one tool into the shared venv once moved transformers and torch
under two others, so their published numbers were set by a neighbour's
install. Each tool declares its interpreter in `params.venv`, and the adapter
refuses to run without it.

| Tool | Interpreter |
|---|---|
| pyannote, nemotron, nemotron_transcribe, moss, fun_asr | `<tool>/venv` |
| diarizen, wespeaker, 3dspeaker, pandemonium | `<tool>/venv`, with its code checked out in `<tool>/repo` |
| deepgram, gemini, mai_transcribe, elevenlabs, speechmatics, assemblyai, azure_speech, aws_transcribe, zoom_scribe, precision, a5s, google_chirp, ibm | none, HTTPS from the shared venv. gemini and ibm also need ffmpeg. aws_transcribe, zoom_scribe and precision also need the aws CLI |

## Commercial endpoints

A hosted system is a paid HTTPS service instead of a checkpoint. It is wired
through `sdbench/diarizers/cloud.py` with **no vendor SDK and no venv**. Every
one of these APIs is plain HTTPS and JSON that `urllib` can speak.

They differ from an open model in ways the code has to answer for.

**A call costs money, so nothing is ever called twice.** Every response is
cached under `evals/diarizers/<tool>/cache/`, keyed by the SHA-256 of the
audio bytes plus the model and every request option that can change the
answer. A rescore and a restart after a crash both hit the cache and cost
nothing. Change the model or an option and the key changes, so the cache
cannot serve a stale configuration.

**A key is a secret and this repo is public.** Credentials come from the
environment only, under the names `.sdbench.env.example` lists. A recipe can
point at a different variable with `params.key_env`. Nothing reads a key out
of a tracked config even if one is written there.

**`params.max_calls` caps a recipe while a key is being tried.** `max_calls: 0`
allows no call at all, so a cached cell replays with no risk of a bill.

**They are not reproducible the way an open checkpoint is.** The model behind
an endpoint can change without notice and without a version number, so a row
records what the service returned on the date of the run and nothing stronger.
Each recipe declares `access: commercial`, so the distinction is data.

**Most of them return words, and Track 1 scores turns.** A speech-to-text API
labels each word with a speaker. `turns_from_words` joins a speaker's
consecutive words into one turn when the pause between them is at most
`params.max_gap_s`. A word of another speaker always ends the turn. The pause
is the row's one setting. Choose it on the dev set. It is applied after the
vendor answered, so a sweep over it costs nothing.

```bash
sdbench run --system deepgram --subset dev                # one paid pass
sdbench run --system deepgram --subset dev --score-only   # every later look is free
```

**A meeting is one long request.** AMI's meetings run up to an hour, so a cell
is 16 or 18 requests. Check each vendor's limit on file size and duration
before a sweep. An endpoint that needs the audio cut into pieces also needs
its speakers linked across the pieces, and that linking is part of the system
under test.

### Before a paid sweep

Every paid sweep runs on an account and under that vendor's terms. Check these
five points before the first paid call. For the published records, Olewave
manages every vendor account, and a new paid sweep starts only after Olewave
confirms the list for that vendor.

1. **The account is the organisation's.** It belongs to Olewave, or to the
   organisation that will publish your scores, and one named person controls
   its plan and its settings.
2. **The vendor keeps no audio for training.** Where a request can carry the
   opt-out, the recipe sets `data_opt_out: true`.
3. **The terms allow benchmarking and publishing the scores.** Read the
   vendor's current terms on the day of the sweep and keep the date. Some
   vendors forbid benchmarking outright, and others allow it on conditions you
   must meet when you publish.
4. **The credit covers the whole sweep.** The four launch cells are 68
   requests, the 34 dev and test meetings on two microphones.
5. **The key stays in `.sdbench.env`.** Never print it, commit it or pass it
   on a command line, where the shell history keeps it.

## Licences of the systems under test

SD-Bench's own code is Apache 2.0. The systems it runs are not part of it.
Each recipe fetches its tool and its weights from upstream into its own
environment, under the upstream terms, and SD-Bench redistributes none of
them. The table records what each recipe fetches, checked in December 2026.
Read the upstream terms before you run a row commercially.

| Recipe | Code | Weights or model | Worth knowing |
|---|---|---|---|
| `pyannote` | pyannote.audio, MIT | pyannote/speaker-diarization-community-1, CC BY 4.0 | gated, accept the conditions on the model page |
| `nemotron` | NeMo, Apache 2.0 | nvidia/Nemotron-3-Diarization, OpenMDW 1.1 | not gated |
| `diarizen` | DiariZen, MIT | BUT-FIT/diarizen-wavlm-large-s80-md-v2, CC BY-NC 4.0 | the weights are for non-commercial use |
| `nemotron_transcribe` | NeMo, Apache 2.0, served by vLLM | nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B, OpenMDW 1.1 | not gated. Needs one GPU with 80 GB or more, and 67 GB of disk for the weights |
| `moss` | MOSS-Transcribe-Diarize, Apache 2.0 | OpenMOSS-Team/MOSS-Transcribe-Diarize, Apache 2.0 | not gated. It runs the model code of its Hugging Face page, at a fixed commit |
| `fun_asr` | FunASR, MIT | FunAudioLLM/Fun-ASR-Nano-2512, funasr/fsmn-vad and funasr/campplus, all Apache 2.0 | not gated |
| `wespeaker` | WeSpeaker, Apache 2.0 | Wespeaker/wespeaker-voxceleb-resnet221-LM, Apache 2.0, and Silero VAD, MIT | not gated |
| `3dspeaker` | 3D-Speaker, Apache 2.0 | CAM++ and FSMN VAD, Apache 2.0, and pyannote/segmentation-3.0, MIT | segmentation-3.0 is gated, accept the conditions on the model page |
| `pandemonium` | Pandemonium and NeMo, both Apache 2.0 | BUT-FIT/Pandemonium, CC BY 4.0, and nvidia/Nemotron-3-Diarization, OpenMDW 1.1 | not gated. English, up to 8 speakers |
| `deepgram` | a web API, called over HTTPS | the vendor's service | the vendor's terms of service apply to every call |
| `gemini` | a web API, called over HTTPS | the vendor's service | the Gemini API terms apply to every call. Use a paid tier, since Google may use free-tier input to improve its products |
| `mai_transcribe` | a web API, called over HTTPS | the vendor's service | Microsoft's terms for Azure apply to every call. A customer who offers a competing service and publishes benchmarks of it waives its own benchmark restrictions toward Microsoft |
| `elevenlabs` | a web API, called over HTTPS | the vendor's service | ElevenLabs' terms apply to every call. They bar using the service or its output to build a competing product, and name no ban on benchmarking |
| `speechmatics` | a web API, called over HTTPS | the vendor's service | Speechmatics' terms apply to every call. They bar using it to build a competing product, and count performance results among confidential information |
| `assemblyai` | a web API, called over HTTPS | the vendor's service | AssemblyAI's terms apply to every call. Section 2.4(f) bars competitive analysis and benchmarking, read on 22 December 2026 |
| `azure_speech` | a web API, called over HTTPS | the vendor's service | Microsoft's terms for Azure apply to every call, the same as for `mai_transcribe` |
| `aws_transcribe` | a web API, called over HTTPS | the vendor's service | the AWS Service Terms apply to every call. Section 1.8 allows benchmarks, and a published one must include what is needed to replicate it |
| `zoom_scribe` | a web API, called over HTTPS | the vendor's service | Zoom's Terms of Service apply to every call. Section 8(vi) bars using the service to build or benchmark a competitive product or service |
| `precision` | a web API, called over HTTPS | the vendor's service | pyannoteAI's terms apply to every call. The version of 22 October 2026, read on 28 December 2026, names no ban on benchmarking. It bars using the results to train a similar diarization program |
| `a5s` | a web API, called over HTTPS | the vendor's service | AirCaps AI's terms apply to every call. They allow benchmarking the service and publishing the results, read on 31 December 2026. They bar using its output to train or improve a speech model |
| `google_chirp` | a web API, called over HTTPS | the vendor's service | Google Cloud's terms apply to every call |
| `ibm` | a web API, called over HTTPS | the vendor's service | IBM's terms apply to every call. Its general Cloud Services Agreement could not be read on 22 December 2026, and its federal versions name no ban on benchmarking |

## Splits

**Membership is defined by committed lists and never by code.** They are
`datasets/languages/en/ami/split/*.list`, one meeting name per line.

| Corpus | Cell | Meetings | Use |
|---|---|---|---|
| AMI | `train` | 136 | training, never scored |
| AMI | `dev` | 18 | tuning |
| AMI | `test` | 16 | the board |

Runs evaluate `dev` and `test` only. A number measured on `train` says nothing
about generalisation.
