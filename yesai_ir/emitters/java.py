"""yesAI-IR → Java emitter (deterministic, no LLM).

Reads an IR module dict (per `docs/architecture/yesai-ir-v0.1.md`) and
produces Java source. Each function becomes a method whose body is a
state-machine: blocks become `case`-labels in a `while(true)switch(state)`
loop. Ugly but bullet-proof for arbitrary IR control-flow graphs.
"""
from __future__ import annotations

from typing import Any


JAVA_KEYWORDS = {
    "abstract", "assert", "boolean", "break", "byte", "case", "catch",
    "char", "class", "const", "continue", "default", "do", "double",
    "else", "enum", "extends", "false", "final", "finally", "float", "for",
    "goto", "if", "implements", "import", "instanceof", "int", "interface",
    "long", "native", "new", "null", "package", "private", "protected",
    "public", "return", "short", "static", "strictfp", "super", "switch",
    "synchronized", "this", "throw", "throws", "transient", "true", "try",
    "void", "volatile", "while",
}


def _safe_ident(name: str) -> str:
    """Make sure name is a valid (non-keyword) Java identifier."""
    n = name.replace("-", "_")
    if n in JAVA_KEYWORDS:
        n += "_"
    return n


def _java_class_name(s: str) -> str:
    parts = s.replace("_", "-").split("-")
    return "".join(p[:1].upper() + p[1:] for p in parts if p)


def _redefined_type(redefining_var: dict, all_globals: list[dict]) -> dict:
    """Return the IR type of the field that `redefining_var` aliases."""
    target = redefining_var.get("redefines")
    for g in all_globals:
        if g["name"] == target:
            return g["type"]
    return {"kind": "STRING"}  # fallback


def ir_type_to_java(t: dict) -> str:
    k = t.get("kind")
    if k == "STRING":
        return "String"
    if k == "BOOL":
        return "boolean"
    if k == "DECIMAL":
        return "BigDecimal"
    if k == "FIXED_NUM":
        return "long" if t.get("digits", 0) > 9 else "int"
    if k == "FLOAT":
        return "double" if t.get("bits", 64) == 64 else "float"
    if k == "REFERENCE":
        return _java_class_name(t.get("to", "Object"))
    if k == "ARRAY":
        return ir_type_to_java(t.get("element", {})) + "[]"
    if k == "RECORD":
        return _java_class_name(t.get("name", "Record"))
    return "Object"


def ir_default_value(t: dict) -> str:
    k = t.get("kind")
    if k == "STRING":
        return '""'
    if k == "BOOL":
        return "false"
    if k == "DECIMAL":
        return "BigDecimal.ZERO"
    if k == "FIXED_NUM":
        return "0L" if t.get("digits", 0) > 9 else "0"
    if k == "FLOAT":
        return "0.0" if t.get("bits", 64) == 64 else "0.0f"
    if k == "ARRAY":
        # COBOL OCCURS arrays default to all-zero / all-empty elements. Java
        # `new T[N]` zero-initialises primitives correctly. Object arrays
        # (String[], BigDecimal[]) leave elements null — the emitter writes
        # a static initializer block alongside the global to fill them
        # (see emit_module).
        elem_t = ir_type_to_java(t.get("element", {}))
        return f"new {elem_t}[{t.get('size', 1)}]"
    return "null"


def render_literal(value: Any, type_hint: str = "") -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int,)):
        return str(value)
    if isinstance(value, float):
        return f'new BigDecimal("{value}")'
    # string
    s = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{s}"'


def render_initial(init: dict, t: dict) -> str:
    """Render the IR `initial` literal as a Java init expression matching the type."""
    if init.get("kind") != "LITERAL":
        return ir_default_value(t)
    val = init.get("value")
    th = init.get("type_hint", "")
    target = t.get("kind")
    if target == "DECIMAL":
        # Always use BigDecimal string-ctor for precision
        return f'new BigDecimal("{val}")'
    if target == "STRING":
        s = str(val).replace("\\", "\\\\").replace('"', '\\"')
        return f'"{s}"'
    return render_literal(val, th)


# ------------- Expression renderer -------------

_BINOP = {
    "ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/", "MOD": "%",
    "AND": "&&", "OR": "||",
    "EQ": "==", "NE": "!=", "LT": "<", "LE": "<=", "GT": ">", "GE": ">=",
    "SHR": ">>", "SHL": "<<", "BAND": "&", "BOR": "|", "XOR": "^",
}


