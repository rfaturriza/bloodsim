package androidx.compose.ui.test;

public final class ComposeAssertions {
    public static boolean assertEqualsInt(int actual, int expected) {
        return actual == expected;
    }

    public static boolean assertEqualsStr(String actual, String expected) {
        if (actual == null) return expected == null;
        return actual.equals(expected);
    }

    public static boolean assertTrue(boolean cond) {
        return cond;
    }

    private ComposeAssertions() {}
}
