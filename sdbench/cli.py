# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0

"""sdbench command-line entrypoints.

Subcommands are thin. They parse arguments and dispatch into the module that
does the work, and that import is lazy, so ``--help`` stays fast.

    sdbench selftest                          # known answers, no corpus, no model
    sdbench score REF.rttm HYP.rttm           # the scorer alone, on files or folders
    sdbench run --system pyannote             # one system on one cell, then its score
    sdbench run --system pyannote --condition distant
    sdbench run --system pyannote --score-only   # rescore the saved hypothesis
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def load_env_file() -> None:
    """Apply ``.sdbench.env``, this machine's settings, to the environment.

    An exported variable always wins, so a one-off override needs no edit.
    Applied here and never by the library, so importing sdbench cannot pick up
    the settings of whatever checkout it is imported from.
    """
    path = Path(os.environ.get("SDBENCH_ENV_FILE")
                or Path(__file__).resolve().parents[1] / ".sdbench.env")
    if not path.is_file():
        return
    for raw in path.read_text().splitlines():
        key, sep, value = raw.strip().removeprefix("export ").partition("=")
        if sep and key.strip() and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def build_parser() -> argparse.ArgumentParser:
    from sdbench import __version__

    p = argparse.ArgumentParser(
        prog="sdbench",
        description="SD-Bench: who spoke when, scored against the corpus's own speaker "
        "turns, on a near and on a distant microphone.",
    )
    p.add_argument("--version", action="version", version=f"sdbench {__version__}")
    sub = p.add_subparsers(dest="command", metavar="<command>")

    st = sub.add_parser("selftest", help="known-answer check of the scoring chain, with no "
                                         "corpus and no model")
    st.add_argument("--out", default="summary/selftest", help="scratch output dir")

    sc = sub.add_parser("score", help="score a hypothesis RTTM against a reference RTTM")
    sc.add_argument("ref", help="reference RTTM file, or a folder of them")
    sc.add_argument("hyp", help="hypothesis RTTM file, or a folder of them")

    rn = sub.add_parser("run", help="run one system on one cell, then score it")
    rn.add_argument("--system", required=True, help="the name a recipe under evals/ declares")
    rn.add_argument("--corpus", default="ami")
    rn.add_argument("--subset", default=None, help="default: the corpus's configured subset")
    rn.add_argument("--condition", default=None, help="default: the corpus's first condition")
    rn.add_argument("--limit", type=int, default=None,
                    help="only the first N recordings, into a cell marked .limitN")
    rn.add_argument("--score-only", action="store_true",
                    help="rescore the saved hypothesis and call no system")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    load_env_file()
    if args.command == "selftest":
        from sdbench import selftest

        return selftest.cmd_selftest(args)
    from sdbench import runner

    return runner.cmd_score(args) if args.command == "score" else runner.cmd_run(args)


if __name__ == "__main__":
    sys.exit(main())
