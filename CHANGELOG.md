# Changelog

## Unreleased

- **A5S Async v1 has an adapter.** `a5s` uploads a meeting to AirCaps AI, reads the words with
  their speakers, and deletes the transcript and the upload from the service. It has not run yet.
- **pyannoteAI Precision-3 has run on all four AMI cells.** A new adapter, `precision`, calls
  pyannoteAI's API with word-level segments. Matías Di Bernardo of pyannoteAI chose that
  setting and answered the data use questions.
- **Pandemonium has run on all four AMI cells.** Nemotron 3 Diarization finds the
  speakers, and BUT's recognizer writes the words of each one with their times.
- **The leaderboard holds nineteen systems, scored by 0.7.0.** Fourteen of them
  return words and are scored on who said what.

## 0.7.0, 28 December 2026

cpWER and tcpWER now clean words with the CHiME-8 challenge's rule, so both
change for every system. Rescore a hypothesis you scored with 0.6.0. You don't
need to run the system again. Five open models join as recipes, and each row
gains the speaker count error.

- **cpWER and tcpWER use CHiME-8's word rule.** Both sides go through the
  challenge's text normalizer, which writes out contractions and numbers, uses
  American spelling and leaves out sounds such as hmm and mm-hmm. The scores now
  compare with published ones that use the same rule. They change for every
  system, so `cpwer_chime_pct` and `tcpwer_chime_pct` from 0.6.0 and earlier do
  not compare with these. `ref_words_chime8` holds their new denominator. WDER,
  cpWER (AA) and tcpWER (AA) keep their word rule and their values.
- **3D-Speaker has run on all four AMI cells.** It clusters speaker embeddings,
  adds overlap from pyannote's segmentation model and returns turns with no words.
- **WeSpeaker has run on all four AMI cells.** It clusters speaker embeddings
  and returns turns with no words.
- **Fun-ASR-Nano has run on all four AMI cells.** FunASR's own pipeline cuts
  the meeting at its silences, transcribes each piece and clusters the speakers.
- **MOSS-Transcribe-Diarize 0.9B has run on all four AMI cells.** One model writes the words,
  the speakers and the times of a whole meeting together.
- **NVIDIA Nemotron 3.5 Transcribe has run on all four AMI cells.** A speech language model that
  writes the words and the speakers of a whole meeting in one pass.
- **Speaker count error joins the row.** `spk_mae` is the mean absolute error of
  the number of speakers, `spk_bias` the mean signed error and `spk_exact_pct`
  the share of meetings with the right number. No other score changes.
- **The leaderboard opens without ranks.** It scores thirteen systems on who
  spoke when, and the ten that return words on who said what, with 0.6.0. It
  lists them by company name. The board rules and the pre-release rules stay
  drafts, version 0.2.0, while we collect feedback on them and on the metrics.
- **The checklist bot skips our own branches.** It checks a pull request from a
  fork and skips one whose branch is in this repository. Before, it went by the
  author's membership, which GitHub hides when the membership is private.
- **Google Chirp 3 can't take a whole AMI meeting.** Google's batch service
  refuses audio over 20 minutes, and 30 of the 34 dev and test meetings are
  longer, so the row stays not run. The adapter now signs in through `gcloud`,
  raises when Google refuses a file, and no longer caches a refusal as an
  answer.

## 0.6.0, 25 December 2026

Ten commercial APIs join the three open diarizers, each run on AMI dev and
test. The AMI reference is now timed by Olign v1.3.1. Scores go on the
leaderboard and not in this repository.

- **Established metrics go by their plain names.** WDER is the formula of El
  Shafey et al. (2019), cpWER is the CHiME-6 challenge's and tcpWER is
  MeetEval's with a 5 s collar. Only Artificial Analysis's versions keep a
  bracket, as in WDER (AA). The CSV columns keep their names.

- **A bot checks outside pull requests that add or update a row.** The
  `pr-checklist` workflow runs `tools/check_pr.py` from `main`, never the
  pull request's code, as FA-Bench does. It names each unticked box, each of
  the four AMI cells with no score and each Hugging Face model with no pinned
  `revision`, and labels the pull request `waiting-on-maker` until nothing is
  missing. The `stale` workflow closes one that keeps the label for 21 days.
- **The AMI reference is timed by Olign v1.3.1.** The same words, speakers and
  vocal sounds as in 0.5.0, aligned again on each speaker's own headset by
  Olign v1.3.1 in place of v1.2.2, on 22 December 2026. One of 7,581 test
  chunks keeps AMI's own times, against two before, and none of 8,656 on dev.
  The test meetings hold 6.69 h of speaker time. A row scored on the 0.5.0
  reference needs a rescore and not a new run, since its hypothesis does not
  change.
