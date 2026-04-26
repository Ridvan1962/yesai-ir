# yesAI Intermediate Representation (IR) v0.1

**Status:** Draft
**Erstellt:** 2026-04-25
**Format:** JSON (Protobuf später, falls Performance es verlangt)

---

## 1. Designziele

| # | Ziel | Bedeutung |
|---|------|-----------|
| 1 | **Sprach-neutral** | C, COBOL, ggf. später VB6/PL/SQL → eine IR. Multi-Source. |
| 2 | **Multi-Target** | IR → Java, C#, Python, Doku. Backend wechselbar ohne Frontend zu ändern. |
| 3 | **Semantisch eindeutig** | Eine IR-Datei beschreibt genau eine Semantik. Keine Sprach-Idiome. |
| 4 | **Equivalence-Checking** | Zwei IRs lassen sich strukturell vergleichen. Basis für "Migration ist semantisch identisch". |
| 5 | **Lesbar** | Menschlich nachvollziehbar (JSON, formatiert). Debuggable. |
| 6 | **Versioniert** | Semver. `ir_version: "0.1"` in jeder Datei. Breaking changes via Major-Bump. |

## Nicht-Ziele

- **LLVM-Ersatz**: kein low-level (Register, Stack-Frames). yesAI-IR ist auf Programm-/Statement-Ebene.
- **Optimierung**: keine Constant-Folding, keine Dead-Code-Elimination. Das ist Backend-Aufgabe.
- **Vollständigkeit**: in v0.1 decken wir nur ab, was unsere bisherigen Migrationen brauchen. Erweiterung nach Bedarf.

---

## 2. Datei-Struktur

Eine IR-Datei beschreibt **ein Modul** (entspricht: ein C-`.c`-File oder ein COBOL `PROGRAM-ID`).

```json
{
  "ir_version": "0.1",
  "module": {
    "name": "AccountManagement",
    "source": {
      "language": "cobol",
      "file": "operations.cob",
      "program_id": "Operations"
    },
    "imports": ["DataProgram"],
    "types": [ /* Type definitions */ ],
    "globals": [ /* Module-level state */ ],
    "functions": [ /* Procedures / paragraphs */ ]
  }
}
```

`source` ist informativ (für Tracing); die IR selbst ist sprach-neutral.

---

## 3. Type-System

Acht Kerntypen. Jeder hat `kind` und je nach Kind weitere Felder.

### 3.1 Primitive

```json
{ "kind": "FIXED_NUM", "digits": 6, "signed": false }
```
Festkomma-Zahl, ohne Dezimalstellen. Java: `long`/`int` je nach `digits`. C#: dito. Python: `int`.

```json
{ "kind": "DECIMAL", "precision": 9, "scale": 2, "encoding": "DISPLAY" }
```
Festkomma mit Nachkommastellen. `encoding`: `DISPLAY`, `PACKED` (= COMP-3), `BINARY` (= COMP). Java: **`BigDecimal`** (immer, wegen finanzieller Korrektheit). Python: `Decimal`.

```json
{ "kind": "STRING", "length": 6, "padding": "SPACE" }
```
String fester Länge. `padding`: `SPACE`, `ZERO`, `NONE`. Java: Helper-Klasse `CobolString` (siehe Sprint 5).

```json
{ "kind": "BOOL" }
```
Boolean. Java: `boolean`. C: `int` (0/!=0).

```json
{ "kind": "FLOAT", "bits": 64 }
```
IEEE-Float. `bits`: 32 oder 64. Java/C#: `float`/`double`.

### 3.2 Strukturen

```json
{
  "kind": "RECORD",
  "name": "Customer",
  "fields": [
    { "name": "id", "type": { "kind": "FIXED_NUM", "digits": 5 } },
    { "name": "balance", "type": { "kind": "DECIMAL", "precision": 9, "scale": 2 } }
  ]
}
```
Struct-/Class-äquivalent. Java: `record` oder `class`. C: `struct`. COBOL: 01-Level mit nested 05/10.

```json
{
  "kind": "ARRAY",
  "element": { "kind": "FIXED_NUM", "digits": 4 },
  "size": 100
}
```
Festes Array. Java: `T[]`. COBOL: `OCCURS 100 TIMES`. `size: null` = variable Länge (z.B. C-Pointer-Array, COBOL `OCCURS DEPENDING ON`).

