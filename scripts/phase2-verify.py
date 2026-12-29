#!/usr/bin/env python3
"""Phase 2 end-to-end verification:
  1. Compiles conformance/ComposeShopApp.java with javac + d8 into a real APK (or --demo fallback).
  2. Exercises 17-tool stdio MCP JSON-RPC 2.0 workflow, SemanticOnly zero rasterization,
     2-screen navigation, checkpoint/rewind, base64 PNG screenshot, config_set, and .simrec replay.
  3. Exercises multi-process Live-Attach BSIMFB01 Shm Ring, InputArbiter HumanTakeover -> paused_by_human,
     human TAP, HANDBACK, live rewind scrubber, detach -> re-attach without restart, and R-09 zero visual drift.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import zipfile

STUB_SOURCES = {
    "android/app/ActivityTaskManager.java": """
package android.app;
public class ActivityTaskManager {
    public static native void startActivity(String name);
    public static native void finishActivity();
    public static native String getCurrentActivity();
}
""",
    "android/view/ViewHost.java": """
package android.view;
public class ViewHost {
    public static native void clearNodes();
    public static native int addComposeNode(String role, String text, String tag, int l, int t, int r, int b, boolean clickable);
    public static native void registerCallbackClass(String cls);
}
""",
    "android/database/sqlite/SQLiteConnection.java": """
package android.database.sqlite;
public class SQLiteConnection {
    public static native int nativeExec(String sql);
}
""",
    "android/util/Log.java": """
