#!/usr/bin/env python3
"""accountsystem demo — load pre-built IR, emit Java, diff against expected.

This example skips the COBOL frontend (parser + AST + cobol_to_ir) which
lives in the closed-source yesAI codebase. The IR JSON files in this
directory show what that frontend produces; this script demonstrates how
to drive only the open-source emitters.

Run:  python3 run.py
Expected output:  3 files OK, 0 differences.
"""
from __future__ import annotations

import json
import sys
from difflib import unified_diff
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))

from yesai_ir.emitters.java import emit_project  # noqa: E402


def main() -> int:
    ir_modules = []
    for ir_file in sorted(HERE.glob("*.ir.json")):
        ir_modules.append(json.loads(ir_file.read_text()))

    files = emit_project(ir_modules)
    expected_dir = HERE / "expected"

    diffs = 0
    for name, src in sorted(files.items()):
        expected_file = expected_dir / name
        if not expected_file.is_file():
            print(f"  + {name} (no expected file — new helper?)")
            continue
        expected = expected_file.read_text()
        if src == expected:
            print(f"  ✓ {name} ({len(src)} chars)")
        else:
            diffs += 1
            print(f"  ✗ {name} differs")
            for line in list(unified_diff(
                expected.splitlines(keepends=True),
                src.splitlines(keepends=True),
                fromfile="expected/" + name, tofile="generated/" + name,
            ))[:40]:
                print(f"    {line}", end="")
    print()
    if diffs == 0:
        print(f"OK — {len(files)} files emitted, all match expected")
        return 0
    print(f"FAIL — {diffs} file(s) differ")
    return 1


if __name__ == "__main__":
    sys.exit(main())
