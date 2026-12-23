#!/usr/bin/env python3
# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""Check an outside pull request that adds or updates a leaderboard row.

The pr-checklist workflow runs this from main, never from the pull request, so
it runs no code from a fork. It reads the PR's description and file list through
the GitHub API. When a row folder changes, every box of the description's
checklist must be ticked, the score table must hold the maker's score on every
scored cell (board rule 1), and every recipe the PR adds or changes that loads a
Hugging Face model must pin its `revision`. The script keeps one comment on the
PR that lists what is missing, labels the PR waiting-on-maker until nothing is,
and fails while anything is. The stale workflow closes a PR that keeps the label
for 21 days.

    python tools/check_pr.py             in the workflow (GITHUB_EVENT_PATH, GH_TOKEN)
    python tools/check_pr.py BODY FILE   offline, BODY a file with the description

Adapted from FA-Bench's tools/check_pr.py.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROW = re.compile(r"evals/diarizers/[^/]+/")
MARK = "<!-- pr-checklist -->"
LABEL = "waiting-on-maker"
CHECKLIST = "## Adding or updating a leaderboard row?"
SCORES = "## Your scores"
RULES = "https://github.com/olewave/sd-bench/blob/main/docs/rules/board_rules.md"
# ponytail: the four AMI cells of launch, name a second corpus here when it is scored
CELLS = [(s, c) for s in ("dev", "test") for c in ("headset", "distant")]
# a Hugging Face id, org/name, as a recipe's model; a local file (one with an extension) is no id
HF_ID = re.compile(r"""^\s*(?:model|model_id|repo_id|hf_repo)\s*:\s*['"]?([A-Za-z0-9][\w.-]*/[\w.-]+?)['"]?\s*(?:#.*)?$""", re.MULTILINE)
FILE = re.compile(r"\.(pt|pth|ckpt|bin|tf|safetensors|onnx|nemo|zip)$")


def unpinned(configs):
    """Recipes, {path: text}, that name a Hugging Face model and no revision."""
    return [f"`{p}` loads `{m}` from Hugging Face without a `revision:`. Pin the model's commit, so a rerun "
            "loads the same weights." for p, t in sorted(configs.items())
            for m in [x for x in HF_ID.findall(t) if not FILE.search(x)][:1]
            if not re.search(r"^\s*revision\s*:\s*\S", t, re.MULTILINE)]


def _section(body, head):
    """The text under a `## ` heading, up to the next one, or None when the heading is gone."""
    i = body.find(head)
    if i < 0:
        return None
    rest = body[i + len(head):]
    j = rest.find("\n## ")
    return rest if j < 0 else rest[:j]


def missing(body, files, configs=None):
    """What the PR still lacks, one line each. Empty when it changes no row folder.
    configs holds the text of each recipe config.yaml the PR adds or changes."""
    if not any(ROW.match(f) for f in files):
        return []
    body = (body or "").replace("\r\n", "\n")
    out = []
    boxes = _section(body, CHECKLIST)
    if boxes is None or "- [" not in boxes:
        out.append(f"The checklist under \"{CHECKLIST[3:]}\" is gone. Copy it back from "
                   "`.github/pull_request_template.md` and tick each box.")
    else:
        out += [f"Not ticked yet. {m.strip()}" for m in re.findall(r"^\s*- \[ \]\s*(.+)$", boxes, re.MULTILINE)]
    table = [ln.lower() for ln in (_section(body, SCORES) or "").splitlines()
             if ln.lstrip().startswith("|") and re.search(r"\d\.\d", ln)]
    gaps = [f"AMI {s} {c}" for s, c in CELLS
            if not any(re.search(rf"\b{s}\b", ln) and c in ln for ln in table)]
    if gaps:
        cells = gaps[0] if len(gaps) == 1 else ", ".join(gaps[:-1]) + " and " + gaps[-1]
        out.append(f"The table under \"{SCORES[3:]}\" needs your score on {cells}, one row per cell "
                   "with the cell's name and its number.")
    return out + unpinned(configs or {})


def comment(items):
    if not items:
        return f"{MARK}\nEverything the checklist asks for is in place. Thank you. We rerun the recipe next."
    lines = "\n".join(f"- {x}" for x in items)
    return (f"{MARK}\nThank you for the pull request. **We merge it once every item below is done.** "
            f"Ticking a box is not enough where the item asks for content. The bot looks for the content."
            f"\n\n{lines}\n\n"
            f"Edit the description and this comment updates by itself. The board rules are at {RULES}. "
            f"A pull request labelled `{LABEL}` closes after 21 days without a change.")


def _gh(*args, data=None, must=False):
    r = subprocess.run(["gh", "api", *args], input=data, capture_output=True, text=True, check=False)
    if must and r.returncode:   # a failed read must not pass the PR
        sys.exit(f"gh api {args[0]} failed: {r.stderr.strip()}")
    return r.stdout


def main(argv):
    if len(argv) == 3:
        items = missing(Path(argv[1]).read_text(), [argv[2]])
        print(comment(items))
        return 1 if items else 0
    pr = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["pull_request"]
    repo, n = os.environ["GITHUB_REPOSITORY"], pr["number"]
    changed = _gh(f"repos/{repo}/pulls/{n}/files", "--paginate", "--jq", '.[] | .status + " " + .filename',
                  must=True).split("\n")
    files = [x.split(" ", 1)[1] for x in changed if x]
    head = pr["head"]["repo"]["full_name"], pr["head"]["sha"]
    configs = {f: _gh(f"repos/{head[0]}/contents/{f}?ref={head[1]}", "-H", "Accept: application/vnd.github.raw",
                      must=True)   # read as text, never run
               for st, f in (x.split(" ", 1) for x in changed if x)
               if st != "removed" and ROW.match(f) and f.endswith("config.yaml")}
    items = missing(pr.get("body"), files, configs)
    ids = _gh(f"repos/{repo}/issues/{n}/comments", "--paginate", "--jq",
              f'.[] | select(.body | startswith("{MARK}")) | .id', must=True).split()
    if items or ids:   # no comment at all on a PR that never missed anything
        body = json.dumps({"body": comment(items)})
        if ids:
            _gh("-X", "PATCH", f"repos/{repo}/issues/comments/{ids[0]}", "--input", "-", data=body, must=True)
        else:
            _gh("-X", "POST", f"repos/{repo}/issues/{n}/comments", "--input", "-", data=body, must=True)
    if items:
        _gh("-X", "POST", f"repos/{repo}/labels", "-f", f"name={LABEL}", "-f", "color=fbca04")  # 422 once it exists
        _gh("-X", "POST", f"repos/{repo}/issues/{n}/labels", "-f", f"labels[]={LABEL}")
    else:
        _gh("-X", "DELETE", f"repos/{repo}/issues/{n}/labels/{LABEL}")
    print("\n".join(items) or "nothing missing")
    return 1 if items else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
