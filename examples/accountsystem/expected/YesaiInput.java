package gen;

import java.util.Scanner;

/** One global Scanner used by every generated class. Per-class Scanners
 * would each claim stdin and the second read would see EOF. */
public final class YesaiInput {
    private static final Scanner SCANNER = new Scanner(System.in);
    private YesaiInput() {}
    public static synchronized String nextLine() { return SCANNER.nextLine(); }
}
