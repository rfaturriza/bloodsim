#!/usr/bin/env python3
"""
Real Android XML APK E2E verification harness for bloodsim (ADR-0006 compliant).

Compiles genuine Android XML APKs on the fly in a temporary directory using the
Android SDK (aapt2, javac, d8), and verifies end-to-end MCP interactions:
  1. Single-screen Real XML APK (TextView, EditText, Button, OnClickListener, rewind)
  2. Complex 3-Screen E-Commerce Multi-Activity Real APK (com.bloodsim.shop):
     - Screen 1 (CatalogActivity): search filter EditText, CheckBox express shipping,
       multi-item cart state, Intent(this, DetailActivity.class) + putExtra + startActivity
     - Screen 2 (DetailActivity): getIntent().getStringExtra/getIntExtra/getBooleanExtra,
       live subtotal + express fee math, quantity update, forward Intent to CheckoutActivity,
       and finish() backstack pop
     - Screen 3 (CheckoutActivity): promo code discount ("HEMAT10"), confirmation state,
       cross-screen CoW checkpoint_rewind (Screen 3 -> Screen 2), double finish() pop
       back to Screen 1, and verified live click listeners after returning to Screen 1
  3. Empty-UI Real APK fail-closed check (bloodsim test returns non-zero)
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile


def find_sdk_tools(sdk_root):
    candidates = [sdk_root] if sdk_root else []
    for env_var in ("ANDROID_SDK_ROOT", "ANDROID_HOME"):
        v = os.environ.get(env_var)
        if v:
            candidates.append(v)
    candidates.extend([
        "/tmp/sdks/android-sdk",
        os.path.expanduser("~/Android/Sdk"),
        os.path.expanduser("~/Library/Android/sdk"),
        "/usr/local/lib/android/sdk",
        r"C:\Android\android-sdk",
    ])
    is_win = sys.platform == "win32"
    aapt2_name = "aapt2.exe" if is_win else "aapt2"
    d8_name = "d8.bat" if is_win else "d8"
    for root in candidates:
        if not root or not os.path.isdir(root):
            continue
        bt_dirs = sorted(glob.glob(os.path.join(root, "build-tools", "*")), reverse=True)
        plat_dirs = sorted(glob.glob(os.path.join(root, "platforms", "android-*")), reverse=True)
        for bt in bt_dirs:
            aapt2 = os.path.join(bt, aapt2_name)
            d8 = os.path.join(bt, d8_name)
            if os.path.isfile(aapt2) and os.path.isfile(d8):
                for plat in plat_dirs:
                    ajar = os.path.join(plat, "android.jar")
                    if os.path.isfile(ajar):
                        return aapt2, d8, ajar
    return None, None, None


MANIFEST_XML = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.bloodsim.realxml">
    <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="35" />
    <application android:label="BloodSim Real XML">
        <activity android:name=".MainActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
"""

LAYOUT_XML = """<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:orientation="vertical">
    <TextView
        android:id="@+id/lbl_title"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:text="Real XML E2E" />
    <EditText
        android:id="@+id/name_input"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:hint="Enter name" />
    <Button
        android:id="@+id/btn_increment"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:text="Increment" />
    <Button
        android:id="@+id/btn_greet"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:text="Greet" />
    <TextView
        android:id="@+id/lbl_count"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:text="Count: 0" />
    <TextView
        android:id="@+id/lbl_greeting"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:text="Hello, Guest!" />
</LinearLayout>
"""

MAIN_ACTIVITY_JAVA = """package com.bloodsim.realxml;

import android.app.Activity;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.TextView;

public class MainActivity extends Activity {
    private int count = 0;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        final TextView lblCount = (TextView) findViewById(R.id.lbl_count);
        final TextView lblGreeting = (TextView) findViewById(R.id.lbl_greeting);
        final EditText nameInput = (EditText) findViewById(R.id.name_input);
        Button btnIncrement = (Button) findViewById(R.id.btn_increment);
        Button btnGreet = (Button) findViewById(R.id.btn_greet);

        btnIncrement.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                count = count + 1;
                lblCount.setText("Count: " + count);
            }
        });

        btnGreet.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                String name = nameInput.getText().toString().trim();
                if (name.isEmpty()) {
                    name = "Guest";
                }
                lblGreeting.setText("Hello, " + name + "!");
            }
        });
    }
}
"""

EMPTY_ACTIVITY_JAVA = """package com.bloodsim.emptyui;

import android.app.Activity;
import android.os.Bundle;

public class EmptyActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
    }
}
"""

EMPTY_MANIFEST_XML = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.bloodsim.emptyui">
    <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="35" />
    <application android:label="Empty UI">
        <activity android:name=".EmptyActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
"""

# ---------- Complex 3-Screen E-Commerce Multi-Activity App (com.bloodsim.shop) ----------

SHOP_MANIFEST_XML = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.bloodsim.shop">
    <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="35" />
    <application android:label="BloodSim Coffee Shop">
        <activity android:name=".CatalogActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
        <activity android:name=".DetailActivity" android:exported="false" />
        <activity android:name=".CheckoutActivity" android:exported="false" />
    </application>
</manifest>
"""

SHOP_LAYOUT_CATALOG = """<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:orientation="vertical">
    <TextView
        android:id="@+id/lbl_shop_title"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:text="Warung Kopi BloodSim" />
    <EditText
        android:id="@+id/search_input"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:hint="Filter menu" />
    <Button
        android:id="@+id/btn_apply_filter"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:text="Filter" />
    <TextView
        android:id="@+id/lbl_catalog_status"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:text="Menu: Kopi Tubruk, Teh Tarik" />
    <Button
        android:id="@+id/btn_add_coffee"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:text="Add Kopi Tubruk (25000)" />
    <CheckBox
        android:id="@+id/chk_express"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:text="Express Delivery (+10000)" />
    <TextView
        android:id="@+id/lbl_cart"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:text="Cart: 0 items" />
    <Button
        android:id="@+id/btn_open_detail"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:text="Review Order" />
</LinearLayout>
"""

SHOP_LAYOUT_DETAIL = """<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:orientation="vertical">
    <TextView
        android:id="@+id/lbl_detail_header"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:text="Order Detail" />
    <TextView
        android:id="@+id/lbl_summary"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:text="Loading..." />
    <Button
        android:id="@+id/btn_plus_one"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:text="+1 Cup" />
    <Button
        android:id="@+id/btn_go_checkout"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:text="Proceed to Checkout" />
    <Button
        android:id="@+id/btn_detail_back"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:text="Back to Catalog" />
</LinearLayout>
"""

SHOP_LAYOUT_CHECKOUT = """<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:orientation="vertical">
    <TextView
        android:id="@+id/lbl_checkout_title"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:text="Checkout" />
    <TextView
        android:id="@+id/lbl_checkout_total"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:text="Total: Rp 0" />
    <EditText
        android:id="@+id/promo_input"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:hint="Promo code" />
    <Button
        android:id="@+id/btn_confirm"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:text="Confirm Order" />
    <TextView
        android:id="@+id/lbl_order_status"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:text="Status: Pending" />
    <Button
        android:id="@+id/btn_checkout_back"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:text="Back to Detail" />
</LinearLayout>
"""