package android.util;
public class Log {
    public static native int i(String tag, String msg);
}
""",
}


def find_d8() -> str | None:
    on_path = shutil.which("d8")
    if on_path:
        return on_path
    for c in [
        "/opt/android-sdk/build-tools/35.0.0/d8",
        "/opt/android-sdk/build-tools/34.0.0/d8",
        "/opt/android-sdk/cmdline-tools/latest/bin/d8",
    ]:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def build_compose_apk(tmp: pathlib.Path, require_d8: bool) -> str:
    javac = shutil.which("javac")
    d8 = find_d8()
    if not (javac and d8):
        if require_d8:
            raise RuntimeError(f"javac/d8 required but missing (javac={bool(javac)} d8={bool(d8)})")
        return "--demo"

    src_dir = tmp / "src"
    cls_dir = tmp / "classes"
    dex_dir = tmp / "dex"
    src_dir.mkdir()
    cls_dir.mkdir()
    dex_dir.mkdir()

    repo = pathlib.Path(__file__).resolve().parent.parent
    java_files = []
    for rel, code in STUB_SOURCES.items():
        p = src_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(code, encoding="utf-8")
        java_files.append(str(p))
    app_dst = src_dir / "ComposeShopApp.java"
    shutil.copyfile(repo / "conformance" / "ComposeShopApp.java", app_dst)
    java_files.append(str(app_dst))

    subprocess.run([javac, "--release", "17", "-d", str(cls_dir)] + java_files, check=True)
    class_files = sorted(str(p) for p in cls_dir.rglob("*.class"))
    subprocess.run([d8, "--min-api", "34", "--output", str(dex_dir)] + class_files, check=True)

    apk_path = tmp / "ComposeShopApp.apk"
    with zipfile.ZipFile(apk_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(dex_dir / "classes.dex", "classes.dex")
    print(f"Built real ComposeShopApp.apk ({apk_path.stat().st_size} bytes)")
    return str(apk_path)


def mcp_call(proc: subprocess.Popen[str], req_id: int, method: str, params: dict) -> dict:
    line = json.dumps({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}, separators=(",", ":"))
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write(line + "\n")
    proc.stdin.flush()
    raw = proc.stdout.readline()
    if not raw:
        err = proc.stderr.read() if proc.stderr else ""
        raise RuntimeError(f"MCP EOF on id={req_id} method={method}; stderr={err}")
    return json.loads(raw)


def mcp_tool(proc: subprocess.Popen[str], req_id: int, name: str, args: dict) -> dict:
    resp = mcp_call(
        proc,
        req_id,
        "tools/call",
        {
            "name": name,
            "arguments": args,
            "_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}},
        },
    )
    assert "result" in resp, f"Expected result for {name}, got {resp}"
    text = resp["result"]["content"][0]["text"]
    return json.loads(text)


def test_headless_mcp(bloodsim: str, apk_arg: str, tmp: pathlib.Path) -> int:
    proc = subprocess.Popen(
        [bloodsim, "run", apk_arg, "--headless", "--mcp"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        disc = mcp_call(
            proc,
            1,
            "server/discover",
            {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}},
        )
        assert "result" in disc, disc

        tl = mcp_call(
            proc,
            2,
            "tools/list",
            {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}},
        )
        tool_names = [t["name"] for t in tl["result"]["tools"]]
        assert len(tool_names) == 17, f"Expected 17 tools, got {len(tool_names)}: {tool_names}"

        # SemanticOnly with 0 rasterizations on cold boot
        st = mcp_tool(proc, 3, "session_status", {})
        assert st["render_state"] == "SemanticOnly", st
        assert st["rasterize_count"] == 0, st

        # Record initial PNG pixel digest for R-09 comparison against LiveAttached
        shot0 = mcp_tool(proc, 4, "screenshot", {})
        png_bytes = base64.b64decode(shot0["data_base64"])
        assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n", "Bad PNG magic"
        assert shot0["render_state"] == "SemanticOnly", shot0
        headless_pixels_digest = int(shot0["pixels_digest"])

        # Multi-screen Compose journey
        tap1 = mcp_tool(proc, 5, "tap", {"node_id": "btn_add_buds"})
        assert tap1["hit"] is True, tap1
        mcp_tool(proc, 6, "type_text", {"node_id": "search_input", "text": "buds"})

        if apk_arg != "--demo":
            tap2 = mcp_tool(proc, 7, "tap", {"node_id": "btn_checkout"})
            assert tap2["activity"] == ".CheckoutActivity", tap2
            cp = mcp_tool(proc, 8, "checkpoint_create", {"label": "before_confirm"})
            mcp_tool(proc, 9, "tap", {"node_id": "btn_confirm"})
            tree_after = mcp_tool(proc, 10, "ui_tree", {})
            assert any(n["text"] == "Order Confirmed!" for n in tree_after["nodes"]), tree_after
            mcp_tool(proc, 11, "checkpoint_rewind", {"checkpoint_id": cp["checkpoint_id"]})
            tree_rw = mcp_tool(proc, 12, "ui_tree", {})
            assert any(n["text"] == "Confirm Order" for n in tree_rw["nodes"]), tree_rw
        else:
            cp = mcp_tool(proc, 8, "checkpoint_create", {"label": "mid"})
            mcp_tool(proc, 11, "checkpoint_rewind", {"checkpoint_id": cp["checkpoint_id"]})

        cfg_tree = mcp_tool(proc, 13, "config_set", {"theme": "dark", "orientation": "landscape", "posture": "unfolded"})
        assert cfg_tree["config"]["theme"] == "dark" and cfg_tree["config"]["posture"] == "unfolded", cfg_tree

        simrec_path = tmp / "journey.simrec"
        rec_out = mcp_tool(proc, 14, "recording_export", {"path": simrec_path.as_posix()})
        assert simrec_path.is_file() and rec_out["events"] >= 2, rec_out
        final_digest = mcp_tool(proc, 15, "session_status", {})["state_digest"]
    finally:
        if proc.stdin:
            proc.stdin.close()
        proc.wait(timeout=10)

    rep = subprocess.run(
        [bloodsim, "replay", simrec_path.as_posix(), "--apk", apk_arg],
        capture_output=True,
        text=True,
        check=True,
    )
    assert f"digest={final_digest}" in rep.stdout, f"Replay digest mismatch: expected {final_digest}, got {rep.stdout}"
    print(f"PASS mcp-headless: 17 tools, 2-screen Compose, PNG ({len(png_bytes)}B), config_set, .simrec replay digest={final_digest}")
    return headless_pixels_digest


def test_live_attach(bloodsim: str, apk_arg: str, tmp: pathlib.Path, expected_pixels_digest: int) -> None:
    port = free_port()
    shm_path = (tmp / "live.shm").as_posix()
    prod = subprocess.Popen(
        [bloodsim, "serve-live", apk_arg, "--port", str(port), "--shm", shm_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert prod.stdout is not None
        ready = prod.stdout.readline().strip()
        assert ready.startswith("READY "), f"Bad READY line: {ready}"

        mcp_tap = 'MCP {"jsonrpc":"2.0","id":9,"method":"tools/call","params":{"name":"tap","arguments":{"node_id":"btn_add_buds"},"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientCapabilities":{}}}}'
        script1 = ";".join([
            "ATTACH",
            "FRAME_DIGEST",
            "TAKEOVER",
            mcp_tap,
            "TAP btn_add_buds",
            "HANDBACK",
            "CHECKPOINT scrub0",
            "CONFIG theme dark",
            "REWIND 0",
            "DETACH",
        ])
        t0 = time.perf_counter_ns()
        v1 = subprocess.run(
            [bloodsim, "attach", "--port", str(port), "--shm", shm_path, "--script", script1],
            capture_output=True,
            text=True,
            check=True,
        )
        v1_out = v1.stdout
        assert "render_state=2" in v1_out, v1_out
        assert "nonzero=true" in v1_out, v1_out
        assert "paused_by_human" in v1_out, v1_out
        assert "OK LEASE AgentOwned" in v1_out, v1_out
        assert "OK DETACH render_state=0" in v1_out, v1_out
        # R-09 Zero Visual Drift: initial LiveAttached pixel digest MUST equal headless OnDemandScreenshot!
        assert f"pixels_digest={expected_pixels_digest}" in v1_out, f"R-09 drift! expected pixels_digest={expected_pixels_digest}\n{v1_out}"
        attach_ms = (time.perf_counter_ns() - t0) / 1e6

        # Viewer 2 re-attaches without restarting producer!
        v2 = subprocess.run(
            [bloodsim, "attach", "--port", str(port), "--shm", shm_path, "--script", "ATTACH;QUIT"],
            capture_output=True,
            text=True,
            check=True,
        )
        assert "SHM_VERIFIED magic=BSIMFB01" in v2.stdout and "nonzero=true" in v2.stdout, v2.stdout
        prod.wait(timeout=10)
        assert prod.returncode == 0, f"Producer exit {prod.returncode}"
        print(f"PASS live-attach: BSIMFB01 attach/takeover/paused_by_human/handback/rewind/detach/re-attach + R-09 zero drift (pixels_digest={expected_pixels_digest}, roundtrip={attach_ms:.1f}ms)")
    finally:
        if prod.poll() is None:
            prod.kill()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bloodsim", required=True)
    parser.add_argument("--require-d8", action="store_true")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="bloodsim-p2-") as tmp_s:
        tmp = pathlib.Path(tmp_s)
        apk_arg = build_compose_apk(tmp, args.require_d8)
        px_digest = test_headless_mcp(args.bloodsim, apk_arg, tmp)
        test_live_attach(args.bloodsim, apk_arg, tmp, px_digest)
    print("ALL PHASE 2 CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
