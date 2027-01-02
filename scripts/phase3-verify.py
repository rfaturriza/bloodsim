#!/usr/bin/env python3
"""End-to-end Phase 3 verification harness for bloodsim:
1. Tier-2 content-addressed native cache (miss -> hit, bit-exact parity).
2. Parallel Mode A test runner (`bloodsim test --parallel auto --repeat 1000 --har ...`).
3. `bloodsim serve` HTTP + RFC 6455 WebSocket live preview off BSIMFB01 Shm ring.
4. `bloodsim adb` wire protocol + real Android SDK `adb` CLI interoperability.
5. Real ELF64 shared objects compiled in /tmp (ZERO .c files in repo):
   - libandroidx_graphics_path.so (JNI_OnLoad + RegisterNatives + libm sqrt + Mode A preserved)
   - libhermes.so + libreactnativejni.so (DT_NEEDED + real pthread_create -> Mode B -32010 + RN MCP & LiveAttached)
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import pathlib
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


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


def find_adb() -> str | None:
    on_path = shutil.which("adb")
    if on_path:
        return on_path
    for c in ["/opt/android-sdk/platform-tools/adb"]:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def find_cc() -> str | None:
    for c in ["gcc", "clang", "cc"]:
        p = shutil.which(c)
        if p:
            return p
    return None


def make_dummy_dex(javac: str | None, d8: str | None, sources: dict[str, str], work: pathlib.Path) -> bytes:
    if not (javac and d8):
        raise RuntimeError("javac/d8 required for Java fixture build")
    src_dir = work / "src"
    cls_dir = work / "cls"
    dex_dir = work / "dex"
    src_dir.mkdir(parents=True, exist_ok=True)
    cls_dir.mkdir(parents=True, exist_ok=True)
    dex_dir.mkdir(parents=True, exist_ok=True)
    java_files = []
    for rel, content in sources.items():
        fp = src_dir / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content, encoding="utf-8")
        java_files.append(str(fp))
    subprocess.run([javac, "--release", "17", "-d", str(cls_dir)] + java_files, check=True)
    class_files = sorted(str(p) for p in cls_dir.rglob("*.class"))
    subprocess.run([d8, "--min-api", "34", "--output", str(dex_dir)] + class_files, check=True)
    return (dex_dir / "classes.dex").read_bytes()


def test_tier2_cache(bloodsim: str, work: pathlib.Path) -> dict:
    cdir = work / "t2cache"
    p1 = subprocess.run([bloodsim, "bench-tier2", "--cache-dir", str(cdir), "--iters", "10000"], capture_output=True, text=True, check=True)
    p2 = subprocess.run([bloodsim, "bench-tier2", "--cache-dir", str(cdir), "--iters", "10000"], capture_output=True, text=True, check=True)
    l1 = p1.stdout.strip()
    l2 = p2.stdout.strip()
    assert "PASS bench-tier2:" in l1 and "cache_hit=false" in l1 and "result=50005000" in l1, l1
    assert "PASS bench-tier2:" in l2 and "cache_hit=true" in l2 and "result=50005000" in l2, l2
    print(f"PASS tier2-cache: run1=({l1}) | run2=({l2})")
    return {"run1": l1, "run2": l2}


def test_parallel_and_har(bloodsim: str, work: pathlib.Path, require_d8: bool) -> dict:
    har_path = work / "fixtures.har"
    har = {
        "log": {
            "version": "1.2",
            "entries": [
                {
                    "host": "api.bloodsim.dev",
                    "port": 443,
                    "req_prefix": "GET /catalog",
                    "time": 12,
                    "request": {"method": "GET", "url": "https://api.bloodsim.dev/catalog"},
                    "response": {"status": 200, "content": {"text": "{\"items\":3}"}},
                }
            ],
        }
    }
    har_path.write_text(json.dumps(har), encoding="utf-8")

    javac = shutil.which("javac")
    d8 = find_d8()
    cmd = [bloodsim, "test", "--demo", "--parallel", "auto", "--repeat", "1000", "--har", str(har_path), "--json"]
    if javac and d8:
        t_dex = make_dummy_dex(
            javac,
            d8,
            {
                "UnitSuite.java": "public class UnitSuite { public static int testAdd() { return (2 + 2 == 4) ? 1 : 0; } }\n",
            },
            work / "unit_dex",
        )
        t_apk = work / "unit-test.apk"
        with zipfile.ZipFile(t_apk, "w") as z:
            z.writestr("classes.dex", t_dex)
        cmd = [
            bloodsim, "test", "--demo", "--test-apk", str(t_apk),
            "--tests", "LUnitSuite;#testAdd", "--parallel", "auto",
            "--repeat", "1000", "--har", str(har_path), "--json",
        ]
    elif require_d8:
        raise RuntimeError("javac/d8 required but missing")

    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(proc.stdout.strip())
    assert data["total"] == 1000 and data["passed"] == 1000 and data["failed"] == 0, data
    print(f"PASS parallel-test-har: {data['passed']}/{data['total']} workers={data['workers']} elapsed_us={data['elapsed_us']} tests_per_sec={data['tests_per_sec']}")
    return data


def ws_recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise RuntimeError("Unexpected EOF on WebSocket")
        buf.extend(chunk)
    return bytes(buf)


def ws_read_server_text(sock: socket.socket) -> str:
    hdr = ws_recv_exact(sock, 2)
    assert (hdr[0] & 0x0F) == 0x1, hdr
    ln = hdr[1] & 0x7F
    if ln == 126:
        ln = struct.unpack(">H", ws_recv_exact(sock, 2))[0]
    elif ln == 127:
        ln = struct.unpack(">Q", ws_recv_exact(sock, 8))[0]
    return ws_recv_exact(sock, ln).decode("utf-8")


def ws_send_client_frame(sock: socket.socket, opcode: int, payload: bytes) -> None:
    mask = b"\x37\xFA\x21\x3D"
    hdr = bytearray([0x80 | opcode])
    ln = len(payload)
    if ln < 126:
        hdr.append(0x80 | ln)
    elif ln <= 65535:
        hdr.append(0x80 | 126)
        hdr.extend(struct.pack(">H", ln))
    else:
        hdr.append(0x80 | 127)
        hdr.extend(struct.pack(">Q", ln))
    hdr.extend(mask)
    masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
    sock.sendall(bytes(hdr) + masked)


def test_web_preview_serve(bloodsim: str, work: pathlib.Path) -> dict:
    port = free_port()
    shm = work / "serve.shm"
    proc = subprocess.Popen(
        [bloodsim, "serve", "--demo", "--port", str(port), "--shm", str(shm)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None
        ready = proc.stdout.readline().strip()
        assert ready.startswith("SERVE_READY "), f"bad ready line: {ready}"

        html = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5).read().decode("utf-8")
        assert "<canvas" in html and ("/state" in html or "WebSocket" in html)

        status = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/status", timeout=5).read().decode("utf-8"))
        assert status["magic"] == "BSIMFB01" and status["write_seq"] >= 1, status

        png = urllib.request.urlopen(f"http://127.0.0.1:{port}/frame.png", timeout=5).read()
        assert png.startswith(PNG_MAGIC), "frame.png missing PNG signature"

        ws_key = base64.b64encode(b"bloodsim-ws-test").decode("ascii")
        expected_accept = base64.b64encode(hashlib.sha1((ws_key + WS_GUID).encode("ascii")).digest()).decode("ascii")
        with socket.create_connection(("127.0.0.1", port), timeout=5) as ws:
            ws.sendall(
                (
                    f"GET /ws HTTP/1.1\r\n"
                    f"Host: 127.0.0.1:{port}\r\n"
                    f"Upgrade: websocket\r\n"
                    f"Connection: Upgrade\r\n"
                    f"Sec-WebSocket-Key: {ws_key}\r\n"
                    f"Sec-WebSocket-Version: 13\r\n\r\n"
                ).encode("ascii")
            )
            hs = b""
            while b"\r\n\r\n" not in hs:
                hs += ws.recv(4096)
            hs_txt = hs.decode("ascii")
            assert "101 Switching Protocols" in hs_txt and expected_accept in hs_txt, hs_txt

            f1 = json.loads(ws_read_server_text(ws))
            assert f1["magic"] == "BSIMFB01" and base64.b64decode(f1["png_base64"]).startswith(PNG_MAGIC)

            ws_send_client_frame(ws, 0x1, b"TAKEOVER")
            f2 = json.loads(ws_read_server_text(ws))
            assert f2["lease"] == "HumanTakeover", f2

            ws_send_client_frame(ws, 0x1, b"TAP 180 186")
            f3 = json.loads(ws_read_server_text(ws))
            assert f3["seq"] > f2["seq"], f3

            ws_send_client_frame(ws, 0x1, b"HANDBACK")
            f4 = json.loads(ws_read_server_text(ws))
            assert f4["lease"] == "AgentOwned", f4

            ws_send_client_frame(ws, 0x8, b"")

        req = urllib.request.Request(f"http://127.0.0.1:{port}/shutdown", method="POST")
        urllib.request.urlopen(req, timeout=5).read()
        proc.wait(timeout=10)
        print(f"PASS web-preview-ws: png={len(png)}B ws_seq={f4['seq']} accept_verified=true")
        return {"png_bytes": len(png), "ws_seq": f4["seq"]}
    finally:
        if proc.poll() is None:
            proc.kill()


def adb_req(port: int, service: str) -> socket.socket:
    s = socket.create_connection(("127.0.0.1", port), timeout=5)
    payload = service.encode("utf-8")
    s.sendall(f"{len(payload):04x}".encode("ascii") + payload)
    status = ws_recv_exact(s, 4)
    if status != b"OKAY":
        raise RuntimeError(f"ADB {service} failed: {status!r} {s.recv(256)!r}")
    return s


def adb_read_len_str(s: socket.socket) -> str:
    n = int(ws_recv_exact(s, 4).decode("ascii"), 16)
    return ws_recv_exact(s, n).decode("utf-8")


def test_adb_bridge(bloodsim: str, work: pathlib.Path, require_d8: bool) -> dict:
    port = free_port()
    extra_args: list[str] = []
    javac = shutil.which("javac")
    d8 = find_d8()
    inst_filter = ""
    if javac and d8:
        t_dex = make_dummy_dex(
            javac,
            d8,
            {"AdbInstSuite.java": "public class AdbInstSuite { public static int testPing() { return 1; } }\n"},
            work / "adb_dex",
        )
        t_apk = work / "adb-test.apk"
        with zipfile.ZipFile(t_apk, "w") as z:
            z.writestr("classes.dex", t_dex)
        extra_args = ["--test-apk", str(t_apk)]
        inst_filter = "-e class AdbInstSuite#testPing"
    elif require_d8:
        raise RuntimeError("javac/d8 required but missing")

    proc = subprocess.Popen(
        [bloodsim, "adb", "--demo", "--port", str(port)] + extra_args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None
        ready = proc.stdout.readline().strip()
        assert ready.startswith("ADB_READY "), ready

        with adb_req(port, "host:version") as s:
            assert adb_read_len_str(s) == "0029"
        with adb_req(port, "host:devices") as s:
            assert f"bloodsim:{port}\tdevice" in adb_read_len_str(s)
        with adb_req(port, "host:get-state") as s:
            assert adb_read_len_str(s) == "device"
        with adb_req(port, f"host-serial:bloodsim:{port}:forward:tcp:9100;tcp:8081") as s:
            assert ws_recv_exact(s, 4) == b"OKAY"
        with adb_req(port, "host:list-forward") as s:
            assert "tcp:9100 tcp:8081" in adb_read_len_str(s)

        # sync: SEND -> STAT -> RECV binary roundtrip
        test_blob = b"\x00\x7fELFbloodsim-sync-test\xff"
        with adb_req(port, "host:transport-any") as s:
            spec = b"sync:"
            s.sendall(f"{len(spec):04x}".encode("ascii") + spec)
            assert ws_recv_exact(s, 4) == b"OKAY"
            send_spec = b"/data/local/tmp/probe.bin,33188"
            s.sendall(b"SEND" + struct.pack("<I", len(send_spec)) + send_spec)
            s.sendall(b"DATA" + struct.pack("<I", len(test_blob)) + test_blob)
            s.sendall(b"DONE" + struct.pack("<I", 0))
            assert ws_recv_exact(s, 8)[:4] == b"OKAY"

            p_bytes = b"/data/local/tmp/probe.bin"
            s.sendall(b"STAT" + struct.pack("<I", len(p_bytes)) + p_bytes)
            st = ws_recv_exact(s, 16)
            assert st[:4] == b"STAT" and struct.unpack("<III", st[4:])[1] == len(test_blob)

            s.sendall(b"RECV" + struct.pack("<I", len(p_bytes)) + p_bytes)
            got = bytearray()
            while True:
                tag_len = ws_recv_exact(s, 8)
                tag = tag_len[:4]
                ln = struct.unpack("<I", tag_len[4:])[0]
                if tag == b"DATA":
                    got.extend(ws_recv_exact(s, ln))
                elif tag == b"DONE":
                    break
                else:
                    raise RuntimeError(f"Unexpected sync tag {tag!r}")
            assert bytes(got) == test_blob
            s.sendall(b"QUIT" + struct.pack("<I", 0))

        # shell:getprop, screencap, am instrument
        with adb_req(port, "host:transport-any") as s:
            cmd = b"shell:getprop ro.build.version.sdk"
            s.sendall(f"{len(cmd):04x}".encode("ascii") + cmd)
            assert ws_recv_exact(s, 4) == b"OKAY"
            out = s.recv(4096).decode("utf-8").strip()
            assert out == "36", out

        with adb_req(port, "host:transport-any") as s:
            cmd = b"shell:screencap -p"
            s.sendall(f"{len(cmd):04x}".encode("ascii") + cmd)
            assert ws_recv_exact(s, 4) == b"OKAY"
            png = bytearray()
            while True:
                ch = s.recv(65536)
                if not ch:
                    break
                png.extend(ch)
            assert bytes(png).startswith(PNG_MAGIC)

        with adb_req(port, "host:transport-any") as s:
            cmd = f"shell:am instrument -w -r {inst_filter}".encode("utf-8")
            s.sendall(f"{len(cmd):04x}".encode("ascii") + cmd)
            assert ws_recv_exact(s, 4) == b"OKAY"
            inst = b""
            while True:
                ch = s.recv(4096)
                if not ch:
                    break
                inst += ch
            inst_txt = inst.decode("utf-8")
            assert "INSTRUMENTATION_STATUS_CODE: 0" in inst_txt and "OK (1 tests)" in inst_txt, inst_txt

        # Real Android SDK `adb` client interop check if installed on host
        adb_bin = find_adb()
        real_adb_tested = False
        if adb_bin:
            env = os.environ.copy()
            env["ANDROID_ADB_SERVER_PORT"] = str(port)
            dev_out = subprocess.run([adb_bin, "devices"], env=env, capture_output=True, text=True, check=True, timeout=10).stdout
            assert f"bloodsim:{port}" in dev_out, dev_out
            sdk_out = subprocess.run([adb_bin, "shell", "getprop", "ro.build.version.sdk"], env=env, capture_output=True, text=True, check=True, timeout=10).stdout.strip()
            assert sdk_out == "36", sdk_out
            pull_dst = work / "pulled.bin"
            subprocess.run([adb_bin, "push", str(work / "fixtures.har"), "/data/local/tmp/up.har"], env=env, capture_output=True, text=True, check=True, timeout=10)
            subprocess.run([adb_bin, "pull", "/data/local/tmp/up.har", str(pull_dst)], env=env, capture_output=True, text=True, check=True, timeout=10)
            assert pull_dst.read_bytes() == (work / "fixtures.har").read_bytes()
            cap = subprocess.run([adb_bin, "exec-out", "screencap", "-p"], env=env, capture_output=True, check=True, timeout=10).stdout
            assert cap.startswith(PNG_MAGIC)
            inst_cmd = [adb_bin, "shell", "am", "instrument", "-w", "-r"] + (inst_filter.split() if inst_filter else [])
            inst_out = subprocess.run(inst_cmd, env=env, capture_output=True, text=True, check=True, timeout=10).stdout
            assert "INSTRUMENTATION_STATUS_CODE: 0" in inst_out, inst_out
            real_adb_tested = True

        with adb_req(port, "host:kill"):
            pass
        proc.wait(timeout=10)
        print(f"PASS adb-bridge: wire_protocol=OK real_sdk_adb={'OK' if real_adb_tested else 'skipped'}")
        return {"real_adb_tested": real_adb_tested}
    finally:
        if proc.poll() is None:
            proc.kill()


def test_real_elf64_and_rn_hermes(bloodsim: str, work: pathlib.Path, require_d8: bool) -> dict:
    cc = find_cc()
    javac = shutil.which("javac")
    d8 = find_d8()
    if os.name != "posix" or not cc or not (sys.platform.startswith("linux")):
        print("SKIP real-elf64: Linux host with gcc/clang required")
        return {"skipped": True}
    if not (javac and d8):
        if require_d8:
            raise RuntimeError("javac/d8 required for ELF64 APK tests")
        print("SKIP real-elf64: javac/d8 missing")
        return {"skipped": True}

    elf_dir = work / "elf_build"
    elf_dir.mkdir(parents=True, exist_ok=True)
    host_abi = "arm64-v8a" if os.uname().machine in ("aarch64", "arm64") else "x86_64"

    # 1. Build libandroidx_graphics_path.so (JNI_OnLoad + RegisterNatives + libm sqrt + __android_log_print + Mode A)
    gp_src = elf_dir / "graphics_path.c"
    gp_so = elf_dir / "libandroidx_graphics_path.so"
    gp_src.write_text(
        """