def render_expr(node: dict, var_types: dict[str, dict] | None = None,
                ref_names: set[str] | None = None) -> str:
    """Render an expression node as a Java expression string.
    `var_types` maps variable name → IR type (helps choose `.equals` for strings).
    `ref_names` lists parameters that were emitted as `T[]` and need `[0]` access."""
    var_types = var_types or {}
    ref_names = ref_names or set()
    if "op" in node:
        op = node["op"]
        args = node.get("args", [])
        if op in _BINOP and len(args) == 2:
            left, right = args
            # String comparison → .equals — wrap a non-String operand with
            # String.valueOf so `.equals(int)` etc. compile (auto-injection
            # of synthetics often gives one operand a wrong int type).
            if op == "EQ" and (_is_string(left, var_types) or _is_string(right, var_types)):
                lr = render_expr(left, var_types, ref_names)
                rr = render_expr(right, var_types, ref_names)
                if not _is_string(left, var_types):
                    lr = f"String.valueOf({lr})"
                if not _is_string(right, var_types):
                    rr = f"String.valueOf({rr})"
                return f"{lr}.equals({rr})"
            if op == "NE" and (_is_string(left, var_types) or _is_string(right, var_types)):
                lr = render_expr(left, var_types, ref_names)
                rr = render_expr(right, var_types, ref_names)
                if not _is_string(left, var_types):
                    lr = f"String.valueOf({lr})"
                if not _is_string(right, var_types):
                    rr = f"String.valueOf({rr})"
                return f"!{lr}.equals({rr})"
            # Decimal arithmetic via BigDecimal
            if _is_decimal(left, var_types) or _is_decimal(right, var_types):
                method = {"ADD": "add", "SUB": "subtract", "MUL": "multiply", "DIV": "divide",
                          "EQ": "equals", "LT": "compareTo", "LE": "compareTo",
                          "GT": "compareTo", "GE": "compareTo"}.get(op)
                if method == "equals":
                    return f"{render_expr(left, var_types, ref_names)}.compareTo({render_expr(right, var_types, ref_names)}) == 0"
                if method == "compareTo":
                    cmp_op = {"LT": "<", "LE": "<=", "GT": ">", "GE": ">="}[op]
                    return f"{render_expr(left, var_types, ref_names)}.compareTo({render_expr(right, var_types, ref_names)}) {cmp_op} 0"
                if method:
                    return f"{render_expr(left, var_types, ref_names)}.{method}({render_expr(right, var_types, ref_names)})"
            return f"({render_expr(left, var_types, ref_names)} {_BINOP[op]} {render_expr(right, var_types, ref_names)})"
        if op == "NOT" and len(args) == 1:
            return f"!({render_expr(args[0], var_types, ref_names)})"
        # C call expression `foo(a, b)` used as a value
        if op == "_CALL_EXPR":
            fn = node.get("fn", "_unknown")
            cls_or_self = _java_class_name(fn) if fn[:1].isupper() else fn
            arg_exprs = ", ".join(render_expr(a, var_types, ref_names) for a in args)
            # malloc/calloc/realloc → null (Java has no manual heap)
            if fn in ("malloc", "calloc", "realloc"):
                return "null"
            if fn == "free":
                return "null"
            # printf/scanf in expr position — treat as no-op string
            if fn in ("printf", "scanf"):
                return "0"
            return f"{fn}({arg_exprs})"
        if op == "_INDEX" and len(args) == 2:
            return f"{render_expr(args[0], var_types, ref_names)}[{render_expr(args[1], var_types, ref_names)}]"
        if op == "_DEREF":
            ptr = node.get("ptr")
            if ptr:
                return f"{_safe_ident(ptr)}[0]"
        if op == "_TERNARY":
            return (
                f"({render_expr(node['cond'], var_types, ref_names)} ? "
                f"{render_expr(node['then'], var_types, ref_names)} : "
                f"{render_expr(node['else'], var_types, ref_names)})"
            )
        return f"/* unsupported op {op} */ null"
    kind = node.get("kind")
    if kind == "LITERAL":
        return render_literal(node.get("value"), node.get("type_hint", ""))
    if kind == "VAR":
        nm = node["name"]
        if nm in ref_names:
            return f"{_safe_ident(nm)}[0]"
        return _safe_ident(nm)
    if kind == "FIELD":
        return f"{_safe_ident(node['object'])}.{_safe_ident(node['field'])}"
    return "/* ?? */ null"


def _is_string(node: dict, var_types: dict[str, dict]) -> bool:
    if node.get("kind") == "VAR":
        t = var_types.get(node["name"], {})
        return t.get("kind") == "STRING"
    if node.get("kind") == "LITERAL":
        return node.get("type_hint") == "string"
    return False


def _is_decimal(node: dict, var_types: dict[str, dict]) -> bool:
    if node.get("kind") == "VAR":
        return var_types.get(node["name"], {}).get("kind") == "DECIMAL"
    return False


# ------------- Function emission -------------

