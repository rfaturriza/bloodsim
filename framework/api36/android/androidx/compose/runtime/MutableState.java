package androidx.compose.runtime;

public final class MutableState {
    private String strVal;
    private int intVal;

    public MutableState(String initial) {
        this.strVal = initial;
        this.intVal = 0;
    }

    public MutableState(int initial) {
        this.strVal = "";
        this.intVal = initial;
    }

    public String getString() { return strVal; }
    public void setString(String v) { this.strVal = v; }
    public int getInt() { return intVal; }
    public void setInt(int v) { this.intVal = v; }
}
