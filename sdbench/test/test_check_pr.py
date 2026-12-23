# Copyright 2026 Olewave, LLC
# SPDX-License-Identifier: Apache-2.0
"""tools/check_pr.py, the checklist gate for outside pull requests that add or update a row."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_pr", ROOT / "tools/check_pr.py")
cp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cp)
TEMPLATE = (ROOT / ".github/pull_request_template.md").read_text()
ROW = ["evals/diarizers/x/config.yaml"]
SCORES = ("\n| Cell | DER |\n|---|---|\n| AMI dev, headset | 18.2 |\n| AMI dev, distant | 22.0 |\n"
          "| AMI test, headset | 19.4 |\n| AMI test, distant | 23.1 |\n")


def test_untouched_template_lists_every_box_and_the_scores():
    items = cp.missing(TEMPLATE, ROW)
    assert sum(i.startswith("Not ticked") for i in items) == TEMPLATE.count("- [ ]") > 0
    assert sum("needs your score" in i for i in items) == 1


def test_filled_description_passes():
    body = TEMPLATE.replace("- [ ]", "- [x]")
    assert cp.missing(body + SCORES, ROW) == []
    assert cp.missing(body + "\n| en/ami/dev/headset | 18.2 |\n| en/ami/dev/distant | 22.0 |\n"
                             "| en/ami/test/headset | 19.4 |\n| en/ami/test/distant | 23.1 |\n", ROW) == []


def test_every_cell_needs_a_score():
    body = TEMPLATE.replace("- [ ]", "- [x]")
    items = cp.missing(body + SCORES.replace("| AMI test, distant | 23.1 |\n", "| AMI test, distant | |\n"), ROW)
    assert len(items) == 1 and "AMI test distant" in items[0] and "AMI dev" not in items[0]


def test_no_row_folder_no_checks():
    assert cp.missing("", ["README.md", "evals/README.md"]) == []


def test_deleted_checklist_is_named():
    assert any("is gone" in i for i in cp.missing("## Your scores" + SCORES, ROW))


def test_a_recipe_pins_its_hugging_face_model():
    unpinned = cp.unpinned
    hf = "diarizer:\n  model: org/some-model   # the maker's model\n"
    assert len(unpinned({"evals/diarizers/x/config.yaml": hf})) == 1
    assert unpinned({"evals/diarizers/x/config.yaml": hf + "  revision: a4d58de4\n"}) == []
    assert unpinned({"evals/diarizers/x/config.yaml": "model: pretrained_models/x.pt\nmodel: nova-3\n"}) == []


def test_the_recipes_on_main_pin_their_models():
    configs = {str(p): p.read_text() for p in ROOT.glob("evals/diarizers/*/config.yaml")}
    assert configs and cp.unpinned(configs) == []