SHOP_CATALOG_JAVA = """package com.bloodsim.shop;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.TextView;

public class CatalogActivity extends Activity {
    private int coffeeQty = 0;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_catalog);

        final EditText searchInput = (EditText) findViewById(R.id.search_input);
        final TextView lblStatus = (TextView) findViewById(R.id.lbl_catalog_status);
        final TextView lblCart = (TextView) findViewById(R.id.lbl_cart);
        final CheckBox chkExpress = (CheckBox) findViewById(R.id.chk_express);
        Button btnFilter = (Button) findViewById(R.id.btn_apply_filter);
        Button btnAddCoffee = (Button) findViewById(R.id.btn_add_coffee);
        Button btnOpenDetail = (Button) findViewById(R.id.btn_open_detail);

        btnFilter.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                String q = searchInput.getText().toString().trim().toLowerCase();
                if (q.contains("kopi")) {
                    lblStatus.setText("Matched: Kopi Tubruk");
                } else if (q.contains("teh")) {
                    lblStatus.setText("Matched: Teh Tarik");
                } else {
                    lblStatus.setText("Menu: Kopi Tubruk, Teh Tarik");
                }
            }
        });

        btnAddCoffee.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                coffeeQty = coffeeQty + 1;
                lblCart.setText("Cart: " + coffeeQty + " items");
            }
        });

        btnOpenDetail.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                Intent intent = new Intent(CatalogActivity.this, DetailActivity.class);
                intent.putExtra("item_name", "Kopi Tubruk");
                intent.putExtra("item_qty", coffeeQty);
                intent.putExtra("express", chkExpress.isChecked());
                startActivity(intent);
            }
        });
    }
}
"""

SHOP_DETAIL_JAVA = """package com.bloodsim.shop;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.TextView;

public class DetailActivity extends Activity {
    private String itemName = "";
    private int qty = 0;
    private boolean express = false;

    private int computeTotal() {
        int total = qty * 25000;
        if (express) {
            total = total + 10000;
        }
        return total;
    }

    private void renderSummary(TextView lbl) {
        String mode = express ? "Express" : "Standard";
        lbl.setText(itemName + " x" + qty + " (" + mode + ") = Rp " + computeTotal());
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_detail);

        Intent in = getIntent();
        itemName = in.getStringExtra("item_name");
        qty = in.getIntExtra("item_qty", 1);
        express = in.getBooleanExtra("express", false);

        final TextView lblSummary = (TextView) findViewById(R.id.lbl_summary);
        Button btnPlusOne = (Button) findViewById(R.id.btn_plus_one);
        Button btnGoCheckout = (Button) findViewById(R.id.btn_go_checkout);
        Button btnBack = (Button) findViewById(R.id.btn_detail_back);

        renderSummary(lblSummary);

        btnPlusOne.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                qty = qty + 1;
                renderSummary(lblSummary);
            }
        });

        btnGoCheckout.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                Intent next = new Intent(DetailActivity.this, CheckoutActivity.class);
                next.putExtra("item_label", itemName + " x" + qty);
                next.putExtra("total_idr", computeTotal());
                startActivity(next);
            }
        });

        btnBack.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                finish();
            }
        });
    }
}
"""

SHOP_CHECKOUT_JAVA = """package com.bloodsim.shop;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.TextView;

public class CheckoutActivity extends Activity {
    private int totalIdr = 0;
    private String itemLabel = "";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_checkout);

        Intent in = getIntent();
        itemLabel = in.getStringExtra("item_label");
        totalIdr = in.getIntExtra("total_idr", 0);

        final TextView lblTotal = (TextView) findViewById(R.id.lbl_checkout_total);
        final EditText promoInput = (EditText) findViewById(R.id.promo_input);
        final TextView lblStatus = (TextView) findViewById(R.id.lbl_order_status);
        Button btnConfirm = (Button) findViewById(R.id.btn_confirm);
        Button btnBack = (Button) findViewById(R.id.btn_checkout_back);

        lblTotal.setText(itemLabel + " | Total: Rp " + totalIdr);

        btnConfirm.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                String code = promoInput.getText().toString().trim();
                int finalTotal = totalIdr;
                if (code.equalsIgnoreCase("HEMAT10")) {
                    finalTotal = totalIdr - (totalIdr / 10);
                }
                lblStatus.setText("Confirmed: Rp " + finalTotal);
            }
        });

        btnBack.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                finish();
            }
        });
    }
}
"""


def build_real_xml_apk(work_dir, aapt2, d8, android_jar):
    res_dir = os.path.join(work_dir, "res", "layout")
    src_dir = os.path.join(work_dir, "src", "com", "bloodsim", "realxml")
    gen_dir = os.path.join(work_dir, "gen")
    cls_dir = os.path.join(work_dir, "classes")
    dex_dir = os.path.join(work_dir, "dex")
    for d in (res_dir, src_dir, gen_dir, cls_dir, dex_dir):
        os.makedirs(d, exist_ok=True)

    manifest_path = os.path.join(work_dir, "AndroidManifest.xml")
    layout_path = os.path.join(res_dir, "activity_main.xml")
    java_path = os.path.join(src_dir, "MainActivity.java")
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write(MANIFEST_XML)
    with open(layout_path, "w", encoding="utf-8") as f:
        f.write(LAYOUT_XML)
    with open(java_path, "w", encoding="utf-8") as f:
        f.write(MAIN_ACTIVITY_JAVA)

    flat_zip = os.path.join(work_dir, "res.zip")
    base_apk = os.path.join(work_dir, "real-xml.apk")
    subprocess.run([aapt2, "compile", "--dir", os.path.join(work_dir, "res"), "-o", flat_zip], check=True)
    subprocess.run([
        aapt2, "link", "-I", android_jar, "--manifest", manifest_path,
        "--java", gen_dir, "-o", base_apk, flat_zip,
    ], check=True)

    r_java = os.path.join(gen_dir, "com", "bloodsim", "realxml", "R.java")
    subprocess.run([
        "javac", "-source", "1.8", "-target", "1.8",
        "-classpath", android_jar, "-d", cls_dir, r_java, java_path,
    ], check=True)

    class_files = glob.glob(os.path.join(cls_dir, "**", "*.class"), recursive=True)
    subprocess.run([d8, "--lib", android_jar, "--output", dex_dir] + class_files, check=True)

    with zipfile.ZipFile(base_apk, "a") as zf:
        zf.write(os.path.join(dex_dir, "classes.dex"), "classes.dex")
    return base_apk


