<p align="center">
  <img src="docs/SD-Bench.png" alt="SD-Bench" width="200">
</p>

<p align="center">
  <a href="https://olewave.com/en/leaderboard/sd-bench"><img src="https://img.shields.io/badge/leaderboard-live-brightgreen" alt="Leaderboard"></a>
  <a href="https://github.com/olewave/sd-bench/actions/workflows/ci.yml"><img src="https://github.com/olewave/sd-bench/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-blue" alt="Apache 2.0 license"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11+">
</p>

# SD-Bench: A Benchmark for Speaker Diarization Models and APIs

<p align="right">
  <b> Click ⭐ at the top right to save SD-Bench into your speech toolbox. Save it now! ↗️</b><br>
  <b> 点击右上角⭐，将SD-Bench收藏进您的语音工具箱，现在就收藏! ↗️</b><br>
  <b> 오른쪽 상단의 ⭐를 클릭해 SD-Bench를 음성 툴박스에 저장하세요. 지금 바로! ↗️</b><br>
  <b> 右上の⭐をクリックして、SD-Bench を音声ツールボックスに保存しましょう。今すぐ！↗️</b><br>
  <b dir="rtl"> انقر على ⭐ في أعلى اليمين لحفظ SD-Bench في صندوق أدوات الكلام لديك. احفظه الآن! ↗️</b>
</p>

