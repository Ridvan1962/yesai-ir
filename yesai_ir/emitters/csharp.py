"""yesAI-IR → C# emitter (deterministic, no LLM).

Sister of `ir_to_java.py` — consumes the same IR (per
`docs/architecture/yesai-ir-v0.1.md`) and emits C# instead of Java.
This is the proof point for the Multi-Target architecture promised in
Sprint 3: ONE IR can drive ANY backend.

Major C#-vs-Java differences handled here:
| Concept | Java | C# |
|---|---|---|
| Decimal type | BigDecimal | decimal (built-in!) |
| String compare | .equals() | == (operator-overloaded) |
| Reference passing primitives | T[] length-1 | ref T |
| Static stdin | Helper class | Console.ReadLine() |
| String.format | String.format | String.Format |
| .toString() | .toString() | .ToString() |
| .length() (String) | .length() | .Length (property) |
"""
from __future__ import annotations

from typing import Any


CSHARP_KEYWORDS = {
    "abstract", "as", "base", "bool", "break", "byte", "case", "catch",
    "char", "checked", "class", "const", "continue", "decimal", "default",
    "delegate", "do", "double", "else", "enum", "event", "explicit", "extern",
    "false", "finally", "fixed", "float", "for", "foreach", "goto", "if",
    "implicit", "in", "int", "interface", "internal", "is", "lock", "long",
    "namespace", "new", "null", "object", "operator", "out", "override",
    "params", "private", "protected", "public", "readonly", "ref", "return",
    "sbyte", "sealed", "short", "sizeof", "stackalloc", "static", "string",
    "struct", "switch", "this", "throw", "true", "try", "typeof", "uint",
    "ulong", "unchecked", "unsafe", "ushort", "using", "virtual", "void",
    "volatile", "while",
}


def _safe_ident(name: str) -> str:
    n = name.replace("-", "_")
    if n in CSHARP_KEYWORDS:
        n = "@" + n
    return n


def _csharp_class_name(s: str) -> str:
    parts = s.replace("_", "-").split("-")
    return "".join(p[:1].upper() + p[1:] for p in parts if p)


def ir_type_to_csharp(t: dict) -> str:
    k = t.get("kind")
    if k == "STRING":
        return "string"
    if k == "BOOL":
        return "bool"
    if k == "DECIMAL":
        return "decimal"
    if k == "FIXED_NUM":
        return "long" if t.get("digits", 0) > 9 else "int"
    if k == "FLOAT":
        return "double" if t.get("bits", 64) == 64 else "float"
    if k == "REFERENCE":
        return _csharp_class_name(t.get("to", "object"))
    if k == "ARRAY":
        return ir_type_to_csharp(t.get("element", {})) + "[]"
    if k == "RECORD":
        return _csharp_class_name(t.get("name", "Record"))
    return "object"


def ir_default_value_cs(t: dict) -> str:
    k = t.get("kind")
    if k == "STRING":
        return '""'
    if k == "BOOL":
        return "false"
    if k == "DECIMAL":
        return "0m"
    if k == "FIXED_NUM":
        return "0L" if t.get("digits", 0) > 9 else "0"
    if k == "FLOAT":
        return "0.0" if t.get("bits", 64) == 64 else "0.0f"
    if k == "ARRAY":
        # COBOL OCCURS arrays. Element-wise init for string[] (default null
        # in C# but COBOL expects "" / 0); BigDecimal isn't reachable here.
        elem_t = ir_type_to_csharp(t.get("element", {}))
        size = t.get("size", 1)
        if elem_t == "string":
            return f"System.Linq.Enumerable.Repeat(\"\", {size}).ToArray()"
        return f"new {elem_t}[{size}]"
    return "null"


def render_literal_cs(value: Any, type_hint: str = "") -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f'{value}m'
    s = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{s}"'


def render_initial_cs(init: dict, t: dict) -> str:
    if init.get("kind") != "LITERAL":
        return ir_default_value_cs(t)
    val = init.get("value")
    target = t.get("kind")
    if target == "DECIMAL":
        return f'{val}m'
    if target == "STRING":
        s = str(val).replace("\\", "\\\\").replace('"', '\\"')
        return f'"{s}"'
    return render_literal_cs(val, init.get("type_hint", ""))


