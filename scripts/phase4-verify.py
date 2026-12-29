#!/usr/bin/env python3
"""Phase 4 end-to-end verification:
1. `win64-elf-probe` (MS64<->SysV trampolines, %fs: TLS/canary rewriter, DWARF guard,
   and live synthetic ELF64 execution on x86_64 hosts including Windows).
2. `gles-probe --verify-pixels` (real Mesa llvmpipe EGL/GLESv2 offscreen readback on Linux,
   fail-closed probe when missing, software fallback parity).
3. `webview-probe` (3-OS host wrapper probe + blood-dom-headless fallback).
4. Live ADB `tcp:<port>` Dart VM Service JSON-RPC relay (`getVM`, `reloadSources`) — runs on all
   OSes using `--demo` when `d8` is absent, or `FlutterDemoApp.apk` when `d8` is present.
5. When `d8` is installed (`--require-d8` to fail if absent):
   - `FlutterDemoApp.apk` (FlutterJNI + TextureRegistry + SemanticOnly + screenshot PNG)
   - `WebViewDemoApp.apk` (WebView DOM + CookieManager + tap + screenshot PNG + CoW rewind digest parity)
"""
import argparse
import base64
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import zipfile
import zlib
from pathlib import Path

META = {
    "io.modelcontextprotocol/protocolVersion": "2026-07-28",
    "io.modelcontextprotocol/clientCapabilities": {},
}


def find_d8() -> str | None:
    on_path = shutil.which("d8")
    if on_path:
        return on_path
    env = os.environ.get("D8")
    if env and os.path.exists(env):
        return env
    for cand in [
        "/opt/android-sdk/build-tools/35.0.0/d8",
        "/opt/android-sdk/build-tools/34.0.0/d8",
        "/usr/local/lib/android/sdk/build-tools/35.0.0/d8",
        "/opt/android-sdk/cmdline-tools/latest/bin/d8",
    ]:
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return None


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def compile_apk(tmp: Path, name: str, sources: dict[str, str], extra_files: dict[str, bytes] | None = None) -> Path:
    javac = shutil.which("javac")
    d8 = find_d8()
    if not (javac and d8):
        raise RuntimeError(f"javac/d8 required (javac={bool(javac)} d8={bool(d8)})")
    work = tmp / name
    src_dir = work / "src"
    cls_dir = work / "cls"
    dex_dir = work / "dex"
    src_dir.mkdir(parents=True, exist_ok=True)
    cls_dir.mkdir(parents=True, exist_ok=True)
    dex_dir.mkdir(parents=True, exist_ok=True)
    java_files = []
    for rel, code in sources.items():
        p = src_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(code, encoding="utf-8")
        java_files.append(str(p))
    subprocess.run([javac, "--release", "17", "-d", str(cls_dir)] + java_files, check=True)
    cls_files = sorted(str(p) for p in cls_dir.rglob("*.class"))
    subprocess.run([d8, "--min-api", "26", "--output", str(dex_dir)] + cls_files, check=True)
    apk_path = work / f"{name}.apk"
    with zipfile.ZipFile(apk_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(dex_dir / "classes.dex", "classes.dex")
        if extra_files:
            for k, v in extra_files.items():
                zf.writestr(k, v)
    return apk_path


def mcp_call(proc: subprocess.Popen[str], req_id: int, method: str, params: dict) -> dict:
    assert proc.stdin is not None and proc.stdout is not None
    line = json.dumps({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}, separators=(",", ":"))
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
        {"name": name, "arguments": args, "_meta": META},
    )
    assert "result" in resp, f"Expected result for {name}, got {resp}"
    return json.loads(resp["result"]["content"][0]["text"])


