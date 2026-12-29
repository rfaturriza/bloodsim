package android.graphics;

public final class Typeface {
    public static final int NORMAL = 0;
    public static final int BOLD = 1;
    public static final int ITALIC = 2;

    public static native int nativeCreate(String family, int style);
    public static native float nativeMeasureText(int handle, String text, float sizePx);

    private Typeface() {}
}