_BINOP_CS = {
    "ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/", "MOD": "%",
    "AND": "&&", "OR": "||",
    "EQ": "==", "NE": "!=", "LT": "<", "LE": "<=", "GT": ">", "GE": ">=",
    "SHR": ">>", "SHL": "<<", "BAND": "&", "BOR": "|", "XOR": "^",
}


def render_expr_cs(node: dict, var_types: dict | None = None,
                   ref_names: set | None = None) -> str:
    var_types = var_types or {}
    ref_names = ref_names or set()
    if "op" in node:
        op = node["op"]
        args = node.get("args", [])
        if op in _BINOP_CS and len(args) == 2:
            left, right = args
            return f"({render_expr_cs(left, var_types, ref_names)} {_BINOP_CS[op]} {render_expr_cs(right, var_types, ref_names)})"
        if op == "NOT" and len(args) == 1:
            return f"!({render_expr_cs(args[0], var_types, ref_names)})"
        return f"/* unsupported op {op} */ 0"
    kind = node.get("kind")
    if kind == "LITERAL":
        return render_literal_cs(node.get("value"), node.get("type_hint", ""))
    if kind == "VAR":
        return _safe_ident(node["name"])
    if kind == "FIELD":
        return f"{_safe_ident(node['object'])}.{_safe_ident(node['field'])}"
    return "/* ?? */ null"


def _render_op_cs(op: dict, local_types: dict, indent: str,
                  ref_names: set | None = None,
                  exec_state: dict | None = None) -> list[str]:
    ref_names = ref_names or set()
    out: list[str] = []
    o = op.get("op")
    if o == "ASSIGN":
        lhs = _safe_ident(op["lhs"])
        rhs = render_expr_cs(op["rhs"], local_types, ref_names)
        out.append(f"{indent}{lhs} = {rhs};")
    elif o == "DISPLAY":
        parts = [render_expr_cs(a, local_types, ref_names) for a in op.get("args", [])]
        if not parts:
            out.append(f"{indent}Console.WriteLine();")
        else:
            joined = " + ".join(f"({p}).ToString()" for p in parts)
            out.append(f"{indent}Console.WriteLine({joined});")
    elif o == "READ_INPUT":
        target = _safe_ident(op["into"])
        target_type = local_types.get(op["into"], {})
        if target_type.get("kind") == "STRING":
            out.append(f"{indent}{target} = Console.ReadLine();")
        elif target_type.get("kind") == "DECIMAL":
            out.append(f"{indent}{target} = decimal.Parse(Console.ReadLine().Trim());")
        else:
            out.append(f"{indent}{target} = int.Parse(Console.ReadLine().Trim());")
    elif o == "CALL":
        cls = _csharp_class_name(op.get("fn", "unknown"))
        # Per-callee passing modes from the registry — wrap REFERENCE args
        # with `ref` and require them to be VARs (literals can't be ref'd).
        callee = (op.get("_call_signatures", {}) or {}).get(cls, [])
        if not callee:
            # Look up via the captured registry from the caller scope —
            # passed in via local_types special key
            callee = local_types.get("__call_signatures__", {}).get(cls, [])
        rendered: list[str] = []
        for i, a in enumerate(op.get("args", [])):
            wants_ref = i < len(callee) and callee[i] == "REFERENCE"
            arg_str = render_expr_cs(a, local_types, ref_names)
            if wants_ref and a.get("kind") == "VAR":
                rendered.append(f"ref {arg_str}")
            elif wants_ref:
                # literal where ref expected — declare a temp var so we can
                # take a ref to it (output-side write is lost). Use id(op)
                # as a per-call-site suffix so multiple calls don't collide.
                site = id(op) & 0xFFFFFF
                tmp = f"__ref_{cls}_{site}_{i}"
                # Pick a sensible type from the literal hint
                if a.get("type_hint") == "string":
                    ty = "string"
                elif isinstance(a.get("value"), int):
                    ty = "int"
                else:
                    ty = "decimal"
                out.append(f"{indent}{ty} {tmp} = {arg_str};")
                rendered.append(f"ref {tmp}")
            else:
                rendered.append(arg_str)
        out.append(f"{indent}{cls}.Run({', '.join(rendered)});")
    elif o == "ASSIGN_DEREF":
        ptr = _safe_ident(op["ptr"])
        rhs = render_expr_cs(op["rhs"], local_types, ref_names)
        # ref-param in C#: just assign the variable directly
        out.append(f"{indent}{ptr} = {rhs};")
    elif o == "ASSIGN_INDEX":
        arr = _safe_ident(op["array"])
        idx = render_expr_cs(op["index"], local_types, ref_names)
        rhs = render_expr_cs(op["rhs"], local_types, ref_names)
        out.append(f"{indent}{arr}[{idx}] = {rhs};")
    elif o == "ASSIGN_FIELD":
        obj = _safe_ident(op["object"])
        fld = _safe_ident(op["field"])
        rhs = render_expr_cs(op["rhs"], local_types, ref_names)
        out.append(f"{indent}{obj}.{fld} = {rhs};")
    elif o == "RETURN":
        out.append(f"{indent}return;")
    elif o == "NOOP":
        out.append(f"{indent}// TODO IR-NOOP: {op.get('comment','')}")
    elif o == "EXEC":
        dialect = (op.get("dialect") or "").upper()
        if dialect == "SQL":
            from .exec_sql import emit_exec_sql_csharp
            out.extend(emit_exec_sql_csharp(op, indent, state=exec_state))
        elif dialect == "CICS":
            from .exec_cics import emit_exec_cics_csharp
            out.extend(emit_exec_cics_csharp(op, indent))
        else:
            host = op.get("host_vars", []) or []
            host_str = f" host_vars={','.join(host)}" if host else ""
            raw = (op.get("raw", "") or "").replace("*/", "* /")
            out.append(f"{indent}// TODO EXEC {dialect or '?'}{host_str}")
            out.append(f"{indent}/* {raw} */")
    else:
        out.append(f"{indent}// TODO IR-OP: {o}")
    return out


