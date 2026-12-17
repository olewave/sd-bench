# Staging AMI

You need the audio of the dev and test meetings. It is free, under CC BY 4.0.
The reference ships in this repository, so there is nothing else to stage.

## The audio

Each meeting needs two files, the headset mix and the first microphone of the
first table array.

```bash
cd /path/to/sd-bench
AMI=/data/amicorpus
for m in $(cat datasets/languages/en/ami/split/dev.list datasets/languages/en/ami/split/test.list); do
  for mic in Mix-Headset Array1-01; do
    wget -c -P "$AMI/$m/audio" \
      "https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/$m/audio/$m.$mic.wav"
  done
done
```

That is 68 files for the 34 meetings. If the mirror has moved, the
[corpus download page](https://groups.inf.ed.ac.uk/ami/download/) builds the
same list. Pick the meetings of the two lists and the streams "Headset mix"
and "Array1-01".

You don't need the train meetings to score. Stage them only when you train.

## The reference

It is under [`datasets/languages/en/ami/reference/`](../languages/en/ami/reference/README.md),
one RTTM file per dev and test meeting, already in NIST's form. Its README says
how it was made.

## Tell SD-Bench where the audio is

```bash
cp .sdbench.env.example .sdbench.env
echo SDBENCH_AMI_ROOT=/data/amicorpus >> .sdbench.env
```

## Check the staging

Score the reference against itself. Every number must be zero, and the count
must be 16 meetings.

```bash
REF=datasets/languages/en/ami/reference/test
sdbench score "$REF" "$REF"
```

Then run any system on two meetings.

```bash
sdbench run --system pyannote --limit 2
```

## BUT's reference, for comparison

The `only_words` set of the AMI diarization setup of BUT Speech@FIT keeps the
corpus's own word times and is the set most papers report. To score a row on
it as well, write it in the same form. The vocal sounds and words come from
the AMI manual annotations, CC BY 4.0 too.

```bash
git clone https://github.com/BUTSpeechFIT/AMI-diarization-setup /data/AMI-diarization-setup
git -C /data/AMI-diarization-setup checkout 2509d8933721023fab4def2618aabd5c28eb82e9
wget -c -P /data https://groups.inf.ed.ac.uk/ami/AMICorpusAnnotations/ami_public_manual_1.6.2.zip
unzip -q -d /data/ami_manual /data/ami_public_manual_1.6.2.zip
python datasets/prep/ami_nist_reference.py /data/AMI-diarization-setup/only_words/rttms \
    /data/ami_manual/words /data/ami_reference_nist
SDBENCH_AMI_REF=/data/ami_reference_nist sdbench run --system pyannote --score-only
```

A `--score-only` run writes over the cell's scores, so copy them aside first
if you want both.