def build_multiscreen_shop_apk(work_dir, aapt2, d8, android_jar):
    res_dir = os.path.join(work_dir, "res", "layout")
    src_dir = os.path.join(work_dir, "src", "com", "bloodsim", "shop")
    gen_dir = os.path.join(work_dir, "gen")
    cls_dir = os.path.join(work_dir, "classes")
    dex_dir = os.path.join(work_dir, "dex")
    for d in (res_dir, src_dir, gen_dir, cls_dir, dex_dir):
        os.makedirs(d, exist_ok=True)

    manifest_path = os.path.join(work_dir, "AndroidManifest.xml")
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write(SHOP_MANIFEST_XML)
    for fname, content in (
        ("activity_catalog.xml", SHOP_LAYOUT_CATALOG),
        ("activity_detail.xml", SHOP_LAYOUT_DETAIL),
        ("activity_checkout.xml", SHOP_LAYOUT_CHECKOUT),
    ):
        with open(os.path.join(res_dir, fname), "w", encoding="utf-8") as f:
            f.write(content)

    java_files = []
    for fname, content in (
        ("CatalogActivity.java", SHOP_CATALOG_JAVA),
        ("DetailActivity.java", SHOP_DETAIL_JAVA),
        ("CheckoutActivity.java", SHOP_CHECKOUT_JAVA),
    ):
        jp = os.path.join(src_dir, fname)
        with open(jp, "w", encoding="utf-8") as f:
            f.write(content)
        java_files.append(jp)

    flat_zip = os.path.join(work_dir, "res.zip")
    base_apk = os.path.join(work_dir, "multiscreen-shop.apk")
    subprocess.run([aapt2, "compile", "--dir", os.path.join(work_dir, "res"), "-o", flat_zip], check=True)
    subprocess.run([
        aapt2, "link", "-I", android_jar, "--manifest", manifest_path,
        "--java", gen_dir, "-o", base_apk, flat_zip,
    ], check=True)

    r_java = os.path.join(gen_dir, "com", "bloodsim", "shop", "R.java")
    subprocess.run([
        "javac", "-source", "1.8", "-target", "1.8",
        "-classpath", android_jar, "-d", cls_dir, r_java,
    ] + java_files, check=True)

    class_files = glob.glob(os.path.join(cls_dir, "**", "*.class"), recursive=True)
    subprocess.run([d8, "--lib", android_jar, "--output", dex_dir] + class_files, check=True)

    with zipfile.ZipFile(base_apk, "a") as zf:
        zf.write(os.path.join(dex_dir, "classes.dex"), "classes.dex")
    return base_apk


def build_empty_ui_apk(work_dir, aapt2, d8, android_jar):
    src_dir = os.path.join(work_dir, "src", "com", "bloodsim", "emptyui")
    cls_dir = os.path.join(work_dir, "classes")
    dex_dir = os.path.join(work_dir, "dex")
    for d in (src_dir, cls_dir, dex_dir):
        os.makedirs(d, exist_ok=True)
    manifest_path = os.path.join(work_dir, "AndroidManifest.xml")
    java_path = os.path.join(src_dir, "EmptyActivity.java")
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write(EMPTY_MANIFEST_XML)
    with open(java_path, "w", encoding="utf-8") as f:
        f.write(EMPTY_ACTIVITY_JAVA)
    base_apk = os.path.join(work_dir, "empty-ui.apk")
    subprocess.run([aapt2, "link", "-I", android_jar, "--manifest", manifest_path, "-o", base_apk], check=True)
    subprocess.run([
        "javac", "-source", "1.8", "-target", "1.8",
        "-classpath", android_jar, "-d", cls_dir, java_path,
    ], check=True)
    class_files = glob.glob(os.path.join(cls_dir, "**", "*.class"), recursive=True)
    subprocess.run([d8, "--lib", android_jar, "--output", dex_dir] + class_files, check=True)
    with zipfile.ZipFile(base_apk, "a") as zf:
        zf.write(os.path.join(dex_dir, "classes.dex"), "classes.dex")
    return base_apk


def mcp_call(proc, mid, name, args=None):
    req = {"jsonrpc": "2.0", "id": mid, "method": "tools/call", "params": {"name": name, "arguments": args or {}}}
    proc.stdin.write(json.dumps(req) + "\n")
    proc.stdin.flush()
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError(f"MCP EOF waiting for {name}: stderr={proc.stderr.read()}")
    resp = json.loads(line)
    if "error" in resp:
        raise RuntimeError(f"MCP error on {name}: {resp['error']}")
    return json.loads(resp["result"]["content"][0]["text"])


def verify_multiscreen_shop(bloodsim, shop_apk):
    proc = subprocess.Popen(
        [bloodsim, "run", shop_apk, "--headless", "--mcp"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        proc.stdin.write(json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "shop-e2e", "version": "1.0"}},
        }) + "\n")
        proc.stdin.flush()
        proc.stdout.readline()

        # Screen 1: CatalogActivity
        t1 = mcp_call(proc, 2, "ui_tree")
        assert t1["package"] == "com.bloodsim.shop", t1
        assert t1["activity"] == "com.bloodsim.shop.CatalogActivity", t1
        n1 = {n["test_tag"]: n for n in t1["nodes"]}
        assert n1["lbl_cart"]["text"] == "Cart: 0 items", n1

        # Filter catalog with case-insensitive Java toLowerCase/contains
        assert mcp_call(proc, 3, "type_text", {"node_id": "search_input", "text": "KOPI"})["updated"] is True
        assert mcp_call(proc, 4, "tap", {"node_id": "btn_apply_filter"})["hit"] is True
        # Add 2 coffees + enable express delivery checkbox
        assert mcp_call(proc, 5, "tap", {"node_id": "btn_add_coffee"})["hit"] is True
        assert mcp_call(proc, 6, "tap", {"node_id": "btn_add_coffee"})["hit"] is True
        assert mcp_call(proc, 7, "tap", {"node_id": "chk_express"})["hit"] is True

        t1b = mcp_call(proc, 8, "ui_tree")
        n1b = {n["test_tag"]: n for n in t1b["nodes"]}
        assert n1b["lbl_catalog_status"]["text"] == "Matched: Kopi Tubruk", n1b["lbl_catalog_status"]
        assert n1b["lbl_cart"]["text"] == "Cart: 2 items", n1b["lbl_cart"]
        assert n1b["chk_express"]["checked"] == 1, n1b["chk_express"]
        shot1 = mcp_call(proc, 9, "screenshot")
        assert shot1["pixels_digest"] != 0, shot1

        # Navigate Screen 1 -> Screen 2 (DetailActivity) via Intent + Extras
        assert mcp_call(proc, 10, "tap", {"node_id": "btn_open_detail"})["hit"] is True
        t2 = mcp_call(proc, 11, "ui_tree")
        assert "DetailActivity" in t2["activity"], t2
        n2 = {n["test_tag"]: n for n in t2["nodes"]}
        # 2 * 25000 + 10000 express = 60000
        assert n2["lbl_summary"]["text"] == "Kopi Tubruk x2 (Express) = Rp 60000", n2["lbl_summary"]

        # Tap +1 Cup -> 3 * 25000 + 10000 = 85000
        assert mcp_call(proc, 12, "tap", {"node_id": "btn_plus_one"})["hit"] is True
        t2b = mcp_call(proc, 13, "ui_tree")
        n2b = {n["test_tag"]: n for n in t2b["nodes"]}
        assert n2b["lbl_summary"]["text"] == "Kopi Tubruk x3 (Express) = Rp 85000", n2b["lbl_summary"]
        shot2 = mcp_call(proc, 14, "screenshot")
        assert shot2["pixels_digest"] != 0 and shot2["pixels_digest"] != shot1["pixels_digest"], (shot1, shot2)

        # Checkpoint on Screen 2 before moving to Screen 3
        cp_detail = mcp_call(proc, 15, "checkpoint_create", {"label": "screen2_detail"})["checkpoint_id"]

        # Navigate Screen 2 -> Screen 3 (CheckoutActivity)
        assert mcp_call(proc, 16, "tap", {"node_id": "btn_go_checkout"})["hit"] is True
        t3 = mcp_call(proc, 17, "ui_tree")
        assert "CheckoutActivity" in t3["activity"], t3
        n3 = {n["test_tag"]: n for n in t3["nodes"]}
        assert n3["lbl_checkout_total"]["text"] == "Kopi Tubruk x3 | Total: Rp 85000", n3["lbl_checkout_total"]

        # Apply promo code HEMAT10 (10% off 85000 -> 76500)
        assert mcp_call(proc, 18, "type_text", {"node_id": "promo_input", "text": "hemat10"})["updated"] is True
        assert mcp_call(proc, 19, "tap", {"node_id": "btn_confirm"})["hit"] is True
        t3b = mcp_call(proc, 20, "ui_tree")
        n3b = {n["test_tag"]: n for n in t3b["nodes"]}
        assert n3b["lbl_order_status"]["text"] == "Confirmed: Rp 76500", n3b["lbl_order_status"]
        shot3 = mcp_call(proc, 21, "screenshot")
        assert shot3["pixels_digest"] != 0, shot3

        # Cross-screen CoW rewind from Screen 3 back to Screen 2
        mcp_call(proc, 22, "checkpoint_rewind", {"checkpoint_id": cp_detail})
        t2_rew = mcp_call(proc, 23, "ui_tree")
        assert "DetailActivity" in t2_rew["activity"], t2_rew
        n2_rew = {n["test_tag"]: n for n in t2_rew["nodes"]}
        assert n2_rew["lbl_summary"]["text"] == "Kopi Tubruk x3 (Express) = Rp 85000", n2_rew["lbl_summary"]

        # Navigate forward to Screen 3 again, then double finish() back to Screen 1
        assert mcp_call(proc, 24, "tap", {"node_id": "btn_go_checkout"})["hit"] is True
        assert "CheckoutActivity" in mcp_call(proc, 25, "ui_tree")["activity"]
        assert mcp_call(proc, 26, "tap", {"node_id": "btn_checkout_back"})["hit"] is True
        assert "DetailActivity" in mcp_call(proc, 27, "ui_tree")["activity"]
        assert mcp_call(proc, 28, "tap", {"node_id": "btn_detail_back"})["hit"] is True

        # Back on Screen 1: verify preserved state AND live click listeners!
        t1_back = mcp_call(proc, 29, "ui_tree")
        assert "CatalogActivity" in t1_back["activity"], t1_back
        n1_back = {n["test_tag"]: n for n in t1_back["nodes"]}
        assert n1_back["lbl_cart"]["text"] == "Cart: 2 items", n1_back["lbl_cart"]
        assert mcp_call(proc, 30, "tap", {"node_id": "btn_add_coffee"})["hit"] is True
        t1_after = mcp_call(proc, 31, "ui_tree")
        n1_after = {n["test_tag"]: n for n in t1_after["nodes"]}
        assert n1_after["lbl_cart"]["text"] == "Cart: 3 items", n1_after["lbl_cart"]
    finally:
        proc.stdin.close()
        proc.wait(timeout=5)