def emit_function_cs(fn: dict, var_types: dict, call_signatures: dict | None = None) -> str:
    # Stash the registry into local_types under a magic key so _render_op_cs
    # can look up REFERENCE-passing modes per callee class.
    var_types = dict(var_types)
    if call_signatures is not None:
        var_types["__call_signatures__"] = call_signatures
    name = _safe_ident(fn["name"])
    if name == "main":
        name = "Run"  # C# convention; static class called via .Run(args)
    params = fn.get("params", [])
    blocks = fn.get("blocks", [])
    entry = fn.get("entry") or (blocks[0]["id"] if blocks else "")

    local_types = dict(var_types)
    cs_params: list[str] = []
    ref_names: set[str] = set()
    for p in params:
        ct = ir_type_to_csharp(p["type"])
        if p.get("passing") == "REFERENCE":
            cs_params.append(f"ref {ct} {_safe_ident(p['name'])}")
            ref_names.add(p["name"])
        else:
            cs_params.append(f"{ct} {_safe_ident(p['name'])}")
        local_types[p["name"]] = p["type"]

    ret_type = fn.get("returns") or {"kind": "BOOL"}
    cs_ret = "void" if ret_type.get("kind") == "BOOL" else ir_type_to_csharp(ret_type)

    state_of = {b["id"]: i for i, b in enumerate(blocks)}
    end_state = -1

    indent = "        "
    lines: list[str] = []
    lines.append(f'    public static {cs_ret} {name}({", ".join(cs_params)})')
    lines.append("    {")

    for loc in fn.get("locals", []):
        ct = ir_type_to_csharp(loc["type"])
        local_types[loc["name"]] = loc["type"]
        lines.append(f"{indent}{ct} {_safe_ident(loc['name'])} = {ir_default_value_cs(loc['type'])};")

    lines.append(f"{indent}int __state = {state_of.get(entry, 0)};")
    lines.append(f"{indent}while (__state >= 0)")
    lines.append(f"{indent}{{")
    lines.append(f"{indent}    switch (__state)")
    lines.append(f"{indent}    {{")
    exec_state: dict = {}
    for blk in blocks:
        sid = state_of[blk["id"]]
        lines.append(f"{indent}        case {sid}: // {blk['id']}")
        lines.append(f"{indent}        {{")
        for op in blk.get("ops", []):
            lines.extend(_render_op_cs(op, local_types, indent + "            ", ref_names, exec_state=exec_state))
        edge = blk.get("edge", {})
        ek = edge.get("kind")
        if ek == "GOTO":
            tgt = state_of.get(edge["target"], end_state)
            lines.append(f"{indent}            __state = {tgt}; break;")
        elif ek == "BRANCH_IF":
            cond = render_expr_cs(edge["cond"], local_types, ref_names)
            cnode = edge["cond"]
            cond_is_bool = "op" in cnode and cnode["op"] in (
                "AND", "OR", "NOT", "EQ", "NE", "LT", "LE", "GT", "GE")
            if not cond_is_bool:
                cond = f"({cond} != 0)"
            then_s = state_of.get(edge["then"], end_state)
            else_s = state_of.get(edge["else"], end_state)
            lines.append(f"{indent}            if ({cond}) {{ __state = {then_s}; }} else {{ __state = {else_s}; }} break;")
        elif ek == "SWITCH":
            subj = render_expr_cs(edge["value"], local_types, ref_names)
            lines.append(f"{indent}            {{ var __sub = {subj};")
            cases = edge.get("cases", [])
            default_s = state_of.get(edge.get("default"), end_state)
            for i, case in enumerate(cases):
                cv = render_expr_cs(case["value"], local_types, ref_names)
                ts = state_of.get(case["target"], end_state)
                kw = "if" if i == 0 else "else if"
                lines.append(f"{indent}              {kw} (__sub == {cv}) {{ __state = {ts}; }}")
            if cases:
                lines.append(f"{indent}              else {{ __state = {default_s}; }}")
            else:
                lines.append(f"{indent}              __state = {default_s};")
            lines.append(f"{indent}            }} break;")
        elif ek == "RETURN":
            ret_val = edge.get("value")
            if ret_val is not None and cs_ret != "void":
                lines.append(f"{indent}            return {render_expr_cs(ret_val, local_types, ref_names)};")
            elif cs_ret != "void":
                lines.append(f"{indent}            return {ir_default_value_cs(ret_type)};")
            else:
                lines.append(f"{indent}            __state = {end_state}; break;")
        else:
            lines.append(f"{indent}            __state = {end_state}; break;")
        lines.append(f"{indent}        }}")
    lines.append(f"{indent}        default: __state = {end_state}; break;")
    lines.append(f"{indent}    }}")
    lines.append(f"{indent}}}")
    if cs_ret != "void":
        lines.append(f"{indent}return {ir_default_value_cs(ret_type)};")
    lines.append("    }")
    return "\n".join(lines)