def emit_function(fn: dict, var_types: dict[str, dict], imports_needed: set,
                  ref_param_names: set[str] | None = None,
                  call_signatures: dict | None = None) -> str:
    _call_signatures = call_signatures or {}
    """Render one IR function as a Java method using a state-machine.

    `ref_param_names` (out-param) gets populated with the parameter names that
    were emitted as `T[]` length-1 arrays — caller-emit-pass uses this to
    wrap matching arguments and read them back after the call."""
    if ref_param_names is None:
        ref_param_names = set()
    name = _safe_ident(fn["name"])
    params = fn.get("params", [])
    blocks = fn.get("blocks", [])
    entry = fn.get("entry") or (blocks[0]["id"] if blocks else "")

    # Build local-var-types from params (so render_expr knows the kind)
    local_types: dict[str, dict] = dict(var_types)
    java_params: list[str] = []
    # For each REFERENCE-passed parameter, the inside of the function reads
    # `name[0]` instead of `name`. We pre-build a rename map so render_expr
    # can apply it.
    ref_names: set[str] = set()
    for p in params:
        java_t = ir_type_to_java(p["type"])
        if p.get("passing") == "REFERENCE":
            java_params.append(f"{java_t}[] {_safe_ident(p['name'])}")
            ref_names.add(p["name"])
            ref_param_names.add(p["name"])
        else:
            java_params.append(f"{java_t} {_safe_ident(p['name'])}")
        local_types[p["name"]] = p["type"]

    # Also map block-id → integer state for the state machine
    state_of: dict[str, int] = {b["id"]: i for i, b in enumerate(blocks)}
    end_state = -1

    # Determine the method return type. Default void for COBOL paragraphs;
    # C functions carry their return type in `fn["returns"]`.
    ret_type = fn.get("returns") or {"kind": "BOOL"}
    if ret_type.get("kind") == "BOOL" and not fn.get("locals") and not any(
        b.get("edge", {}).get("kind") == "RETURN" and b.get("edge", {}).get("value")
        for b in blocks
    ):
        java_ret = "void"
    else:
        java_ret = ir_type_to_java(ret_type)
        if java_ret == "BigDecimal":
            imports_needed.add("java.math.BigDecimal")
        # void IR (COBOL) returns BOOL → still emit as void
        if ret_type.get("kind") == "BOOL":
            java_ret = "void"

    indent = "        "
    lines: list[str] = []
    if name == "main":
        lines.append(f'    public static {java_ret} {name}({", ".join(java_params)}) {{')
        if not java_params and java_ret == "void":
            lines = [f'    public static void {name}(String[] args) {{']
    else:
        lines.append(f'    public static {java_ret} {name}({", ".join(java_params)}) {{')
    # Pre-declare every local variable (collected by the IR builder) at
    # method entry. C-source `int x = 0;` becomes IR `ASSIGN lhs=x rhs=0`,
    # and Java requires `x` to exist before assignment.
    for loc in fn.get("locals", []):
        jt = ir_type_to_java(loc["type"])
        if jt == "BigDecimal":
            imports_needed.add("java.math.BigDecimal")
        local_types[loc["name"]] = loc["type"]
        lines.append(f"{indent}{jt} {_safe_ident(loc['name'])} = {ir_default_value(loc['type'])};")
    lines.append(f"{indent}int __state = {state_of.get(entry, 0)};")
    lines.append(f"{indent}while (__state >= 0) {{")
    lines.append(f"{indent}    switch (__state) {{")

    # Cross-statement state for cursors (DECLARE → OPEN → FETCH → CLOSE).
    # Scoped per function — most COBOL cursors live within one paragraph so
    # this matches how the IR groups ops into basic blocks.
    exec_state: dict = {}
    for blk in blocks:
        sid = state_of[blk["id"]]
        lines.append(f"{indent}        case {sid}: {{ // {blk['id']}")
        for op in blk.get("ops", []):
            lines.extend(_render_op(op, local_types, imports_needed,
                                    indent + "            ",
                                    ref_names=ref_names,
                                    call_signatures=_call_signatures,
                                    exec_state=exec_state))
        edge = blk.get("edge", {})
        ek = edge.get("kind")
        if ek == "GOTO":
            tgt = state_of.get(edge["target"], end_state)
            lines.append(f"{indent}            __state = {tgt}; break;")
        elif ek == "BRANCH_IF":
            cond = render_expr(edge["cond"], local_types, ref_names)
            # Java demands a boolean condition. If the IR cond is a bare
            # variable or numeric expression (common in C: `if (n)`), wrap
            # with the appropriate not-default check (!=0 for ints, !=null
            # for objects/strings/arrays).
            cnode = edge["cond"]
            cond_is_bool = (
                ("op" in cnode and cnode["op"] in ("AND", "OR", "NOT", "EQ", "NE", "LT", "LE", "GT", "GE"))
                or (cnode.get("kind") == "LITERAL" and isinstance(cnode.get("value"), bool))
            )
            if not cond_is_bool:
                # Inspect underlying type if the cond is a VAR — pick !=null vs !=0
                cmp_to_null = False
                if cnode.get("kind") == "VAR":
                    vt = local_types.get(cnode["name"], {}).get("kind")
                    if vt in ("STRING", "REFERENCE", "RECORD", "ARRAY"):
                        cmp_to_null = True
                # NOT around a non-bool var: Java needs (!cond) → (cond == null/0)
                if "op" in cnode and cnode["op"] == "NOT" and cnode.get("args"):
                    inner = cnode["args"][0]
                    if inner.get("kind") == "VAR":
                        ivt = local_types.get(inner["name"], {}).get("kind")
                        if ivt in ("STRING", "REFERENCE", "RECORD", "ARRAY"):
                            cond = f"({_safe_ident(inner['name'])} == null)"
                            cond_is_bool = True
                if not cond_is_bool:
                    cond = f"({cond} != null)" if cmp_to_null else f"({cond} != 0)"
            then_s = state_of.get(edge["then"], end_state)
            else_s = state_of.get(edge["else"], end_state)
            lines.append(f"{indent}            if ({cond}) {{ __state = {then_s}; }} else {{ __state = {else_s}; }} break;")
        elif ek == "SWITCH":
            subject_node = edge["value"]
            cases = edge.get("cases", [])
            default_s = state_of.get(edge.get("default"), end_state)
            # COBOL `EVALUATE TRUE WHEN <bool>` pattern: subject is the literal
            # `true`, each WHEN is a boolean expression (often a resolved
            # level-88 condition). Emit as if/else-if without `__sub` — just
            # use the WHEN-expressions directly.
            is_evaluate_true = (
                subject_node.get("kind") == "LITERAL"
                and subject_node.get("value") is True
                and subject_node.get("type_hint") == "bool"
            )
            if is_evaluate_true:
                for i, case in enumerate(cases):
                    cv = render_expr(case["value"], local_types, ref_names)
                    ts = state_of.get(case["target"], end_state)
                    kw = "if" if i == 0 else "else if"
                    lines.append(f"{indent}            {kw} ({cv}) {{ __state = {ts}; }}")
                if cases:
                    lines.append(f"{indent}            else {{ __state = {default_s}; }} break;")
                else:
                    lines.append(f"{indent}            __state = {default_s}; break;")
            else:
                subj = render_expr(subject_node, local_types, ref_names)
                lines.append(f"{indent}            {{ var __sub = {subj};")
                for i, case in enumerate(cases):
                    cv = render_expr(case["value"], local_types, ref_names)
                    ts = state_of.get(case["target"], end_state)
                    # Use .equals for String, == for primitives
                    cmp = f"__sub.equals({cv})" if case["value"].get("type_hint") == "string" else f"__sub == {cv}"
                    kw = "if" if i == 0 else "else if"
                    lines.append(f"{indent}              {kw} ({cmp}) {{ __state = {ts}; }}")
                if cases:
                    lines.append(f"{indent}              else {{ __state = {default_s}; }}")
                else:
                    lines.append(f"{indent}              __state = {default_s};")
                lines.append(f"{indent}            }} break;")
        elif ek == "RETURN":
            ret_val = edge.get("value")
            if ret_val is not None and java_ret != "void":
                rendered = render_expr(ret_val, local_types, ref_names)
                lines.append(f"{indent}            return {rendered};")
            elif java_ret != "void":
                lines.append(f"{indent}            return {ir_default_value(ret_type)};")
            else:
                lines.append(f"{indent}            __state = {end_state}; break;")
        else:
            lines.append(f"{indent}            __state = {end_state}; break;")
        lines.append(f"{indent}        }}")

    lines.append(f"{indent}        default: __state = {end_state};")
    lines.append(f"{indent}    }}")
    lines.append(f"{indent}}}")
    # Non-void methods need a guaranteed return after the loop exits.
    if java_ret != "void":
        lines.append(f"{indent}return {ir_default_value(ret_type)};")
    lines.append(f"    }}")
    return "\n".join(lines)


