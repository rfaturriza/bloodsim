package android.graphics;

public final class Canvas {
    public static native void drawColor(int argb);
    public static native void drawRect(int l, int t, int r, int b, int argb);
    public static native void drawRoundRect(int l, int t, int r, int b, int radius, int argb);
    public static native void drawCircle(int cx, int cy, int radius, int argb);
    public static native void drawLine(int x0, int y0, int x1, int y1, int argb);
    public static native void drawPath(int pathId, int argb);
    public static native void drawText(int x, int y, String text, int argb);
    public static native void clearCustom();
    public static native void commitFrame();

    public static void drawPathObject(Path p, int argb) {
        if (p != null) {
            drawPath(p.getHandle(), argb);
        }
    }

    private Canvas() {}
}
