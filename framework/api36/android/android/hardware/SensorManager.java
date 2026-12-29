package android.hardware;

public final class SensorManager {
    public static final int TYPE_ACCELEROMETER = 1;
    public static native int getDefaultSensorType(int type);
    private SensorManager() {}
}
