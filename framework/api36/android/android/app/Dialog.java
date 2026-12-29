package android.app;

import android.view.ViewHost;
import android.view.WindowManager;

public final class Dialog {
    private final String title;
    private final boolean modal;
    private int windowId = 0;

    public Dialog(String title, boolean modal) {
        this.title = title;
        this.modal = modal;
    }

    public int show(int left, int top, int right, int bottom) {
        if (windowId == 0) {
            windowId = WindowManager.addWindow("dialog", title, modal, left, top, right, bottom);
        }
        return windowId;
    }

    public int addButton(String text, String tag, int l, int t, int r, int b) {
        return ViewHost.addComposeNode("button", text, tag, l, t, r, b, true);
    }

    public int addText(String text, String tag, int l, int t, int r, int b) {
        return ViewHost.addComposeNode("text", text, tag, l, t, r, b, false);
    }

    public void dismiss() {
        if (windowId > 1) {
            WindowManager.removeWindow(windowId);
            windowId = 0;
        }
    }

    public int getWindowId() {
        return windowId;
    }
}
