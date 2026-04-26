# COBOL REDEFINES + OCCURS Migration-Patterns

## REDEFINES — UNION-Type

`REDEFINES` erlaubt mehrere Sichten auf dieselbe Speicherstelle. In modernen
Sprachen ist das eine **Union** (Sealed Class in Java, discriminated union in C#).

### COBOL

```cobol
01 CUSTOMER-RECORD.
   05 CUSTOMER-DATA.
      10 CUST-ID    PIC 9(6).
      10 CUST-NAME  PIC X(30).
   05 EMPLOYEE-VIEW REDEFINES CUSTOMER-DATA.
      10 EMP-ID     PIC X(6).
      10 EMP-FLAGS  PIC X(30).
```

`CUSTOMER-DATA` und `EMPLOYEE-VIEW` belegen denselben 36-Byte-Block.
Welcher Typ "wahr" ist, entscheidet ein Diskriminator-Feld
(typisch ein Type-Code).

### yesAI-IR

```json
{
  "kind": "RECORD",
  "name": "CUSTOMER_RECORD",
  "fields": [
    {"name": "CUSTOMER_DATA", "type": {
      "kind": "UNION",
      "variants": [
        {"name": "asCustomerData", "type": {"kind": "RECORD", "fields": [...]}},
        {"name": "asEmployeeView", "type": {"kind": "RECORD", "fields": [...]}}
      ]
    }}
  ]
}
```

### Java (Sealed Class)

```java
public sealed interface CustomerRecord
        permits CustomerData, EmployeeView {}

public record CustomerData(int custId, String custName) implements CustomerRecord {}
public record EmployeeView(String empId, String empFlags) implements CustomerRecord {}

// Pattern matching
switch (record) {
    case CustomerData(int id, String name) -> ...
    case EmployeeView(String id, String flags) -> ...
}
```

## OCCURS — ARRAY-Type

`OCCURS N TIMES` deklariert ein Array fester Länge.

### COBOL

```cobol
01 SCORES.
   05 SCORE OCCURS 10 TIMES PIC 9(3).
```

`SCORES` ist 30 Bytes (10 × 3 Digits). `SCORE(1)` bis `SCORE(10)` sind
die Elemente (1-basiert!).

### yesAI-IR

```json
{
  "kind": "RECORD",
  "fields": [{
    "name": "SCORE",
    "type": {"kind": "ARRAY", "size": 10, "element": {"kind": "FIXED_NUM", "digits": 3}}
  }]
}
```

### Java

```java
int[] SCORE = new int[10];
// 0-basiert! COBOL SCORE(1) → Java SCORE[0]
```

**Migration-Falle:** COBOL ist 1-basiert, Java 0-basiert. Der Emitter
muss bei jedem Index-Zugriff `idx - 1` einsetzen.

## OCCURS DEPENDING ON — variable Länge

```cobol
01 SCORE-TABLE.
   05 NUM-SCORES    PIC 9(2).
   05 SCORE         OCCURS 1 TO 99 TIMES DEPENDING ON NUM-SCORES PIC 9(3).
```

Variable-length Array — die tatsächliche Länge steht in `NUM-SCORES`.

### Java

```java
int numScores = 0;
int[] SCORE = new int[99];  // max-allocation, Index ≤ numScores
```

Oder besser: `List<Integer>` mit dynamischer Länge. Der Emitter
entscheidet basierend auf Performance-Anforderungen.

## INDEXED BY — explizite Indizes

```cobol
01 SCORE-TABLE.
   05 SCORE OCCURS 100 TIMES INDEXED BY SCORE-IDX PIC 9(3).
```

`SCORE-IDX` ist ein spezieller Typ (kein normaler PIC), nur für SET / SEARCH.

### Migration

In Java reicht `int scoreIdx = 0` — die SET-Statements werden zu Assignments,
SEARCH wird zu while/for-Loops.

## SEARCH — sequential lookup

```cobol
SET SCORE-IDX TO 1.
SEARCH SCORE
    AT END DISPLAY "Not found"
    WHEN SCORE(SCORE-IDX) = TARGET
        DISPLAY "Found at " SCORE-IDX
END-SEARCH.
```

### Java

```java
int found = -1;
for (int i = 0; i < SCORE.length; i++) {
    if (SCORE[i] == target) { found = i; break; }
}
if (found < 0) System.out.println("Not found");
else System.out.println("Found at " + (found + 1));  // Re-1-base!
```

## SEARCH ALL — binary search

`SEARCH ALL` setzt voraus dass das OCCURS sortiert ist (`ASCENDING KEY`).

### Java

```java
int idx = Arrays.binarySearch(SCORE, target);
if (idx >= 0) ... else ...
```
