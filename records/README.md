# Results

SD-Bench publishes its numbers on the
**[leaderboard](https://olewave.com/en/leaderboard/sd-bench)**. This
repository holds the scorer, the system adapters and the dataset definitions.
The result tables of each snapshot and the detailed analysis behind them are
kept by Olewave and are no part of the open release.

## Snapshots

Every snapshot scores AMI test on the headset mix and on the distant
microphone. AMI dev is where each API's one setting is chosen.

| Snapshot | Systems | Cells |
|---|---|---|
| December 2026, scored by 0.6.0 | 13, three open models and ten commercial APIs | AMI test headset, AMI test distant |
| 28 December 2026, scored by 0.7.0 | 19, nine open models and ten commercial APIs | AMI test headset, AMI test distant |

Each snapshot names the release that produced it. cpWER and tcpWER changed their
word rule in 0.7.0, so theirs don't compare across the two.

## Retired rows

A row leaves the board when a newer version of the same system takes its place, under rule 3 of the
[board rules](../docs/rules/board_rules.md). Its last board scores stay here, with the date it left.

| System | Version | Track | Last board score | Rank on its last day | Left the board | Replaced by |
|---|---|---|---|---|---|---|
| none yet | | | | | | |

## Use of AMI

Each row answers whether AMI's train, dev and test meetings went into the system. Olewave publishes a short summary of
its review of each row at [olewave.com](https://olewave.com/en/leaderboard/sd-bench/data-use), and the full review, with
its sources and history, is available on request. The rules behind the answers are open, in
[`docs/rules/data_use.md`](../docs/rules/data_use.md).

## About AMI

The AMI Meeting Corpus is about 100 hours of meetings, most of them with four
people around a table. Every participant wore a headset microphone, and
microphone arrays on the table recorded the room. The University of Edinburgh
distributes it under CC BY 4.0.

What makes it the reference here is how it was annotated. People transcribed
every word, each speaker from that speaker's own headset channel, so **who
said each word is known by construction**. No annotator had to tell two voices
apart by ear.

The times need a few honest sentences. The corpus timed its words with
**forced alignment**, a recognizer run on each headset channel with the
transcript in hand, and those times leave no gap between the words of a turn,
even across a pause you can hear. SD-Bench aligns the same words again on the
same headset channels with **Olign v1.3.1**, Olewave's forced aligner. So the
words and their speakers are human work, and the turn boundaries are a
machine's reading of clean close-talk audio. Every word is speech, a speaker's
own pause of 0.3 s or less is joined into the turn, as NIST did, and laughter
and other vocal sounds are neither speech nor scored.

**Olewave makes Olign and runs this board.** So the reference was checked
against an independent re-alignment, the labels NTT made with the Montreal
Forced Aligner (Horiguchi et al., 2025). On the 16 test meetings, with the same
0.3 s join, NTT's labels hold 6.79 h of speaker time and Olign's 6.69 h, and
both rank the three open models in the same order. The `only_words` reference
of the [AMI diarization setup](https://github.com/BUTSpeechFIT/AMI-diarization-setup)
of BUT Speech@FIT keeps the corpus's own times, holds 8.53 h, and is the set
most papers report. Its numbers are not comparable with this board's.
[`datasets/prep/ami_nist_reference.py`](../datasets/prep/ami_nist_reference.py)
writes it in the same form, so any row can be scored on both.

Read the numbers with that in mind.

- **Speaker confusion is the firm number.** It asks whether speech went to the
  right person, and no boundary convention moves it much.
- **Missed speech and false alarm carry the convention.** Scored with no
  collar, they also measure how closely a system's turn edges follow the
  corpus's alignment. A system that bridges a pause longer than 0.3 s pays
  false alarm for it.

Scored here are **dev (18 meetings)** and **test (16 meetings)** of the
corpus's own Full-corpus-ASR partition. The 136 train meetings are never
scored.

## The two conditions

Both conditions are recordings of the same meetings, scored against the same
reference.

| Condition | Source | What it is |
|---|---|---|
| `headset` | `Mix-Headset` | The corpus's own mix of every participant's headset microphone. Each voice is close and dry |
| `distant` | `Array1-01` | One microphone of the first table array. Every voice arrives with the room's reverberation, and quiet talkers sink toward the noise |

The gap between a system's two numbers is what the room costs it. Every table
shows both on one row.
