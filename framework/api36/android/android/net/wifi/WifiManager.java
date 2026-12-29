package android.net.wifi;

public final class WifiManager {
    public static native int getMaxSignalLevel();
    public static native int getRssi();
    public static native boolean isWifiEnabled();
    private WifiManager() {}
}
