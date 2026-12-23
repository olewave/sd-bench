## What this pull request does

<!-- One or two sentences. -->

## Adding or updating a leaderboard row?

A bot checks this list and the score table below, and one comment says what is still missing. The [board rules](https://github.com/olewave/sd-bench/blob/main/docs/rules/board_rules.md) explain each item.

- [ ] The row's folder holds `data_use.yaml`, copied from [`docs/rules/templates/data_use.yaml`](https://github.com/olewave/sd-bench/blob/main/docs/rules/templates/data_use.yaml) and filled in. CI fails without it.
- [ ] `python tools/check_data_use.py` passes.
- [ ] Settings chosen by a score were chosen on the dev split ([training and tuning data](https://github.com/olewave/sd-bench/blob/main/docs/rules/data_use.md)), and the sweep is linked below.
- [ ] The recipe is told nothing about the reference. It receives no speaker count and no speech regions ([board rule 4](https://github.com/olewave/sd-bench/blob/main/docs/rules/board_rules.md)).
- [ ] Your own scores on every scored cell are below.

## Your scores

<!-- One row per cell with its DER, such as "AMI test, headset | 19.4". At launch the cells are AMI dev and test, each on headset and distant. -->