SD-Bench measures how well a system says who spoke when in a recording of
several people, and how much of that accuracy survives a distant microphone.
The reference is the speaker turns of the
[AMI Meeting Corpus](records/README.md#about-ami). The words and who said
them are the corpus's own annotation, and we add **no new annotation**. Their
times come from aligning each word again on its speaker's own headset with
[Olign](https://olewave.com/en/olign-olewaves-lancet-accurate-speech-to-text-forced-alignment-service/),
Olewave's forced aligner. The reference ships in this repository.

Every system runs on **two recordings of the same meeting**, the headset mix
and [one distant microphone](records/README.md#the-two-conditions)
(`headset`, `distant`). The reference is the same for both, so the gap between
the two numbers is what the room costs. Systems are scored in **two tracks
that never share a leaderboard**. A diarizer returns speaker turns, so only its
answer to who spoke when is tested. A speaker-attributed ASR returns words with
a speaker on each, so its score carries its recognition error too. This release
scores both.

**No system is told the answer.** A row never receives the number of speakers,
the speech regions or any other part of the reference. Every run is
reproducible from a single command.

**Nineteen systems scored**, nine open models and ten commercial APIs.

- **Diarizers**, returning speaker turns.
  [DiariZen](https://huggingface.co/BUT-FIT/diarizen-wavlm-large-s80-md-v2) of BUT Speech@FIT ·
  [NVIDIA Nemotron 3 Diarization](https://huggingface.co/nvidia/Nemotron-3-Diarization) ·
  [pyannote community-1](https://huggingface.co/pyannote/speaker-diarization-community-1) ·
  [WeSpeaker](https://github.com/wenet-e2e/wespeaker) ·
  [3D-Speaker](https://github.com/modelscope/3D-Speaker)
- **Open models that return words**, each with a speaker.
  [NVIDIA Nemotron 3.5 Transcribe](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B) ·
  [MOSS-Transcribe-Diarize](https://huggingface.co/OpenMOSS-Team/MOSS-Transcribe-Diarize) ·
  [Fun-ASR-Nano](https://huggingface.co/FunAudioLLM/Fun-ASR-Nano-2512) with CAM++ ·
  [Pandemonium](https://huggingface.co/BUT-FIT/Pandemonium) with Nemotron 3 Diarization
- **Commercial APIs** run over plain HTTPS with no vendor SDK.
  [Deepgram Nova-3](https://deepgram.com/),
  [Gemini Transcribe 1](https://ai.google.dev/gemini-api/docs/speech-to-text),
  [MAI-Transcribe 2.5](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/mai-transcribe),
  [ElevenLabs Scribe v3](https://elevenlabs.io/speech-to-text),
  [Speechmatics Enhanced](https://www.speechmatics.com/),
  [AssemblyAI STT-3.7](https://www.assemblyai.com/),
  [Azure Speech](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/fast-transcription-create),
  [Amazon Transcribe](https://aws.amazon.com/transcribe/),
  [Zoom Scribe Pro](https://www.zoom.com/en/products/ai-services/scribe-api/) and
  [IBM Watson Speech to Text](https://www.ibm.com/products/speech-to-text)
  have run on AMI dev and test, each on the headset mix and on the distant
  microphone.
  [Google Chirp 3](https://cloud.google.com/speech-to-text/v2/docs/chirp_3-model) and
  [A5S Async v1](https://aircaps.ai/models/a5s-async) are wired and not run yet.
  [pyannoteAI Precision-3](https://docs.pyannote.ai/api-reference/diarize) has run and joins the leaderboard at its next update.

**Results** are on the
[leaderboard](https://olewave.com/en/leaderboard/sd-bench), and the
[methodology](https://olewave.com/en/leaderboard/sd-bench/methodology) page
shows how each number is made.
[`records/`](records/README.md) describes the corpus, the two conditions and
the snapshots.

> **Licensed under the [Apache License 2.0](LICENSE).** Copyright 2026 Olewave,
> LLC. The name SD-Bench stays with Olewave, as [the name policy](#the-name)
> explains. Contributions are welcome under [`CONTRIBUTING.md`](CONTRIBUTING.md),
> and the AMI reference keeps its own licence, CC BY 4.0 ([`NOTICE`](NOTICE)).
> A row on the board follows the [board rules](docs/rules/board_rules.md).

---

## Install

```bash
uv venv --python 3.12 .venv && . .venv/bin/activate
uv pip install -e ".[test]"         # the scorer, the runner and pytest
```

That is enough to run the self-test and to score your own RTTM files. Each
system installs itself from its own recipe,
`evals/<kind>/<tool>/download_and_install.sh`, into its own environment. See
[`evals/README.md`](evals/README.md).

---

## Quickstart

```bash
sdbench selftest                    # prove the scoring chain with NO corpus and NO model
sdbench score ref.rttm hyp.rttm     # score any hypothesis against any reference
```

If you see `sdbench: command not found`, the venv is not active. Run
`. .venv/bin/activate`, or call `./bin/sdbench`, which always uses this
checkout.

`selftest` is the known-answer check on the measurement chain. Run it on a
fresh clone. It scores five oracle systems whose errors are prescribed, so
each number has one answer fixed in advance, and a broken chain fails loudly
instead of reporting plausible numbers.

`score` takes two RTTM files, or two folders of them. You can score any system
this way without writing an adapter.

```bash
sdbench score datasets/languages/en/ami/reference/test my_system/rttms
```

---

## Running it

```bash
evals/diarizers/pyannote/download_and_install.sh    # the system's own environment, once
sdbench run --system pyannote                       # AMI test on the headset mix, then its score
sdbench run --system pyannote --condition distant   # the same meetings from one distant microphone
sdbench run --system pyannote --subset dev          # the dev set, where settings are chosen
```

A run takes one system and one cell. It writes what the system returned and
the score into the cell's own folder.

```
evals/diarizers/pyannote/en/ami/test/headset/
  hyp.rttm            what the system returned
  scores.csv          the cell's row
  per_recording.csv   error seconds for each meeting
```

The hypothesis stays on disk, so a change to a metric is a **rescore**. It
takes seconds and calls no model and no paid endpoint.

```bash
sdbench run --system pyannote --score-only
```

Try a new adapter on two meetings before you spend a full run on it. A cut-down
run lands in a cell marked `.limit2`, so it can never be taken for a full one.

```bash
sdbench run --system nemotron --limit 2
```

AMI is **open, and you stage it yourself**. SD-Bench ships the meeting lists
and never the audio. [`datasets/prep/README.md`](datasets/prep/README.md) has
the commands, and `.sdbench.env` says where your copy is. A corpus that is not
staged stops the run with the variable to set. Nothing is fetched behind your
back.

---

## Where things live

```
sdbench/     the library, with the scorer, the adapter contracts and the runner
evals/       how each system is run, with recipes, environments and raw output
datasets/    meeting lists and per-corpus config, with prep/ for staging
docs/rules/  the board rules, the pre-release rules and the training-data questions
records/     what each published snapshot covers, numbers on the leaderboard
```

Every path below `evals/` shares one cell key,
`<lang>/<corpus>/<subset>/<condition>`.

| Path | Holds | Tracked? |
|---|---|---|
| `evals/<kind>/<tool>/config.yaml` | the recipe, with its version pin and settings | yes |
| `evals/<kind>/<tool>/<cell>/` | one run, with `hyp.rttm` and its scores together | no |
| `evals/<kind>/<tool>/cache/` | every answer a paid endpoint gave, so none is billed twice | no |

Nothing you run is tracked, so reproducing the benchmark leaves `git status`
clean. **Publishing is a separate, deliberate act.** Olewave posts the numbers
of a snapshot on the
[leaderboard](https://olewave.com/en/leaderboard/sd-bench) and names the
release that produced them.

Further reading. [`evals/README.md`](evals/README.md) explains how the systems
are run, [`datasets/README.md`](datasets/README.md) covers the conditions,
staging, the meeting lists and the reference, and
[`datasets/prep/README.md`](datasets/prep/README.md) has the commands that stage
the audio.

---

## Configuration

**There is no run config to write.** A recipe says how a system runs, a corpus
config says what the data is, and the command line names the cell.

- `evals/<kind>/<tool>/config.yaml` holds one system's version, adapter and
  settings.
- `datasets/languages/<lang>/<corpus>/config.yaml` holds one corpus's
  conditions and where its files sit under a staged root.
- `datasets/languages/<lang>/config.yaml` lists the corpora the board scores.

One file carries what is specific to you.

| File | Holds | Tracked? |
|---|---|---|
| `.sdbench.env` | what the **machine** is, with staged corpus roots and API keys | no (template in `.sdbench.env.example`) |

An exported variable always wins over the file.

```bash
SDBENCH_AMI_ROOT=/mnt/other/amicorpus sdbench run --system pyannote
```

---

## Metrics

SD-Bench scores under one setting for every row. **No collar** forgives a
turn that starts or ends a little off, and **overlapped speech is scored** for
every person talking, as in the DIHARD challenges. Two rules come from NIST's
Rich Transcription evaluations, where DER began.

- **A speaker's own pause of 0.3 s or less is speech.** The scorer joins such
  pauses in the reference, as NIST's `rttmSmooth.pl` did. A system's output is
  scored as it is given, as md-eval scores it.
- **Vocal sounds are not scored.** A laugh, a cough or another vocal sound the
  reference marks as a `NON-LEX` line is left out, as md-eval does by default.
  Its zone widens by up to 0.5 s on each side, never past the nearest edge of
  a reference turn or word, and not at all on a side that falls inside a word.
  [`datasets/prep/`](datasets/prep/README.md) adds AMI's own vocal sounds and
  words to the reference.

- **Diarization error rate** (`der_pct`). System speakers are first mapped one
  to one onto reference speakers so that the pairs share the most speech. DER
  is then the seconds of error over the seconds of reference speech, pooled
  over the meetings of a cell. It can pass 100.
- **Its three parts** say why a second was wrong. `miss_pct` is speech
  where the system reported fewer people than were talking, one person's time
  for each one left out. `fa_pct` is speech the system reported where the
  reference has less. `conf_pct` is speech given to the wrong person. The
  three add up to the DER.
- **Jaccard error rate** (`jer_pct`). Each reference speaker is scored
  against its best partner and every speaker weighs the same. A system that
  serves the two dominant talkers and loses the quiet third keeps a fair DER
  and pays here.
- **Speaker-labelled boundary F1** (`bf1_pct`), an auxiliary number. Every
  onset and every offset of every speaker is an event. A system event is a hit
  when it lies within 0.25 s of a reference event of the same kind and its
  speaker is the one DER mapped onto that reference speaker. Each reference
  event takes at most one hit, and events inside an unscored zone are left
  out. DER weighs a turn by its seconds, so a missed one-second reply costs
  little there. Here every turn edge counts the same. The 0.25 s is NIST's
  collar width, and on AMI it covers 93 to 95% of the disagreement between
  two independent forced aligners.
- **Speaker count error**, in three numbers. A meeting's error is the number of
  speakers the system reports minus the number in the reference, and every
  meeting weighs the same.
  - **Mean absolute error**, `spk_mae`, is how many speakers the count is off
    by, whichever way.
  - **Bias**, `spk_bias`, keeps the sign. Above zero the system reports too
    many people, and below zero too few. Errors in both directions cancel
    here, so read it beside the mean absolute error.
  - **Exact count**, `spk_exact_pct`, is the share of meetings with the right
    number.

  A system speaker counts however little it says, so one stray label costs a
  full speaker. A meeting the system returned nothing for counts as zero
  speakers. Nearly every AMI meeting has four people, so on AMI these numbers
  say little about how a system copes with other group sizes.
- **Word diarization error rate**, in two versions. WDER asks who said each
  word of the reference, so a system's turn edges matter only where they leave
  a word with no speaker at all. Each scored word goes to the system speaker
  that covers most of its time. When two or more cover it equally, the word is
  right only if one of them said it and each of them is talking during it.
  System speakers are paired one to one with reference speakers so that the
  most words are right. Fillers such as uh are not scored, and backchannels
  such as mm-hmm are. Only reference words are scored, so false alarm costs
  nothing here.
  - **WDER (AA)**, `wder_aa_pct`, counts wrong and missed words over every
    scored word, as the
    [Artificial Analysis Diarization Index](https://artificialanalysis.ai/articles/artificial-analysis-diarization-index)
    v1.1 does. AA is Artificial Analysis.
  - **WDER**, `wder_google_pct`, counts wrong words over the words a
    system gives to someone, the formula of El Shafey et al. at Google
    ([arXiv 1907.05337](https://arxiv.org/abs/1907.05337)). The formula scores
    the words aligned between two transcripts. A diarizer returns no words, so
    each reference word stands in for the system's own, and a missed word drops
    out as a deletion. A system that stays silent where it is unsure lowers this
    version, which is why Artificial Analysis counts missed words.
- **cpWER and tcpWER**, in two versions each, for a system that returns its
  own words as `LEXEME` lines in its RTTM. Each speaker's words are joined in
  time order on both sides, and speakers are paired one to one with the fewest
  errors. A system that returns only turns has none of the four.

  | | A right word under the wrong speaker costs two | It costs one |
  |---|---|---|
  | Times ignored | cpWER, `cpwer_chime_pct` | cpWER (AA), `cpwer_aa_pct` |
  | Words align only within 5 s | tcpWER, `tcpwer_chime_pct` | tcpWER (AA), `tcpwer_aa_pct` |

  cpWER and tcpWER clean the words on both sides with the text normalizer of the
  CHiME-8 challenge, so they compare with published results that use it. It
  writes out contractions and numbers, uses American spelling and leaves out
  fillers and sounds such as hmm and mm-hmm. It runs on each word by itself, and
  a word it splits gives its time in equal parts to the new words. The AA
  versions follow the word rule of WDER above, which is Artificial Analysis's.

  - **cpWER** is the CHiME-6 challenge's own (Watanabe et al.,
    [arXiv 2004.09249](https://arxiv.org/abs/2004.09249)). A right word under
    the wrong speaker is a deletion and an insertion.
  - **tcpWER** adds the 5 s collar of von Neumann et al.
    ([arXiv 2307.11394](https://arxiv.org/abs/2307.11394)), the setting the
    CHiME-8 challenge ranks on
    ([arXiv 2407.16447](https://arxiv.org/abs/2407.16447)).
    The limit forgives inexact word times without matching a word to the same
    word said much later. Its authors recommend 5 s for most systems.
  - **tcpWER (AA)** is what Artificial Analysis publishes as its cpWER. The
    words tcpWER leaves over are aligned again across all speakers,
    in time order and within the same 5 s. A right word under another speaker
    costs one error there, as does a different word, so leaving a word out
    never scores better than giving it to the wrong person.
  - **cpWER (AA)** runs the same second pass after cpWER, with no
    time limit.
- **Counts.** `ref_speech_s` is the denominator, the reference speech outside
  the unscored zones. `ref_words` is the denominator of WDER and the AA
  versions, the reference words their rule scores. `ref_words_chime8` is the
  denominator of cpWER and tcpWER. `n_recordings` and `n_absent`
  say how many meetings the cell holds and how many the system returned
  nothing for. An absent meeting stays in the denominator as missed speech,
  so skipping hard material costs the row.

`per_recording.csv` keeps the error seconds, the speaker counts and the right,
wrong and missed words of each meeting. Further analysis is part of Olewave's
analysis work, and this repository does not compute it. That covers confidence
intervals, rank ranges, collar variants and the split by overlap and by number
of speakers.

---

## Status

The roster is listed at the top. Every system on it but Google Chirp 3 has run on AMI dev
and test, each on the headset mix and on the distant microphone, and is scored
against the reference that ships here. Their numbers are on the
[leaderboard](https://olewave.com/en/leaderboard/sd-bench). The ten commercial APIs ran on 22 December 2026, and each
answer is what its endpoint returned that day.

**Olign gives accurate and cost-effective forced alignment and ASR with
timestamps**, and it gave this reference its word times. It is a hosted
service at a launch price of $0.18 per audio hour (list price $0.21), and every
new account comes with free credits. Register at
<https://dashboard.olewave.com/#signup> and create an API key under Profile → API
keys. SD-Bench itself needs no Olign account, since the reference ships here.

[`docs/rules/board_rules.md`](docs/rules/board_rules.md) says how a system joins
the board, and [`docs/rules/prerelease_rules.md`](docs/rules/prerelease_rules.md)
covers a model that is not public yet.

Reproduce the checks with `.venv/bin/python -m pytest -q` and
`sdbench selftest`.

---

## License

SD-Bench is licensed under the [Apache License 2.0](LICENSE). Copyright 2026
Olewave, LLC. [`NOTICE`](NOTICE) names the third-party material in the tree,
and the AMI reference keeps its licence, CC BY 4.0, beside it.

### The name

SD-Bench is a name of Olewave, LLC. Results that Olewave runs under the
published protocol are SD-Bench results. Results you produce with this code
are welcome, and you can describe them as scored with the SD-Bench scorer,
version 0.7. The Apache 2.0 license covers the code. The name stays with
Olewave.

### What this repository leaves out, and why

- **The corpus.** AMI is free to use under CC BY 4.0, and it is large.
  SD-Bench ships the meeting lists and the recipe that stages your own copy.
- **System outputs.** Every hypothesis stays on the machine that produced it,
  and the published tables hold numbers only.
- **Olewave's analysis tools.** The result tables of each snapshot, the code
  that builds them, the intervals and rank ranges, and the review of each
  row's training data are Olewave's own work. The scorer that produces every
  headline number is here in full.
- **Machine settings.** `.sdbench.env` holds your corpus paths and API keys.
  The tracked template is `.sdbench.env.example`.

### Getting the corpus

The **AMI Meeting Corpus** is distributed by the University of Edinburgh at
[groups.inf.ed.ac.uk/ami](https://groups.inf.ed.ac.uk/ami/corpus/) under
CC BY 4.0. The reference ships in this repository, under
[`datasets/languages/en/ami/reference/`](datasets/languages/en/ami/reference/README.md),
and is CC BY 4.0 as well. [`datasets/prep/README.md`](datasets/prep/README.md)
stages the audio.

### Systems under test

Each system is installed by its own recipe under its own terms, and SD-Bench
redistributes none of their code or weights. [`evals/README.md`](evals/README.md)
lists each recipe with its licence.

---

## Related benchmarks

Argmax published SDBench in 2025
([arXiv 2507.16136](https://arxiv.org/abs/2507.16136)), a suite that scores
diarization systems on 13 datasets and reports DER and speed. It has since
become [OpenBench](https://github.com/argmaxinc/OpenBench). SD-Bench shares
its goal and differs in protocol. It scores one setting per row with no
collar, pairs every headset cell with a distant one, asks every row four
training-data questions, and gives each maker a fixed number of places.

The [pyannote](https://github.com/pyannote/pyannote-audio) model cards report
DER on many corpora under the same strict setting, so the numbers can be read
side by side. The [DIHARD challenges](https://dihardchallenge.github.io/dihard3/)
introduced that setting and the Jaccard error rate.

[FA-Bench](https://github.com/olewave/fa-bench) is the sister benchmark for
word and phone timestamps. SD-Bench follows its rules and its layout.