```json
{
  "kind": "UNION",
  "name": "PersonView",
  "variants": [
    { "name": "asCustomer", "type": { "kind": "REFERENCE", "to": "Customer" } },
    { "name": "asEmployee", "type": { "kind": "REFERENCE", "to": "Employee" } }
  ]
}
```
Diskriminierte Union. COBOL `REDEFINES`. C `union`. Java: Sealed class. C#: discriminated union (record + switch).

### 3.3 Referenzen

```json
{ "kind": "REFERENCE", "to": "Customer", "lifetime": "managed" }
```
Pointer/Reference. `lifetime`: `managed` (GC), `manual` (malloc/free), `borrowed` (Funktions-param). Java: object reference. C: pointer.

```json
{ "kind": "FUNCTION_REF", "params": [...], "returns": {...} }
```
Funktionszeiger / Lambda. Java: `@FunctionalInterface`. C: function pointer. COBOL: `CALL` mit Variable.

---

## 4. Globals

Modul-Variablen. Entspricht COBOL `WORKING-STORAGE` oder C `static` globals.

```json
{
  "name": "FINAL_BALANCE",
  "type": { "kind": "DECIMAL", "precision": 9, "scale": 2 },
  "initial": { "kind": "LITERAL", "value": "1000.00" },
  "visibility": "private"
}
```

`initial` ist optional (sonst zero/null nach Type-Default).

---

## 5. Functions

Eine Funktion entspricht einem COBOL-Paragraph oder einer C-Function.

```json
{
  "name": "creditAccount",
  "params": [
    { "name": "amount", "type": { "kind": "DECIMAL", "precision": 9, "scale": 2 }, "passing": "VALUE" }
  ],
  "returns": { "kind": "FIXED_NUM", "digits": 1 },
  "blocks": [ /* Basic-Block list */ ]
}
```

`passing`: `VALUE` (in), `REFERENCE` (in/out), `OUT` (out only).

---

## 6. Control-Flow: Basic-Blocks

Funktion-Body besteht aus **Basic-Blocks** mit linearer Ops-Sequenz und einer Edge am Ende.

```json
{
  "id": "B1",
  "ops": [
    { "op": "CALL", "fn": "DataProgram.read", "args": ["FINAL_BALANCE"] },
    { "op": "ASSIGN", "lhs": "FINAL_BALANCE", "rhs": { "op": "ADD", "args": ["FINAL_BALANCE", "amount"] } },
    { "op": "CALL", "fn": "DataProgram.write", "args": ["FINAL_BALANCE"] }
  ],
  "edge": { "kind": "GOTO", "target": "B2" }
}
```

### 6.1 Operations innerhalb eines Blocks

| Op | Felder | Bedeutung |
|---|---|---|
| `ASSIGN` | `lhs`, `rhs` | `lhs = rhs` |
| `CALL` | `fn`, `args`, optional `result` | Funktionsaufruf |
| `DISPLAY` | `args` | Output (println) |
| `READ_INPUT` | `into` | Input lesen (ACCEPT, scanf) |
| `RETURN` | `value` (optional) | Return aus Funktion |
| `NOOP` | — | Platzhalter |

### 6.2 Expressions als `rhs`

`rhs` ist entweder ein **Literal**, eine **Variable-Reference**, oder ein **Operator-Aufruf**.

```json
{ "kind": "LITERAL", "value": 42 }
{ "kind": "VAR", "name": "FINAL_BALANCE" }
{ "kind": "FIELD", "object": "g", "field": "nodes" }
{ "op": "ADD", "args": [...] }   // ADD/SUB/MUL/DIV/MOD/AND/OR/NOT/EQ/NE/LT/LE/GT/GE
```

### 6.3 Edges (Block-Ende)

| Kind | Felder | Bedeutung |
|---|---|---|
| `GOTO` | `target` | Unbedingter Sprung |
| `BRANCH_IF` | `cond`, `then`, `else` | If/else |
| `SWITCH` | `value`, `cases: [{value, target}]`, `default` | Switch/EVALUATE |
| `LOOP` | `cond`, `body_start`, `exit`, `kind: "WHILE"\|"UNTIL"\|"FOR"` | Loop |
| `RETURN` | `value` (optional) | Funktions-Ende |