def _render_op(op: dict, local_types: dict[str, dict], imports_needed: set, indent: str,
               ref_names: set[str] | None = None,
               call_signatures: dict | None = None,
               exec_state: dict | None = None) -> list[str]:
    """Render a single block-op as Java statement(s).

    `ref_names`        : params of THIS function that were emitted as `T[]`.
    `call_signatures`  : registry `{className: [param_passing_kinds]}` so we
                         can wrap caller args + read them back when calling
                         another module's function with REFERENCE params.
    """
    ref_names = ref_names or set()
    call_signatures = call_signatures or {}
    out: list[str] = []
    o = op.get("op")
    if o == "ASSIGN":
        lhs_name = op["lhs"]
        lhs = _safe_ident(lhs_name) + ("[0]" if lhs_name in ref_names else "")
        rhs = render_expr(op["rhs"], local_types, ref_names)
        # COBOL allows MOVE between mixed types (String ↔ Number). Java doesn't.
        # Insert conversions so synthetic-typed globals + cross-section MOVEs
        # (e.g. PIC X field receiving a numeric literal) compile.
        lhs_type = local_types.get(lhs_name, {})
        rhs_node = op["rhs"]
        rhs_is_int_lit = (rhs_node.get("kind") == "LITERAL"
                          and rhs_node.get("type_hint") == "number"
                          and isinstance(rhs_node.get("value"), int))
        rhs_is_str_var = (rhs_node.get("kind") == "VAR"
                          and local_types.get(rhs_node.get("name"), {}).get("kind") == "STRING")
        rhs_is_num_var = (rhs_node.get("kind") == "VAR"
                          and local_types.get(rhs_node.get("name"), {}).get("kind") in ("FIXED_NUM", "DECIMAL", "FLOAT"))
        # Resolved level-88 conditions land here as `{op:EQ,...}` → Java boolean
        rhs_is_bool_expr = (isinstance(rhs_node, dict) and rhs_node.get("op") in
                             ("EQ", "NE", "LT", "LE", "GT", "GE", "AND", "OR", "NOT"))
        if lhs_type.get("kind") == "STRING" and (rhs_is_int_lit or rhs_is_num_var or rhs_is_bool_expr):
            rhs = f"String.valueOf({rhs})"
        elif lhs_type.get("kind") in ("FIXED_NUM", "DECIMAL", "FLOAT") and rhs_is_str_var:
            rhs = f"Integer.parseInt({rhs})"
        elif lhs_type.get("kind") == "BOOL" and not rhs_is_bool_expr:
            # Defensive cast for synthetic BOOLs receiving non-bool — emit
            # an Object-comparison rather than crash compilation.
            rhs = f"Boolean.parseBoolean(String.valueOf({rhs}))"
        out.append(f"{indent}{lhs} = {rhs};")
    elif o == "DISPLAY":
        # COBOL `DISPLAY a b c` concatenates without a separator. Numeric
        # values follow the PIC clause's fixed format (e.g. PIC 9(6)V99 →
        # "001000.00"). We emit `_cobolFmt(x, type)` for typed Vars and
        # plain `String.valueOf(x)` for literals/expressions.
        rendered_parts: list[str] = []
        for a in op.get("args", []):
            expr_str = render_expr(a, local_types, ref_names)
            if a.get("kind") == "VAR":
                t = local_types.get(a["name"], {})
                if t.get("kind") == "DECIMAL":
                    p = t.get("precision", 0); s = t.get("scale", 0)
                    int_digits = max(p - s, 1)
                    rendered_parts.append(
                        f'_cobolFmtDecimal({expr_str}, {int_digits}, {s})'
                    )
                    continue
                if t.get("kind") == "FIXED_NUM":
                    digits = t.get("digits", 1)
                    rendered_parts.append(f'_cobolFmtInt({expr_str}, {digits})')
                    continue
            rendered_parts.append(f"String.valueOf({expr_str})")
        if not rendered_parts:
            out.append(f"{indent}System.out.println();")
        else:
            out.append(f"{indent}System.out.println({' + '.join(rendered_parts)});")
    elif o == "READ_INPUT":
        target_name = op["into"]
        target = _safe_ident(target_name) + ("[0]" if target_name in ref_names else "")
        target_type = local_types.get(target_name, {})
        # YesaiInput.nextLine() uses ONE global Scanner across all generated
        # classes — multiple per-class Scanners would each claim stdin and
        # the second read would hit EOF.
        if target_type.get("kind") == "STRING":
            out.append(f"{indent}{target} = YesaiInput.nextLine();")
        elif target_type.get("kind") == "DECIMAL":
            imports_needed.add("java.math.BigDecimal")
            out.append(f"{indent}{target} = new BigDecimal(YesaiInput.nextLine().trim());")
        else:
            out.append(f"{indent}{target} = Integer.parseInt(YesaiInput.nextLine().trim());")
    elif o == "CALL":
        fn = op.get("fn", "unknown")
        # Standard C library functions that have no Java target — emit as
        # NOOP-comment so the emitter doesn't try to call `Free.main(...)`.
        _C_STDLIB = {"malloc", "calloc", "realloc", "free", "memcpy", "memset",
                     "strcmp", "strcpy", "strlen", "printf", "scanf", "fprintf",
                     "exit", "abort"}
        if fn in _C_STDLIB:
            out.append(f"{indent}// TODO C-stdlib: {fn}(...)")
            return out
        cls = _java_class_name(fn)
        callee_passing = call_signatures.get(cls, [])
        rendered_args: list[str] = []
        post_call: list[str] = []
        # Per-function counter for unique `__ref_*` suffixes — must be
        # deterministic across runs (id(op) was not). exec_state lives for
        # the scope of one emit_function call, see emit_function below.
        if exec_state is not None:
            exec_state["__call_site"] = exec_state.get("__call_site", 0) + 1
            site = exec_state["__call_site"]
        else:
            site = id(op) & 0xFFFFFF
        for i, a in enumerate(op.get("args", [])):
            wants_ref = i < len(callee_passing) and callee_passing[i] == "REFERENCE"
            arg_str = render_expr(a, local_types, ref_names)
            if wants_ref and a.get("kind") == "VAR":
                var_name = a["name"]
                java_t = ir_type_to_java(local_types.get(var_name, {"kind": "STRING"}))
                tmp = f"__ref_{cls}_{site}_{i}"
                out.append(f"{indent}{java_t}[] {tmp} = new {java_t}[]{{ {arg_str} }};")
                rendered_args.append(tmp)
                lhs = _safe_ident(var_name) + ("[0]" if var_name in ref_names else "")
                post_call.append(f"{indent}{lhs} = {tmp}[0];")
            elif wants_ref:
                # Literal passed where reference expected — wrap, no read-back.
                # Pick the array type from the literal's type hint.
                if a.get("type_hint") == "string":
                    java_t = "String"
                elif a.get("type_hint") == "number" and isinstance(a.get("value"), int):
                    java_t = "int"
                else:
                    java_t = "BigDecimal"
                    imports_needed.add("java.math.BigDecimal")
                rendered_args.append(f"new {java_t}[]{{ {arg_str} }}")
            else:
                rendered_args.append(arg_str)
        out.append(f"{indent}{cls}.main({', '.join(rendered_args)});")
        out.extend(post_call)
    elif o == "ASSIGN_DEREF":
        # `*p = x` — Java treats by-ref as T[] length-1 array
        ptr = _safe_ident(op["ptr"])
        rhs = render_expr(op["rhs"], local_types, ref_names)
        out.append(f"{indent}{ptr}[0] = {rhs};")
    elif o == "ASSIGN_INDEX":
        arr = _safe_ident(op["array"])
        idx = render_expr(op["index"], local_types, ref_names)
        rhs = render_expr(op["rhs"], local_types, ref_names)
        out.append(f"{indent}{arr}[{idx}] = {rhs};")
    elif o == "ASSIGN_FIELD":
        obj = _safe_ident(op["object"])
        fld = _safe_ident(op["field"])
        rhs = render_expr(op["rhs"], local_types, ref_names)
        out.append(f"{indent}{obj}.{fld} = {rhs};")
    elif o == "RETURN":
        out.append(f"{indent}return;")
    elif o == "NOOP":
        out.append(f"{indent}// TODO IR-NOOP: {op.get('comment','')}")
    elif o == "EXEC":
        # Embedded SQL → JDBC PreparedStatement; CICS → helper-call (Sprint 2.9).
        # Anything we can't classify falls back to a TODO so nothing silently drops.
        dialect = (op.get("dialect") or "").upper()
        if dialect == "SQL":
            from .exec_sql import emit_exec_sql_java
            out.extend(emit_exec_sql_java(op, indent, state=exec_state, local_types=local_types))
        elif dialect == "CICS":
            from .exec_cics import emit_exec_cics_java
            out.extend(emit_exec_cics_java(op, indent))
        else:
            host = op.get("host_vars", []) or []
            host_str = f" host_vars={','.join(host)}" if host else ""
            raw = (op.get("raw", "") or "").replace("*/", "* /")
            out.append(f"{indent}// TODO EXEC {dialect or '?'}{host_str}")
            out.append(f"{indent}/* {raw} */")
    else:
        out.append(f"{indent}// TODO IR-OP: {o}")
    return out


