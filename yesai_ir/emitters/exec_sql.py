"""COBOL EXEC SQL → JDBC code generation.

Classifies the captured SQL payload (CONNECT/SELECT/INSERT/UPDATE/DELETE/
COMMIT/ROLLBACK/DECLARE/OPEN/FETCH/CLOSE) and emits idiomatic Java JDBC
PreparedStatement code. Host variables `:NAME` become `?` placeholders with
`setObject` bindings; SELECT...INTO pulls back into the host variables via
ResultSet getters.

Anything we don't classify falls back to a TODO comment so the LLM
modernizer / human can finish it.
"""
from __future__ import annotations

import re

# Identifies the SQL verb (first non-whitespace word after stripping trailing periods).
_VERB_RE = re.compile(r"^\s*([A-Za-z]+)", re.IGNORECASE)

# DECLARE <name> [SCROLL|...] CURSOR [WITH ...] FOR <select>
_DECLARE_CURSOR_RE = re.compile(
    r"\bDECLARE\s+([A-Z][\w-]*)\s+(?:[A-Z]+\s+)*CURSOR\s+(?:WITH\s+[A-Z]+\s+)?FOR\s+(.+)$",
    re.IGNORECASE | re.DOTALL,
)
# FETCH <cursor> [NEXT|...] [FROM] INTO :v1, :v2 ...
_FETCH_RE = re.compile(
    r"\bFETCH\s+(?:NEXT\s+(?:FROM\s+)?)?([A-Z][\w-]*)\s+INTO\s+(.+)$",
    re.IGNORECASE | re.DOTALL,
)
# OPEN <cursor> / CLOSE <cursor>
_CURSOR_NAME_RE = re.compile(r"\b(?:OPEN|CLOSE)\s+([A-Z][\w-]*)", re.IGNORECASE)

# `INTO :V1, :V2, ...` — only between SELECT and FROM.
_SELECT_INTO_RE = re.compile(
    r"\bSELECT\b\s+(.*?)\s+\bINTO\b\s+(.*?)\s+\bFROM\b",
    re.IGNORECASE | re.DOTALL,
)

# Bare host vars `:NAME` (no leading word char to avoid eating `::` or labels).
_HOST_VAR_RE = re.compile(r"(?<![:\w]):([A-Za-z][\w-]*)")


def _normalize_name(n: str) -> str:
    """COBOL `WS-NAME` → Java identifier `WS_NAME`."""
    return n.replace("-", "_")


def _split_into_targets(into_clause: str) -> list[str]:
    """`:WS-NAME, :WS-AGE` → ['WS_NAME', 'WS_AGE'] (commas + whitespace tolerated)."""
    parts = [p.strip().lstrip(":") for p in re.split(r"[,\s]+", into_clause) if p.strip()]
    return [_normalize_name(p) for p in parts if p]


def _replace_host_vars_with_qmarks(sql: str) -> tuple[str, list[str]]:
    """Replace each `:NAME` with `?` and return (new_sql, ordered_var_list)."""
    bindings: list[str] = []

    def _sub(m: re.Match) -> str:
        bindings.append(_normalize_name(m.group(1)))
        return "?"
    new_sql = _HOST_VAR_RE.sub(_sub, sql)
    return new_sql, bindings


def _strip_into_clause(sql: str) -> str:
    """Remove `INTO :v1, :v2, ...` from a SELECT — JDBC prepares without it."""
    return _SELECT_INTO_RE.sub(lambda m: f"SELECT {m.group(1)} FROM", sql, count=1)


def _java_string_literal(sql: str) -> str:
    """Multi-line SQL → single Java string literal with newline escapes."""
    cleaned = " ".join(sql.split())  # collapse whitespace
    escaped = cleaned.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _classify(sql: str) -> str:
    m = _VERB_RE.match(sql)
    return m.group(1).upper() if m else ""


def _coerce(target: str, raw_expr: str, local_types: dict | None) -> str:
    """Wrap a String-returning JDBC expression so it fits the target's IR type.
    `target` is the COBOL field name; `raw_expr` is the Java RHS text. Numeric
    targets get an `Integer.parseInt` (or BigDecimal-ctor) wrap so the
    generated code compiles standalone."""
    if not local_types:
        return raw_expr
    t = (local_types.get(target) or {}).get("kind")
    if t in ("FIXED_NUM",):
        return f"Integer.parseInt({raw_expr})"
    if t == "DECIMAL":
        return f"new java.math.BigDecimal({raw_expr})"
    return raw_expr


