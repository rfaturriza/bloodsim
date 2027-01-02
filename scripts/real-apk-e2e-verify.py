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

        # Verify fail-closed bloodsim test
        p_ok = subprocess.run([args.bloodsim, "test", xml_apk], capture_output=True, text=True)
        assert p_ok.returncode == 0 and "PASS test: passed=1/1 failed=0" in p_ok.stdout, (p_ok.returncode, p_ok.stdout, p_ok.stderr)

        p_shop = subprocess.run([args.bloodsim, "test", shop_apk], capture_output=True, text=True)
        assert p_shop.returncode == 0 and "PASS test: passed=1/1 failed=0" in p_shop.stdout, (p_shop.returncode, p_shop.stdout, p_shop.stderr)

        p_fail = subprocess.run([args.bloodsim, "test", empty_apk], capture_output=True, text=True)
        assert p_fail.returncode != 0 and "FAIL test: passed=0/1 failed=1" in p_fail.stdout, (p_fail.returncode, p_fail.stdout, p_fail.stderr)

    print("PASS real-apk-e2e-verify: single_xml=OK multiscreen_3act_shop=OK (Intent+Extras+CheckBox+Promo+CrossScreenRewind+DoubleFinish) empty_apk=FAIL_CLOSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
