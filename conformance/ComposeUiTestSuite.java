// 8-scenario Jetpack Compose UI Test suite compiled with real javac + d8
// against bloodsim's clean-room API 36 framework bundle (framework/api36/).
import android.app.ActivityTaskManager;
import android.app.Dialog;
import android.database.sqlite.SQLiteConnection;
import android.graphics.Canvas;
import android.graphics.Path;
import android.graphics.Typeface;
import android.hardware.SensorManager;
import android.net.ConnectivityManager;
import android.net.wifi.WifiManager;
import android.util.Log;
import android.view.Choreographer;
import android.view.ViewHost;
import androidx.compose.runtime.MutableState;
import androidx.compose.runtime.SnapshotState;
import androidx.compose.ui.test.ComposeAssertions;

public class ComposeUiTestSuite {
    static MutableState queryState;
    static MutableState cartCountState;
    static Dialog activeDialog;
    static int activePathId = 0;

    static void renderCatalog() {
        ViewHost.clearNodes();
        ViewHost.addComposeNode("text", "BloodSim Compose API36", "lbl_title", 16, 60, 344, 96, false);
        String qText = queryState.getString();
        ViewHost.addComposeNode("input", qText, "search_input", 16, 108, 344, 148, true);
        ViewHost.addComposeNode("button", "Add Buds", "btn_add_buds", 16, 164, 344, 208, true);
        ViewHost.addComposeNode("button", "Open Dialog", "btn_open_dialog", 16, 220, 344, 264, true);
        ViewHost.addComposeNode("button", "Checkout", "btn_checkout", 16, 276, 344, 320, true);
        ViewHost.addComposeNode("button", "Check Services", "btn_services", 16, 332, 344, 376, true);
        int cnt = cartCountState.getInt();
        String badge = cnt > 0 ? "CartCount:" + cnt : "CartCount:0";
        ViewHost.addComposeNode("text", badge, "lbl_cart", 16, 388, 344, 424, false);
    }

    static void renderCheckout() {
        ViewHost.clearNodes();
        ViewHost.addComposeNode("text", "Checkout Screen", "lbl_checkout", 16, 60, 344, 96, false);
        ViewHost.addComposeNode("button", "Confirm", "btn_confirm", 16, 120, 344, 164, true);
    }

    public static void boot() {
        queryState = SnapshotState.mutableStringStateOf("Search...");
        cartCountState = SnapshotState.mutableIntStateOf(0);
        activeDialog = null;

        SQLiteConnection.nativeExec("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)");
        ViewHost.registerCallbackClass("LComposeUiTestSuite;");

        // Exercise Path + Canvas.drawPath + Typeface measurement
        Path p = new Path();
        p.moveTo(20f, 460f);
        p.lineTo(140f, 460f);
        p.lineTo(140f, 520f);
        p.close();
        p.addRect(160f, 460f, 220f, 520f);
        p.addCircle(270f, 490f, 24f);
        activePathId = p.getHandle();
        Canvas.drawPathObject(p, 0xFF00C853);

        int tf = Typeface.nativeCreate("Roboto", Typeface.BOLD);
        float measured = Typeface.nativeMeasureText(tf, "BloodSim", 14f);
        int pathPts = p.pointCount();

        // Exercise Choreographer bounded infinite animation policy
        Choreographer.setInfiniteAnimation(true);

        int wifiMax = WifiManager.getMaxSignalLevel();
        int accel = SensorManager.getDefaultSensorType(SensorManager.TYPE_ACCELEROMETER);
        boolean ok = ComposeAssertions.assertEqualsInt(wifiMax, 4)
            && ComposeAssertions.assertEqualsInt(accel, 1)
            && ComposeAssertions.assertTrue(pathPts >= 7)
            && ComposeAssertions.assertTrue(measured > 10f);
        Log.i("ComposeUiTestSuite", ok ? "BOOT_ASSERT_OK" : "BOOT_ASSERT_FAIL");
        renderCatalog();
    }

    public static void onNodeTap(String tag) {
        if ("btn_add_buds".equals(tag)) {
            int next = cartCountState.getInt() + 1;
            cartCountState.setInt(next);
            SQLiteConnection.nativeExec("INSERT INTO items (id, name) VALUES (" + next + ", 'Buds')");
            renderCatalog();
        } else if ("btn_open_dialog".equals(tag)) {
            activeDialog = new Dialog("Confirm Modal", true);
            activeDialog.show(40, 180, 320, 360);
            activeDialog.addText("Modal Active", "lbl_modal", 56, 220, 304, 256);
            activeDialog.addButton("Dismiss Modal", "btn_dismiss_modal", 56, 280, 304, 324);
        } else if ("btn_dismiss_modal".equals(tag)) {
            if (activeDialog != null) {
                activeDialog.dismiss();
                activeDialog = null;
            }
        } else if ("btn_checkout".equals(tag)) {
            ActivityTaskManager.startActivity(".CheckoutActivity");
            renderCheckout();
        } else if ("btn_confirm".equals(tag)) {
            ViewHost.clearNodes();
            ViewHost.addComposeNode("text", "CONFIRMED_OK", "lbl_done", 16, 100, 344, 140, false);
        } else if ("btn_services".equals(tag)) {
            boolean online = ConnectivityManager.isNetworkAvailable();
            int wifiMax = WifiManager.getMaxSignalLevel();
            String msg = (online ? "NET_ONLINE" : "NET_OFFLINE") + "_W" + wifiMax;
            ViewHost.addComposeNode("text", msg, "lbl_net_status", 16, 434, 344, 464, false);
        }
    }

    public static void onTextInput(String tag, String text) {
        if ("search_input".equals(tag)) {
            queryState.setString(text);
        }
    }

    public static void onKeyEvent(String key) {
        if ("BACK".equals(key)) {
            if (activeDialog != null) {
                activeDialog.dismiss();
                activeDialog = null;
            } else {
                ActivityTaskManager.finishActivity();
                renderCatalog();
            }
        }
    }
}
