# yesai-ir

[![tests](https://github.com/Ridvan1962/yesai-ir/actions/workflows/test.yml/badge.svg)](https://github.com/Ridvan1962/yesai-ir/actions/workflows/test.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Open-source intermediate representation + Java/C# emitters for the
**[yesAI](https://yesai.de)** COBOL modernization platform.

`yesai-ir` defines a small, language-neutral JSON format that captures the
semantics of legacy code (today: COBOL programs; tomorrow: VB6, PL/SQL, …)
and ships two reference backends that turn it into modern Java 21 / C# 8
source code.

The COBOL frontend (parser, AST, IR-builder) and the production migration
pipeline live in the closed-source yesAI distribution. This repo contains
just the IR specification and the emitters — enough to:

- Understand the IR format (see [`docs/yesai-ir-v0.1.md`](docs/yesai-ir-v0.1.md))
- Write your own frontend that targets the IR (Pascal? Cobol-85? a custom
  DSL?) and reuse our backends
- Write a third-party backend (Python? Go? Rust?) that consumes any IR
  produced by yesAI or by other frontends

## Quick start

```bash
git clone https://github.com/Ridvan1962/yesai-ir
cd yesai-ir
python3 examples/accountsystem/run.py
```

Expected output: `OK — 5 files emitted, all match expected`.

The example loads three pre-built IR JSONs (representing a 3-program COBOL
account-management system), feeds them through `yesai_ir.emitters.java.emit_project`,
and diffs the result against the checked-in expected Java files.

## CLI tools

```bash
# Pretty-print an IR module as an indented tree
python3 -m yesai_ir visualize examples/accountsystem/MainProgram.ir.json

# Show structural diff between two IR modules (added/removed globals,
# functions, type changes, block-count deltas)
python3 -m yesai_ir diff examples/accountsystem/DataProgram.ir.json \
                         examples/accountsystem/MainProgram.ir.json
```

## What's included

| Module | Lines | Role |
|---|---|---|
| `yesai_ir/emitters/java.py` | ~700 | IR module → Java 21 class (basic-block state machine) |
| `yesai_ir/emitters/csharp.py` | ~390 | IR module → C# 8 class (parallel layout) |
| `yesai_ir/emitters/exec_sql.py` | ~330 | EXEC SQL ops → JDBC PreparedStatement, cursor flow, COMMIT/ROLLBACK |
| `yesai_ir/emitters/exec_cics.py` | ~190 | EXEC CICS ops → `YesaiCics` helper-class calls |
| `yesai_ir/runtime/*.java` | 4 files | Helper classes the generated code depends on |
| `examples/accountsystem/` | 3 .cob + 3 IR + 5 expected Java | End-to-end demo |
| `tests/` | ~150 | pytest unit-tests for every emitter |

## What's NOT included (commercial edition)

- COBOL parser + AST + COBOL → IR builder (the actually hard part)
- LLM modernizer (state-machine Java → idiomatic Java)
- Equivalence checker (cobc + javac, stdin/stdout diff)
- Web UI for migrations
- C frontend, future PL/SQL / VB6 frontends

If you need those, see [yesai.de](https://yesai.de) or open an issue to
discuss a commercial licence.

## IR at a glance

```json
{
  "ir_version": "0.1",
  "module": {
    "name": "DataProgram",
    "source": {"language": "cobol", "file": "data.cob", "program_id": "DataProgram"},
    "globals": [
      {"name": "ACCT_ID", "type": {"kind": "FIXED_NUM", "digits": 8, "signed": true}},
      {"name": "ACCT_BAL", "type": {"kind": "DECIMAL", "precision": 9, "scale": 2}}
    ],
    "functions": [
      {
        "name": "main",
        "params": [],
        "returns": {"kind": "FIXED_NUM", "digits": 1, "signed": true},
        "entry": "B1",
        "blocks": [
          {"id": "B1", "ops": [
            {"op": "DISPLAY", "args": [{"kind": "LITERAL", "value": "Hello", "type_hint": "string"}]}
          ], "edge": {"kind": "RETURN"}}
        ]
      }
    ]
  }
}
```

Full type system + control-flow ops in [`docs/yesai-ir-v0.1.md`](docs/yesai-ir-v0.1.md).

## Status

**v0.1 — first cut**. The IR shape is stable enough to use; minor field
additions may happen in v0.2. The Java/C# emitters cover ~90% of the
COBOL constructs encountered in a real-world legacy benchmark (the IBM
[COBOL Programming Course](https://github.com/openmainframeproject/cobol-programming-course)
codebase + a 40-file mainframe sample).

Covered:
- ✓ COPY-Books with REPLACING
- ✓ EXEC SQL → JDBC PreparedStatement / cursor flow (DECLARE/OPEN/FETCH/CLOSE) / COMMIT/ROLLBACK
- ✓ EXEC CICS → YesaiCics helper-class calls (SEND/RECEIVE/READ/WRITE/RETURN/ABEND/LINK/XCTL)
- ✓ OCCURS (fixed-size arrays) + OCCURS DEPENDING ON (variable-length, length-field tracked)
- ✓ Single-level REDEFINES (memory aliasing via getter/setter)
- ✓ Group-level REDEFINES (documented as Javadoc — Java can't replicate byte-overlay)
- ✓ COMP-3 / Packed Decimal encoding tag in IR
- ✓ Nested 05/10/15-level group items (FILE SECTION + WORKING-STORAGE)

Remaining gaps (PRs welcome):
- EXEC SQL DECLARE-CURSOR exotic variants (`WITH HOLD`, scrollable cursors)
- EXEC CICS minor verbs (HANDLE CONDITION, ASKTIME, …)
- True byte-overlay REDEFINES (would need a custom memory-buffer runtime)

## License

MIT — see [LICENSE](LICENSE).

## Citation

If `yesai-ir` helps your research/migration, a citation is appreciated:

```
@software{yesai_ir_2026,
  author = {Yesiltepe, Ridvan},
  title  = {yesai-ir: open-source intermediate representation for legacy code modernization},
  year   = {2026},
  url    = {https://github.com/Ridvan1962/yesai-ir}
}
```
