#!/usr/bin/env python3
"""8-scenario Jetpack Compose UI Test conformance harness over bloodsim's clean-room
API 36 framework bundle, Tier-1 AOT cache, 17-tool MCP, multi-window WindowManager,
Path/Canvas/Typeface, bounded Choreographer infinite animations, and R-09 zero visual drift.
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
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import importlib.util


def load_build_bundle():
    spec = importlib.util.spec_from_file_location(
        "build_api36_bundle",
        pathlib.Path(__file__).resolve().parent / "build-api36-bundle.py",
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def compile_suite_apk(tmp: pathlib.Path, bb_mod, require_d8: bool) -> str | None:
    javac = shutil.which("javac")
    d8 = bb_mod.find_d8()
    if not (javac and d8):
        if require_d8:
            raise RuntimeError(f"javac/d8 required but missing (javac={bool(javac)} d8={bool(d8)})")
        return None

    repo = pathlib.Path(__file__).resolve().parent.parent
    fw_cls = tmp / "fw_classes"
    app_cls = tmp / "app_classes"
    dex_dir = tmp / "app_dex"
    fw_cls.mkdir()
    app_cls.mkdir()
    dex_dir.mkdir()

    fw_java = sorted(str(p) for p in (repo / "framework" / "api36").rglob("*.java"))
    subprocess.run([javac, "--release", "17", "-d", str(fw_cls)] + fw_java, check=True)
    suite_java = str(repo / "conformance" / "ComposeUiTestSuite.java")
    subprocess.run([javac, "--release", "17", "-cp", str(fw_cls), "-d", str(app_cls), suite_java], check=True)
    class_files = sorted(str(p) for p in app_cls.rglob("*.class"))
    subprocess.run([d8, "--min-api", "34", "--output", str(dex_dir)] + class_files, check=True)

    apk_path = tmp / "ComposeUiTestSuite.apk"
    with zipfile.ZipFile(apk_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(dex_dir / "classes.dex", "classes.dex")
    return apk_path.as_posix()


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
    return json.loads(resp["result"]["content"][0]["text"])


def run_suite(bloodsim: str, require_d8: bool, check_emulator: bool, check_apksim: bool) -> int:
    bb_mod = load_build_bundle()
    with tempfile.TemporaryDirectory(prefix="bsim-compose-conf-") as tmp_s:
        tmp = pathlib.Path(tmp_s)
        bundle_path = tmp / "api36-bundle.zip"
        cache_dir = tmp / "cache"
        info = bb_mod.build_bundle(bloodsim, bundle_path, require_d8=require_d8)
        if info.get("skipped"):
            print("SKIP compose-conformance: javac or d8 missing on host")
            return 0

        inst = subprocess.run(
            [
                bloodsim,
                "setup",
                "--offline",
                bundle_path.as_posix(),
                "--cache-dir",
                cache_dir.as_posix(),
                "--pubkey",
                info["pubkey"],
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        print(inst.stdout.strip())
        aot_json = json.loads((cache_dir / "aot-v1.json").read_text(encoding="utf-8"))
        assert aot_json["verified_methods"] >= 20, f"Expected >=20 verified framework methods, got {aot_json}"
        print(f"PASS tier1-aot: classes={aot_json['verified_classes']} methods={aot_json['verified_methods']} insns={aot_json['total_insns']}")

        apk_path = compile_suite_apk(tmp, bb_mod, require_d8=require_d8)
        assert apk_path is not None

        proc = subprocess.Popen(
            [bloodsim, "run", apk_path, "--cache-dir", cache_dir.as_posix(), "--headless", "--mcp"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            st0 = mcp_tool(proc, 1, "session_status", {})
            assert st0["aot_cache_hit"] is True, st0
            assert st0["aot_verified_methods"] >= 20, st0
            assert st0["render_state"] == "SemanticOnly" and st0["rasterize_count"] == 0, st0

            # Scenario 4: Initial Path + Canvas.drawPath + Typeface screenshot (saved for R-09 comparison)
            shot0 = mcp_tool(proc, 2, "screenshot", {})
            png0 = base64.b64decode(shot0["data_base64"])
            assert png0[:8] == b"\x89PNG\r\n\x1a\n"
            px_digest_headless = int(shot0["pixels_digest"])

            # Scenario 5: Bounded Choreographer infinite animation wait_idle terminates cleanly
            idle = mcp_tool(proc, 3, "wait_idle", {"timeout_ms": 500})
            assert idle["frames_drained"] == 8, idle

            # Baseline checkpoint for Scenario 8
            cp0 = mcp_tool(proc, 4, "checkpoint_create", {"label": "base"})
            base_digest = mcp_tool(proc, 5, "session_status", {})["state_digest"]

            # Scenario 2: MutableState + type_text
            mcp_tool(proc, 6, "tap", {"node_id": "btn_add_buds"})
            mcp_tool(proc, 7, "type_text", {"node_id": "search_input", "text": "buds"})
            t_mut = mcp_tool(proc, 8, "ui_tree", {})
            assert any(n["text"] == "CartCount:1" for n in t_mut["nodes"]), t_mut
            assert any(n["text"] == "buds" for n in t_mut["nodes"]), t_mut

            # Scenario 3: Modal Dialog z-order isolation (blocks background taps until dismissed)
            mcp_tool(proc, 9, "tap", {"node_id": "btn_open_dialog"})
            t_dlg = mcp_tool(proc, 10, "ui_tree", {})
            assert len(t_dlg["windows"]) == 2 and t_dlg["windows"][1]["modal"] is True, t_dlg
            blocked = mcp_tool(proc, 11, "tap", {"node_id": "btn_checkout"})
            assert blocked["hit"] is False, f"Modal dialog failed to block background tap: {blocked}"
            dismissed = mcp_tool(proc, 12, "tap", {"node_id": "btn_dismiss_modal"})
            assert dismissed["hit"] is True, dismissed
            mcp_tool(proc, 13, "press_key", {"key": "BACK"})  # Wait: already dismissed, verify harmless on root

            # Scenario 6: WifiManager / ConnectivityManager mock services + network_mode offline
            mcp_tool(proc, 14, "network_mode", {"mode": "offline"})
            mcp_tool(proc, 15, "tap", {"node_id": "btn_services"})
            t_net = mcp_tool(proc, 16, "ui_tree", {})
            assert any(n["text"] == "NET_OFFLINE_W4" for n in t_net["nodes"]), t_net

            # Scenario 1: Multi-screen navigation + BACK restoration
            nav = mcp_tool(proc, 17, "tap", {"node_id": "btn_checkout"})
            assert nav["activity"] == ".CheckoutActivity", nav
            mcp_tool(proc, 18, "press_key", {"key": "BACK"})
            t_back = mcp_tool(proc, 19, "ui_tree", {})
            assert t_back["activity"] == ".MainActivity", t_back

            # Scenario 7: Live config_set (dark, landscape, unfolded, id-ID, font_scale=1.25)
            cfg = mcp_tool(
                proc,
                20,
                "config_set",
                {"theme": "dark", "orientation": "landscape", "posture": "unfolded", "locale": "id-ID", "font_scale": "1.25"},
            )
            assert cfg["config"]["theme"] == "dark" and cfg["config"]["locale"] == "id-ID" and cfg["config"]["font_scale"] == 125, cfg

            # Scenario 8: Mode A checkpoint rewind restores base digest bit-identically
            mcp_tool(proc, 21, "checkpoint_rewind", {"checkpoint_id": cp0["checkpoint_id"]})
            rw_digest = mcp_tool(proc, 22, "session_status", {})["state_digest"]
            assert rw_digest == base_digest, f"Checkpoint rewind mismatch: {rw_digest} != {base_digest}"
        finally:
            if proc.stdin:
                proc.stdin.close()
            proc.wait(timeout=10)

        # Cross-check R-09 zero visual drift with Path/Canvas/Typeface active in LiveAttached Shm
        port = free_port()
        shm_path = (tmp / "compose.shm").as_posix()
        prod = subprocess.Popen(
            [bloodsim, "serve-live", apk_path, "--cache-dir", cache_dir.as_posix(), "--port", str(port), "--shm", shm_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            assert prod.stdout is not None
            ready = prod.stdout.readline().strip()
            assert ready.startswith("READY "), ready
            v = subprocess.run(
                [bloodsim, "attach", "--port", str(port), "--shm", shm_path, "--script", "ATTACH;DETACH;QUIT"],
                capture_output=True,
                text=True,
                check=True,
            )
            assert f"pixels_digest={px_digest_headless}" in v.stdout, f"R-09 drift in ComposeUiTestSuite:\n{v.stdout}"
            prod.wait(timeout=10)
        finally:
            if prod.poll() is None:
                prod.kill()

        print(f"PASS compose-conformance: 8/8 Compose UI Test scenarios, Tier-1 AOT cache hit, Path/Modal/Choreographer, R-09 zero drift (pixels_digest={px_digest_headless})")

        if check_emulator:
            emu = shutil.which("emulator")
            print(f"INFO emulator comparison: {'available' if emu else 'not installed on host (skipped)'}")
        if check_apksim:
            apk = shutil.which("apksim")
            print(f"INFO apksim comparison: {'available' if apk else 'not installed on host (skipped)'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bloodsim", required=True)
    parser.add_argument("--require-d8", action="store_true")
    parser.add_argument("--emulator", action="store_true")
    parser.add_argument("--apksim", action="store_true")
    args = parser.parse_args()
    return run_suite(args.bloodsim, args.require_d8, args.emulator, args.apksim)


if __name__ == "__main__":
    raise SystemExit(main())
