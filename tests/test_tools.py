"""Tests for the yesai_ir CLI tools (visualize, diff)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from yesai_ir.tools.visualize import visualize  # noqa: E402
from yesai_ir.tools.diff import diff, format_diff  # noqa: E402


SAMPLE_IR = {
    "ir_version": "0.1",
    "module": {
        "name": "Sample",
        "source": {"language": "cobol", "file": "sample.cob", "program_id": "SAMPLE"},
        "globals": [
            {"name": "CTR", "type": {"kind": "FIXED_NUM", "digits": 4, "signed": True}},
            {"name": "NAME", "type": {"kind": "STRING", "length": 20}},
            {"name": "ITEMS", "type": {"kind": "ARRAY",
                                       "element": {"kind": "STRING", "length": 8},
                                       "size": 50, "length_field": "CTR"}},
        ],
        "functions": [{
            "name": "main", "params": [],
            "returns": {"kind": "FIXED_NUM", "digits": 1, "signed": True},
            "entry": "B1",
            "blocks": [
                {"id": "B1",
                 "ops": [{"op": "DISPLAY", "args": [
                     {"kind": "LITERAL", "value": "hi", "type_hint": "string"}]}],
                 "edge": {"kind": "GOTO", "target": "B2"}},
                {"id": "B2", "ops": [], "edge": {"kind": "RETURN"}},
            ],
        }],
    },
}


def test_visualize_renders_globals_and_blocks():
    out = visualize(SAMPLE_IR)
    assert "Module Sample" in out
    assert "CTR" in out
    assert "STR(8)[50,len=CTR]" in out  # ARRAY type-summary with length_field
    assert "main()" in out
    assert "block B1 [entry]" in out
    assert "DISPLAY" in out
    assert "→ B2" in out


def test_diff_no_changes_for_identical_irs():
    d = diff(SAMPLE_IR, SAMPLE_IR)
    assert all(not v for v in d.values())
    assert "(no structural differences)" in format_diff(d, "a", "b")


def test_diff_detects_added_global_and_function():
    other = json.loads(json.dumps(SAMPLE_IR))  # deep-copy
    other["module"]["globals"].append(
        {"name": "NEW_FIELD", "type": {"kind": "STRING"}}
    )
    other["module"]["functions"].append({
        "name": "helper", "params": [], "returns": {"kind": "FIXED_NUM", "digits": 1},
        "entry": "X", "blocks": [{"id": "X", "ops": [], "edge": {"kind": "RETURN"}}],
    })
    d = diff(SAMPLE_IR, other)
    assert any("NEW_FIELD" in g for g in d["globals_added"])
    assert "helper" in d["functions_added"]


def test_diff_detects_type_change():
    other = json.loads(json.dumps(SAMPLE_IR))
    other["module"]["globals"][0]["type"] = {"kind": "DECIMAL", "precision": 9, "scale": 2}
    d = diff(SAMPLE_IR, other)
    assert any("CTR" in entry and "INT" in entry and "DEC" in entry
               for entry in d["globals_type_changed"])