# ---------- Complex XML (ConstraintLayout + CardView + RecyclerView) ----------

FEED_MANIFEST_XML = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.bloodsim.feed">
    <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="35" />
    <application android:label="BloodSim Complex XML Feed">
        <activity android:name=".FeedActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
"""

FEED_LAYOUT_XML = """<?xml version="1.0" encoding="utf-8"?>
<androidx.constraintlayout.widget.ConstraintLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent"
    android:layout_height="match_parent">
    <androidx.cardview.widget.CardView
        android:id="@+id/header_card"
        android:layout_width="match_parent"
        android:layout_height="wrap_content">
        <TextView
            android:id="@+id/lbl_feed_title"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:text="ConstraintLayout + RecyclerView Feed" />
    </androidx.cardview.widget.CardView>
    <Button
        android:id="@+id/btn_scroll_8"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:text="Scroll to #8" />
    <androidx.recyclerview.widget.RecyclerView
        android:id="@+id/rv_feed"
        android:layout_width="match_parent"
        android:layout_height="match_parent" />
</androidx.constraintlayout.widget.ConstraintLayout>
"""

RV_STUB_JAVA = """package androidx.recyclerview.widget;
import android.content.Context;
import android.view.View;
public class RecyclerView extends View {
    public RecyclerView(Context c) { super(c); }
    public static class LayoutManager {}
    public static abstract class Adapter {
        public abstract int getItemCount();
        public abstract String getItemLabel(int position);
    }
    public void setLayoutManager(LayoutManager lm) {}
    public void setAdapter(Adapter a) {}
    public void scrollToPosition(int pos) {}
}
"""

LM_STUB_JAVA = """package androidx.recyclerview.widget;
import android.content.Context;
public class LinearLayoutManager extends RecyclerView.LayoutManager {
    public LinearLayoutManager(Context c) {}
}
"""

FEED_ACTIVITY_JAVA = """package com.bloodsim.feed;

import android.app.Activity;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;

public class FeedActivity extends Activity {
    private static class FeedAdapter extends RecyclerView.Adapter {
        @Override
        public int getItemCount() {
            return 15;
        }
        @Override
        public String getItemLabel(int position) {
            return "Article #" + position;
        }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_feed);

        final RecyclerView rv = (RecyclerView) findViewById(R.id.rv_feed);
        rv.setLayoutManager(new LinearLayoutManager(this));
        rv.setAdapter(new FeedAdapter());

        Button btnScroll = (Button) findViewById(R.id.btn_scroll_8);
        btnScroll.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                rv.scrollToPosition(8);
            }
        });
    }
}
"""

# ---------- Complex Jetpack Compose (LazyColumn + Row + Column + Card + NavController) ----------

COMPOSE_MANIFEST_XML = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.bloodsim.composeapp">
    <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="35" />
    <application android:label="BloodSim Compose LazyColumn">
        <activity android:name=".ComposeMainActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
"""

COMPOSE_STUBS = {
    "kotlin/jvm/functions/Function0.java": "package kotlin.jvm.functions; public interface Function0 { Object invoke(); }",
    "kotlin/jvm/functions/Function1.java": "package kotlin.jvm.functions; public interface Function1 { Object invoke(Object a); }",
    "kotlin/jvm/functions/Function2.java": "package kotlin.jvm.functions; public interface Function2 { Object invoke(Object a, Object b); }",
    "kotlin/jvm/functions/Function3.java": "package kotlin.jvm.functions; public interface Function3 { Object invoke(Object a, Object b, Object c); }",
    "kotlin/jvm/functions/Function4.java": "package kotlin.jvm.functions; public interface Function4 { Object invoke(Object a, Object b, Object c, Object d); }",
    "androidx/compose/runtime/Composer.java": "package androidx.compose.runtime; public interface Composer {}",
    "androidx/compose/ui/Modifier.java": "package androidx.compose.ui; public interface Modifier { Modifier Companion = new Modifier() {}; }",
    "androidx/compose/ui/platform/TestTagKt.java": "package androidx.compose.ui.platform; import androidx.compose.ui.Modifier; public class TestTagKt { public static Modifier testTag(Modifier m, String tag) { return m; } }",
    "androidx/activity/compose/ComponentActivityKt.java": "package androidx.activity.compose; import android.app.Activity; import kotlin.jvm.functions.Function2; public class ComponentActivityKt { public static void setContent(Activity a, Object parent, Function2 content) {} }",
    "androidx/compose/foundation/layout/ColumnKt.java": "package androidx.compose.foundation.layout; import kotlin.jvm.functions.Function3; public class ColumnKt { public static void Column(Object m, Function3 content, Object c, int ch) {} }",
    "androidx/compose/foundation/layout/RowKt.java": "package androidx.compose.foundation.layout; import kotlin.jvm.functions.Function3; public class RowKt { public static void Row(Object m, Function3 content, Object c, int ch) {} }",
    "androidx/compose/material3/CardKt.java": "package androidx.compose.material3; import kotlin.jvm.functions.Function3; public class CardKt { public static void Card(Object m, Function3 content, Object c, int ch) {} }",
    "androidx/compose/material3/TextKt.java": "package androidx.compose.material3; import androidx.compose.ui.Modifier; public class TextKt { public static void Text(String text, Modifier m, Object c, int ch) {} }",
    "androidx/compose/material3/ButtonKt.java": "package androidx.compose.material3; import androidx.compose.ui.Modifier; import kotlin.jvm.functions.Function0; import kotlin.jvm.functions.Function3; public class ButtonKt { public static void Button(Function0 onClick, Modifier m, boolean en, Object sh, Object col, Object el, Object bo, Object cp, Object is, Function3 content, Object c, int ch) {} }",
    "androidx/compose/foundation/lazy/LazyListScope.java": "package androidx.compose.foundation.lazy; import kotlin.jvm.functions.Function3; import kotlin.jvm.functions.Function4; public interface LazyListScope { void item(Object key, Object ct, Function3 content); void items(int count, Object key, Object ct, Function4 itemContent); }",
    "androidx/compose/foundation/lazy/LazyDslKt.java": "package androidx.compose.foundation.lazy; import kotlin.jvm.functions.Function1; public class LazyDslKt { public static void LazyColumn(Object m, Object st, Object cp, boolean rev, Object va, Object ha, Object fb, boolean usr, Function1 content, Object c, int ch, int def) {} }",
    "androidx/navigation/NavController.java": "package androidx.navigation; public class NavController { public void navigate(String route) {} public boolean popBackStack() { return true; } public String getCurrentRoute() { return \"\"; } }",
}

