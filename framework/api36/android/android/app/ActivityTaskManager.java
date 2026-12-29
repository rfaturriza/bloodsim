package android.app;

public final class ActivityTaskManager {
    public static native void startActivity(String name);
    public static native void finishActivity();
    public static native String getCurrentActivity();
    private ActivityTaskManager() {}
}
