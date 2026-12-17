# Where the AMI split comes from

The three lists are the **Full-corpus-ASR partition** of the AMI Meeting
Corpus, the split the corpus itself publishes for recognition work. SD-Bench
draws no split of its own.

| List | Meetings | Use |
|---|---|---|
| `train.list` | 136 | training, and never scored |
| `dev.list` | 18 | tuning. Choose every setting here |
| `test.list` | 16 | the score on the board |

Each line is one meeting name. No meeting sits in two lists. Every microphone
of a meeting belongs to the meeting's split, so the headset mix and the
distant microphone of `ES2004a` are both test data.

The lists match `lists/{train,dev,test}.meetings.txt` of the
[AMI diarization setup](https://github.com/BUTSpeechFIT/AMI-diarization-setup)
at commit `2509d89`, read on 9 December 2026. The pyannote, DiariZen and VBx
results on AMI use the same lists, so numbers can be read side by side.

Check the counts with one command.

```bash
wc -l datasets/languages/en/ami/split/*.list
```
