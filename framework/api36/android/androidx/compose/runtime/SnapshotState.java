package androidx.compose.runtime;

public final class SnapshotState {
    public static MutableState mutableStringStateOf(String initial) {
        return new MutableState(initial);
    }

    public static MutableState mutableIntStateOf(int initial) {
        return new MutableState(initial);
    }

    private SnapshotState() {}
}
