# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

"""``sdbench run`` and ``sdbench score``. One system on one cell, then its score.

A cell is ``<lang>/<corpus>/<subset>/<condition>``, and everything about one
cell sits in one directory under the system's recipe.

    evals/diarizers/<tool>/en/ami/test/headset/
        hyp.rttm            what the system returned, kept
        scores.csv          the cell's row
        per_recording.csv   error seconds per recording, for intervals and rank ranges

The hypothesis is kept on disk, so a change to a metric is a rescore
(``--score-only``) that takes seconds and calls no model and no paid endpoint.

The dataset definitions and the recipes are read from the checkout this
package sits in, ``datasets/`` and ``evals/`` beside ``sdbench/``.
"""

from __future__ import annotations

import csv
import os
import sys
from pathlib import Path

import yaml

from sdbench import __version__
from sdbench.schema import Turn, dump_rttm, load_rttm
from sdbench.score.der import score_cell

ROOT = Path(__file__).resolve().parents[1]

#: The shapes a recipe takes under evals/. The official recipe, a variant of
#: it, and a historical version kept runnable. Named positionally, so a
#: config.yaml deep inside a tool's venv is never mistaken for a recipe.
_RECIPE_GLOBS = ("*/*/config.yaml", "*/*/exps/*/config.yaml", "*/*/v*/config.yaml")


def find_recipe(name: str) -> tuple[Path, dict]:
    """A recipe is found by the name it declares, never by its directory name."""
    for pattern in _RECIPE_GLOBS:
        for cfg_path in sorted((ROOT / "evals").glob(pattern)):
            cfg = yaml.safe_load(cfg_path.read_text()) or {}
            if cfg.get("name") == name:
                return cfg_path.parent, cfg
    raise SystemExit(f"no recipe under evals/ declares name: {name}")


def find_corpus(corpus: str) -> tuple[Path, dict]:
    hits = sorted((ROOT / "datasets/languages").glob(f"*/{corpus}/config.yaml"))
    if not hits:
        raise SystemExit(f"no corpus {corpus!r} under datasets/languages/")
    return hits[0].parent, yaml.safe_load(hits[0].read_text())


def _staged(name: str, what: str) -> Path:
    """A staged path from the environment. Unset fails loudly, and nothing is fetched."""
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"{name} is not set. It names {what}. Put it in .sdbench.env, "
                         "as datasets/prep/README.md explains.")
    return Path(value)


def _turns(path: Path, kind: str = "SPEAKER") -> list[Turn]:
    return [t for ts in load_rttm(path, kind).values() for t in ts]


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def describe(row: dict) -> str:
    def pct(x: float | None) -> str:
        return "n/a" if x is None else f"{x:.2f}%"

    cp = ("" if row["cpwer_aa_pct"] is None else
          f"cpWER {pct(row['cpwer_chime_pct'])}, cpWER (AA) {pct(row['cpwer_aa_pct'])}, "
          f"tcpWER {pct(row['tcpwer_chime_pct'])}, tcpWER (AA) {pct(row['tcpwer_aa_pct'])}   ")
    return (f"DER {row['der_pct']:.2f}%  (missed {row['miss_pct']:.2f}, false alarm "
            f"{row['fa_pct']:.2f}, confusion {row['conf_pct']:.2f})   JER {row['jer_pct']:.2f}%   "
            f"boundary F1 {row['bf1_pct']:.2f}%   "
            f"speaker count error {row['spk_mae']:.2f}, bias {row['spk_bias']:+.2f}, "
            f"exact {row['spk_exact_pct']:.1f}%   "
            f"WDER (AA) {pct(row['wder_aa_pct'])}, WDER {pct(row['wder_google_pct'])}   {cp}"
            f"{row['n_recordings']} recordings, {row['n_absent']} absent, "
            f"{row['ref_speech_s'] / 3600:.2f} h of reference speech")


def cmd_score(args) -> int:
    row, _ = score_cell(load_rttm(args.ref), load_rttm(args.hyp),
                        load_rttm(args.ref, "NON-LEX"), load_rttm(args.ref, "LEXEME"),
                        load_rttm(args.hyp, "LEXEME"))
    print(describe(row))
    return 0


def cmd_run(args) -> int:
    from sdbench.diarizers import get_adapter

    recipe_dir, recipe = find_recipe(args.system)
    corpus_dir, corpus = find_corpus(args.corpus)
    subset = args.subset or corpus["subset"]
    condition = args.condition or next(iter(corpus["audio"]))
    if condition not in corpus["audio"]:
        raise SystemExit(f"{args.corpus} has no condition {condition!r}; it has {list(corpus['audio'])}")
    recordings = (corpus_dir / "split" / f"{subset}.list").read_text().split()
    cell = f"{corpus_dir.parent.name}/{args.corpus}/{subset}/{condition}"
    if args.limit:
        # A cut-down run never lands in the cell a full run is published from.
        recordings, cell = recordings[: args.limit], f"{cell}.limit{args.limit}"
    cell_dir = recipe_dir / cell

    env = f"SDBENCH_{args.corpus.upper()}"
    # The reference ships with the corpus config. SDBENCH_<CORPUS>_REF scores against another one.
    ref_root = Path(os.environ.get(f"{env}_REF") or corpus_dir / "reference")
    ref_files = {rec: ref_root / corpus["reference"].format(subset=subset, rec=rec) for rec in recordings}
    ref = {rec: _turns(f) for rec, f in ref_files.items()}
    vocal = {rec: _turns(f, "NON-LEX") for rec, f in ref_files.items()}
    words = {rec: _turns(f, "LEXEME") for rec, f in ref_files.items()}

    failed: list[str] = []
    if not args.score_only:
        audio_root = _staged(f"{env}_ROOT", "the staged corpus audio")
        items = {rec: str(audio_root / corpus["audio"][condition].format(rec=rec))
                 for rec in recordings}
        missing = [a for a in items.values() if not Path(a).is_file()]
        if missing:
            raise SystemExit(f"{len(missing)} of {len(items)} audio files are missing, "
                             f"the first is {missing[0]}")
        out = get_adapter(recipe, recipe_dir).diarize_corpus(items)
        failed = [rec for rec in recordings if rec not in out]
        dump_rttm({rec: o.turns + o.words for rec, o in out.items()}, cell_dir / "hyp.rttm")

    row, per = score_cell(ref, load_rttm(cell_dir / "hyp.rttm"), vocal, words,
                          load_rttm(cell_dir / "hyp.rttm", "LEXEME"))
    row = {"system": recipe["name"], "cell": cell, **row, "scorer": __version__}
    _write_csv(cell_dir / "scores.csv", [row])
    _write_csv(cell_dir / "per_recording.csv", per)
    print(f"{recipe['name']} on {cell}\n  {describe(row)}\n  {cell_dir.relative_to(ROOT)}/scores.csv")
    if failed:
        print(f"{len(failed)} recording(s) came back with nothing: {' '.join(failed)}",
              file=sys.stderr)
    return 1 if failed else 0