def emit_exec_sql_java(op: dict, indent: str = "        ",
                       state: dict | None = None,
                       local_types: dict | None = None) -> list[str]:
    """Return Java JDBC code lines for a single EXEC SQL IR op.

    Assumes a `java.sql.Connection conn` is available in scope. Cursor flow
    (DECLARE/OPEN/FETCH/CLOSE) needs cross-statement state — pass a dict
    that persists across emit calls within the same module/function and the
    emitter will track the cursor SQL → variable wiring automatically.

    `local_types` (optional): IR type-map keyed by COBOL field name. When
    given, INTO-targets with numeric types receive `Integer.parseInt` /
    `new BigDecimal` wraps so the generated assignment compiles standalone.
    """
    if state is None:
        state = {}
    cursor_sqls: dict[str, str] = state.setdefault("cursor_sqls", {})

    raw = (op.get("raw") or "").strip().rstrip(".")
    verb = _classify(raw)

    if verb in ("BEGIN", "END") and "DECLARE" in raw.upper():
        return [f"{indent}// EXEC SQL {raw} (no-op: declare-section marker)"]

    if verb == "DECLARE":
        m = _DECLARE_CURSOR_RE.search(raw)
        if m:
            cur, sql = m.group(1), m.group(2).strip().rstrip(".")
            cursor_sqls[cur.upper()] = sql
            return [f"{indent}// EXEC SQL DECLARE {cur} CURSOR — SQL captured for OPEN"]
        # Non-cursor DECLARE — fall through to TODO

    if verb == "OPEN":
        m = _CURSOR_NAME_RE.search(raw)
        if m:
            cur = m.group(1).upper()
            ident = _normalize_name(cur)
            sql = cursor_sqls.get(cur, "/* unknown cursor SQL */")
            prepared, bindings = _replace_host_vars_with_qmarks(sql)
            lines = [
                f"{indent}java.sql.PreparedStatement {ident}_ps;",
                f"{indent}java.sql.ResultSet {ident}_rs;",
                f"{indent}try {{",
                f"{indent}    {ident}_ps = YesaiDb.conn.prepareStatement({_java_string_literal(prepared)});",
            ]
            for i, b in enumerate(bindings, start=1):
                lines.append(f"{indent}    {ident}_ps.setObject({i}, {b});")
            lines.append(f"{indent}    {ident}_rs = {ident}_ps.executeQuery();")
            lines.append(f"{indent}}} catch (java.sql.SQLException _e) {{ throw new RuntimeException(_e); }}")
            return lines

    if verb == "FETCH":
        m = _FETCH_RE.search(raw)
        if m:
            cur = m.group(1).upper()
            ident = _normalize_name(cur)
            targets = _split_into_targets(m.group(2))
            lines = [f"{indent}try {{"]
            lines.append(f"{indent}    if ({ident}_rs.next()) {{")
            for i, t in enumerate(targets, start=1):
                rhs = _coerce(t, f"String.valueOf({ident}_rs.getObject({i}))", local_types)
                lines.append(f"{indent}        {t} = {rhs};")
            lines.append(f"{indent}        SQLCODE = 0;")
            lines.append(f"{indent}    }} else {{")
            lines.append(f"{indent}        SQLCODE = 100;  // no more rows (DB2 convention)")
            lines.append(f"{indent}    }}")
            lines.append(f"{indent}}} catch (java.sql.SQLException _e) {{ throw new RuntimeException(_e); }}")
            return lines

    if verb == "CLOSE":
        m = _CURSOR_NAME_RE.search(raw)
        if m:
            cur = m.group(1).upper()
            ident = _normalize_name(cur)
            return [
                f"{indent}try {{ {ident}_rs.close(); {ident}_ps.close(); }}",
                f"{indent}catch (java.sql.SQLException _e) {{ throw new RuntimeException(_e); }}",
            ]

    if verb == "CONNECT":
        return [
            f"{indent}// EXEC SQL CONNECT — wire your DriverManager / DataSource here",
            f"{indent}// {raw}",
        ]

    if verb in ("COMMIT", "ROLLBACK"):
        method = "commit" if verb == "COMMIT" else "rollback";
        return [
            f"{indent}try {{ YesaiDb.conn.{method}(); }}",
            f"{indent}catch (java.sql.SQLException _e) {{ throw new RuntimeException(_e); }}",
        ]

    if verb == "SELECT":
        # SELECT [cols] INTO :v1,:v2 FROM ... WHERE ...
        m = _SELECT_INTO_RE.search(raw)
        targets: list[str] = _split_into_targets(m.group(2)) if m else []
        sql_no_into = _strip_into_clause(raw) if m else raw
        prepared, bindings = _replace_host_vars_with_qmarks(sql_no_into)
        lines = [
            f"{indent}try (java.sql.PreparedStatement _ps = YesaiDb.conn.prepareStatement({_java_string_literal(prepared)})) {{"
        ]
        for i, b in enumerate(bindings, start=1):
            lines.append(f"{indent}    _ps.setObject({i}, {b});")
        lines.append(f"{indent}    try (java.sql.ResultSet _rs = _ps.executeQuery()) {{")
        lines.append(f"{indent}        if (_rs.next()) {{")
        for i, t in enumerate(targets, start=1):
            rhs = _coerce(t, f"String.valueOf(_rs.getObject({i}))", local_types)
            lines.append(f"{indent}            {t} = {rhs};")
        if not targets:
            lines.append(f"{indent}            // (no INTO clause — caller may iterate manually)")
        lines.append(f"{indent}        }}")
        lines.append(f"{indent}    }}")
        lines.append(f"{indent}}} catch (java.sql.SQLException _e) {{ throw new RuntimeException(_e); }}")
        return lines

    if verb in ("INSERT", "UPDATE", "DELETE"):
        prepared, bindings = _replace_host_vars_with_qmarks(raw)
        lines = [
            f"{indent}try (java.sql.PreparedStatement _ps = YesaiDb.conn.prepareStatement({_java_string_literal(prepared)})) {{"
        ]
        for i, b in enumerate(bindings, start=1):
            lines.append(f"{indent}    _ps.setObject({i}, {b});")
        lines.append(f"{indent}    _ps.executeUpdate();")
        lines.append(f"{indent}}} catch (java.sql.SQLException _e) {{ throw new RuntimeException(_e); }}")
        return lines

    # Cursor verbs (DECLARE/OPEN/FETCH/CLOSE) are handled at the top of this
    # function with cross-statement state; if the regex didn't match we fall
    # through to this TODO so the developer/LLM still sees the raw SQL.

    # Unclassified statement — keep as TODO so nothing is silently dropped.
    return [
        f"{indent}// TODO EXEC SQL ({verb or '?'}) — emitter does not classify yet",
        f"{indent}// {raw}",
    ]