# ------------- Module emission -------------

def emit_module(ir: dict, call_signatures: dict | None = None) -> str:
    """Render an IR module dict as a complete Java source file (`.java`).

    `call_signatures` is a registry `{ClassName: ['REFERENCE'|'VALUE', ...]}`
    of OTHER modules' first-function param-passing modes, so this emitter
    knows whether to wrap caller args. The pipeline-level `emit_project`
    function collects this from all modules before calling emit_module."""
    mod = ir.get("module", {})
    cls_name = _java_class_name(mod.get("name", "Generated"))
    globals_ = mod.get("globals", [])
    functions = mod.get("functions", [])

    # Build module-level var-type map
    var_types = {g["name"]: g["type"] for g in globals_}

    imports_needed: set = set()
    fn_blocks: list[str] = []
    for fn in functions:
        # Add params to var-types map for THIS function
        local = dict(var_types)
        for p in fn.get("params", []):
            local[p["name"]] = p["type"]
        block_text = emit_function(fn, local, imports_needed,
                                   call_signatures=call_signatures)
        fn_blocks.append(block_text)

    # Globals as static fields. ARRAYs of String/DECIMAL need element-init
    # because `new T[N]` leaves objects as null — collected here, emitted as
    # a static{} block after the field declarations.
    field_lines: list[str] = []
    array_inits: list[tuple[str, dict]] = []
    for g in globals_:
        jt = ir_type_to_java(g["type"])
        if jt == "BigDecimal" or "BigDecimal" in jt:
            imports_needed.add("java.math.BigDecimal")
        # REDEFINES: emit as Java getter/setter that reroutes onto the original
        # field. We can't replicate COBOL's bit-level memory-overlay in Java,
        # so this approximation works when both fields are typed compatibly.
        if "redefines" in g:
            target = _safe_ident(g["redefines"])
            ident = _safe_ident(g["name"])
            field_lines.append(
                f"    // REDEFINES {g['redefines']} → alias on {target}"
            )
            field_lines.append(f"    private static {jt} get_{ident}() {{ return ({jt}) (Object) {target}; }}")
            field_lines.append(f"    private static void set_{ident}({jt} _v) {{ {target} = ({ir_type_to_java(_redefined_type(g, globals_))}) (Object) _v; }}")
            continue
        init = render_initial(g["initial"], g["type"]) if "initial" in g else ir_default_value(g["type"])
        field_lines.append(f"    private static {jt} {_safe_ident(g['name'])} = {init};")
        if g["type"].get("kind") == "ARRAY":
            elem = g["type"].get("element", {})
            if elem.get("kind") in ("STRING", "DECIMAL"):
                array_inits.append((_safe_ident(g["name"]), g["type"]))
            # OCCURS DEPENDING ON: leave array sized at the upper bound but
            # surface the length-field with a comment so the developer (or
            # LLM) knows which scalar holds the live element count.
            if "length_field" in g["type"]:
                field_lines.append(
                    f"    // {_safe_ident(g['name'])} length tracked by {_safe_ident(g['type']['length_field'])}"
                )

    if array_inits:
        field_lines.append("")
        field_lines.append("    static {")
        for ident, atype in array_inits:
            elem = atype.get("element", {})
            size = atype.get("size", 1)
            default = ir_default_value(elem)
            field_lines.append(
                f"        for (int __i = 0; __i < {size}; __i++) {ident}[__i] = {default};"
            )
        field_lines.append("    }")

    # YesaiInput is a project-level helper (one file). emit_project writes
    # it next to the modules — see HELPER_FILES below.

    # If the body uses any COBOL formatting helper, inject the static import.
    if any("_cobolFmt" in fb for fb in fn_blocks):
        imports_needed.add("static gen.YesaiFormat.*")
    imports_block = "\n".join(f"import {i};" for i in sorted(imports_needed))
    lines = ["package gen;", ""]
    if imports_block:
        lines.append(imports_block)
        lines.append("")
    # Group-level REDEFINES: documented as a Javadoc above the class so the
    # developer sees that two field-groups in this module overlap the same
    # COBOL memory region (Java doesn't replicate byte-overlay semantics).
    nested_redefs = mod.get("nested_redefines") or []
    if nested_redefs:
        lines.append("/**")
        lines.append(" * COBOL group-level REDEFINES — these field groups share memory in COBOL,")
        lines.append(" * but here exist as independent Java fields. Be aware when one group is")
        lines.append(" * mutated, the COBOL program would also see the change in the overlapping group:")
        for r in nested_redefs:
            lines.append(f" *   - {r['redefining']} REDEFINES {r['original']}")
        lines.append(" */")
    lines.append(f"public class {cls_name} {{")
    lines.append("")
    lines.extend(field_lines)
    lines.append("")
    for b in fn_blocks:
        lines.append(b)
        lines.append("")

    # If this module has no LINKAGE-section parameters (i.e. it's a stand-alone
    # entry-point program), but its functions are named after paragraphs
    # (MAIN_LOGIC etc.), emit a `public static void main(String[] args)`
    # bootstrap that calls the first function so the JVM can run it.
    has_param_function = any(fn.get("params") for fn in functions)
    has_real_main = any(_safe_ident(fn["name"]) == "main" and not fn.get("params") for fn in functions)
    if functions and not has_param_function and not has_real_main:
        first = _safe_ident(functions[0]["name"])
        lines.append(f"    public static void main(String[] args) {{ {first}(); }}")
        lines.append("")

    lines.append("}")
    return "\n".join(lines)