- **Deepgram Nova-3 runs.** The first commercial API on AMI dev and test, each
  on the headset mix and on the distant microphone, 68 requests on 22 December
  2026. Its one setting, `max_gap_s`, is 0.2 s, chosen on dev.
- **A system's words reach the word scores.** An adapter that returns words with
  their speakers passes them on, and the hypothesis holds them as `LEXEME`
  lines beside the turns, so cpWER and tcpWER score the system. Deepgram is the
  first. Before, its hypothesis held turns only and those scores were empty.
- **Gemini Transcribe 1 runs.** A new adapter, `gemini`, calls Google's
  Interactions API in verbatim mode with a speaker on each word, and sends a
  whole meeting in one request as lossless FLAC. It ran on AMI dev and test,
  each on the headset mix and on the distant microphone, 68 requests on 22
  December 2026.
- **MAI-Transcribe 2.5 runs.** A new adapter, `mai_transcribe`, calls Azure
  Speech's fast transcription endpoint with Microsoft AI's model and diarization
  on. Speakers come on phrases, so each word takes its phrase's speaker. It ran
  on AMI dev and test, each on the headset mix and on the distant microphone, 68
  requests on 22 December 2026. Its one setting, `max_gap_s`, is 0.3 s, chosen
  on dev.
- **ElevenLabs Scribe v3 runs.** A new adapter, `elevenlabs`, calls ElevenLabs'
  speech-to-text endpoint with `diarize` on, and each word carries a speaker. It
  ran on AMI dev and test, each on the headset mix and on the distant
  microphone, 68 requests on 22 December 2026. Its one setting, `max_gap_s`, is
  0.5 s, chosen on dev.
- **Speechmatics Enhanced runs.** A new adapter, `speechmatics`, runs a
  Speechmatics batch job with `diarization: speaker`, and each word carries a
  speaker. It ran on AMI dev and test, each on the headset mix and on the
  distant microphone, 68 requests on 22 December 2026. Its one setting,
  `max_gap_s`, is 0.2 s, chosen on dev.
- **AssemblyAI STT-3.7 runs.** A new adapter, `assemblyai`, uploads the audio to
  AssemblyAI and polls a transcript with `speaker_labels` on, and each word
  carries a speaker. It ran on AMI dev and test, each on the headset mix and on
  the distant microphone, 68 requests on 22 December 2026. Its one setting,
  `max_gap_s`, is 0.4 s, chosen on dev.
- **Azure Speech runs.** A new adapter, `azure_speech`, calls the fast
  transcription endpoint MAI-Transcribe uses, with Azure's own model and
  diarization on. It ran on AMI dev and test, each on the headset mix and on the
  distant microphone, 68 requests on 22 December 2026. Its one setting,
  `max_gap_s`, is 0.75 s, chosen on dev.
- **Amazon Transcribe runs.** A new adapter, `aws_transcribe`, runs an Amazon
  Transcribe batch job with `ShowSpeakerLabels` through the aws CLI, from an S3
  copy deleted afterwards. It ran on AMI dev and test, each on the headset mix
  and on the distant microphone, 68 requests on 22 December 2026. Its one
  setting, `max_gap_s`, is 0.25 s, chosen on dev.
- **Zoom Scribe Pro runs.** A new adapter, `zoom_scribe`, calls Zoom Scribe in
  fast mode with diarization on, from an S3 link that lasts an hour. Speakers
  come on segments, so each word takes its segment's. It ran on AMI dev and
  test, each on the headset mix and on the distant microphone, 68 requests on 22
  December 2026. Its one setting, `max_gap_s`, is 0.5 s, chosen on dev.
- **Google Chirp 3 is wired, not run yet.** A new adapter, `google_chirp`, runs
  a Speech-to-Text v2 batch job with Chirp 3 and `diarizationConfig`, from a
  Cloud Storage copy deleted afterwards.
- **IBM Watson Speech to Text runs.** A new adapter, `ibm`, runs an IBM Watson
  asynchronous recognition with `speaker_labels` on and matches the speakers to
  the words by start time. It ran on AMI dev and test, each on the headset mix
  and on the distant microphone, 68 requests on 22 December 2026. Its one
  setting, `max_gap_s`, is 0.4 s, chosen on dev.
- **Each paid call's time is kept.** Beside each cached answer,
  `cache/timing/<key>.json` holds when the call started, its wall time, the
  audio's size, and how much of the time was retry backoff and the sleep
  between polls of a batch job, as FA-Bench keeps it. Answers cached before this
  have no timing file.

