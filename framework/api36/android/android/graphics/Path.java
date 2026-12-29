package android.graphics;

public final class Path {
    private final int handle;

    public Path() {
        this.handle = nativeInit();
    }

    public int getHandle() { return handle; }
    public void moveTo(float x, float y) { nativeMoveTo(handle, x, y); }
    public void lineTo(float x, float y) { nativeLineTo(handle, x, y); }
    public void addRect(float l, float t, float r, float b) { nativeAddRect(handle, l, t, r, b); }
    public void addCircle(float cx, float cy, float rad) { nativeAddCircle(handle, cx, cy, rad); }
    public void close() { nativeClose(handle); }
    public void reset() { nativeReset(handle); }
    public int pointCount() { return nativePointCount(handle); }

    public static native int nativeInit();
    public static native void nativeMoveTo(int id, float x, float y);
    public static native void nativeLineTo(int id, float x, float y);
    public static native void nativeAddRect(int id, float l, float t, float r, float b);
    public static native void nativeAddCircle(int id, float cx, float cy, float rad);
    public static native void nativeClose(int id);
    public static native void nativeReset(int id);
    public static native int nativePointCount(int id);
}
