package android.net;

public final class ConnectivityManager {
    public static native boolean isNetworkAvailable();
    public static native int getActiveNetworkType();
    private ConnectivityManager() {}
}