## 0.5.0, 17 December 2026

The first release. It holds the scorer, the AMI reference and the recipes of
three open diarizers, each run on AMI dev and test. The leaderboard opens with
the first snapshot.

- **Scorer.** Diarization error rate with its three parts and the Jaccard
  error rate, with no collar and overlap scored. The DER parts equal
  `pyannote.metrics` to the float on random recordings, and the JER follows
  DIHARD's dscore.
- **NIST's rules and boundary F1.** A speaker's own pause of 0.3 s or less is
  speech in the reference, and vocal sounds marked as `NON-LEX` are not
  scored, as md-eval does. On AMI test with Olign's word times, DER is within
  0.03 to 0.06 points of md-eval v22 once scored over md-eval's span. The rest
  of the gap is md-eval dropping a zone that starts where another ends.
  Speaker-labelled boundary F1 at 0.25 s joins the row as `bf1_pct`.
- **Zones stop at word edges, as md-eval's do.** The reference now carries
  AMI's words as `LEXEME` lines. Without them a laugh inside a long turn took
  up to 0.5 s of words on each side out of scoring, 1,666 s of speaker time on
  AMI test, and DER came out 0.6 to 1.2 points low.
  `datasets/prep/ami_nist_reference.py` writes the AMI reference in this form.
- **Word scores, each in two versions.** WDER gives each scored reference word
  to the system speaker that covers most of it. WDER (AA), `wder_aa_pct`,
  counts wrong and missed words, as the Artificial Analysis Diarization Index
  v1.1 does. WDER (Google), `wder_google_pct`, counts wrong words over the
  words given to someone, the formula of El Shafey et al. (2019) at Google.
  cpWER and tcpWER score a system that returns its words as `LEXEME` lines.
  cpWER (CHiME-6), `cpwer_chime_pct`, ignores times, and tcpWER (CHiME-8),
  `tcpwer_chime_pct`, aligns words only within 5 s. Both count a right word
  under the wrong speaker twice. cpWER (AA) and tcpWER (AA), `cpwer_aa_pct`
  and `tcpwer_aa_pct`, align the words those leave over a second time and
  count it once. tcpWER (AA) is what Artificial Analysis publishes as cpWER.
  cpWER (CHiME-6) equals MeetEval's `cpwer` and tcpWER (CHiME-8) its `tcpwer`
  on 300 random recordings. A version is named metric (institute), and AA is
  Artificial Analysis. The reference's `LEXEME` lines now keep their words, so
  fillers are left out.
- **Self-test.** `sdbench selftest` scores five oracle systems against answers
  fixed in advance.
- **Adapters.** One contract for diarizers. Open models run in their own
  interpreter through a worker, and commercial APIs run over plain HTTPS with
  a response cache and a spend cap. Recipes for pyannote community-1,
  NVIDIA Nemotron 3 Diarization and DiariZen, each run on all four AMI cells,
  and an adapter for Deepgram Nova-3, not run yet.
- **Runner.** `sdbench run` takes one system and one cell and keeps the
  hypothesis, so a metric change is a rescore.
- **Dataset.** AMI dev and test on two conditions, the headset mix and one
  distant microphone.
- **The reference is Olign's re-timing of AMI's words, and it ships here.**
  AMI's own word times leave no gap between words, so a speaker's pauses
  count as speech. Olign v1.2.2 aligned the same words and speakers again on each
  speaker's own headset, and the turns follow NIST's 0.3 s join. The files
  are under `datasets/languages/en/ami/reference/`, CC BY 4.0. Olewave makes
  Olign and runs the board, so the check is NTT's independent alignment,
  6.79 h of speaker time on test against Olign's 6.69 h, with the same order
  of models. BUT's `only_words` reference, 8.53 h, is still what most papers
  report, and `SDBENCH_AMI_REF` scores against it for comparison.
- **IB4002 aligned on the right headsets.** AMI's `meetings.xml` names the
  wrong headset for all four speakers of this dev meeting, so Olign had
  aligned their words on other speakers' microphones. The reference builder
  now checks that each speaker is loudest on their own headset before any
  call, and IB4002 was aligned again. The test meetings all passed the
  check, so the board does not move.
- **A second look at clip edges.** A chunk whose first or last word Olign put
  at the edge of its clip went again, joined with the speaker's next chunk or
  with 1.0 s of context, 1,033 clips in all. Speaker time barely moves, and
  every DER rises by 0.05 to 0.34 points with the order unchanged.
- **Rules.** Drafts of the board rules, the pre-release rules and the
  training-data questions, from FA-Bench's, with a CI check of every row's
  `data_use.yaml`.
