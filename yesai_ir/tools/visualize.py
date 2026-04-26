"""Pretty-print a yesAI-IR module as an indented tree.

Usage:  python -m yesai_ir visualize <module.ir.json>

Output: hierarchical view of globals + functions + basic blocks + ops.
Useful for sanity-checking a frontend's output before piping into the
emitter.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def _type_str(t: dict) -> str:
    """One-line type-summary used in field/param/return labels."""
    k = t.get("kind", "?")
    if k == "FIXED_NUM":
        sign = "S" if t.get("signed") else "U"
        return f"{sign}INT({t.get('digits', '?')})"
    if k == "DECIMAL":
        enc = f",{t['encoding']}" if "encoding" in t else ""
        return f"DEC({t.get('precision','?')},{t.get('scale','?')}{enc})"
    if k == "STRING":
        return f"STR({t.get('length','?')})" if "length" in t else "STR"
    if k == "ARRAY":
        size = t.get("size", "?")
        suffix = f"[{size},len={t['length_field']}]" if "length_field" in t else f"[{size}]"
        return _type_str(t.get("element", {})) + suffix
    if k == "RECORD":
        return f"RECORD({t.get('name', '?')})"
    if k == "REFERENCE":
        return f"REF({t.get('to', '?')})"
    return k


def _op_str(op: dict) -> str:
    o = op.get("op", "?")
    if o == "DISPLAY":
        return "DISPLAY " + ", ".join(_arg_str(a) for a in op.get("args", []))
    if o == "ASSIGN":
        return f"{op.get('lhs','?')} := {_arg_str(op.get('rhs', {}))}"
    if o == "READ_INPUT":
        return f"READ_INPUT → {op.get('into','?')}"
    if o == "CALL":
        return f"CALL {op.get('fn','?')}({', '.join(_arg_str(a) for a in op.get('args', []))})"
    if o == "RETURN":
        return "RETURN"
    if o == "EXEC":
        d = op.get("dialect", "?")
        return f"EXEC {d}: {(op.get('raw') or '')[:60]}"
    if o == "NOOP":
        return f"NOOP ({op.get('comment','')})"
    return o


def _arg_str(a: dict) -> str:
    if a.get("kind") == "VAR":
        return a.get("name", "?")
    if a.get("kind") == "LITERAL":
        v = a.get("value")
        if isinstance(v, str):
            return f'"{v}"'
        return str(v)
    if "op" in a:
        return f"({a['op']} …)"
    return "?"


def _edge_str(edge: dict) -> str:
    k = edge.get("kind", "?")
    if k == "GOTO":
        return f"→ {edge.get('target','?')}"
    if k == "BRANCH_IF":
        return f"if {_arg_str(edge.get('cond', {}))} → {edge.get('then','?')} else → {edge.get('else','?')}"
    if k == "RETURN":
        return "↵ RETURN"
    if k == "SWITCH":
        cases = ", ".join(f"{c.get('value')} → {c.get('target')}" for c in edge.get("cases", []))
        return f"switch ({_arg_str(edge.get('expr', {}))}) {{{cases}}}"
    return k


def visualize(ir: dict) -> str:
    """Render an IR module as an indented tree string."""
    mod = ir.get("module", {})
    out: list[str] = []
    out.append(f"Module {mod.get('name','?')}  (IR v{ir.get('ir_version','?')})")
    src = mod.get("source", {})
    if src:
        out.append(f"  source: {src.get('language','?')} / {src.get('file','?')} / {src.get('program_id','?')}")

    globals_ = mod.get("globals", [])
    out.append(f"  globals ({len(globals_)})")
    for g in globals_:
        marker = " [REDEFINES " + g["redefines"] + "]" if "redefines" in g else ""
        out.append(f"    • {g['name']:30s} : {_type_str(g['type'])}{marker}")

    functions = mod.get("functions", [])
    out.append(f"  functions ({len(functions)})")
    for fn in functions:
        params = ", ".join(f"{p['name']}:{_type_str(p['type'])}" for p in fn.get("params", []))
        out.append(f"    ├─ {fn['name']}({params}) → {_type_str(fn.get('returns', {}))}")
        for blk in fn.get("blocks", []):
            entry = " [entry]" if blk["id"] == fn.get("entry") else ""
            out.append(f"    │   block {blk['id']}{entry}")
            for op in blk.get("ops", []):
                out.append(f"    │     ▸ {_op_str(op)}")
            out.append(f"    │     {_edge_str(blk.get('edge', {}))}")
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m yesai_ir visualize <module.ir.json>", file=sys.stderr)
        return 2
    ir = json.loads(Path(argv[0]).read_text())
    print(visualize(ir))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
