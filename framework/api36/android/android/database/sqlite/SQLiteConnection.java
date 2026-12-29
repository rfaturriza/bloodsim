package android.database.sqlite;

public final class SQLiteConnection {
    public static native int nativeExec(String sql);
    public static native int nativeQueryCount(String sql);
    public static native String nativeQueryScalar(String sql);
    private SQLiteConnection() {}
}