def emit_exec_sql_csharp(op: dict, indent: str = "        ",
                         state: dict | None = None) -> list[str]:
    """Return C# code lines (System.Data.Common-based) for one EXEC SQL op.

    Cursor-flow uses the same `state` dict mechanic as the Java emitter."""
    if state is None:
        state = {}
    cursor_sqls: dict[str, str] = state.setdefault("cursor_sqls", {})
    raw = (op.get("raw") or "").strip().rstrip(".")
    verb = _classify(raw)

    if verb in ("BEGIN", "END") and "DECLARE" in raw.upper():
        return [f"{indent}// EXEC SQL {raw} (no-op: declare-section marker)"]

    if verb == "DECLARE":
        m = _DECLARE_CURSOR_RE.search(raw)
        if m:
            cur, sql = m.group(1), m.group(2).strip().rstrip(".")
            cursor_sqls[cur.upper()] = sql
            return [f"{indent}// EXEC SQL DECLARE {cur} CURSOR — SQL captured for OPEN"]

    if verb == "OPEN":
        m = _CURSOR_NAME_RE.search(raw)
        if m:
            cur = m.group(1).upper()
            ident = _normalize_name(cur)
            sql = cursor_sqls.get(cur, "/* unknown cursor SQL */")
            prepared, bindings = _replace_host_vars_with_qmarks(sql)
            lines = [
                f"{indent}var {ident}_cmd = _conn.CreateCommand();",
                f"{indent}{ident}_cmd.CommandText = {_java_string_literal(prepared)};",
            ]
            for i, b in enumerate(bindings, start=1):
                lines.append(f"{indent}{{ var _p = {ident}_cmd.CreateParameter(); _p.ParameterName = \"@p{i}\"; _p.Value = {b}; {ident}_cmd.Parameters.Add(_p); }}")
            lines.append(f"{indent}var {ident}_rdr = {ident}_cmd.ExecuteReader();")
            return lines

    if verb == "FETCH":
        m = _FETCH_RE.search(raw)
        if m:
            cur = m.group(1).upper()
            ident = _normalize_name(cur)
            targets = _split_into_targets(m.group(2))
            lines = [f"{indent}if ({ident}_rdr.Read()) {{"]
            for i, t in enumerate(targets, start=1):
                lines.append(f"{indent}    {t} = {ident}_rdr.GetValue({i - 1});")
            lines.append(f"{indent}    SQLCODE = 0;")
            lines.append(f"{indent}}} else {{")
            lines.append(f"{indent}    SQLCODE = 100;  // no more rows")
            lines.append(f"{indent}}}")
            return lines

    if verb == "CLOSE":
        m = _CURSOR_NAME_RE.search(raw)
        if m:
            cur = m.group(1).upper()
            ident = _normalize_name(cur)
            return [
                f"{indent}{ident}_rdr.Dispose();",
                f"{indent}{ident}_cmd.Dispose();",
            ]

    if verb == "CONNECT":
        return [
            f"{indent}// EXEC SQL CONNECT — wire your DbConnection here",
            f"{indent}// {raw}",
        ]
    if verb == "COMMIT":
        return [f"{indent}_tx.Commit();"]
    if verb == "ROLLBACK":
        return [f"{indent}_tx.Rollback();"]

    if verb == "SELECT":
        m = _SELECT_INTO_RE.search(raw)
        targets: list[str] = _split_into_targets(m.group(2)) if m else []
        sql_no_into = _strip_into_clause(raw) if m else raw
        prepared, bindings = _replace_host_vars_with_qmarks(sql_no_into)
        lines = [
            f"{indent}using (var _cmd = _conn.CreateCommand()) {{",
            f"{indent}    _cmd.CommandText = {_java_string_literal(prepared)};",
        ]
        for i, b in enumerate(bindings, start=1):
            lines.append(f"{indent}    {{ var _p = _cmd.CreateParameter(); _p.ParameterName = \"@p{i}\"; _p.Value = {b}; _cmd.Parameters.Add(_p); }}")
        lines.append(f"{indent}    using (var _rdr = _cmd.ExecuteReader()) {{")
        lines.append(f"{indent}        if (_rdr.Read()) {{")
        for i, t in enumerate(targets, start=1):
            lines.append(f"{indent}            {t} = _rdr.GetValue({i - 1});")
        if not targets:
            lines.append(f"{indent}            // (no INTO clause — caller may iterate manually)")
        lines.append(f"{indent}        }}")
        lines.append(f"{indent}    }}")
        lines.append(f"{indent}}}")
        return lines

    if verb in ("INSERT", "UPDATE", "DELETE"):
        prepared, bindings = _replace_host_vars_with_qmarks(raw)
        lines = [
            f"{indent}using (var _cmd = _conn.CreateCommand()) {{",
            f"{indent}    _cmd.CommandText = {_java_string_literal(prepared)};",
        ]
        for i, b in enumerate(bindings, start=1):
            lines.append(f"{indent}    {{ var _p = _cmd.CreateParameter(); _p.ParameterName = \"@p{i}\"; _p.Value = {b}; _cmd.Parameters.Add(_p); }}")
        lines.append(f"{indent}    _cmd.ExecuteNonQuery();")
        lines.append(f"{indent}}}")
        return lines

    return [
        f"{indent}// TODO EXEC SQL ({verb or '?'}) — emitter does not classify yet",
        f"{indent}// {raw}",
    ]