def emit_module_cs(ir: dict, call_signatures: dict | None = None) -> str:
    mod = ir.get("module", {})
    cls_name = _csharp_class_name(mod.get("name", "Generated"))
    globals_ = mod.get("globals", [])
    functions = mod.get("functions", [])

    var_types = {g["name"]: g["type"] for g in globals_}
    fn_blocks: list[str] = []
    for fn in functions:
        local = dict(var_types)
        for p in fn.get("params", []):
            local[p["name"]] = p["type"]
        fn_blocks.append(emit_function_cs(fn, local, call_signatures))

    lines: list[str] = ["using System;", ""]
    lines.append(f"public static class {cls_name}")
    lines.append("{")
    for g in globals_:
        ct = ir_type_to_csharp(g["type"])
        init = render_initial_cs(g["initial"], g["type"]) if "initial" in g else ir_default_value_cs(g["type"])
        lines.append(f"    private static {ct} {_safe_ident(g['name'])} = {init};")
    lines.append("")
    for b in fn_blocks:
        lines.append(b)
        lines.append("")
    lines.append("}")
    return "\n".join(lines)


def emit_project_cs(modules: list[dict]) -> dict[str, str]:
    sigs: dict[str, list[str]] = {}
    for ir in modules:
        cls = _csharp_class_name(ir.get("module", {}).get("name", ""))
        fns = ir.get("module", {}).get("functions", [])
        if fns:
            sigs[cls] = [p.get("passing", "VALUE") for p in fns[0].get("params", [])]
    out: dict[str, str] = {}
    for ir in modules:
        cls = _csharp_class_name(ir.get("module", {}).get("name", "Generated"))
        out[f"{cls}.cs"] = emit_module_cs(ir, sigs)
    return out