COMPOSE_MAIN_JAVA = """package com.bloodsim.composeapp;

import android.app.Activity;
import android.os.Bundle;
import androidx.activity.compose.ComponentActivityKt;
import androidx.compose.foundation.layout.ColumnKt;
import androidx.compose.foundation.layout.RowKt;
import androidx.compose.foundation.lazy.LazyDslKt;
import androidx.compose.foundation.lazy.LazyListScope;
import androidx.compose.material3.ButtonKt;
import androidx.compose.material3.CardKt;
import androidx.compose.material3.TextKt;
import androidx.compose.ui.Modifier;
import androidx.compose.ui.platform.TestTagKt;
import androidx.navigation.NavController;
import kotlin.jvm.functions.Function0;
import kotlin.jvm.functions.Function1;
import kotlin.jvm.functions.Function2;
import kotlin.jvm.functions.Function3;
import kotlin.jvm.functions.Function4;

public class ComposeMainActivity extends Activity {
    private NavController nav = new NavController();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        nav.navigate("home");

        ComponentActivityKt.setContent(this, null, new Function2() {
            @Override
            public Object invoke(Object composer, Object changed) {
                ColumnKt.Column(Modifier.Companion, new Function3() {
                    @Override
                    public Object invoke(Object colScope, Object c1, Object ch1) {
                        RowKt.Row(Modifier.Companion, new Function3() {
                            @Override
                            public Object invoke(Object rowScope, Object c2, Object ch2) {
                                TextKt.Text("Route: " + nav.getCurrentRoute(), TestTagKt.testTag(Modifier.Companion, "lbl_route"), c2, 0);
                                ButtonKt.Button(new Function0() {
                                    @Override
                                    public Object invoke() {
                                        if ("home".equals(nav.getCurrentRoute())) {
                                            nav.navigate("settings");
                                        } else {
                                            nav.popBackStack();
                                        }
                                        return null;
                                    }
                                }, TestTagKt.testTag(Modifier.Companion, "btn_toggle_route"), true, null, null, null, null, null, null, new Function3() {
                                    @Override
                                    public Object invoke(Object bs, Object c3, Object ch3) {
                                        TextKt.Text("Toggle Route", Modifier.Companion, c3, 0);
                                        return null;
                                    }
                                }, c2, 0);
                                return null;
                            }
                        }, c1, 0);

                        CardKt.Card(Modifier.Companion, new Function3() {
                            @Override
                            public Object invoke(Object cardScope, Object c4, Object ch4) {
                                LazyDslKt.LazyColumn(Modifier.Companion, null, null, false, null, null, null, true, new Function1() {
                                    @Override
                                    public Object invoke(Object scopeObj) {
                                        LazyListScope scope = (LazyListScope) scopeObj;
                                        scope.item(null, null, new Function3() {
                                            @Override
                                            public Object invoke(Object is, Object c5, Object ch5) {
                                                TextKt.Text("Lazy Header", TestTagKt.testTag(Modifier.Companion, "lazy_header"), c5, 0);
                                                return null;
                                            }
                                        });
                                        scope.items(6, null, null, new Function4() {
                                            @Override
                                            public Object invoke(Object is, Object idxObj, Object c6, Object ch6) {
                                                int idx = ((Integer) idxObj).intValue();
                                                TextKt.Text("Row #" + idx, TestTagKt.testTag(Modifier.Companion, "lazy_row_" + idx), c6, 0);
                                                return null;
                                            }
                                        });
                                        return null;
                                    }
                                }, c4, 0, 0);
                                return null;
                            }
                        }, c1, 0);
                        return null;
                    }
                }, composer, 0);
                return null;
            }
        });
    }
}
"""


def build_complex_xml_feed_apk(work_dir, aapt2, d8, android_jar):
    res_dir = os.path.join(work_dir, "res", "layout")
    src_root = os.path.join(work_dir, "src")
    gen_dir = os.path.join(work_dir, "gen")
    cls_dir = os.path.join(work_dir, "classes")
    dex_dir = os.path.join(work_dir, "dex")
    for d in (res_dir, os.path.join(src_root, "com", "bloodsim", "feed"), os.path.join(src_root, "androidx", "recyclerview", "widget"), gen_dir, cls_dir, dex_dir):
        os.makedirs(d, exist_ok=True)

    manifest_path = os.path.join(work_dir, "AndroidManifest.xml")
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write(FEED_MANIFEST_XML)
    with open(os.path.join(res_dir, "activity_feed.xml"), "w", encoding="utf-8") as f:
        f.write(FEED_LAYOUT_XML)

    rv_j = os.path.join(src_root, "androidx", "recyclerview", "widget", "RecyclerView.java")
    lm_j = os.path.join(src_root, "androidx", "recyclerview", "widget", "LinearLayoutManager.java")
    act_j = os.path.join(src_root, "com", "bloodsim", "feed", "FeedActivity.java")
    for pth, content in ((rv_j, RV_STUB_JAVA), (lm_j, LM_STUB_JAVA), (act_j, FEED_ACTIVITY_JAVA)):
        with open(pth, "w", encoding="utf-8") as f:
            f.write(content)

    flat_zip = os.path.join(work_dir, "res.zip")
    base_apk = os.path.join(work_dir, "complex-xml-feed.apk")
    subprocess.run([aapt2, "compile", "--dir", os.path.join(work_dir, "res"), "-o", flat_zip], check=True)
    subprocess.run([
        aapt2, "link", "-I", android_jar, "--manifest", manifest_path,
        "--java", gen_dir, "-o", base_apk, flat_zip,
    ], check=True)

    r_java = os.path.join(gen_dir, "com", "bloodsim", "feed", "R.java")
    subprocess.run([
        "javac", "-source", "1.8", "-target", "1.8",
        "-classpath", android_jar, "-d", cls_dir, r_java, rv_j, lm_j, act_j,
    ], check=True)

    # Exclude stub androidx classes from DEX so RecyclerView/LinearLayoutManager dispatch to BloodSim native bridge
    class_files = [
        cf for cf in glob.glob(os.path.join(cls_dir, "**", "*.class"), recursive=True)
        if os.sep + "androidx" + os.sep not in cf
    ]
    subprocess.run([d8, "--lib", android_jar, "--output", dex_dir] + class_files, check=True)
    with zipfile.ZipFile(base_apk, "a") as zf:
        zf.write(os.path.join(dex_dir, "classes.dex"), "classes.dex")
    return base_apk


