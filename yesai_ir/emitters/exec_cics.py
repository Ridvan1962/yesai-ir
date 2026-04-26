"""COBOL EXEC CICS → Java/C# helper-call generation.

CICS is the IBM mainframe transaction monitor. Migrating CICS programs to
Java/C# usually means replacing the EXEC CICS verbs with calls to a thin
helper-layer (`YesaiCics.send/receive/read/write/...`) that wraps whatever
the new platform uses (e.g. plain Servlet IO, message queues, REST).

This emitter classifies the most common verbs and emits stub helper calls
with the original parenthesised options preserved as a comment so the
developer/LLM has full context to finish the wiring.
"""
from __future__ import annotations

import re

_VERB_RE = re.compile(r"^\s*([A-Za-z]+)", re.IGNORECASE)

# CICS option pattern: KEYWORD(VALUE) — e.g. FROM(:WS-MSG) LENGTH(:WS-LEN)
_OPTION_RE = re.compile(r"\b([A-Z][A-Z-]*)\s*\(\s*([^()]+?)\s*\)", re.IGNORECASE)


def _normalize_name(n: str) -> str:
    return n.strip().lstrip(":").replace("-", "_")


def _parse_options(payload: str) -> dict[str, str]:
    """KEYWORD(VAR) … → {KEYWORD: VAR}. COBOL host-var sigils dropped."""
    opts: dict[str, str] = {}
    for m in _OPTION_RE.finditer(payload):
        opts[m.group(1).upper()] = _normalize_name(m.group(2))
    return opts


def _comment_raw(raw: str, indent: str) -> str:
    return f"{indent}// raw: {raw.replace(chr(10), ' ').strip()}"


def emit_exec_cics_java(op: dict, indent: str = "        ") -> list[str]:
    """Return Java helper-call lines for one EXEC CICS IR op.

    Generated calls target `app.runtime.YesaiCics` (a stub helper users
    drop in for their target platform). Method signatures follow the CICS
    verb names so the mapping is obvious in code review.
    """
    raw = (op.get("raw") or "").strip().rstrip(".")
    verb = (_VERB_RE.match(raw) or [None, ""])[1].upper()
    opts = _parse_options(raw)

    if verb == "SEND":
        # Common variant: SEND TEXT FROM(area) LENGTH(len) [ERASE]
        frm = opts.get("FROM", "/* ? */")
        length = opts.get("LENGTH", "0")
        return [
            f"{indent}YesaiCics.sendText({frm}, {length});",
            _comment_raw(raw, indent),
        ]
    if verb == "RECEIVE":
        into = opts.get("INTO", "/* ? */")
        length = opts.get("LENGTH", "0")
        return [
            f"{indent}{into} = YesaiCics.receive({length});",
            _comment_raw(raw, indent),
        ]
    if verb == "READ":
        # READ FILE(name) INTO(area) RIDFLD(key)
        file = opts.get("FILE") or opts.get("DATASET", "/* ? */")
        into = opts.get("INTO", "/* ? */")
        key = opts.get("RIDFLD", "null")
        return [
            f'{indent}{into} = YesaiCics.readRecord("{file}", {key});',
            _comment_raw(raw, indent),
        ]
    if verb in ("WRITE", "REWRITE"):
        file = opts.get("FILE") or opts.get("DATASET", "/* ? */")
        frm = opts.get("FROM", "/* ? */")
        key = opts.get("RIDFLD", "null")
        method = "writeRecord" if verb == "WRITE" else "rewriteRecord"
        return [
            f'{indent}YesaiCics.{method}("{file}", {key}, {frm});',
            _comment_raw(raw, indent),
        ]
    if verb == "DELETE":
        file = opts.get("FILE") or opts.get("DATASET", "/* ? */")
        key = opts.get("RIDFLD", "null")
        return [
            f'{indent}YesaiCics.deleteRecord("{file}", {key});',
            _comment_raw(raw, indent),
        ]
    if verb == "RETURN":
        # CICS RETURN ends the transaction in COBOL, but our IR doesn't model
        # that as control-flow — subsequent ops appear in the same basic block.
        # Emitting `return 0;` here breaks compilation with "unreachable
        # statement". Just call the helper and let normal flow continue;
        # YesaiCics.returnTransaction() can throw or set state if the host
        # platform needs hard termination.
        return [
            f"{indent}YesaiCics.returnTransaction();",
            _comment_raw(raw, indent),
        ]
    if verb == "ABEND":
        code = opts.get("ABCODE", '"YESAIABEND"')
        return [
            f"{indent}YesaiCics.abend({code});",
            _comment_raw(raw, indent),
        ]
    if verb in ("LINK", "XCTL"):
        prog = opts.get("PROGRAM", "/* ? */")
        method = "linkProgram" if verb == "LINK" else "xctlProgram"
        return [
            f'{indent}YesaiCics.{method}("{prog}");',
            _comment_raw(raw, indent),
        ]
    # Fallback — keep TODO with full payload visible
    return [
        f"{indent}// TODO EXEC CICS ({verb or '?'}) — emitter does not classify yet",
        _comment_raw(raw, indent),
    ]


