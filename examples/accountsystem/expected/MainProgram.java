package gen;

public class MainProgram {

    private static int USER_CHOICE = 0;
    private static String CONTINUE_FLAG = "YES";

    public static int MAIN_LOGIC() {
        int __state = 0;
        while (__state >= 0) {
            switch (__state) {
                case 0: { // B1
                    __state = 1; break;
                }
                case 1: { // LOOP_H3
                    if (CONTINUE_FLAG.equals("NO")) { __state = 8; } else { __state = 7; } break;
                }
                case 2: { // B6
                    Operations.main(new String[]{ "TOTAL " });
                    __state = 1; break;
                }
                case 3: { // B7
                    Operations.main(new String[]{ "CREDIT" });
                    __state = 1; break;
                }
                case 4: { // B8
                    Operations.main(new String[]{ "DEBIT " });
                    __state = 1; break;
                }
                case 5: { // B9
                    CONTINUE_FLAG = "NO";
                    __state = 1; break;
                }
                case 6: { // B10
                    System.out.println(String.valueOf("Invalid choice, please select 1-4."));
                    __state = 1; break;
                }
                case 7: { // LOOP_B4
                    System.out.println(String.valueOf("--------------------------------"));
                    System.out.println(String.valueOf("Account Management System"));
                    System.out.println(String.valueOf("1. View Balance"));
                    System.out.println(String.valueOf("2. Credit Account"));
                    System.out.println(String.valueOf("3. Debit Account"));
                    System.out.println(String.valueOf("4. Exit"));
                    System.out.println(String.valueOf("--------------------------------"));
                    System.out.println(String.valueOf("Enter your choice (1-4): "));
                    USER_CHOICE = Integer.parseInt(YesaiInput.nextLine().trim());
                    { var __sub = USER_CHOICE;
                      if (__sub == 1) { __state = 2; }
                      else if (__sub == 2) { __state = 3; }
                      else if (__sub == 3) { __state = 4; }
                      else if (__sub == 4) { __state = 5; }
                      else { __state = 6; }
                    } break;
                }
                case 8: { // B5
                    System.out.println(String.valueOf("Exiting the program. Goodbye!"));
                    __state = 9; break;
                }
                case 9: { // END2
                    return 0;
                }
                default: __state = -1;
            }
        }
        return 0;
    }

    public static void main(String[] args) { MAIN_LOGIC(); }

}