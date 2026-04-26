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
