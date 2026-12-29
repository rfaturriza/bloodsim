package bloodsim.core;

/** Clean-room Apache-2.0 deterministic core runtime helpers for core-oj.dex (API 36). */
public final class CoreRuntime {
    public static final int API_LEVEL = 36;

    public static int clampInt(int v, int lo, int hi) {
        if (v < lo) return lo;
        if (v > hi) return hi;
        return v;
    }

    public static int hashMix(int h, int x) {
        return (h ^ x) * 16777619;
    }

    public static boolean eqStr(String a, String b) {
        if (a == null) return b == null;
        return a.equals(b);
    }

    private CoreRuntime() {}
}
