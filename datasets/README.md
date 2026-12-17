# datasets, the canonical dataset config and split definitions

One folder per corpus, grouped by language, with a language-level config
beside them.

```
datasets/languages/en/
  config.yaml          which corpora the board scores
  <corpus>/
    config.yaml        that corpus's own config (default subset, conditions, reference)
    split/<name>.list  membership, one recording name per line
datasets/prep/         how to stage a copy, with the commands
```

This folder says what the data **is**. [`prep/`](prep/README.md) says how you
**stage** it.

## Conditions

A condition is one recording of the same event. AMI has two, `headset` and
`distant`. Both are scored against the same reference, so a table can show how
much of a system's accuracy survives the room. A corpus with a single
recording per event has one condition, `origin`.

A cell is `<lang>/<corpus>/<subset>/<condition>`.

```bash
sdbench run --system pyannote --corpus ami --subset test --condition distant
```

## Staging

SD-Bench ships lists, references and recipes, never audio. You stage each
corpus and say where it is in the gitignored `.sdbench.env`.

```bash
SDBENCH_AMI_ROOT=/data/amicorpus
```

A corpus whose reference ships here reads it from `<corpus>/reference/`.
`SDBENCH_<CORPUS>_REF` points a run at another reference instead.

With no root set, a run stops and names the variable. Nothing is fetched. A
licensed corpus that joins later follows the same rule, and its prep page will
say how to obtain it.

## Splits

Split membership is defined by the `.list` files. Read them, and never
re-derive membership from name patterns. Each `split/README.md` says where its
split came from.

## The reference

The words and speakers of a reference are the corpus's own annotation.
SD-Bench adds none. Each corpus config names the reference set it uses, and
[`records/README.md`](../records/README.md) says how that set was made and what
it can and cannot measure.

## Adding a corpus

Drop in the folder, write its `config.yaml` with `subset`, `audio` and
`reference`, add its lists, and name it in `<lang>/config.yaml`. No code
changes. Every row's `data_use.yaml` must then answer for it, and
`tools/check_data_use.py` says so.