def collect_call_signatures(modules: list[dict]) -> dict:
    """Build the cross-module passing-mode registry needed by emit_module.

    For each module, take its FIRST function (the conventional entry-point
    for `CALL 'X'` from another COBOL program) and record its parameter
    passing modes."""
    sigs: dict[str, list[str]] = {}
    for ir in modules:
        mod = ir.get("module", {})
        cls = _java_class_name(mod.get("name", ""))
        fns = mod.get("functions", [])
        if not fns:
            continue
        sigs[cls] = [p.get("passing", "VALUE") for p in fns[0].get("params", [])]
    return sigs


YESAI_INPUT_HELPER = """\
package gen;

import java.util.Scanner;

/** One global Scanner used by every generated class. Per-class Scanners
 * would each claim stdin and the second read would see EOF. */
public final class YesaiInput {
    private static final Scanner SCANNER = new Scanner(System.in);
    private YesaiInput() {}
    public static synchronized String nextLine() { return SCANNER.nextLine(); }
}
"""


YESAI_DB_HELPER = """\
package gen;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;

/** JDBC connection facade used by EXEC SQL → JDBC emit-output.
 * <p>Default behaviour: in-memory H2 if no init() call is made — handy for
 * smoke-compile + tests. Production code should call {@link #init(String,String,String)}
 * with a real JDBC URL before any generated class accesses {@link #conn}.
 */
public final class YesaiDb {
    public static Connection conn;
    private YesaiDb() {}

    public static synchronized void init(String url, String user, String password) {
        try {
            conn = DriverManager.getConnection(url, user, password);
        } catch (SQLException e) {
            throw new RuntimeException(e);
        }
    }

    static {
        // Lazy default — gives generated code a usable `conn` even if the
        // host application forgot to wire init(). Replace before going live.
        try {
            conn = DriverManager.getConnection("jdbc:h2:mem:yesai;DB_CLOSE_DELAY=-1");
        } catch (SQLException e) {
            // Driver not on classpath — leave conn null and let real init() set it.
        }
    }
}
"""