def build_complex_compose_apk(work_dir, aapt2, d8, android_jar):
    src_root = os.path.join(work_dir, "src")
    cls_dir = os.path.join(work_dir, "classes")
    dex_dir = os.path.join(work_dir, "dex")
    for d in (os.path.join(src_root, "com", "bloodsim", "composeapp"), cls_dir, dex_dir):
        os.makedirs(d, exist_ok=True)

    manifest_path = os.path.join(work_dir, "AndroidManifest.xml")
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write(COMPOSE_MANIFEST_XML)

    stub_files = []
    for rel, content in COMPOSE_STUBS.items():
        fp = os.path.join(src_root, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8") as f:
            f.write(content)
        stub_files.append(fp)

    act_j = os.path.join(src_root, "com", "bloodsim", "composeapp", "ComposeMainActivity.java")
    with open(act_j, "w", encoding="utf-8") as f:
        f.write(COMPOSE_MAIN_JAVA)

    base_apk = os.path.join(work_dir, "complex-compose.apk")
    subprocess.run([aapt2, "link", "-I", android_jar, "--manifest", manifest_path, "-o", base_apk], check=True)
    subprocess.run([
        "javac", "-source", "1.8", "-target", "1.8",
        "-classpath", android_jar, "-d", cls_dir,
    ] + stub_files + [act_j], check=True)

    # Keep only app classes in DEX so Compose/NavController calls route to BloodSim's Compose bridge
    class_files = [
        cf for cf in glob.glob(os.path.join(cls_dir, "**", "*.class"), recursive=True)
        if os.sep + "com" + os.sep + "bloodsim" + os.sep in cf
    ]
    subprocess.run([d8, "--lib", android_jar, "--output", dex_dir] + class_files, check=True)
    with zipfile.ZipFile(base_apk, "a") as zf:
        zf.write(os.path.join(dex_dir, "classes.dex"), "classes.dex")
    return base_apk


def verify_complex_xml_feed(bloodsim, feed_apk):
    proc = subprocess.Popen(
        [bloodsim, "run", feed_apk, "--headless", "--mcp"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        proc.stdin.write(json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "feed-e2e", "version": "1.0"}},
        }) + "\n")
        proc.stdin.flush()
        proc.stdout.readline()

        t0 = mcp_call(proc, 2, "ui_tree")
        texts0 = [n["text"] for n in t0["nodes"]]
        assert "ConstraintLayout + RecyclerView Feed" in texts0, texts0
        assert "Article #0" in texts0 and "Article #4" in texts0, texts0
        assert "Article #8" not in texts0, texts0

        cp0 = mcp_call(proc, 3, "checkpoint_create", {"label": "rv_top"})["checkpoint_id"]
        assert mcp_call(proc, 4, "tap", {"node_id": "btn_scroll_8"})["hit"] is True
        t1 = mcp_call(proc, 5, "ui_tree")
        texts1 = [n["text"] for n in t1["nodes"]]
        assert "Article #8" in texts1 and "Article #12" in texts1, texts1
        assert "Article #0" not in texts1, texts1

        mcp_call(proc, 6, "checkpoint_rewind", {"checkpoint_id": cp0})
        t2 = mcp_call(proc, 7, "ui_tree")
        texts2 = [n["text"] for n in t2["nodes"]]
        assert "Article #0" in texts2 and "Article #8" not in texts2, texts2
    finally:
        proc.stdin.close()
        proc.wait(timeout=5)


def verify_complex_compose(bloodsim, compose_apk):
    proc = subprocess.Popen(
        [bloodsim, "run", compose_apk, "--headless", "--mcp"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        proc.stdin.write(json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "compose-e2e", "version": "1.0"}},
        }) + "\n")
        proc.stdin.flush()
        proc.stdout.readline()

        t0 = mcp_call(proc, 2, "ui_tree")
        by_tag0 = {n["test_tag"]: n["text"] for n in t0["nodes"] if n["test_tag"]}
        assert by_tag0.get("lbl_route") == "Route: home", by_tag0
        assert by_tag0.get("lazy_header") == "Lazy Header", by_tag0
        assert by_tag0.get("lazy_row_0") == "Row #0", by_tag0
        assert by_tag0.get("lazy_row_5") == "Row #5", by_tag0

        # Tap Compose Button inside Row -> NavController.navigate("settings") + recomposition
        assert mcp_call(proc, 3, "tap", {"node_id": "btn_toggle_route"})["hit"] is True
        t1 = mcp_call(proc, 4, "ui_tree")
        by_tag1 = {n["test_tag"]: n["text"] for n in t1["nodes"] if n["test_tag"]}
        assert by_tag1.get("lbl_route") == "Route: settings", by_tag1

        # Tap again -> NavController.popBackStack() -> back to "home"
        assert mcp_call(proc, 5, "tap", {"node_id": "btn_toggle_route"})["hit"] is True
        t2 = mcp_call(proc, 6, "ui_tree")
        by_tag2 = {n["test_tag"]: n["text"] for n in t2["nodes"] if n["test_tag"]}
        assert by_tag2.get("lbl_route") == "Route: home", by_tag2
    finally:
        proc.stdin.close()
        proc.wait(timeout=5)



# ---------- Tier 1: ViewModel/LiveData + Compose LazyVerticalGrid + AndroidView Interop ----------

TIER1_MANIFEST_XML = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.bloodsim.tier1">
    <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="35" />
    <application android:label="BloodSim Tier1 MVVM + Grid + AndroidView">
        <activity android:name=".Tier1Activity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
"""

TIER1_STUBS = {
    "androidx/lifecycle/ViewModel.java": "package androidx.lifecycle; public abstract class ViewModel { protected void onCleared() {} }",
    "androidx/lifecycle/ViewModelProvider.java": "package androidx.lifecycle; public class ViewModelProvider { public ViewModelProvider(Object owner) {} public <T extends ViewModel> T get(Class<T> cls) { return null; } }",
    "androidx/lifecycle/Observer.java": "package androidx.lifecycle; public interface Observer<T> { void onChanged(T value); }",
    "androidx/lifecycle/LiveData.java": "package androidx.lifecycle; public class LiveData<T> { public T getValue() { return null; } public void observe(Object owner, Observer<T> obs) {} public void observeForever(Observer<T> obs) {} public void removeObserver(Observer<T> obs) {} }",
    "androidx/lifecycle/MutableLiveData.java": "package androidx.lifecycle; public class MutableLiveData<T> extends LiveData<T> { public MutableLiveData() {} public MutableLiveData(T init) {} public void setValue(T v) {} public void postValue(T v) {} }",
    "androidx/compose/foundation/lazy/grid/GridCells.java": "package androidx.compose.foundation.lazy.grid; public interface GridCells { public static class Fixed implements GridCells { public Fixed(int count) {} } }",
    "androidx/compose/foundation/lazy/grid/LazyGridScope.java": "package androidx.compose.foundation.lazy.grid; import kotlin.jvm.functions.Function3; import kotlin.jvm.functions.Function4; public interface LazyGridScope { void item(Object key, Object span, Object ct, Function3 content); void items(int count, Object key, Object span, Object ct, Function4 itemContent); }",
    "androidx/compose/foundation/lazy/grid/LazyGridDslKt.java": "package androidx.compose.foundation.lazy.grid; import kotlin.jvm.functions.Function1; public class LazyGridDslKt { public static void LazyVerticalGrid(GridCells cols, Object m, Function1 content, Object c, int ch) {} }",
    "androidx/compose/ui/viewinterop/AndroidViewKt.java": "package androidx.compose.ui.viewinterop; import androidx.compose.ui.Modifier; import kotlin.jvm.functions.Function1; public class AndroidViewKt { public static void AndroidView(Function1 factory, Modifier m, Function1 update, Object c, int ch, int def) {} }",
}

TIER1_VM_JAVA = """package com.bloodsim.tier1;

