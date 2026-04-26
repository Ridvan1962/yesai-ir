"""Structural diff of two yesAI-IR modules.

Usage:  python -m yesai_ir diff <a.ir.json> <b.ir.json>

Compares globals (added/removed/type-changed) and functions (added/removed +
per-function block-count delta). Useful when iterating on a frontend to see
how IR-level output changes between versions.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def _by_name(items: list[dict]) -> dict[str, dict]:
    return {it["name"]: it for it in items}


def _type_summary(t: dict) -> str:
    """Compact one-line type for diff output (matches visualize._type_str)."""
    k = t.get("kind", "?")
    if k == "FIXED_NUM":
        return f"INT({t.get('digits','?')},{'S' if t.get('signed') else 'U'})"
    if k == "DECIMAL":
        return f"DEC({t.get('precision','?')},{t.get('scale','?')})"
    if k == "STRING":
        return f"STR({t.get('length','?')})" if "length" in t else "STR"
    if k == "ARRAY":
        return _type_summary(t.get("element", {})) + f"[{t.get('size','?')}]"
    return k


def diff(a: dict, b: dict) -> dict:
    """Return a dict of structural differences between IR a and IR b."""
    out: dict[str, list] = {
        "module_renamed": [], "globals_added": [], "globals_removed": [],
        "globals_type_changed": [], "functions_added": [], "functions_removed": [],
        "functions_blocks_delta": [],
    }
    ma, mb = a.get("module", {}), b.get("module", {})
    if ma.get("name") != mb.get("name"):
        out["module_renamed"] = [ma.get("name"), mb.get("name")]

    ga, gb = _by_name(ma.get("globals", [])), _by_name(mb.get("globals", []))
    for n in sorted(set(gb) - set(ga)):
        out["globals_added"].append(f"{n} : {_type_summary(gb[n]['type'])}")
    for n in sorted(set(ga) - set(gb)):
        out["globals_removed"].append(f"{n} : {_type_summary(ga[n]['type'])}")
    for n in sorted(set(ga) & set(gb)):
        if _type_summary(ga[n]["type"]) != _type_summary(gb[n]["type"]):
            out["globals_type_changed"].append(
                f"{n} : {_type_summary(ga[n]['type'])} → {_type_summary(gb[n]['type'])}"
            )

    fa, fb = _by_name(ma.get("functions", [])), _by_name(mb.get("functions", []))
    for n in sorted(set(fb) - set(fa)):
        out["functions_added"].append(n)
    for n in sorted(set(fa) - set(fb)):
        out["functions_removed"].append(n)
    for n in sorted(set(fa) & set(fb)):
        bla = len(fa[n].get("blocks", []))
        blb = len(fb[n].get("blocks", []))
        if bla != blb:
            out["functions_blocks_delta"].append(f"{n}: {bla} → {blb} blocks")

    return out


def format_diff(d: dict, a_path: str, b_path: str) -> str:
    out = [f"diff {a_path} → {b_path}", ""]
    if d["module_renamed"]:
        out.append(f"  module renamed: {d['module_renamed'][0]} → {d['module_renamed'][1]}")
    sections = [
        ("globals_added", "  + global", "+ "),
        ("globals_removed", "  - global", "- "),
        ("globals_type_changed", "  ~ global", "~ "),
        ("functions_added", "  + function", "+ "),
        ("functions_removed", "  - function", "- "),
        ("functions_blocks_delta", "  ~ blocks", "~ "),
    ]
    any_changes = bool(d["module_renamed"])
    for key, _, prefix in sections:
        if d[key]:
            any_changes = True
            for item in d[key]:
                out.append(f"  {prefix}{item}")
    if not any_changes:
        out.append("  (no structural differences)")
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python -m yesai_ir diff <a.ir.json> <b.ir.json>", file=sys.stderr)
        return 2
    a = json.loads(Path(argv[0]).read_text())
    b = json.loads(Path(argv[1]).read_text())
    print(format_diff(diff(a, b), argv[0], argv[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
