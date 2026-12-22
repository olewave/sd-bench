# The AMI reference

SD-Bench scores AMI against these files. There is one RTTM file per meeting
for the 18 dev and 16 test meetings of the corpus's Full-corpus-ASR
partition, in NIST's form.

## What a file holds

| Line | What it is |
|---|---|
| `SPEAKER` | One speaker's speech. A speaker's own gap of 0.3 s or less is joined, as NIST's `rttmSmooth.pl -s 0.3` did |
| `LEXEME` | One word, with Olign's times. Word edges bound the zones that are not scored |
| `NON-LEX` | One of AMI's vocal sounds, a laugh, a cough or another sound. It is neither speech nor scored. A mark with no length gets 0.01 s |

## How it was made

1. **Words and speakers.** They come from the AMI manual annotations 1.6.2.
   Each speaker's words are taken without punctuation or vocal sounds, the
   word set of BUT's `only_words`.
2. **Times.** Each speaker's words are cut into chunks at pauses over 0.5 s,
   none longer than 30 s. Each chunk's stretch of that speaker's own headset
   channel, with up to 0.3 s of context on each side, goes to Olign v1.3.1 with
   the chunk's words. The word times Olign returns are kept. A chunk Olign
   cannot align keeps AMI's own times. That happened to 1 of 7,581 chunks on
   test and none of 8,656 on dev. The calls went to Olign API v1 on 22
   December 2026 UTC, when it served v1.3.1. Olign's answers do not name the
   release, so the version comes from the date. Release 0.5.0 shipped the
   same build on Olign v1.2.2, called between 10 and 15 December 2026.
   Before any call, each speaker must be loudest on their own headset during
   their own words. AMI's `meetings.xml` names the wrong headset for all
   four speakers of IB4002, a dev meeting, so its words were aligned on the
   headsets they are loudest on.
   Where Olign put a chunk's first or last word at the very edge of its clip,
   the speech may run past it, so the chunk was sent again. It was joined
   with the speaker's next chunk where the clip stopped between the two, and
   given 1.0 s of context where the 0.3 s stopped it. That was 648 clips on
   dev and 386 on test.
3. **Turns.** Words that touch are joined, and then each speaker's own gaps of
   0.3 s or less.
4. **Vocal sounds.** They are AMI's own, from the same annotations.

The builder calls Olign, so it is kept in Olewave's records and not here.
These files are its output, and anyone can score against them without Olign.

## Who made it, and the check

Olign is Olewave's forced aligner, and Olewave runs SD-Bench. So the
reference was checked against an independent re-alignment of the same words,
the labels NTT made with the Montreal Forced Aligner (Horiguchi et al., 2025,
[nttcslab-sp/diar-forced-alignment](https://github.com/nttcslab-sp/diar-forced-alignment)).
These are the 16 test meetings, each with the same 0.3 s join.

| Reference | Speaker time | Order of the three open models |
|---|---|---|
| This one, Olign v1.3.1 | 6.69 h | Nemotron 3, DiariZen, pyannote community-1 |
| NTT's, Montreal Forced Aligner | 6.79 h | The same |
| BUT's `only_words`, AMI's own times | 8.53 h | pyannote community-1, DiariZen, Nemotron 3 |

AMI's own times leave no gap between the words of a turn, even across a
pause you can hear. BUT's `only_words` keeps them and is the set most papers
report. [`datasets/prep/README.md`](../../../../prep/README.md) writes it in
this same form, so any row can be scored on both.

## License

These files are derived from the manual annotations 1.6.2 of the
[AMI Meeting Corpus](https://groups.inf.ed.ac.uk/ami/corpus/), University of
Edinburgh, licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). They are
distributed under CC BY 4.0 as well, not under the Apache License of the
code. What changed from the annotations is that the word times were aligned
again by Olign v1.3.1, the words were joined into speaker turns, and the files
were written as RTTM.