YESAI_CICS_HELPER = """\
package gen;

/** Stub helper for EXEC CICS verbs. The generated COBOL→Java code calls
 * these methods directly; the host application overrides each one to talk
 * to its real platform (servlet IO, message queue, REST endpoint, …).
 *
 * <p>Default implementations no-op or throw so production code fails loudly
 * if the wiring was forgotten. Adjust as needed.
 */
public final class YesaiCics {
    private YesaiCics() {}

    public static void sendText(Object data, Object length) {
        System.out.print(data == null ? "" : data.toString());
    }

    public static String receive(Object length) {
        java.util.Scanner s = new java.util.Scanner(System.in);
        return s.hasNextLine() ? s.nextLine() : "";
    }

    public static Object readRecord(String file, Object key) {
        throw new UnsupportedOperationException("YesaiCics.readRecord stub — wire to your storage");
    }

    public static void writeRecord(String file, Object key, Object data) {
        throw new UnsupportedOperationException("YesaiCics.writeRecord stub — wire to your storage");
    }

    public static void rewriteRecord(String file, Object key, Object data) {
        throw new UnsupportedOperationException("YesaiCics.rewriteRecord stub — wire to your storage");
    }

    public static void deleteRecord(String file, Object key) {
        throw new UnsupportedOperationException("YesaiCics.deleteRecord stub — wire to your storage");
    }

    public static void returnTransaction() { /* no-op */ }

    public static void abend(Object code) {
        throw new RuntimeException("CICS ABEND: " + code);
    }

    public static void linkProgram(String name) {
        throw new UnsupportedOperationException("YesaiCics.linkProgram stub — wire to your dispatcher");
    }

    public static void xctlProgram(String name) {
        throw new UnsupportedOperationException("YesaiCics.xctlProgram stub — wire to your dispatcher");
    }
}
"""


