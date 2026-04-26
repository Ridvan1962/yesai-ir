package gen;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;

/** JDBC connection facade used by EXEC SQL → JDBC emit-output.
 * <p>Default behaviour: in-memory H2 if no init() call is made — handy for
 * smoke-compile + tests. Production code should call {@link #init(String,String,String)}
 * with a real JDBC URL before any generated class accesses {@link #conn}.
 */
public final class YesaiDb {
    public static Connection conn;
    private YesaiDb() {}

    public static synchronized void init(String url, String user, String password) {
        try {
            conn = DriverManager.getConnection(url, user, password);
        } catch (SQLException e) {
            throw new RuntimeException(e);
        }
    }

    static {
        // Lazy default — gives generated code a usable `conn` even if the
        // host application forgot to wire init(). Replace before going live.
        try {
            conn = DriverManager.getConnection("jdbc:h2:mem:yesai;DB_CLOSE_DELAY=-1");
        } catch (SQLException e) {
            // Driver not on classpath — leave conn null and let real init() set it.
        }
    }
}