---

## 7. Versionierung

`ir_version` in jeder Datei. Semver:
- **Major** (0.x → 1.0): Breaking change (Field umbenannt, Struktur geändert)
- **Minor** (0.1 → 0.2): Additive Änderung (neuer Op, neuer Type-Kind)
- **Patch** (0.1.0 → 0.1.1): Klarstellung der Spec, kein Schema-Change

Backward-compat: ein v0.1-Konsument darf v0.1.x lesen, **muss** v0.2+ ablehnen.

---

## 8. Beispiele

### 8.1 COBOL → IR

**Input** (`data.cob`):
```cobol
       IDENTIFICATION DIVISION.
       PROGRAM-ID. DataProgram.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  STORAGE-BALANCE    PIC 9(6)V99 VALUE 1000.00.
       LINKAGE SECTION.
       01  PASSED-OPERATION   PIC X(6).
       01  BALANCE            PIC 9(6)V99.
       PROCEDURE DIVISION USING PASSED-OPERATION BALANCE.
           IF PASSED-OPERATION = 'READ'
               MOVE STORAGE-BALANCE TO BALANCE
           ELSE IF PASSED-OPERATION = 'WRITE'
               MOVE BALANCE TO STORAGE-BALANCE
           END-IF
           GOBACK.
```

**IR**:
```json
{
  "ir_version": "0.1",
  "module": {
    "name": "DataProgram",
    "source": { "language": "cobol", "file": "data.cob", "program_id": "DataProgram" },
    "globals": [
      {
        "name": "STORAGE_BALANCE",
        "type": { "kind": "DECIMAL", "precision": 8, "scale": 2 },
        "initial": { "kind": "LITERAL", "value": "1000.00" }
      }
    ],
    "functions": [
      {
        "name": "main",
        "params": [
          { "name": "PASSED_OPERATION", "type": { "kind": "STRING", "length": 6 }, "passing": "REFERENCE" },
          { "name": "BALANCE", "type": { "kind": "DECIMAL", "precision": 8, "scale": 2 }, "passing": "REFERENCE" }
        ],
        "blocks": [
          {
            "id": "B0",
            "ops": [],
            "edge": {
              "kind": "BRANCH_IF",
              "cond": { "op": "EQ", "args": [{"kind":"VAR","name":"PASSED_OPERATION"}, {"kind":"LITERAL","value":"READ"}] },
              "then": "B1", "else": "B2"
            }
          },
          {
            "id": "B1",
            "ops": [{"op":"ASSIGN","lhs":"BALANCE","rhs":{"kind":"VAR","name":"STORAGE_BALANCE"}}],
            "edge": { "kind": "GOTO", "target": "B_END" }
          },
          {
            "id": "B2",
            "ops": [],
            "edge": {
              "kind": "BRANCH_IF",
              "cond": { "op": "EQ", "args": [{"kind":"VAR","name":"PASSED_OPERATION"}, {"kind":"LITERAL","value":"WRITE"}] },
              "then": "B3", "else": "B_END"
            }
          },
          {
            "id": "B3",
            "ops": [{"op":"ASSIGN","lhs":"STORAGE_BALANCE","rhs":{"kind":"VAR","name":"BALANCE"}}],
            "edge": { "kind": "GOTO", "target": "B_END" }
          },
          { "id": "B_END", "ops": [], "edge": { "kind": "RETURN" } }
        ]
      }
    ]
  }
}
```

### 8.2 C → IR (analog, vereinfacht)

```c
int bit_count(unsigned int v) {
    int c = 0;
    while (v != 0) { c += v & 1; v >>= 1; }
    return c;
}
```

