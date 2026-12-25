# SD-Bench board rules

Version 0.2.0, a draft open for feedback. 25 December 2026.

The published board lists the systems by company name and doesn't rank them yet. Where a rule speaks of a rank or a rank range, it says how the board will work once it ranks. Tell us what to change in a [GitHub issue](https://github.com/olewave/sd-bench/issues).

These rules decide which systems hold a row on the [SD-Bench leaderboard](https://olewave.com/en/leaderboard/sd-bench). They apply to every maker in the same way, for open and hosted systems alike. The [pre-release rules](prerelease_rules.md) cover scoring a model before its launch.

The rules follow the [FA-Bench board rules](https://github.com/olewave/fa-bench/blob/main/docs/rules/board_rules.md), version 1.3.0, and change only what diarization changes.

## The principle

The board is free and will stay free. Before a row goes on it, we check how the system was trained and tuned, and that check takes time. So each maker gets a fixed number of places, and each place shows the maker's current work.

## Six terms

**Maker.** Whoever builds and releases the system. A maker can be a company, a lab or a single person, and every rule applies to each the same way. For example, a speech company is a maker, and so is a student who releases a diarizer on their own. A person who submits a system built at their company counts as that company.

**Track.** One of the board's two tasks. Track 1 is diarization, which hears the audio and says who spoke when. Track 2 is speaker-attributed ASR, which hears the audio and says who said what. A system that returns words with a speaker on each can hold a row on both.

**System.** One method from one maker. A new speaker encoder, new training data or a new checkpoint inside the same method makes a new version of the same system. For example, a release that keeps its method but retrains its segmentation model on more meetings is a new version of the same system.

**Size.** One of several sizes a maker ships. A size counts as its own system on a track when it has at most half the parameters of the largest size and still ranks with it there. Ranking with it means its rank range on the board overlaps the largest size's range, or sits above it. Such a size keeps the larger model's accuracy at a fraction of the cost, and readers want to see that. A smaller size that ranks below the larger one is a version of the same system. For example, a maker ships a large model and a small model of one design. If the large model's rank range is 2 to 4 and the small model's is 3 to 5, the small model is a system apart. If the small model's range is 8 to 10, it shares the large model's place, and the maker picks which of the two the place shows.

**Setting.** An option of one version, such as a clustering threshold or the shortest turn a system reports. For example, the pause that joins a hosted system's words into turns is a setting. A system shows one setting on the board, as rule 4 says.

**Recipe.** The config that pins a version, its revision and its settings. For example, `evals/diarizers/pyannote/config.yaml` runs pyannote's community-1 pipeline with its default settings.

## The rules

1. **A row costs nothing and comes by pull request.** Open a PR on [github.com/olewave/sd-bench](https://github.com/olewave/sd-bench). It adds a recipe, and an adapter if the system needs one. It reports your own numbers on every scored cell, and it answers the training-data questions of rule 6. The scored cells are the dev and test sets of each corpus on each of its conditions. At launch that is four cells, AMI dev and test, each on the headset mix and on the distant microphone. We run the recipe again on our hardware, and the row goes live when the two runs agree.

2. **Each maker holds at most two places on each track, and the two must be different systems.** Two systems differ when they use different architectures, or when one is a smaller size that counts as its own system under the Size term above. Two versions or two settings of one system never fill two places. A system on both tracks takes one place on each. For example, a maker with a clustering pipeline and an end-to-end model can hold both of its Track 1 places with them.

3. **Versions of one system share one place.** The newest public version takes the place, even when an earlier version scores higher. The earlier row leaves the board when the newer row goes live. A place belongs to one track, so an earlier row stays on a track until a newer version reaches that track too. For example, when a maker's version 4 goes live, its version 3 leaves the board on the same day.

4. **The board shows one setting per row, and no row is told the answer.** You pick the recipe your row runs, and that one setting runs every test set and every condition. A row can't switch settings by corpus or by microphone. No row receives the number of speakers, the speech regions or any other part of the reference. Your other settings stay in the repository as recipes anyone can run. We score each row's output exactly as its recipe returns it. SD-Bench adds no voice activity detection, joins no turns and drops no short turns. Any such step belongs to the maker's recipe, where it runs on every cell. For example, a recipe that is told each meeting has four speakers is a recipe off the board.

5. **A retired row keeps its numbers.** Its last board scores go into the Retired rows table of [`records/README.md`](../../records/README.md), with the date it left the board.

6. **Every row answers four training-data questions.** Was SD-Bench's test set used for training? Was it used for tuning? Was its dev set used for training? Was its train set used for training? Answer them for each dataset in `data_use.yaml` in your row's folder, copied from [the template](templates/data_use.yaml). [`data_use.md`](data_use.md) says what each question means, and CI checks the file. The board shows each answer with its source, and asks each question the other way round, so a clean system reads Yes there. Your `no` shows as a green Yes, your `yes` as a yellow No, and `not disclosed` as an orange Unstated. [`data_use.md`](data_use.md) gives the full mapping. A missing answer shows as Unstated, so telling us never costs you more than staying silent. Every answer is the maker's own statement. We check it against the maker's public papers, model cards, code and configs, and the board shows what we find. The board links each answer to its source, so the maker stands behind it in public. If a later source contradicts an answer, the board changes it and says why. For example, a model card that says AMI was used without naming the meetings gives `not disclosed`, which the board shows as Unstated. For example, a diarizer whose clustering threshold was chosen partly on AMI test meetings answers `yes` to the tuning question, a yellow No on the board.

7. **Tune on the dev sets.** We ask every row to choose its settings without SD-Bench's test sets. The dev set is there for tuning, listed in [`ami/split/dev.list`](../../datasets/languages/en/ami/split/dev.list) under `datasets/languages/en/`. If a setting was chosen on test audio, we ask you to choose it again on the dev set. When the dev set picks the same value, report the sweep in the PR, and the answer becomes `no`, a green Yes on the board. Until then the row keeps its rank, and its test-tuning answer is `yes`, which the board shows as a yellow No under Tuning free of test data. AMI's split is the corpus's own and has been public for years, so a choice made on its test meetings counts whenever it was made.

8. **One update per place each month.** Each rerun takes us real time, and we would rather spend it on new models than on a stream of small updates to the same one. So we rerun at most one pull request per maker for each place in a calendar month. Two reruns of the same place also sit at least 20 days apart, so a rerun on the 31st and another on the 1st can't both happen. A later PR for the same place waits in order for its turn, so nothing is turned away. A fix that we ask for in a review, or a rerun that failed on our side, doesn't count. A maker with two places can update both in the same month.

## Olewave's own systems

Olewave runs the board. A system that Olewave makes is listed unranked at the end of its table, and no rank, chart or count includes it. Its training-data review is the maker's own and says so at its top.

## Questions

Ask about these rules in a [GitHub issue](https://github.com/olewave/sd-bench/issues). The answer stays public, so every maker
reads the same one.

## Changes

- **0.2.0, 25 December 2026.** The board opens with both tracks, by company name and without ranks. The rules stay a draft while we collect feedback, so this replaces the 1.0.0 posted earlier the same day. No rule changes.
- **0.1.1, 15 December 2026.** Rule 4 says we score each row's output exactly as its recipe returns it, with no step of ours added.
- **0.1.0, 9 December 2026.** First draft, from the FA-Bench board rules 1.3.0. Rule 4 adds that no row is told the answer. Rule 7 counts a choice made on AMI test meetings whenever it was made. A section covers Olewave's own systems.