import androidx.lifecycle.MutableLiveData;
import androidx.lifecycle.ViewModel;

public class StatusViewModel extends ViewModel {
    private final MutableLiveData<String> status = new MutableLiveData<String>("Ready");
    private int clicks = 0;

    public MutableLiveData<String> getStatus() {
        return status;
    }

    public void bump() {
        clicks++;
        status.setValue("Clicks: " + clicks);
    }
}
"""

TIER1_ACT_JAVA = """package com.bloodsim.tier1;

import android.app.Activity;
import android.content.Context;
import android.os.Bundle;
import android.widget.TextView;
import androidx.activity.compose.ComponentActivityKt;
import androidx.compose.foundation.layout.ColumnKt;
import androidx.compose.foundation.lazy.grid.GridCells;
import androidx.compose.foundation.lazy.grid.LazyGridDslKt;
import androidx.compose.foundation.lazy.grid.LazyGridScope;
import androidx.compose.material3.ButtonKt;
import androidx.compose.material3.TextKt;
import androidx.compose.ui.Modifier;
import androidx.compose.ui.platform.TestTagKt;
import androidx.compose.ui.viewinterop.AndroidViewKt;
import androidx.lifecycle.Observer;
import androidx.lifecycle.ViewModelProvider;
import kotlin.jvm.functions.Function0;
import kotlin.jvm.functions.Function1;
import kotlin.jvm.functions.Function2;
import kotlin.jvm.functions.Function3;
import kotlin.jvm.functions.Function4;

public class Tier1Activity extends Activity {
    private String observedStatus = "Init";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        final StatusViewModel vm = new ViewModelProvider(this).get(StatusViewModel.class);
        vm.getStatus().observe(this, new Observer<String>() {
            @Override
            public void onChanged(String value) {
                observedStatus = value;
            }
        });

