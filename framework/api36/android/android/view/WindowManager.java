package android.view;

public final class WindowManager {
    public static native int addWindow(String type, String title, boolean modal, int l, int t, int r, int b);
    public static native void removeWindow(int windowId);
    public static native int getWindowCount();
    public static native int getTopWindowId();
    private WindowManager() {}
}
