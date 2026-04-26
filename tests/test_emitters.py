"""Tests for the open-source emitters — IR dict → Java/C# strings.

These tests work with hand-built IR dicts so they don't need the COBOL
frontend (parser + AST + cobol_to_ir) which lives in the closed-source
yesAI distribution.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from yesai_ir.emitters.exec_sql import (  # noqa: E402
    emit_exec_sql_java, emit_exec_sql_csharp,
)
from yesai_ir.emitters.exec_cics import (  # noqa: E402
    emit_exec_cics_java, emit_exec_cics_csharp,
)
from yesai_ir.emitters.java import emit_project, ir_default_value  # noqa: E402


# ---------- EXEC SQL → JDBC ----------

def test_jdbc_select_into_emits_prepared_statement():
    op = {"op": "EXEC", "dialect": "SQL",
          "raw": "SELECT NAME INTO :WS-NAME FROM CUSTOMERS WHERE ID = :WS-ID",
          "host_vars": ["WS-NAME", "WS-ID"]}
    code = "\n".join(emit_exec_sql_java(op))
    assert "PreparedStatement" in code
    assert "SELECT NAME FROM CUSTOMERS WHERE ID = ?" in code
    assert "_ps.setObject(1, WS_ID)" in code
    assert "WS_NAME = String.valueOf(_rs.getObject(1))" in code


def test_jdbc_insert_emits_executeUpdate():
    op = {"op": "EXEC", "dialect": "SQL",
          "raw": "INSERT INTO CUSTOMERS (ID, NAME) VALUES (:WS-ID, :WS-NAME)",
          "host_vars": ["WS-ID", "WS-NAME"]}
    code = "\n".join(emit_exec_sql_java(op))
    assert "VALUES (?, ?)" in code
    assert "executeUpdate" in code


def test_jdbc_commit_rollback_use_yesai_db():
    code_commit = "\n".join(emit_exec_sql_java(
        {"op": "EXEC", "dialect": "SQL", "raw": "COMMIT"}))
    assert "YesaiDb.conn.commit()" in code_commit
    code_rb = "\n".join(emit_exec_sql_java(
        {"op": "EXEC", "dialect": "SQL", "raw": "ROLLBACK"}))
    assert "YesaiDb.conn.rollback()" in code_rb


# ---------- Cursor state machine ----------

def test_cursor_declare_open_fetch_close_via_state():
    state: dict = {}
    declare = {"op": "EXEC", "dialect": "SQL",
               "raw": "DECLARE C1 CURSOR FOR SELECT NAME, BAL FROM CUSTOMERS"}
    open_ = {"op": "EXEC", "dialect": "SQL", "raw": "OPEN C1"}
    fetch = {"op": "EXEC", "dialect": "SQL",
             "raw": "FETCH C1 INTO :WS-NAME, :WS-BAL"}
    close = {"op": "EXEC", "dialect": "SQL", "raw": "CLOSE C1"}

    decl_lines = emit_exec_sql_java(declare, state=state)
    assert any("captured" in ln for ln in decl_lines)
    open_code = "\n".join(emit_exec_sql_java(open_, state=state))
    assert "C1_ps = YesaiDb.conn.prepareStatement" in open_code
    assert "SELECT NAME, BAL FROM CUSTOMERS" in open_code

    fetch_code = "\n".join(emit_exec_sql_java(fetch, state=state))
    assert "C1_rs.next()" in fetch_code
    assert "WS_NAME = String.valueOf(C1_rs.getObject(1))" in fetch_code
    assert "SQLCODE = 0" in fetch_code
    assert "SQLCODE = 100" in fetch_code

    close_code = "\n".join(emit_exec_sql_java(close, state=state))
    assert "C1_rs.close()" in close_code
    assert "C1_ps.close()" in close_code


# ---------- EXEC CICS ----------

def test_cics_send_text_emits_helper_call():
    op = {"op": "EXEC", "dialect": "CICS",
          "raw": "SEND TEXT FROM(:WS-MSG) LENGTH(:WS-LEN)"}
    code = "\n".join(emit_exec_cics_java(op))
    assert "YesaiCics.sendText(WS_MSG, WS_LEN);" in code


def test_cics_csharp_pascal_case():
    op = {"op": "EXEC", "dialect": "CICS",
          "raw": "SEND TEXT FROM(:WS-MSG) LENGTH(:WS-LEN)"}
    code = "\n".join(emit_exec_cics_csharp(op))
    assert "YesaiCics.SendText(WS_MSG, WS_LEN);" in code


# ---------- Runtime helpers wired conditionally ----------

def test_emit_project_includes_yesai_db_when_jdbc_used():
    ir = {
        "ir_version": "0.1",
        "module": {
            "name": "T", "globals": [], "source": {"language": "test", "file": "t", "program_id": "T"},
            "functions": [{
                "name": "main", "params": [],
                "returns": {"kind": "FIXED_NUM", "digits": 1, "signed": True},
                "entry": "B1",
                "blocks": [{"id": "B1", "ops": [
                    {"op": "EXEC", "dialect": "SQL", "raw": "COMMIT", "host_vars": []},
                ], "edge": {"kind": "RETURN"}}],
            }],
        },
    }
    files = emit_project([ir])
    assert "YesaiDb.java" in files
    assert "public static Connection conn" in files["YesaiDb.java"]


def test_emit_project_omits_helpers_when_unused():
    ir = {
        "ir_version": "0.1",
        "module": {
            "name": "Plain", "globals": [], "source": {"language": "test", "file": "t", "program_id": "P"},
            "functions": [{
                "name": "main", "params": [],
                "returns": {"kind": "FIXED_NUM", "digits": 1, "signed": True},
                "entry": "B1",
                "blocks": [{"id": "B1", "ops": [
                    {"op": "DISPLAY", "args": [{"kind": "LITERAL", "value": "hi", "type_hint": "string"}]},
                ], "edge": {"kind": "RETURN"}}],
            }],
        },
    }
    files = emit_project([ir])
    assert "YesaiDb.java" not in files
    assert "YesaiCics.java" not in files


# ---------- OCCURS / REDEFINES (Sprints 2.11/2.12) ----------

def test_array_default_for_primitives():
    t = {"kind": "ARRAY", "element": {"kind": "FIXED_NUM", "digits": 5}, "size": 10}
    assert ir_default_value(t) == "new int[10]"


def test_array_default_for_objects_uses_element_type():
    t = {"kind": "ARRAY", "element": {"kind": "STRING"}, "size": 5}
    assert ir_default_value(t) == "new String[5]"


def test_nested_redefines_renders_as_javadoc():
    """Group-level REDEFINES (parent groups overlap memory in COBOL but not
    in Java) is documented above the class as a Javadoc warning."""
    from yesai_ir.emitters.java import emit_module
    ir = {
        "ir_version": "0.1",
        "module": {
            "name": "Sample",
            "source": {"language": "test", "file": "t", "program_id": "S"},
            "globals": [
                {"name": "RAW_X", "type": {"kind": "STRING", "length": 8}},
                {"name": "PARSED_X", "type": {"kind": "FIXED_NUM", "digits": 8, "signed": False}},
            ],
            "functions": [{
                "name": "main", "params": [],
                "returns": {"kind": "FIXED_NUM", "digits": 1, "signed": True},
                "entry": "B1",
                "blocks": [{"id": "B1", "ops": [], "edge": {"kind": "RETURN"}}],
            }],
            "nested_redefines": [
                {"redefining": "PARSED_REC", "original": "RAW_REC"},
            ],
        },
    }
    java = emit_module(ir)
    assert "/**" in java
    assert "COBOL group-level REDEFINES" in java
    assert "PARSED_REC REDEFINES RAW_REC" in java


def test_occurs_depending_on_surfaces_length_field():
    """ARRAY with 'length_field' (OCCURS DEPENDING ON) emits a comment that
    points at the COBOL field tracking the live element count."""
    from yesai_ir.emitters.java import emit_module
    ir = {
        "ir_version": "0.1",
        "module": {
            "name": "T", "source": {"language": "test", "file": "t", "program_id": "T"},
            "globals": [
                {"name": "ITEM_COUNT", "type": {"kind": "FIXED_NUM", "digits": 3, "signed": False}},
                {"name": "ITEM_NAME", "type": {
                    "kind": "ARRAY", "element": {"kind": "STRING"},
                    "size": 100, "length_field": "ITEM_COUNT",
                }},
            ],
            "functions": [{
                "name": "main", "params": [],
                "returns": {"kind": "FIXED_NUM", "digits": 1, "signed": True},
                "entry": "B1",
                "blocks": [{"id": "B1", "ops": [], "edge": {"kind": "RETURN"}}],
            }],
        },
    }
    java = emit_module(ir)
    assert "String[] ITEM_NAME = new String[100];" in java
    assert "// ITEM_NAME length tracked by ITEM_COUNT" in java
