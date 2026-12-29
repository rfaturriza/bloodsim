// Multi-screen Compose-style shop fixture APK compiled with real javac + d8
// against bloodsim's pure-Blood Android/Compose JNI stubs.
public class ComposeShopApp {
    static int cartCount = 0;

    static void renderCatalog() {
        android.view.ViewHost.clearNodes();
        android.view.ViewHost.addComposeNode("text", "BloodSim Shop", "lbl_title", 16, 60, 344, 96, false);
        android.view.ViewHost.addComposeNode("input", "Search...", "search_input", 16, 108, 344, 148, true);
        android.view.ViewHost.addComposeNode("button", "Add Pixel Buds", "btn_add_buds", 16, 164, 344, 208, true);
        android.view.ViewHost.addComposeNode("button", "Checkout", "btn_checkout", 16, 224, 344, 268, true);
        String badge = cartCount > 0 ? "Cart: 1 item" : "Cart: empty";
        android.view.ViewHost.addComposeNode("text", badge, "lbl_cart", 16, 284, 344, 320, false);
    }

    static void renderCheckout() {
        android.view.ViewHost.clearNodes();
        android.view.ViewHost.addComposeNode("text", "Order Summary", "lbl_checkout", 16, 60, 344, 96, false);
        android.view.ViewHost.addComposeNode("text", "Total: $199", "lbl_total", 16, 110, 344, 146, false);
        android.view.ViewHost.addComposeNode("button", "Confirm Order", "btn_confirm", 16, 170, 344, 214, true);
        android.view.ViewHost.addComposeNode("text", "Pending", "lbl_status", 16, 232, 344, 268, false);
    }

    public static void boot() {
        cartCount = 0;
        android.database.sqlite.SQLiteConnection.nativeExec(
            "CREATE TABLE cart (id INTEGER PRIMARY KEY, item TEXT)"
        );
        android.view.ViewHost.registerCallbackClass("LComposeShopApp;");
        android.util.Log.i("ComposeShopApp", "boot complete");
        renderCatalog();
    }

    public static void onNodeTap(String tag) {
        if ("btn_add_buds".equals(tag)) {
            cartCount = cartCount + 1;
            android.database.sqlite.SQLiteConnection.nativeExec(
                "INSERT INTO cart (id, item) VALUES (1, 'Pixel Buds')"
            );
            android.util.Log.i("ComposeShopApp", "added buds");
            renderCatalog();
        } else if ("btn_checkout".equals(tag)) {
            android.app.ActivityTaskManager.startActivity(".CheckoutActivity");
            renderCheckout();
        } else if ("btn_confirm".equals(tag)) {
            android.database.sqlite.SQLiteConnection.nativeExec(
                "INSERT INTO cart (id, item) VALUES (99, 'ORDER_CONFIRMED')"
            );
            android.view.ViewHost.clearNodes();
            android.view.ViewHost.addComposeNode("text", "Order Confirmed!", "lbl_status", 16, 100, 344, 148, false);
        }
    }

    public static void onTextInput(String tag, String text) {
        android.util.Log.i("ComposeShopApp", "input updated");
    }

    public static void onKeyEvent(String key) {
        if ("BACK".equals(key)) {
            android.app.ActivityTaskManager.finishActivity();
            renderCatalog();
        }
    }
}
