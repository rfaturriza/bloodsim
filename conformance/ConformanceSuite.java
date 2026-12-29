public class ConformanceSuite {
    interface Adder {
        int add(int x);
    }

    static class BaseBox {
        int baseVal = 11;

        int compute(int x) {
            return x + baseVal;
        }
    }

    static class SubBox extends BaseBox implements Adder {
        int subVal = 7;

        @Override
        int compute(int x) {
            return x + baseVal + subVal;
        }

        @Override
        public int add(int x) {
            return compute(x);
        }
    }

    static int initCounter;
    static {
        initCounter = 41;
    }

    public static int testIntOverflowWrap() {
        int max = 2147483647;
        int min = -2147483648;
        int wrapped = max + 1;
        int divMin = min / -1;
        int remMin = min % -1;
        if (wrapped == min && divMin == min && remMin == 0) {
            return 101;
        }
        return -1;
    }

    public static long testLongArithmetic() {
        long a = 1000000000000L;
        long b = 234567890123L;
        long c = a + b;
        long d = c - 100000000000L;
        return d + 7L;
    }

    public static int testDivByZeroCatch() {
        int z = 0;
        try {
            int x = 42 / z;
            return x;
        } catch (ArithmeticException e) {
            return 202;
        }
    }

    public static int testTypedCatchHierarchy() {
        int z = 0;
        try {
            return 10 / z;
        } catch (NullPointerException e) {
            return 1;
        } catch (RuntimeException e) {
            return 303;
        }
    }

    public static int testReturnInsideTry() {
        try {
            int v = 404;
            return v;
        } catch (Throwable t) {
            return -999;
        }
    }

    public static int testVirtualAndInterfaceDispatch() {
        SubBox sb = new SubBox();
        BaseBox b = sb;
        Adder a = sb;
        return b.compute(10) + a.add(20);
    }

    public static int testCheckCastAndInstanceOf() {
        Object o = new SubBox();
        int score = 0;
        if (o instanceof BaseBox) score += 1;
        if (o instanceof Adder) score += 2;
        if (o instanceof SubBox) score += 4;
        if (!(o instanceof String)) score += 8;
        BaseBox b = (BaseBox) o;
        if (b != null) score += 16;
        try {
            String s = (String) o;
            if (s != null) score = -1;
        } catch (ClassCastException e) {
            score += 32;
        }
        return score;
    }

    private static int packed(int k) {
        switch (k) {
            case 0: return 10;
            case 1: return 20;
            case 2: return 30;
            case 3: return 40;
            default: return 99;
        }
    }

    private static int sparse(int k) {
        switch (k) {
            case -10: return 5;
            case 100: return 15;
            case 10000: return 25;
            default: return 1;
        }
    }

    public static int testSwitches() {
        return packed(2) + packed(9) + sparse(-10) + sparse(10000) + sparse(7);
    }

    public static int testArraysAndBoundsCatch() {
        int[] arr = new int[]{3, 5, 7, 11};
        int sum = 0;
        for (int i = 0; i < arr.length; i++) {
            sum += arr[i];
        }
        try {
            int bad = arr[10];
            return bad;
        } catch (ArrayIndexOutOfBoundsException e) {
            sum += 100;
        }
        return sum;
    }

    public static int testClinitStaticFields() {
        initCounter = initCounter + 1;
        return initCounter;
    }

    public static int testReflectionAndSystemArraycopy() {
        int[] src = new int[]{2, 4, 6, 8};
        int[] dst = new int[4];
        System.arraycopy(src, 0, dst, 0, 4);
        String name = SubBox.class.getSimpleName();
        return dst[0] + dst[1] + dst[2] + dst[3] + name.length();
    }

    public static int testLoopHotIc() {
        SubBox sb = new SubBox();
        int acc = 0;
        for (int i = 0; i < 25; i++) {
            acc += sb.compute(i);
        }
        return acc;
    }

    private static void emitInt(StringBuilder sb, String name, int val, boolean comma) {
        if (comma) sb.append(",");
        sb.append("\"").append(name).append("\":{\"kind\":\"int\",\"value\":").append(val).append("}");
    }

    private static void emitLong(StringBuilder sb, String name, long val, boolean comma) {
        if (comma) sb.append(",");
        sb.append("\"").append(name).append("\":{\"kind\":\"long\",\"value\":").append(val).append("}");
    }

    public static void main(String[] args) {
        StringBuilder sb = new StringBuilder();
        sb.append("{");
        emitInt(sb, "testIntOverflowWrap", testIntOverflowWrap(), false);
        emitLong(sb, "testLongArithmetic", testLongArithmetic(), true);
        emitInt(sb, "testDivByZeroCatch", testDivByZeroCatch(), true);
        emitInt(sb, "testTypedCatchHierarchy", testTypedCatchHierarchy(), true);
        emitInt(sb, "testReturnInsideTry", testReturnInsideTry(), true);
        emitInt(sb, "testVirtualAndInterfaceDispatch", testVirtualAndInterfaceDispatch(), true);
        emitInt(sb, "testCheckCastAndInstanceOf", testCheckCastAndInstanceOf(), true);
        emitInt(sb, "testSwitches", testSwitches(), true);
        emitInt(sb, "testArraysAndBoundsCatch", testArraysAndBoundsCatch(), true);
        emitInt(sb, "testClinitStaticFields", testClinitStaticFields(), true);
        emitInt(sb, "testReflectionAndSystemArraycopy", testReflectionAndSystemArraycopy(), true);
        emitInt(sb, "testLoopHotIc", testLoopHotIc(), true);
        sb.append("}");
        System.out.println(sb.toString());
    }
}
