# Contributing to SD-Bench

SD-Bench is built from contracts and recipes. You add a component by dropping
in files, with few or no core edits. Each folder's README carries the full
recipe with code. In short,

- to **add an open model**, write `evals/diarizers/<name>/config.yaml`,
  `download_and_install.sh` and `worker.py`. No file in `sdbench/` changes.
  [`evals/README.md`](evals/README.md) shows the three files.
- to **add a commercial API**, subclass `CloudDiarizer` in
  `sdbench/diarizers/cloud.py`, add one line to
  `sdbench/diarizers/__init__.py::_REGISTRY`, and write its recipe.
- to **add a corpus**, write `datasets/languages/<lang>/<corpus>/config.yaml`
  with its lists, and name it in `datasets/languages/<lang>/config.yaml`.
  [`datasets/README.md`](datasets/README.md) has the fields.

A row on the leaderboard follows the [board rules](docs/rules/board_rules.md).
It needs a `data_use.yaml` beside its recipe, and CI checks it.

## Dev setup

```bash
uv venv --python 3.12 .venv && . .venv/bin/activate
uv pip install -e ".[test]"
.venv/bin/python -m pytest        # must be green before a PR
tools/ci.sh                       # the three CI jobs, as the pipelines run them
```

## CI

Every pull or merge request runs three jobs, the full `pytest`, the synthetic
`sdbench selftest`, and an advisory `ruff check`. Both pipelines,
`.github/workflows/ci.yml` on GitHub and `.gitlab-ci.yml` on GitLab, run them
through `tools/ci.sh`, so the same script checks your work before you push.

```bash
tools/ci.sh                 # all three jobs on a clean export of HEAD
tools/ci.sh lint            # one job
tools/ci.sh --worktree      # the working tree, uncommitted edits included
```

It runs them in `.venv-ci`, a Python 3.12 environment holding only what CI
installs, and exits non-zero when any job fails, lint included. Tests that
need an optional dependency or a staged corpus skip themselves, so the jobs
pass on a clean runner.

A pull request from outside Olewave that adds or updates a row also meets a
bot. The `pr-checklist` workflow runs `tools/check_pr.py` from `main`, never
the pull request's code. It reads the description and keeps one comment that
lists what is missing, an unticked box, a scored cell with no score or a
Hugging Face model with no pinned `revision`. Until nothing is missing, the
pull request carries the `waiting-on-maker` label, and the `stale` workflow
closes it after 21 days with the label and no change.

One test compares the DER here with `pyannote.metrics` on random recordings.
It skips unless that package is installed. Run it when you touch the scorer.

```bash
uv pip install pyannote.metrics && python -m pytest sdbench/score
```

## License

SD-Bench is licensed under the **Apache License 2.0** (see [LICENSE](LICENSE)
and [NOTICE](NOTICE)). Copyright 2026 Olewave, LLC.

## Contributions

You license your contribution under the Apache License 2.0, the licence of the
project, in the way section 5 of that licence describes. You keep your
copyright. Submit only work you have the right to license this way. If you
contribute as part of your job, your employer may own the code, so confirm
that they agree before you open the pull request.

New source files carry this header, below a shebang if there is one and above
the module docstring.

```python
# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
```

## Data

SD-Bench ships lists and recipes, never audio. A new corpus config must name
where a staged copy sits and must never fetch one. A recipe for a licensed
corpus says how to obtain it and stops when it is not staged.
