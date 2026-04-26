# COBOL PIC-Clause Cheat-Sheet

PIC (kurz für PICTURE) definiert Datentyp und -format einer Variable.

## Numerische Typen

| PIC | Bedeutung | yesAI-IR | Java | Beispiel |
|---|---|---|---|---|
| `9` | 1 ungesigned digit | FIXED_NUM(1) | int | `01 X PIC 9` → 0..9 |
| `9(N)` | N ungesigned digits (≤18) | FIXED_NUM(N) | int (N≤9) / long (>9) | `PIC 9(6)` → 0..999999 |
| `S9` | 1 signed digit | FIXED_NUM(1, signed) | int | `S9` → -9..9 |
| `S9(N)` | N signed digits | FIXED_NUM(N, signed) | int/long | `S9(6)` → -999999..999999 |
| `9V99` | 1 int + 2 fract = `0.00..9.99` | DECIMAL(3, 2) | BigDecimal | `01 X PIC 9V99 VALUE 1.00` |
| `9(6)V99` | 6 int + 2 fract = bis `999999.99` | DECIMAL(8, 2) | BigDecimal | klassisch für Geldbeträge |
| `S9(6)V99` | signed Geldbetrag | DECIMAL(8, 2, signed) | BigDecimal | -999999.99..999999.99 |

### USAGE-Klauseln (Speicher-Format)

| Klausel | Speicher | yesAI-IR encoding | Notiz |
|---|---|---|---|
| `DISPLAY` (Default) | 1 Byte pro Digit (ASCII/EBCDIC) | DECIMAL(..., DISPLAY) | menschen-lesbar |
| `COMP` / `COMP-4` | Binary (1, 2, 4, 8 Byte) | DECIMAL(..., BINARY) | schnell, nicht portabel zwischen Mainframe und x86 |
| `COMP-3` | Packed Decimal (½ Byte pro Digit) | DECIMAL(..., PACKED) | mainframe-spezifisch, häufig in legacy code |
| `COMP-5` | Binary in Native-Endianness | DECIMAL(..., BINARY) | 1-Byte-Granularität wie COMP-4 |

**Wichtig für Java-Migration:** Bei `COMP-3` ist der Wertebereich gleich
wie bei DISPLAY, aber das Bit-Layout im RAM ist anders. Für Migration
nutzen wir BigDecimal (Wert-Identität); bei Round-Trip mit binärer
Kompatibilität (z.B. EBCDIC-Files lesen) braucht es einen Encoder.

## Alphanumerische Typen

| PIC | Bedeutung | yesAI-IR | Java |
|---|---|---|---|
| `X` | 1 char | STRING(1) | String/char |
| `X(N)` | N chars (fixed-length, mit SPACE-Padding) | STRING(N, SPACE) | String + CobolString-Helper |
| `A` | 1 alphabetic (A-Z, Space) | STRING(1) | String |
| `A(N)` | N alphabetic | STRING(N) | String |

## Edited Pictures (Display-Formatting)

PIC-Clauses können **edit characters** enthalten für formatierte Ausgabe:

| Symbol | Bedeutung | Beispiel |
|---|---|---|
| `Z` | Suppress leading zero | `PIC ZZZ9` für "  12" statt "0012" |
| `*` | Leading-zero replacement mit `*` | `PIC ***9` für "**12" |
| `$` | Currency floating | `PIC $$,$$$,$$9.99` |
| `,` | Thousands separator | `PIC 9,999.99` |
| `.` | Decimal point | implizit bei V, explizit ausgegeben |
| `+/-` | Sign indicator | `PIC -9(6).99` |
| `B` | Blank (literal space) | `PIC 99B99` für "12 34" |
| `0` | Literal zero | |
| `/` | Date separator | `PIC 99/99/9999` |
| `CR/DB` | Credit/Debit suffix | `PIC 9(7).99CR` |

**Migration:** edited PICs sind komplex — yesAI-IR speichert das raw als
`STRING(format)` und der Java-Emitter ruft einen Format-Helper auf
(BigDecimal mit `DecimalFormat`).

## Beispiele aus accountsystem

```cobol
01 STORAGE-BALANCE PIC 9(6)V99 VALUE 1000.00.
   → IR: DECIMAL(precision=8, scale=2, encoding=DISPLAY)
   → Java: BigDecimal STORAGE_BALANCE = new BigDecimal("1000.00");

01 OPERATION-TYPE PIC X(6).
   → IR: STRING(length=6, padding=SPACE)
   → Java: String OPERATION_TYPE = "";

01 USER-CHOICE PIC 9 VALUE 0.
   → IR: FIXED_NUM(digits=1, signed=false)
   → Java: int USER_CHOICE = 0;
```

## Häufige Missverständnisse bei der Migration

1. **`PIC 9(6)V99` ≠ `double` in Java.** Floating-Point-Rundung würde
   bei Geldbeträgen zu Cent-Differenzen führen. **Immer BigDecimal.**

2. **`PIC 9(6)` ≠ `int`** wenn Leading-Zeros bei der Anzeige gewünscht
   sind. COBOL `DISPLAY` schreibt `001000`, Java `System.out.print(int)`
   schreibt `1000`. yesAI nutzt `_cobolFmtInt(value, digits)` Helper.

3. **`X(6)` ist fixed-length mit Padding.** Wenn ein 3-char-Wert
   zugewiesen wird, wird auf 6 Zeichen mit Spaces aufgefüllt. Java
   String hat keine fixed-length-Semantik; vergleichende Operationen
   müssen das beachten (`.trim()` oder gepaddete Vergleichswerte).
