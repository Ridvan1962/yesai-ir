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