#include <math.h>
#include <stdint.h>
extern int __android_log_print(int prio, const char* tag, const char* fmt);
typedef struct { const char* name; const char* sig; void* fnPtr; } JNINativeMethod;
typedef struct JNIEnv_ { void** functions; } JNIEnv;
typedef struct JavaVM_ { void** functions; } JavaVM;
static int g_counter = 0;
int64_t nativeMeasurePath(int64_t a, int64_t b, int64_t unused) {
    (void)unused;
    g_counter += 1;
    __android_log_print(4, "GraphicsPath", "measure");
    return (int64_t)sqrt((double)(a * a + b * b));
}
static JNINativeMethod g_methods[] = {
    { "nativeMeasurePath", "(JJJ)J", (void*)nativeMeasurePath }
};
int32_t JNI_OnLoad(JavaVM* vm, void* reserved) {
    (void)reserved;
    JNIEnv* env = 0;
    int (*get_env)(JavaVM*, JNIEnv**, int32_t) = (int (*)(JavaVM*, JNIEnv**, int32_t))vm->functions[6];
    if (get_env(vm, &env, 0x00010006) != 0 || !env) return -1;
    void* (*find_cls)(JNIEnv*, const char*) = (void* (*)(JNIEnv*, const char*))env->functions[6];
    int (*reg_nat)(JNIEnv*, void*, JNINativeMethod*, int32_t) = (int (*)(JNIEnv*, void*, JNINativeMethod*, int32_t))env->functions[215];
    void* cls = find_cls(env, "androidx/graphics/path/PathIterator");
    if (reg_nat(env, cls, g_methods, 1) != 0) return -1;
    return 0x00010006;
}
""",
        encoding="utf-8",
    )
    subprocess.run([cc, "-shared", "-fPIC", "-O2", str(gp_src), "-lm", "-o", str(gp_so)], check=True)
    gp_dex = make_dummy_dex(
        javac,
        d8,
        {"GraphicsPathApp.java": "public class GraphicsPathApp { public static void boot() {} }\n"},
        work / "gp_dex",
    )
    gp_apk = work / "GraphicsPathApp.apk"
    with zipfile.ZipFile(gp_apk, "w") as z:
        z.writestr("classes.dex", gp_dex)
        z.writestr(f"lib/{host_abi}/libandroidx_graphics_path.so", gp_so.read_bytes())

    gp_compat = json.loads(subprocess.run([bloodsim, "compat", str(gp_apk), "--json"], capture_output=True, text=True, check=True).stdout)
    assert gp_compat["compatible"] and gp_compat["predicted_mode"] == "ModeA_Deterministic", gp_compat
    gp_ver = json.loads(subprocess.run([bloodsim, "elf-verify", str(gp_apk)], capture_output=True, text=True, check=True).stdout)
    assert gp_ver["libs_loaded"] == 1 and gp_ver["jni_onload_version"] == 65542 and gp_ver["native_result"] == 5 and gp_ver["vm_mode"] == "ModeA_Deterministic", gp_ver

    # 2. Build libhermes.so + libreactnativejni.so (DT_NEEDED + real pthread_create -> Mode B escalation)
    hm_src = elf_dir / "hermes.c"
    hm_so = elf_dir / "libhermes.so"
    hm_src.write_text("int hermes_compute(int x) { return x * 2 + 10; }\n", encoding="utf-8")
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-Wl,-soname,libhermes.so", str(hm_src), "-o", str(hm_so)], check=True)

    rn_src = elf_dir / "reactnativejni.c"
    rn_so = elf_dir / "libreactnativejni.so"
    rn_src.write_text(
        """