YESAI_FORMAT_HELPER = """\
package gen;

import java.math.BigDecimal;
import java.math.RoundingMode;

/** COBOL-compatible number formatting helpers. PIC 9(6)V99 in COBOL
 * displays as "001000.00" — fixed-width, leading zeros. */
public final class YesaiFormat {
    private YesaiFormat() {}

    /** Format a BigDecimal with the COBOL PIC 9(intDigits)V9(scale) layout. */
    public static String _cobolFmtDecimal(BigDecimal v, int intDigits, int scale) {
        if (v == null) v = BigDecimal.ZERO;
        BigDecimal scaled = v.setScale(scale, RoundingMode.HALF_UP);
        String s = scaled.abs().toPlainString();
        String[] parts = s.split("\\\\.", -1);
        String iPart = parts[0];
        String fPart = parts.length > 1 ? parts[1] : "";
        StringBuilder sb = new StringBuilder();
        if (v.signum() < 0) sb.append('-');
        for (int i = iPart.length(); i < intDigits; i++) sb.append('0');
        sb.append(iPart);
        if (scale > 0) {
            sb.append('.').append(fPart);
            for (int i = fPart.length(); i < scale; i++) sb.append('0');
        }
        return sb.toString();
    }

    /** Format an int/long with COBOL PIC 9(N) — leading zeros, fixed width. */
    public static String _cobolFmtInt(long v, int digits) {
        StringBuilder sb = new StringBuilder();
        boolean neg = v < 0;
        String abs = Long.toString(neg ? -v : v);
        if (neg) sb.append('-');
        for (int i = abs.length(); i < digits; i++) sb.append('0');
        sb.append(abs);
        return sb.toString();
    }
}
"""


def emit_project(modules: list[dict], records: list[dict] | None = None) -> dict[str, str]:
    """Render every IR module to Java, with a global call-signature
    registry so cross-class calls pass references correctly.
    `records`: optional list of IR RECORD types — emitted as plain
    public classes (one .java each) in the same package."""
    sigs = collect_call_signatures(modules)
    out: dict[str, str] = {
        "YesaiInput.java": YESAI_INPUT_HELPER,
        "YesaiFormat.java": YESAI_FORMAT_HELPER,
    }
    needs_db = False
    needs_cics = False
    for ir in modules:
        cls = _java_class_name(ir.get("module", {}).get("name", "Generated"))
        src = emit_module(ir, call_signatures=sigs)
        if "YesaiDb.conn" in src or "YesaiDb." in src:
            needs_db = True
        if "YesaiCics." in src:
            needs_cics = True
        out[f"{cls}.java"] = src

    # Helper-stubs only when they're actually referenced — keeps small
    # accountsystem-style projects from carrying unused JDBC/CICS infrastructure.
    if needs_db:
        out["YesaiDb.java"] = YESAI_DB_HELPER
    if needs_cics:
        out["YesaiCics.java"] = YESAI_CICS_HELPER

    for rec in (records or []):
        cls = _java_class_name(rec.get("name", "Record"))
        if f"{cls}.java" in out:
            continue  # don't clobber a function-class with the same name
        lines = ["package gen;", ""]
        # Detect BigDecimal fields → import java.math.BigDecimal
        if any(ir_type_to_java(f.get("type", {})) == "BigDecimal" for f in rec.get("fields", [])):
            lines.append("import java.math.BigDecimal;")
            lines.append("")
        lines.append(f"public class {cls} {{")
        for f in rec.get("fields", []):
            jt = ir_type_to_java(f.get("type", {}))
            lines.append(f"    public {jt} {_safe_ident(f['name'])};")
        lines.append("}")
        out[f"{cls}.java"] = "\n".join(lines)
    return out