        ComponentActivityKt.setContent(this, null, new Function2() {
            @Override
            public Object invoke(Object composer, Object changed) {
                ColumnKt.Column(Modifier.Companion, new Function3() {
                    @Override
                    public Object invoke(Object cs, Object c1, Object ch1) {
                        TextKt.Text("VM: " + observedStatus, TestTagKt.testTag(Modifier.Companion, "lbl_vm_status"), c1, 0);
                        ButtonKt.Button(new Function0() {
                            @Override
                            public Object invoke() {
                                vm.bump();
                                return null;
                            }
                        }, TestTagKt.testTag(Modifier.Companion, "btn_vm_bump"), true, null, null, null, null, null, null, new Function3() {
                            @Override
                            public Object invoke(Object bs, Object c2, Object ch2) {
                                TextKt.Text("Bump VM", Modifier.Companion, c2, 0);
                                return null;
                            }
                        }, c1, 0);

                        LazyGridDslKt.LazyVerticalGrid(new GridCells.Fixed(2), Modifier.Companion, new Function1() {
                            @Override
                            public Object invoke(Object gsObj) {
                                LazyGridScope gs = (LazyGridScope) gsObj;
                                gs.items(4, null, null, null, new Function4() {
                                    @Override
                                    public Object invoke(Object is, Object idxObj, Object c3, Object ch3) {
                                        int idx = ((Integer) idxObj).intValue();
                                        TextKt.Text("Grid #" + idx, TestTagKt.testTag(Modifier.Companion, "grid_" + idx), c3, 0);
                                        return null;
                                    }
                                });
                                return null;
                            }
                        }, c1, 0);

                        AndroidViewKt.AndroidView(new Function1() {
                            @Override
                            public Object invoke(Object ctxObj) {
                                return new TextView((Context) ctxObj);
                            }
                        }, TestTagKt.testTag(Modifier.Companion, "interop_tv"), new Function1() {
                            @Override
                            public Object invoke(Object vObj) {
                                ((TextView) vObj).setText("Interop: " + observedStatus);
                                return null;
                            }
                        }, c1, 0, 0);
                        return null;
                    }
                }, composer, 0);
                return null;
            }
        });
    }
}
"""


def build_tier1_mvvm_grid_apk(work_dir, aapt2, d8, android_jar):
    src_root = os.path.join(work_dir, "src")
    cls_dir = os.path.join(work_dir, "classes")
    dex_dir = os.path.join(work_dir, "dex")
    for d in (os.path.join(src_root, "com", "bloodsim", "tier1"), cls_dir, dex_dir):
        os.makedirs(d, exist_ok=True)

    manifest_path = os.path.join(work_dir, "AndroidManifest.xml")
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write(TIER1_MANIFEST_XML)

    stub_files = []
    merged_stubs = dict(COMPOSE_STUBS)
    merged_stubs.update(TIER1_STUBS)
    for rel, content in merged_stubs.items():
        fp = os.path.join(src_root, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8") as f:
            f.write(content)
        stub_files.append(fp)

    vm_j = os.path.join(src_root, "com", "bloodsim", "tier1", "StatusViewModel.java")
    act_j = os.path.join(src_root, "com", "bloodsim", "tier1", "Tier1Activity.java")
    with open(vm_j, "w", encoding="utf-8") as f:
        f.write(TIER1_VM_JAVA)
    with open(act_j, "w", encoding="utf-8") as f:
        f.write(TIER1_ACT_JAVA)

    base_apk = os.path.join(work_dir, "tier1-mvvm-grid.apk")
    subprocess.run([aapt2, "link", "-I", android_jar, "--manifest", manifest_path, "-o", base_apk], check=True)
    subprocess.run([
        "javac", "-source", "1.8", "-target", "1.8",
        "-classpath", android_jar, "-d", cls_dir,
    ] + stub_files + [vm_j, act_j], check=True)

    class_files = [
        cf for cf in glob.glob(os.path.join(cls_dir, "**", "*.class"), recursive=True)
        if os.sep + "com" + os.sep + "bloodsim" + os.sep in cf
    ]
    subprocess.run([d8, "--lib", android_jar, "--output", dex_dir] + class_files, check=True)
    with zipfile.ZipFile(base_apk, "a") as zf:
        zf.write(os.path.join(dex_dir, "classes.dex"), "classes.dex")
    return base_apk


def verify_tier1_mvvm_grid(bloodsim, tier1_apk):
    proc = subprocess.Popen(
        [bloodsim, "run", tier1_apk, "--headless", "--mcp"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        proc.stdin.write(json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "tier1-e2e", "version": "1.0"}},
        }) + "\n")
        proc.stdin.flush()
        proc.stdout.readline()

        t0 = mcp_call(proc, 2, "ui_tree")
        by_tag0 = {n["test_tag"]: n["text"] for n in t0["nodes"] if n["test_tag"]}
        assert by_tag0.get("lbl_vm_status") == "VM: Ready", by_tag0
        assert by_tag0.get("grid_0") == "Grid #0", by_tag0
        assert by_tag0.get("grid_3") == "Grid #3", by_tag0
        assert by_tag0.get("interop_tv") == "Interop: Ready", by_tag0

        cp0 = mcp_call(proc, 3, "checkpoint_create", {"label": "vm_init"})["checkpoint_id"]
        assert mcp_call(proc, 4, "tap", {"node_id": "btn_vm_bump"})["hit"] is True
        t1 = mcp_call(proc, 5, "ui_tree")
        by_tag1 = {n["test_tag"]: n["text"] for n in t1["nodes"] if n["test_tag"]}
        assert by_tag1.get("lbl_vm_status") == "VM: Clicks: 1", by_tag1
        assert by_tag1.get("interop_tv") == "Interop: Clicks: 1", by_tag1

        mcp_call(proc, 6, "checkpoint_rewind", {"checkpoint_id": cp0})
        t2 = mcp_call(proc, 7, "ui_tree")
        by_tag2 = {n["test_tag"]: n["text"] for n in t2["nodes"] if n["test_tag"]}
        assert by_tag2.get("lbl_vm_status") == "VM: Ready", by_tag2
    finally:
        proc.stdin.close()
        proc.wait(timeout=5)

def main():
    parser = argparse.ArgumentParser(description="Verify real Android XML APKs (single + 3-screen multi-Activity) E2E in bloodsim")
    parser.add_argument("--bloodsim", default="/tmp/bloodsim", help="Path to bloodsim binary")
    parser.add_argument("--sdk-root", default=None, help="Path to Android SDK root")
    parser.add_argument("--require-sdk", action="store_true", help="Fail if Android SDK tools are unavailable")
    args = parser.parse_args()

    aapt2, d8, android_jar = find_sdk_tools(args.sdk_root)
    javac = shutil.which("javac")
    if not (aapt2 and d8 and android_jar and javac):
        msg = "SKIP real-apk-e2e-verify: Android SDK (aapt2/d8/android.jar) or javac not found"
        if args.require_sdk:
            print(f"FAIL {msg}", file=sys.stderr)
            return 1
        print(msg)
        return 0

    with tempfile.TemporaryDirectory(prefix="bloodsim_real_xml_", ignore_cleanup_errors=True) as tmp:
        xml_apk = build_real_xml_apk(os.path.join(tmp, "xml"), aapt2, d8, android_jar)
        shop_apk = build_multiscreen_shop_apk(os.path.join(tmp, "shop"), aapt2, d8, android_jar)
        empty_apk = build_empty_ui_apk(os.path.join(tmp, "empty"), aapt2, d8, android_jar)

        proc = subprocess.Popen(
            [args.bloodsim, "run", xml_apk, "--headless", "--mcp"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        proc.stdin.write(json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "e2e", "version": "1.0"}},
        }) + "\n")
        proc.stdin.flush()
        proc.stdout.readline()

        tree0 = mcp_call(proc, 2, "ui_tree")
        assert tree0["package"] == "com.bloodsim.realxml", tree0
        assert tree0["activity"] == "com.bloodsim.realxml.MainActivity", tree0
        nodes0 = {n["test_tag"]: n for n in tree0["nodes"]}
        assert len(nodes0) == 6, nodes0
        assert nodes0["lbl_count"]["text"] == "Count: 0"
        assert nodes0["lbl_greeting"]["text"] == "Hello, Guest!"

        cp_id = mcp_call(proc, 3, "checkpoint_create", {"label": "boot"})["checkpoint_id"]

        t1 = mcp_call(proc, 4, "tap", {"node_id": "btn_increment"})
        assert t1["hit"] is True, t1
        t2 = mcp_call(proc, 5, "tap", {"node_id": "btn_increment"})
        assert t2["hit"] is True, t2
        ty = mcp_call(proc, 6, "type_text", {"node_id": "name_input", "text": "Agent"})
        assert ty["updated"] is True, ty
        tg = mcp_call(proc, 7, "tap", {"node_id": "btn_greet"})
        assert tg["hit"] is True, tg

        tree1 = mcp_call(proc, 8, "ui_tree")
        nodes1 = {n["test_tag"]: n for n in tree1["nodes"]}
        assert nodes1["lbl_count"]["text"] == "Count: 2", nodes1["lbl_count"]
        assert nodes1["lbl_greeting"]["text"] == "Hello, Agent!", nodes1["lbl_greeting"]

        shot = mcp_call(proc, 9, "screenshot")
        assert shot["width"] == 360 and shot["height"] == 640 and shot["pixels_digest"] != 0, shot

        mcp_call(proc, 10, "checkpoint_rewind", {"checkpoint_id": cp_id})
        tree2 = mcp_call(proc, 11, "ui_tree")
        nodes2 = {n["test_tag"]: n for n in tree2["nodes"]}
        assert nodes2["lbl_count"]["text"] == "Count: 0", nodes2["lbl_count"]
        assert nodes2["lbl_greeting"]["text"] == "Hello, Guest!", nodes2["lbl_greeting"]

        proc.stdin.close()
        proc.wait(timeout=5)

        # Complex 3-screen E-Commerce Multi-Activity E2E
        verify_multiscreen_shop(args.bloodsim, shop_apk)

        # Complex XML (ConstraintLayout + CardView + RecyclerView + scrollToPosition + CoW rewind)
        feed_apk = build_complex_xml_feed_apk(os.path.join(tmp, "feed"), aapt2, d8, android_jar)
        verify_complex_xml_feed(args.bloodsim, feed_apk)

        # Complex Jetpack Compose (Column + Row + Card + LazyColumn/items + NavController)
        compose_apk = build_complex_compose_apk(os.path.join(tmp, "compose"), aapt2, d8, android_jar)
        verify_complex_compose(args.bloodsim, compose_apk)

        # Tier 1: ViewModel/LiveData + Compose LazyVerticalGrid + AndroidView Interop + CoW rewind
        tier1_apk = build_tier1_mvvm_grid_apk(os.path.join(tmp, "tier1"), aapt2, d8, android_jar)
        verify_tier1_mvvm_grid(args.bloodsim, tier1_apk)

        # Verify fail-closed bloodsim test
        p_ok = subprocess.run([args.bloodsim, "test", xml_apk], capture_output=True, text=True)
        assert p_ok.returncode == 0 and "PASS test: passed=1/1 failed=0" in p_ok.stdout, (p_ok.returncode, p_ok.stdout, p_ok.stderr)

        p_shop = subprocess.run([args.bloodsim, "test", shop_apk], capture_output=True, text=True)
        assert p_shop.returncode == 0 and "PASS test: passed=1/1 failed=0" in p_shop.stdout, (p_shop.returncode, p_shop.stdout, p_shop.stderr)

        p_fail = subprocess.run([args.bloodsim, "test", empty_apk], capture_output=True, text=True)
        assert p_fail.returncode != 0 and "FAIL test: passed=0/1 failed=1" in p_fail.stdout, (p_fail.returncode, p_fail.stdout, p_fail.stderr)

    print("PASS real-apk-e2e-verify: single_xml=OK multiscreen_3act_shop=OK constraint_rv_feed=OK compose_lazycol_row_nav=OK tier1_mvvm_grid_interop=OK empty_apk=FAIL_CLOSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