#include <pthread.h>
#include <stdint.h>
extern int hermes_compute(int x);
typedef struct JNIEnv_ { void** functions; } JNIEnv;
typedef struct JavaVM_ { void** functions; } JavaVM;
static void* worker_fn(void* arg) {
    int* out = (int*)arg;
    *out = hermes_compute(16); // 16 * 2 + 10 = 42
    return 0;
}
int64_t nativeEvalBundle(int64_t a, int64_t b, int64_t c) {
    (void)a; (void)b; (void)c;
    int result = 0;
    pthread_t th;
    if (pthread_create(&th, 0, worker_fn, &result) != 0) return -1;
    pthread_join(th, 0);
    return (int64_t)result;
}
int32_t JNI_OnLoad(JavaVM* vm, void* reserved) {
    (void)vm; (void)reserved;
    return 0x00010006;
}
""",
        encoding="utf-8",
    )
    subprocess.run(
        [cc, "-shared", "-fPIC", "-O2", "-Wl,-soname,libreactnativejni.so", str(rn_src), "-L", str(elf_dir), "-lhermes", "-lpthread", "-o", str(rn_so)],
        check=True,
    )
    rn_dex = make_dummy_dex(
        javac,
        d8,
        {
            "com/facebook/hermes/reactexecutor/HermesExecutor.java": (
                "package com.facebook.hermes.reactexecutor;\n"
                "public class HermesExecutor { public static native int evalBundle(); }\n"
            ),
            "ReactNativeApp.java": (
                "import com.facebook.hermes.reactexecutor.HermesExecutor;\n"
                "public class ReactNativeApp {\n"
                "  public static void boot() {\n"
                "    System.loadLibrary(\"hermes\");\n"
                "    HermesExecutor.evalBundle();\n"
                "  }\n"
                "}\n"
            ),
        },
        work / "rn_dex",
    )
    rn_apk = work / "ReactNativeHermesApp.apk"
    with zipfile.ZipFile(rn_apk, "w") as z:
        z.writestr("classes.dex", rn_dex)
        z.writestr("assets/index.android.bundle", "renderText('Hello Hermes');renderButton('Tap RN');")
        z.writestr(f"lib/{host_abi}/libhermes.so", hm_so.read_bytes())
        z.writestr(f"lib/{host_abi}/libreactnativejni.so", rn_so.read_bytes())

    rn_compat = json.loads(subprocess.run([bloodsim, "compat", str(rn_apk), "--json"], capture_output=True, text=True, check=True).stdout)
    assert rn_compat["has_rn_bundle"] and rn_compat["predicted_mode"] == "ModeB_MultiThread", rn_compat

    rn_ver = json.loads(subprocess.run([bloodsim, "elf-verify", str(rn_apk)], capture_output=True, text=True, check=True).stdout)
    assert rn_ver["libs_loaded"] == 2 and rn_ver["pthread_create_count"] >= 1 and rn_ver["native_result"] == 42 and rn_ver["vm_mode"] == "ModeB_MultiThread", rn_ver

    # Headless MCP validation on ReactNativeHermesApp.apk (Mode B -32010 + RN UI tree without Metro)
    meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}
    mcp_in = "\n".join(
        json.dumps(m)
        for m in [
            {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": meta}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "session_status", "arguments": {}, "_meta": meta}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "ui_tree", "arguments": {}, "_meta": meta}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "checkpoint_rewind", "arguments": {"checkpoint_id": "cp_0"}, "_meta": meta}},
        ]
    ) + "\n"
    mcp_out = subprocess.run([bloodsim, "run", str(rn_apk), "--headless", "--mcp"], input=mcp_in, capture_output=True, text=True, check=True).stdout
    lines = [json.loads(x) for x in mcp_out.strip().splitlines() if x.strip()]
    by_id = {x["id"]: x for x in lines if "id" in x}
    st_txt = by_id[2]["result"]["content"][0]["text"]
    tree_txt = by_id[3]["result"]["content"][0]["text"]
    assert "ModeB_MultiThread" in st_txt, st_txt
    assert "Hello Hermes" in tree_txt and "Tap RN" in tree_txt and "react_native" in tree_txt, tree_txt
    assert by_id[4]["error"]["code"] == -32010, by_id[4]

    # LiveAttached mode on ReactNativeHermesApp.apk
    lp = free_port()
    lshm = work / "rn_live.shm"
    prod = subprocess.Popen([bloodsim, "serve-live", str(rn_apk), "--port", str(lp), "--shm", str(lshm)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert prod.stdout is not None
        assert prod.stdout.readline().startswith("READY ")
        att = subprocess.run([bloodsim, "attach", "--port", str(lp), "--shm", str(lshm), "--script", "ATTACH;DETACH;QUIT"], capture_output=True, text=True, check=True).stdout
        assert "SHM_VERIFIED magic=BSIMFB01" in att and "nonzero=true" in att, att
        prod.wait(timeout=10)
    finally:
        if prod.poll() is None:
            prod.kill()

    print(
        f"PASS real-elf64-rn: graphics_path(relocs={gp_ver['relocations']},sqrt={gp_ver['native_result']},mode={gp_ver['vm_mode']}) "
        f"| rn_hermes(libs={rn_ver['libs_loaded']},relocs={rn_ver['relocations']},pthread={rn_ver['pthread_create_count']},res={rn_ver['native_result']},mode={rn_ver['vm_mode']},mcp_-32010=OK,live_attach=OK)"
    )
    return {"graphics_path": gp_ver, "rn_hermes": rn_ver}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bloodsim", required=True)
    parser.add_argument("--require-d8", action="store_true")
    parser.add_argument("--rn-apk", default="")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="bloodsim-p3-") as td:
        work = pathlib.Path(td)
        test_tier2_cache(args.bloodsim, work)
        test_parallel_and_har(args.bloodsim, work, args.require_d8)
        test_web_preview_serve(args.bloodsim, work)
        test_adb_bridge(args.bloodsim, work, args.require_d8)
        test_real_elf64_and_rn_hermes(args.bloodsim, work, args.require_d8)

    if args.rn_apk:
        if pathlib.Path(args.rn_apk).exists():
            rep = subprocess.run([args.bloodsim, "compat", args.rn_apk, "--json"], capture_output=True, text=True, check=True).stdout.strip()
            print(f"EXTERNAL rn-apk compat: {rep}")
        else:
            print(f"SKIP external rn-apk: {args.rn_apk} not found on host")
    else:
        print("SKIP external upstream React Native APK: not installed on host (skipped)")

    print("ALL PHASE 3 CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
