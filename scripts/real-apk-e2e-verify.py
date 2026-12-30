#!/usr/bin/env python3
"""
Real Android XML APK E2E verification harness for bloodsim (ADR-0006 compliant).

Compiles a genuine Android XML APK (android.app.Activity + binary AndroidManifest.xml +
resources.arsc + res/layout/activity_main.xml) on the fly in a temporary directory using
the Android SDK (aapt2, javac, d8), and verifies end-to-end MCP interactions:
  - ui_tree discovers real inflated XML nodes (TextView, EditText, Button)
  - tap invokes real View.OnClickListener DEX bytecode (counter increments)
  - type_text + tap reads EditText.getText().toString() and updates TextView
  - screenshot renders non-blank pixels
  - checkpoint_rewind restores both VM heap fields and UI nodes
  - bloodsim test passes on the real XML APK and fails closed on an empty-UI real APK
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
        "/usr/local/lib/android/sdk",
    ])
    for root in candidates:
        if not root or not os.path.isdir(root):
            continue
        bt_dirs = sorted(glob.glob(os.path.join(root, "build-tools", "*")), reverse=True)
        plat_dirs = sorted(glob.glob(os.path.join(root, "platforms", "android-*")), reverse=True)
        for bt in bt_dirs:
            aapt2 = os.path.join(bt, "aapt2")
            d8 = os.path.join(bt, "d8")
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
    with open(manifest_path, "w") as f:
        f.write(MANIFEST_XML)
    with open(layout_path, "w") as f:
        f.write(LAYOUT_XML)
    with open(java_path, "w") as f:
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


def build_empty_ui_apk(work_dir, aapt2, d8, android_jar):
    src_dir = os.path.join(work_dir, "src", "com", "bloodsim", "emptyui")
    cls_dir = os.path.join(work_dir, "classes")
    dex_dir = os.path.join(work_dir, "dex")
    for d in (src_dir, cls_dir, dex_dir):
        os.makedirs(d, exist_ok=True)
    manifest_path = os.path.join(work_dir, "AndroidManifest.xml")
    java_path = os.path.join(src_dir, "EmptyActivity.java")
    with open(manifest_path, "w") as f:
        f.write(EMPTY_MANIFEST_XML)
    with open(java_path, "w") as f:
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


def main():
    parser = argparse.ArgumentParser(description="Verify real Android XML APK E2E in bloodsim")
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

    with tempfile.TemporaryDirectory(prefix="bloodsim_real_xml_") as tmp:
        xml_apk = build_real_xml_apk(os.path.join(tmp, "xml"), aapt2, d8, android_jar)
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

        # Verify fail-closed bloodsim test
        p_ok = subprocess.run([args.bloodsim, "test", xml_apk], capture_output=True, text=True)
        assert p_ok.returncode == 0 and "PASS test: passed=1/1 failed=0" in p_ok.stdout, (p_ok.returncode, p_ok.stdout, p_ok.stderr)

        p_fail = subprocess.run([args.bloodsim, "test", empty_apk], capture_output=True, text=True)
        assert p_fail.returncode != 0 and "FAIL test: passed=0/1 failed=1" in p_fail.stdout, (p_fail.returncode, p_fail.stdout, p_fail.stderr)

    print("PASS real-apk-e2e-verify: xml_nodes=6 tap_count=2 greeting='Hello, Agent!' rewind=ok test_xml=PASS test_empty=FAIL_CLOSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
