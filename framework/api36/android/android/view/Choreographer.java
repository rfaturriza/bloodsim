package android.view;

public final class Choreographer {
    public static native void postFrameCallback();
    public static native void setInfiniteAnimation(boolean active);
    public static native long getFrameCount();
    public static native long getFrameTimeNanos();
    private Choreographer() {}
}
