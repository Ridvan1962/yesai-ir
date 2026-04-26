# EXEC SQL → Java (JPA / JDBC) Mapping-Patterns

COBOL-Programme im Mainframe-Banking-/Versicherungsumfeld nutzen häufig
**embedded SQL** via DB2 (auf z/OS). Diese Statements werden vom DB2-
Precompiler übersetzt — yesAI ersetzt sie durch JPA oder JDBC.

## Verbindung herstellen

### COBOL (DB2)

```cobol
EXEC SQL CONNECT TO MYDB USER 'usr' USING 'pwd' END-EXEC.
```

### Java (JPA — empfohlen)

```java
EntityManager em = Persistence
    .createEntityManagerFactory("MYDB")
    .createEntityManager();
```

### Java (JDBC — wenn JPA zu schwer)

```java
Connection conn = DriverManager.getConnection(
    "jdbc:db2://host:50000/MYDB", "usr", "pwd"
);
```

## SELECT INTO

### COBOL

```cobol
EXEC SQL
    SELECT NAME, BALANCE
    INTO :CUST-NAME, :CUST-BALANCE
    FROM CUSTOMERS
    WHERE ID = :CUST-ID
END-EXEC.
```

### Java (JPA)

```java
Customer c = em.createQuery(
    "SELECT c FROM Customer c WHERE c.id = :id", Customer.class)
    .setParameter("id", custId)
    .getSingleResult();
String custName = c.getName();
BigDecimal custBalance = c.getBalance();
```

### Java (JDBC)

```java
PreparedStatement ps = conn.prepareStatement(
    "SELECT name, balance FROM customers WHERE id = ?");
ps.setInt(1, custId);
ResultSet rs = ps.executeQuery();
if (rs.next()) {
    custName = rs.getString("name");
    custBalance = rs.getBigDecimal("balance");
}
```

## CURSOR-Pattern (Multi-Row)

### COBOL

```cobol
EXEC SQL DECLARE C1 CURSOR FOR
    SELECT ID, NAME FROM CUSTOMERS WHERE STATUS = :STATUS
END-EXEC.

EXEC SQL OPEN C1 END-EXEC.

PERFORM UNTIL SQLCODE NOT = 0
    EXEC SQL FETCH C1 INTO :ID, :NAME END-EXEC
    DISPLAY ID NAME
END-PERFORM.

EXEC SQL CLOSE C1 END-EXEC.
```

### Java (JPA Stream)

```java
em.createQuery("SELECT c FROM Customer c WHERE c.status = :s", Customer.class)
  .setParameter("s", status)
  .getResultStream()
  .forEach(c -> System.out.println(c.getId() + " " + c.getName()));
```

### Java (JDBC)

```java
PreparedStatement ps = conn.prepareStatement(
    "SELECT id, name FROM customers WHERE status = ?");
ps.setString(1, status);
try (ResultSet rs = ps.executeQuery()) {
    while (rs.next()) {
        System.out.println(rs.getInt("id") + " " + rs.getString("name"));
    }
}
```

## INSERT / UPDATE / DELETE

### COBOL

```cobol
EXEC SQL
    UPDATE CUSTOMERS
    SET BALANCE = :NEW-BAL
    WHERE ID = :CUST-ID
END-EXEC.
```

### Java (JPA)

```java
em.getTransaction().begin();
Customer c = em.find(Customer.class, custId);
c.setBalance(newBal);
em.getTransaction().commit();
```

## SQLCODE & Fehlerbehandlung

COBOL nutzt `SQLCODE` (special register) nach jedem EXEC SQL:
- `0` = OK
- `+100` = no row found
- negativ = error

### Java (JPA)

```java
try {
    Customer c = em.createQuery(...).getSingleResult();
    // SQLCODE = 0
} catch (NoResultException e) {
    // SQLCODE = +100
} catch (PersistenceException e) {
    // SQLCODE < 0
}
```

## Mapping-Empfehlungen für yesAI

1. **Default: JPA** — moderner, type-safe, transaction-aware
2. **Wenn COBOL-Source ausschließlich Reads macht:** JDBC reicht
3. **Wenn EXEC SQL transaction-stark mit COMMIT/ROLLBACK:** JPA mit
   expliziten Transactions
4. **Bei OCCURS DEPENDING ON in SELECT-Listen:** Stream API mit
   `.collect(Collectors.toList())` und Längen-Tracking

## EXEC SQL DESCRIBE / Dynamic SQL

Selten in echten Migrationen. Wenn doch: JPA Native Queries oder
JDBC PreparedStatement mit String-Concat (Vorsicht: SQL-Injection!
Use prepared statements + bind variables).

## EXEC SQL INCLUDE — COPY-Books für SQL

```cobol
EXEC SQL INCLUDE SQLCA END-EXEC.
EXEC SQL INCLUDE CUSTREC END-EXEC.
```

→ Werden zu Java-Imports + Entity-Klassen-Definitionen, die yesAI
generiert (Sprint 2.6 Roadmap).