```json
{
  "name": "bit_count",
  "params": [{"name":"v","type":{"kind":"FIXED_NUM","digits":10,"signed":false},"passing":"VALUE"}],
  "returns": {"kind":"FIXED_NUM","digits":10,"signed":true},
  "blocks": [
    { "id":"B0", "ops":[{"op":"ASSIGN","lhs":"c","rhs":{"kind":"LITERAL","value":0}}],
      "edge":{"kind":"GOTO","target":"B_LOOP"} },
    { "id":"B_LOOP", "ops":[],
      "edge":{"kind":"LOOP","cond":{"op":"NE","args":[{"kind":"VAR","name":"v"},{"kind":"LITERAL","value":0}]},
              "body_start":"B_BODY","exit":"B_END","kind_loop":"WHILE"} },
    { "id":"B_BODY",
      "ops":[
        {"op":"ASSIGN","lhs":"c","rhs":{"op":"ADD","args":[{"kind":"VAR","name":"c"},{"op":"AND","args":[{"kind":"VAR","name":"v"},{"kind":"LITERAL","value":1}]}]}},
        {"op":"ASSIGN","lhs":"v","rhs":{"op":"SHR","args":[{"kind":"VAR","name":"v"},{"kind":"LITERAL","value":1}]}}
      ],
      "edge":{"kind":"GOTO","target":"B_LOOP"} },
    { "id":"B_END", "ops":[], "edge":{"kind":"RETURN","value":{"kind":"VAR","name":"c"}} }
  ]
}
```

### 8.3 IR → Java (Emitter-Beispiel)

Aus 8.1 erzeugt der Java-Emitter:

```java
package gen;
import java.math.BigDecimal;

public class DataProgram {
    private static BigDecimal STORAGE_BALANCE = new BigDecimal("1000.00");

    public static void main(String[] PASSED_OPERATION_in, BigDecimal[] BALANCE_inout) {
        String PASSED_OPERATION = PASSED_OPERATION_in[0];
        BigDecimal BALANCE = BALANCE_inout[0];
        // B0
        if (PASSED_OPERATION.equals("READ")) {
            // B1
            BALANCE = STORAGE_BALANCE;
        } else if (PASSED_OPERATION.equals("WRITE")) {
            // B3
            STORAGE_BALANCE = BALANCE;
        }
        BALANCE_inout[0] = BALANCE;
    }
}
```

### 8.4 IR → C# (gleiches IR, anderer Emitter)

```csharp
using System;
public static class DataProgram {
    private static decimal STORAGE_BALANCE = 1000.00m;

    public static void Main(string PASSED_OPERATION, ref decimal BALANCE) {
        if (PASSED_OPERATION == "READ") {
            BALANCE = STORAGE_BALANCE;
        } else if (PASSED_OPERATION == "WRITE") {
            STORAGE_BALANCE = BALANCE;
        }
    }
}
```

Beide Emitter konsumieren **dieselbe IR** — der Beweis für die Multi-Target-Architektur.

---

## 9. Validation-Schema (JSON-Schema-Skizze)

Wird in `docs/architecture/yesai-ir-v0.1.schema.json` als ausführbares JSON-Schema gepflegt. Tooling: `jsonschema`-Python-Lib zur Validierung.

Pflichtfelder pro `module`: `name`, `source`, `functions` (kann leer sein).
Pflichtfelder pro `function`: `name`, `params` (kann leer sein), `blocks` (mind. 1).
Pflichtfelder pro `block`: `id`, `ops` (kann leer sein), `edge`.

---

## 10. Roadmap

- **v0.1 (heute):** Basis-Spec, COBOL-/C-Beispiele, Java-/C#-Emitter-Beispiele.
- **v0.2:** EXEC SQL → DB-Operationen als eigene Op-Familie.
- **v0.3:** EXEC CICS → Transaction-Operationen (für Mainframe-Migration).
- **v0.4:** Type-Inference (z.B. C `void *` → konkrete IR-Typen aus Kontext).
- **v1.0:** Spec eingefroren, Backwards-Compat-Garantie.

---

## 11. Offene Fragen

1. **Encoding:** JSON vs. Protobuf? Für v0.1 JSON. Protobuf bei Performance-Bedarf.
2. **Identifier-Casing:** Source-original (z.B. COBOL `STORAGE-BALANCE`) oder normalisiert (`storage_balance`)? Aktuell **bleiben Originalnamen** (`-` → `_` für Java/C#); informativ bleibt `source.identifier_original`.
3. **Tail-Comments / Line-Number-Mapping:** für IDE-Mapping zwischen Source und IR. v0.2.
4. **Generics / Templates:** noch nicht im Type-System. Nur konkretisierte Typen.

---

**Diese Spec ist die Grundlage für Sprint 4 (COBOL → IR Builder), Sprint 5 (IR → Java Emitter), Sprint 7 (Equivalence Checking) und Sprint 8 (C → IR Builder).**
