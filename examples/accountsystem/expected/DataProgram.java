package gen;

import java.math.BigDecimal;

public class DataProgram {

    private static BigDecimal STORAGE_BALANCE = new BigDecimal("1000.0");
    private static String OPERATION_TYPE = "";

    public static int main(String[] PASSED_OPERATION, BigDecimal[] BALANCE) {
        int __state = 0;
        while (__state >= 0) {
            switch (__state) {
                case 0: { // B1
                    OPERATION_TYPE = PASSED_OPERATION[0];
                    if (OPERATION_TYPE.equals("READ")) { __state = 1; } else { __state = 2; } break;
                }
                case 1: { // B3
                    BALANCE[0] = STORAGE_BALANCE;
                    __state = 4; break;
                }
                case 2: { // B4
                    if (OPERATION_TYPE.equals("WRITE")) { __state = 3; } else { __state = 4; } break;
                }
                case 3: { // B5
                    STORAGE_BALANCE = BALANCE[0];
                    __state = 4; break;
                }
                case 4: { // END2
                    return 0;
                }
                default: __state = -1;
            }
        }
        return 0;
    }

}