def open_mcp(bloodsim: str, apk_arg: str) -> tuple[subprocess.Popen[str], int]:
    proc = subprocess.Popen(
        [bloodsim, "run", apk_arg, "--headless", "--mcp"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    disc = mcp_call(proc, 1, "server/discover", {"_meta": META})
    assert "result" in disc, disc
    tl = mcp_call(proc, 2, "tools/list", {"_meta": META})
    tool_names = [t["name"] for t in tl["result"]["tools"]]
    assert len(tool_names) == 17, f"Expected 17 MCP tools, got {len(tool_names)}: {tool_names}"
    return proc, len(tool_names)


def verify_win64_elf_probe(bloodsim: str) -> dict:
    res = subprocess.run([bloodsim, "win64-elf-probe"], text=True, capture_output=True, check=True, timeout=30)
    data = json.loads(res.stdout.strip().splitlines()[-1])
    assert data["status"] == "ok", data
    assert data["fs_rewrites"] == 2, data
    assert data["fs_unrecognized"] == 0, data
    assert data["win32_shim_mappings"] == 8, data
    assert data["ms64_to_sysv_bytes"] > 180, data
    assert data["sysv_to_ms64_bytes"] > 20, data
    assert data["dwarf_guard_bytes"] > 200, data
    if data["executed"]:
        assert data["jni_onload_version"] == 65542, data
        assert data["registered_natives"] == 1, data
        assert data["add_result"] == 42, data
        assert data["spawn_result"] == 42, data
        assert data["vm_mode"] == "ModeB_MultiThread", data
        if platform.system() == "Windows":
            assert data["win64_fs_patches"] == 2, data
            assert data["guard_flag_after"] == 0, data
    else:
        assert platform.machine().lower() in ("arm64", "aarch64"), f"Expected live execution on x86_64: {data}"
    return data


def recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise RuntimeError(f"Unexpected EOF after {len(buf)}/{n} bytes")
        buf.extend(chunk)
    return bytes(buf)


def recv_json_rpc(sock: socket.socket) -> dict:
    buf = bytearray()
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            break
        buf.extend(chunk)
        try:
            return json.loads(buf.decode("utf-8"))
        except json.JSONDecodeError:
            continue
    return json.loads(buf.decode("utf-8"))


def minimal_dex() -> bytes:
    hdr = bytearray(112)
    hdr[0:8] = b"dex\n035\x00"
    hdr[32:36] = (112).to_bytes(4, "little")
    hdr[36:40] = (112).to_bytes(4, "little")
    hdr[40:44] = (0x12345678).to_bytes(4, "little")
    hdr[12:32] = hashlib.sha1(hdr[32:]).digest()
    hdr[8:12] = (zlib.adler32(hdr[12:]) & 0xFFFFFFFF).to_bytes(4, "little")
    return bytes(hdr)


def host_android_abi() -> str:
    return "arm64-v8a" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"


def verify_gles_probe(bloodsim: str, egl_path: str = "", gles_path: str = "") -> dict:
    cmd = [bloodsim, "gles-probe", "--verify-pixels"]
    if egl_path and gles_path:
        cmd.extend(["--egl", egl_path, "--gles", gles_path])
    res = subprocess.run(cmd, text=True, capture_output=True, check=True, timeout=30)
    data = json.loads(res.stdout.strip().splitlines()[-1])
    assert data["status"] == "ok", data
    miss = subprocess.run(
        [bloodsim, "gles-probe", "--egl", "/nonexistent/libEGL.so", "--gles", "/nonexistent/libGLESv2.so"],
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    miss_data = json.loads(miss.stdout.strip().splitlines()[-1])
    assert miss_data["available"] is False, miss_data
    if platform.system() == "Linux":
        assert data["available"] is True, data
    if data["available"]:
        assert data["egl_major"] >= 1, data
        assert data["bytes"] == 4096, data
        r0, g0, b0, a0 = data["px_0_0"]
        assert r0 == 0 and 126 <= g0 <= 129 and b0 == 255 and a0 == 255, data
        assert data["px_12_12"] == [255, 0, 0, 255], data
    return data


def verify_webview_probe(bloodsim: str) -> dict:
    res = subprocess.run([bloodsim, "webview-probe"], text=True, capture_output=True, check=True, timeout=30)
    data = json.loads(res.stdout.strip().splitlines()[-1])
    assert data["status"] == "ok", data
    assert data["fallback_engine"] == "blood-dom-headless", data
    assert data["os_family"] in ("linux", "macos", "windows"), data
    return data


def verify_real_androidx_apk(bloodsim: str, apk_path: str) -> dict:
    abi = host_android_abi()
    entry = f"lib/{abi}/libandroidx.graphics.path.so"
    with tempfile.TemporaryDirectory(prefix="bloodsim-androidx-") as td:
        mini = Path(td) / "mini_gp.apk"
        with zipfile.ZipFile(apk_path) as zf:
            so_bytes = zf.read(entry)
        with zipfile.ZipFile(mini, "w") as out:
            out.writestr("classes.dex", minimal_dex())
            out.writestr(entry, so_bytes)
        res = subprocess.run(
            [bloodsim, "elf-verify", str(mini)],
            text=True,
            capture_output=True,
            check=True,
            timeout=30,
        )
        data = json.loads(res.stdout.strip().splitlines()[-1])
    assert data["status"] == "ok", data
    assert data["libs_loaded"] == 1, data
    assert data["jni_onload_version"] == 65542, data
    assert data["registered_natives"] == 8, data
    assert data["vm_mode"] == "ModeA_Deterministic", data
    return {"abi": abi, "entry": entry, **data}


def verify_real_flutter_apk(bloodsim: str, flutter_apk_path: str) -> dict:
    abi = host_android_abi()
    res = subprocess.run(
        [bloodsim, "compat", flutter_apk_path, "--json"],
        text=True,
        capture_output=True,
        check=True,
        timeout=60,
    )
    compat = json.loads(res.stdout)
    assert compat["dex_count"] >= 1, compat
    by_path = {lib["path"]: lib for lib in compat["libs"]}
    p_app = f"lib/{abi}/libapp.so"
    p_ds = f"lib/{abi}/libdatastore_shared_counter.so"
    p_fl = f"lib/{abi}/libflutter.so"
    for req in (p_app, p_ds, p_fl):
        assert req in by_path, f"Missing {req} in {sorted(by_path)}"
    assert len(by_path[p_app]["unresolved_symbols"]) == 0, by_path[p_app]
    assert len(by_path[p_ds]["unresolved_symbols"]) == 0, by_path[p_ds]
    fl_unres = by_path[p_fl]["unresolved_symbols"]
    assert len(fl_unres) <= 35, f"Too many unresolved libflutter.so symbols ({len(fl_unres)}): {fl_unres}"

    with tempfile.TemporaryDirectory(prefix="bloodsim-flutter-") as td:
        mini = Path(td) / "mini_fl.apk"
        with zipfile.ZipFile(flutter_apk_path) as zf:
            app_b = zf.read(p_app)
            ds_b = zf.read(p_ds)
        with zipfile.ZipFile(mini, "w") as out:
            out.writestr("classes.dex", minimal_dex())
            out.writestr(p_app, app_b)
            out.writestr(p_ds, ds_b)
        ev = subprocess.run(
            [bloodsim, "elf-verify", str(mini)],
            text=True,
            capture_output=True,
            check=True,
            timeout=60,
        )
        ev_data = json.loads(ev.stdout.strip().splitlines()[-1])
    assert ev_data["status"] == "ok", ev_data
    assert ev_data["libs_loaded"] == 2, ev_data
    assert ev_data["vm_mode"] == "ModeA_Deterministic", ev_data
    return {
        "abi": abi,
        "dex_count": compat["dex_count"],
        "libflutter_unresolved": len(fl_unres),
        "libapp_unresolved": 0,
        "libdatastore_unresolved": 0,
        "elf_verify": ev_data,
    }


def verify_adb_dart_vm_relay(bloodsim: str, apk_arg: str) -> list[str]:
    """Verifies real ADB host:forward + transport-any -> tcp:<port> JSON-RPC relay."""
    vm_srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    vm_srv.bind(("127.0.0.1", 0))
    vm_srv.listen(4)
    vm_port = vm_srv.getsockname()[1]
    seen_methods: list[str] = []

    def serve_vm() -> None:
        for _ in range(2):
            conn, _ = vm_srv.accept()
            with conn:
                raw = conn.recv(4096).decode("utf-8")
                req = json.loads(raw)
                m = req.get("method", "")
                seen_methods.append(m)
                if m == "getVM":
                    body = {"jsonrpc": "2.0", "id": req["id"], "result": {"type": "VM", "name": "bloodsim-dart"}}
                elif m == "reloadSources":
                    body = {"jsonrpc": "2.0", "id": req["id"], "result": {"type": "ReloadReport", "success": True}}
                else:
                    body = {"jsonrpc": "2.0", "id": req["id"], "error": {"code": -32601, "message": "unknown"}}
                conn.sendall(json.dumps(body).encode("utf-8"))

    t = threading.Thread(target=serve_vm, daemon=True)
    t.start()

    adb_port = free_port()
    adb_proc = subprocess.Popen(
        [bloodsim, "adb", apk_arg, "--port", str(adb_port), "--max-conns", "3"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert adb_proc.stdout is not None
        ready = adb_proc.stdout.readline().strip()
        assert ready.startswith("ADB_READY"), ready
        with socket.create_connection(("127.0.0.1", adb_port), timeout=5) as s:
            cmd = f"host:forward:tcp:0;tcp:{vm_port}"
            s.sendall(f"{len(cmd):04x}{cmd}".encode("utf-8"))
            assert recv_exact(s, 8) == b"OKAYOKAY"
        for idx, method in enumerate(["getVM", "reloadSources"], start=1):
            with socket.create_connection(("127.0.0.1", adb_port), timeout=5) as s:
                tcmd = "host:transport-any"
                s.sendall(f"{len(tcmd):04x}{tcmd}".encode("utf-8"))
                assert recv_exact(s, 4) == b"OKAY"
                rcmd = f"tcp:{vm_port}"
                s.sendall(f"{len(rcmd):04x}{rcmd}".encode("utf-8"))
                assert recv_exact(s, 4) == b"OKAY"
                s.sendall(json.dumps({"jsonrpc": "2.0", "id": idx, "method": method}).encode("utf-8"))
                parsed = recv_json_rpc(s)
                if method == "getVM":
                    assert parsed["result"]["name"] == "bloodsim-dart", parsed
                else:
                    assert parsed["result"]["success"] is True, parsed
        adb_proc.wait(timeout=10)
    finally:
        if adb_proc.poll() is None:
            adb_proc.kill()
        vm_srv.close()
    assert seen_methods == ["getVM", "reloadSources"], seen_methods
    return seen_methods


def verify_flutter_stack(bloodsim: str, tmp: Path) -> dict:
    flutter_sources = {
        "io/flutter/embedding/engine/FlutterJNI.java": """
package io.flutter.embedding.engine;
public class FlutterJNI {
    public static native void attachToNative();
    public static native void setVmServicePort(int port);
    public static native void setGpuBackend(String name);
    public static native int updateSemanticsNode(String role, String text, String tag, int l, int t, int r, int b);
    public static native void markFrame();
}""",
        "io/flutter/view/TextureRegistry.java": """
package io.flutter.view;
public class TextureRegistry {
    public static native int createSurfaceTexture(int w, int h, int argb);
}""",
        "FlutterDemoApp.java": """
import io.flutter.embedding.engine.FlutterJNI;
import io.flutter.view.TextureRegistry;
public class FlutterDemoApp {
    public static void boot() {
        FlutterJNI.attachToNative();
        FlutterJNI.setVmServicePort(8181);
        FlutterJNI.setGpuBackend("egl-glesv2");
        TextureRegistry.createSurfaceTexture(120, 80, 0xFF0175C2);
        FlutterJNI.updateSemanticsNode("text", "Flutter API 36", "fl_title", 16, 40, 320, 80);
        FlutterJNI.updateSemanticsNode("button", "Hot Reload", "fl_reload", 16, 96, 220, 140);
        FlutterJNI.markFrame();
    }
}""",
    }
    apk = compile_apk(tmp, "flutter_demo", flutter_sources)
    proc, tool_count = open_mcp(bloodsim, str(apk))
    try:
        status = mcp_tool(proc, 3, "session_status", {})
        assert status["flutter_active"] is True, status
        assert status["flutter_vm_service_port"] == 8181, status
        assert status["gpu_backend"] == "egl-glesv2", status
        assert status["external_layers"] == 1, status
        assert status["render_state"] == "SemanticOnly", status
        assert status["rasterize_count"] == 0, status
        tree = mcp_tool(proc, 4, "ui_tree", {})
        assert any(n["source"] == "flutter" and n["test_tag"] == "fl_reload" for n in tree["nodes"]), tree
        shot = mcp_tool(proc, 5, "screenshot", {})
        assert shot["render_state"] == "SemanticOnly", shot
        png = base64.b64decode(shot["data_base64"])
        assert png.startswith(b"\x89PNG\r\n\x1a\n"), "Invalid Flutter screenshot PNG"
        assert int(shot["pixels_digest"]) > 0, shot
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    methods = verify_adb_dart_vm_relay(bloodsim, str(apk))
    return {"flutter_active": True, "mcp_tools": tool_count, "dart_vm_methods": methods, "png_bytes": len(png)}


def verify_webview_stack(bloodsim: str, tmp: Path) -> dict:
    wv_sources = {
        "android/webkit/CookieManager.java": """
package android.webkit;
public class CookieManager {
    public static native void setCookie(String domain, String value);
    public static native String getCookie(String url);
}""",
        "android/webkit/WebView.java": """
package android.webkit;
public class WebView {
    public static native void loadData(String baseUrl, String html);
    public static native void loadUrl(String url);
    public static native void addJavascriptInterface(String name, String cls);
    public static native String evaluateJavascript(String script);
    public static native int goBack();
    public static native String getTitle();
}""",
        "WebViewDemoApp.java": """
import android.webkit.CookieManager;
import android.webkit.WebView;
public class WebViewDemoApp {
    public static void boot() {
        CookieManager.setCookie("shop.local", "session=xyz");
        WebView.addJavascriptInterface("Bridge", "LWebViewDemoApp;");
        WebView.loadData("https://shop.local/home",
            "<html><head><title>Shop</title></head><body><h1 id='hdr'>Welcome</h1><button id='buy'>Buy</button></body></html>");
    }
}""",
    }
    apk = compile_apk(tmp, "webview_demo", wv_sources)
    proc, tool_count = open_mcp(bloodsim, str(apk))
    try:
        status = mcp_tool(proc, 3, "session_status", {})
        assert status["webview_active"] is True, status
        assert status["webview_backend"] == "blood-dom-headless", status
        assert status["webview_dom_nodes"] == 2, status
        assert status["external_layers"] == 1, status
        tree = mcp_tool(proc, 4, "ui_tree", {})
        assert any(n["source"] == "webview" and n["test_tag"] == "buy" for n in tree["nodes"]), tree
        cp = mcp_tool(proc, 5, "checkpoint_create", {"label": "wv0"})
        cp_id = cp["checkpoint_id"]
        tap = mcp_tool(proc, 6, "tap", {"test_tag": "buy"})
        assert tap["hit"] is True, tap
        shot = mcp_tool(proc, 7, "screenshot", {})
        png = base64.b64decode(shot["data_base64"])
        assert png.startswith(b"\x89PNG\r\n\x1a\n"), "Invalid WebView screenshot PNG"
        rew = mcp_tool(proc, 8, "checkpoint_rewind", {"checkpoint_id": cp_id})
        assert rew["state_digest"] == status["state_digest"], (rew, status)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    return {"webview_dom_nodes": status["webview_dom_nodes"], "mcp_tools": tool_count, "png_bytes": len(png)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bloodsim", default=os.environ.get("BLOODSIM_BIN", "/tmp/bloodsim"))
    ap.add_argument("--require-d8", action="store_true")
    ap.add_argument("--egl", default="")
    ap.add_argument("--gles", default="")
    ap.add_argument("--real-apk", default="")
    ap.add_argument("--flutter-apk", default="")
    args = ap.parse_args()
    bloodsim = args.bloodsim

    win64 = verify_win64_elf_probe(bloodsim)
    print(f"PASS win64-elf-probe: {json.dumps(win64)}")

    gles = verify_gles_probe(bloodsim, args.egl, args.gles)
    print(f"PASS gles-probe: {json.dumps(gles)}")

    wv_p = verify_webview_probe(bloodsim)
    print(f"PASS webview-probe: {json.dumps(wv_p)}")

    if args.real_apk:
        ax = verify_real_androidx_apk(bloodsim, args.real_apk)
        print(f"PASS real-androidx-so: {json.dumps(ax)}")

    if args.flutter_apk:
        fl_real = verify_real_flutter_apk(bloodsim, args.flutter_apk)
        print(f"PASS real-flutter-apk: {json.dumps(fl_real)}")

    d8 = find_d8()
    javac = shutil.which("javac")
    if not (d8 and javac):
        if args.require_d8:
            print(f"FAIL: --require-d8 set but missing javac={bool(javac)} d8={bool(d8)}", file=sys.stderr)
            return 1
        methods = verify_adb_dart_vm_relay(bloodsim, "--demo")
        print(f"PASS adb-dart-vm-relay (--demo): {json.dumps({'dart_vm_methods': methods})}")
        print("SKIP Flutter/WebView DEX APKs: javac/d8 not installed")
        return 0

    with tempfile.TemporaryDirectory(prefix="bloodsim-p4-") as td:
        tmp = Path(td)
        fl = verify_flutter_stack(bloodsim, tmp)
        print(f"PASS flutter-stack: {json.dumps(fl)}")
        wv = verify_webview_stack(bloodsim, tmp)
        print(f"PASS webview-stack: {json.dumps(wv)}")
    print("PASS phase4-verify: all checks succeeded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
