package gen;

import java.math.BigDecimal;
import static gen.YesaiFormat.*;

public class Operations {

    private static String OPERATION_TYPE = "";
    private static BigDecimal AMOUNT = BigDecimal.ZERO;
    private static BigDecimal FINAL_BALANCE = new BigDecimal("1000.0");

    public static int main(String[] PASSED_OPERATION) {
        int __state = 0;
        while (__state >= 0) {
            switch (__state) {
                case 0: { // B1
                    OPERATION_TYPE = PASSED_OPERATION[0];
                    if (OPERATION_TYPE.equals("TOTAL ")) { __state = 1; } else { __state = 2; } break;
                }
                case 1: { // B3
                    BigDecimal[] __ref_DataProgram_1_1 = new BigDecimal[]{ FINAL_BALANCE };
                    DataProgram.main(new String[]{ "READ" }, __ref_DataProgram_1_1);
                    FINAL_BALANCE = __ref_DataProgram_1_1[0];
                    System.out.println(String.valueOf("Current balance: ") + _cobolFmtDecimal(FINAL_BALANCE, 6, 2));
                    __state = 8; break;
                }
                case 2: { // B4
                    if (OPERATION_TYPE.equals("CREDIT")) { __state = 3; } else { __state = 4; } break;
                }
                case 3: { // B5
                    System.out.println(String.valueOf("Enter credit amount: "));
                    AMOUNT = new BigDecimal(YesaiInput.nextLine().trim());
                    BigDecimal[] __ref_DataProgram_2_1 = new BigDecimal[]{ FINAL_BALANCE };
                    DataProgram.main(new String[]{ "READ" }, __ref_DataProgram_2_1);
                    FINAL_BALANCE = __ref_DataProgram_2_1[0];
                    FINAL_BALANCE = FINAL_BALANCE.add(AMOUNT);
                    BigDecimal[] __ref_DataProgram_3_1 = new BigDecimal[]{ FINAL_BALANCE };
                    DataProgram.main(new String[]{ "WRITE" }, __ref_DataProgram_3_1);
                    FINAL_BALANCE = __ref_DataProgram_3_1[0];
                    System.out.println(String.valueOf("Amount credited. New balance: ") + _cobolFmtDecimal(FINAL_BALANCE, 6, 2));
                    __state = 8; break;
                }
                case 4: { // B6
                    if (OPERATION_TYPE.equals("DEBIT ")) { __state = 5; } else { __state = 8; } break;
                }
                case 5: { // B7
                    System.out.println(String.valueOf("Enter debit amount: "));
                    AMOUNT = new BigDecimal(YesaiInput.nextLine().trim());
                    BigDecimal[] __ref_DataProgram_4_1 = new BigDecimal[]{ FINAL_BALANCE };
                    DataProgram.main(new String[]{ "READ" }, __ref_DataProgram_4_1);
                    FINAL_BALANCE = __ref_DataProgram_4_1[0];
                    if (FINAL_BALANCE.compareTo(AMOUNT) >= 0) { __state = 6; } else { __state = 7; } break;
                }
                case 6: { // B8
                    FINAL_BALANCE = FINAL_BALANCE.subtract(AMOUNT);
                    BigDecimal[] __ref_DataProgram_5_1 = new BigDecimal[]{ FINAL_BALANCE };
                    DataProgram.main(new String[]{ "WRITE" }, __ref_DataProgram_5_1);
                    FINAL_BALANCE = __ref_DataProgram_5_1[0];
                    System.out.println(String.valueOf("Amount debited. New balance: ") + _cobolFmtDecimal(FINAL_BALANCE, 6, 2));
                    __state = 8; break;
                }
                case 7: { // B9
                    System.out.println(String.valueOf("Insufficient funds for this debit."));
                    __state = 8; break;
                }
                case 8: { // END2
                    return 0;
                }
                default: __state = -1;
            }
        }
        return 0;
    }

}