def emit_exec_cics_csharp(op: dict, indent: str = "        ") -> list[str]:
    """C# variant — same dispatch table, calls into a YesaiCics static class."""
    # Method signatures match the Java helper, the only language-specific bit
    # is the assignment + comment style.
    raw = (op.get("raw") or "").strip().rstrip(".")
    verb = (_VERB_RE.match(raw) or [None, ""])[1].upper()
    opts = _parse_options(raw)

    if verb == "SEND":
        frm = opts.get("FROM", "/* ? */")
        length = opts.get("LENGTH", "0")
        return [
            f"{indent}YesaiCics.SendText({frm}, {length});",
            _comment_raw(raw, indent),
        ]
    if verb == "RECEIVE":
        into = opts.get("INTO", "/* ? */")
        length = opts.get("LENGTH", "0")
        return [
            f"{indent}{into} = YesaiCics.Receive({length});",
            _comment_raw(raw, indent),
        ]
    if verb == "READ":
        file = opts.get("FILE") or opts.get("DATASET", "/* ? */")
        into = opts.get("INTO", "/* ? */")
        key = opts.get("RIDFLD", "null")
        return [
            f'{indent}{into} = YesaiCics.ReadRecord("{file}", {key});',
            _comment_raw(raw, indent),
        ]
    if verb in ("WRITE", "REWRITE"):
        file = opts.get("FILE") or opts.get("DATASET", "/* ? */")
        frm = opts.get("FROM", "/* ? */")
        key = opts.get("RIDFLD", "null")
        method = "WriteRecord" if verb == "WRITE" else "RewriteRecord"
        return [
            f'{indent}YesaiCics.{method}("{file}", {key}, {frm});',
            _comment_raw(raw, indent),
        ]
    if verb == "DELETE":
        file = opts.get("FILE") or opts.get("DATASET", "/* ? */")
        key = opts.get("RIDFLD", "null")
        return [
            f'{indent}YesaiCics.DeleteRecord("{file}", {key});',
            _comment_raw(raw, indent),
        ]
    if verb == "RETURN":
        return [
            f"{indent}YesaiCics.ReturnTransaction();",
            _comment_raw(raw, indent),
        ]
    if verb == "ABEND":
        code = opts.get("ABCODE", '"YESAIABEND"')
        return [
            f"{indent}YesaiCics.Abend({code});",
            _comment_raw(raw, indent),
        ]
    if verb in ("LINK", "XCTL"):
        prog = opts.get("PROGRAM", "/* ? */")
        method = "LinkProgram" if verb == "LINK" else "XctlProgram"
        return [
            f'{indent}YesaiCics.{method}("{prog}");',
            _comment_raw(raw, indent),
        ]
    return [
        f"{indent}// TODO EXEC CICS ({verb or '?'}) — emitter does not classify yet",
        _comment_raw(raw, indent),
    ]
