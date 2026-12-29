package android.view;

public final class ViewHost {
    public static native void clearNodes();
    public static native int addNode(String role, String text, String tag);
    public static native int addComposeNode(String role, String text, String tag, int l, int t, int r, int b, boolean clickable);
    public static native void setText(int nodeId, String text);
    public static native void setChecked(int nodeId, int checked);
    public static native int tapNode(int nodeId);
    public static native void registerCallbackClass(String cls);
    private ViewHost() {}
}
