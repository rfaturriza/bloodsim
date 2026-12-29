#!/usr/bin/env python3
"""Head-to-head benchmark & external-artifact verification: bloodsim vs aglose/apksim.

Verifies (using external artifacts staged outside the git repository):
  1. Disk footprint (single bloodsim binary vs unpacked apksim distribution + optional libSkiaSharp.so).
  2. Real Skia C-API (libSkiaSharp.so) draw dispatch with exact pixel verification (zero Cairo fallback).
  3. Real AOSP API 36 android.jar resources.arsc parsing (180,915 strings, 7 packages) + Ed25519 offline setup.
  4. Interleaved 5-run `compat --json` head-to-head benchmark (os.wait4 wall ms + peak RSS MB) on real APKs.
  5. Headless launch/UI/screenshot benchmark (clearly labeling shared vs tool-specific workloads).
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import pathlib
import re
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile


def dir_size_bytes(path: pathlib.Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for fn in files:
            fp = os.path.join(root, fn)
            if not os.path.islink(fp):
                total += os.path.getsize(fp)
    return total


def run_wait4(cmd: list[str], stdin_bytes: bytes | None = None, timeout_s: float = 60.0) -> tuple[float, float, bytes, bytes, int]:
    """Run cmd and return (wall_ms, peak_rss_mb, stdout, stderr, returncode)."""
    t0 = time.perf_counter_ns()
    if hasattr(os, "wait4") and stdin_bytes is None:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdout is not None and proc.stderr is not None
        out = bytearray()
        err = bytearray()
        # Drain pipes via communicate-like helper after reaping? Avoid deadlock using threads.
        import threading

        def drain(stream, buf: bytearray) -> None:
            while True:
                chunk = stream.read(65536)
                if not chunk:
                    break
                buf.extend(chunk)

        t_out = threading.Thread(target=drain, args=(proc.stdout, out), daemon=True)
        t_err = threading.Thread(target=drain, args=(proc.stderr, err), daemon=True)
        t_out.start()
        t_err.start()
        _, status, rusage = os.wait4(proc.pid, 0)
        t_out.join(timeout=timeout_s)
        t_err.join(timeout=timeout_s)
        dt_ms = (time.perf_counter_ns() - t0) / 1e6
        rc = os.waitstatus_to_exitcode(status)
        rss_mb = (rusage.ru_maxrss / 1024.0) if sys.platform.startswith("linux") else (rusage.ru_maxrss / (1024.0 * 1024.0))
        return dt_ms, rss_mb, bytes(out), bytes(err), rc

    proc_r = subprocess.run(cmd, input=stdin_bytes, capture_output=True, timeout=timeout_s)
    dt_ms = (time.perf_counter_ns() - t0) / 1e6
    rss_mb = 0.0
    if hasattr(os, "wait4"):
        # Approximate via subprocess when stdin is provided: caller can measure dedicated Popen if needed.
        rss_mb = 0.0
    return dt_ms, rss_mb, proc_r.stdout, proc_r.stderr, proc_r.returncode


def run_wait4_stdin(cmd: list[str], stdin_bytes: bytes, timeout_s: float = 60.0) -> tuple[float, float, bytes, bytes, int]:
    """Run cmd with stdin_bytes and capture exact os.wait4 peak RSS."""
    import threading

    t0 = time.perf_counter_ns()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None and proc.stdout is not None and proc.stderr is not None
    out = bytearray()
    err = bytearray()

    def drain(stream, buf: bytearray) -> None:
        while True:
            chunk = stream.read(65536)
            if not chunk:
                break
            buf.extend(chunk)

    def feed() -> None:
        try:
            proc.stdin.write(stdin_bytes)
            proc.stdin.flush()
        finally:
            proc.stdin.close()

    t_out = threading.Thread(target=drain, args=(proc.stdout, out), daemon=True)
    t_err = threading.Thread(target=drain, args=(proc.stderr, err), daemon=True)
    t_in = threading.Thread(target=feed, daemon=True)
    t_out.start()
    t_err.start()
    t_in.start()
    if hasattr(os, "wait4"):
        _, status, rusage = os.wait4(proc.pid, 0)
        rc = os.waitstatus_to_exitcode(status)
        rss_mb = (rusage.ru_maxrss / 1024.0) if sys.platform.startswith("linux") else (rusage.ru_maxrss / (1024.0 * 1024.0))
    else:
        rc = proc.wait(timeout=timeout_s)
        rss_mb = 0.0
    t_in.join(timeout=timeout_s)
    t_out.join(timeout=timeout_s)
    t_err.join(timeout=timeout_s)
    dt_ms = (time.perf_counter_ns() - t0) / 1e6
    return dt_ms, rss_mb, bytes(out), bytes(err), rc


def bench_compat_pair(bloodsim: str, apksim: str, apk: str, runs: int) -> dict:
    # Warm-up 1 run each (excluded from median)
    b_warm = run_wait4([bloodsim, "compat", apk, "--json"])
    a_warm = run_wait4([apksim, "compat", apk, "--json"])
    if b_warm[4] != 0:
        raise RuntimeError(f"bloodsim compat failed on {apk}: {b_warm[3].decode(errors='replace')}")
    if a_warm[4] != 0:
        raise RuntimeError(f"apksim compat failed on {apk}: {a_warm[3].decode(errors='replace')}")

    b_times, b_rss = [], []
    a_times, a_rss = [], []
    b_last = b_warm[2]
    a_last = a_warm[2]

    for i in range(runs):
        if i % 2 == 0:
            dt, rss, out, _, rc = run_wait4([bloodsim, "compat", apk, "--json"])
            assert rc == 0
            b_times.append(dt); b_rss.append(rss); b_last = out
            dt, rss, out, _, rc = run_wait4([apksim, "compat", apk, "--json"])
            assert rc == 0
            a_times.append(dt); a_rss.append(rss); a_last = out
        else:
            dt, rss, out, _, rc = run_wait4([apksim, "compat", apk, "--json"])
            assert rc == 0
            a_times.append(dt); a_rss.append(rss); a_last = out
            dt, rss, out, _, rc = run_wait4([bloodsim, "compat", apk, "--json"])
            assert rc == 0
            b_times.append(dt); b_rss.append(rss); b_last = out

    b_data = json.loads(b_last.decode("utf-8"))
    a_data = json.loads(a_last.decode("utf-8"))
    x64 = [l for l in b_data["libs"] if l["abi"] == "x86_64"]
    syms = collections.Counter()
    for l in x64:
        for s in l["unresolved_symbols"]:
            syms[s] += 1

    return {
        "apk": os.path.basename(apk),
        "apk_bytes": os.path.getsize(apk),
        "runs": runs,
        "bloodsim": {
            "wall_median_ms": round(statistics.median(b_times), 2),
            "wall_min_ms": round(min(b_times), 2),
            "wall_max_ms": round(max(b_times), 2),
            "peak_rss_median_mb": round(statistics.median(b_rss), 2),
            "dex_count": b_data["dex_count"],
            "has_rn_bundle": b_data["has_rn_bundle"],
            "predicted_mode": b_data["predicted_mode"],
            "elf64_libs_total": len(b_data["libs"]),
            "x86_64_libs": len(x64),
            "apk_resolved_edges_x86_64": sum(l.get("apk_resolved_count", 0) for l in x64),
            "unique_unresolved_x86_64": len(syms),
            "top_unresolved_x86_64": syms.most_common(8),
            "warnings": len(b_data["warnings"]),
        },
        "apksim": {
            "wall_median_ms": round(statistics.median(a_times), 2),
            "wall_min_ms": round(min(a_times), 2),
            "wall_max_ms": round(max(a_times), 2),
            "peak_rss_median_mb": round(statistics.median(a_rss), 2),
            "dex_count": a_data.get("dexFiles"),
            "verdict": a_data.get("verdict"),
            "findings": len(a_data.get("findings", [])),
        },
        "wall_speedup_x": round(statistics.median(a_times) / max(statistics.median(b_times), 0.01), 2),
        "rss_ratio_x": round(statistics.median(a_rss) / max(statistics.median(b_rss), 0.01), 2),
    }


def bench_apksim_headless_launch(apksim: str, apk: str) -> dict:
    import threading

    t0 = time.perf_counter_ns()
    proc = subprocess.Popen(
        [apksim, "--headless", "--timeout", "30", "--control", "auto", apk],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert proc.stderr is not None and proc.stdout is not None
    port = None
    markers: dict[str, int] = {}
    out_buf: list[str] = []

    def drain_out() -> None:
        for ln in proc.stdout:
            out_buf.append(ln)

    t_out = threading.Thread(target=drain_out, daemon=True)
    t_out.start()

    stderr_tail: list[str] = []
    for line in proc.stderr:
        s = line.rstrip()
        stderr_tail.append(s)
        if len(stderr_tail) > 20:
            stderr_tail.pop(0)
        m_port = re.search(r"control port (\d+)", s)
        if m_port:
            port = int(m_port.group(1))
        m_mark = re.search(r"\[apksim\]\s+(jvm-main|apk-indexed|framework-ready|first-frame)\s+(\d+)\s*ms", s)
        if m_mark:
            markers[m_mark.group(1)] = int(m_mark.group(2))
        if "framework-ready" in markers or (time.perf_counter_ns() - t0) / 1e9 > 15.0:
            break

    ui_latency_ms = None
    ui_reply = ""
    if port is not None:
        t_ui = time.perf_counter_ns()
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=2) as sock:
                    f = sock.makefile("rw")
                    f.write("ui\n")
                    f.flush()
                    ui_reply = f.readline().strip()
                    ui_latency_ms = (time.perf_counter_ns() - t_ui) / 1e6
                    f.write("quit\n")
                    f.flush()
                break
            except OSError:
                time.sleep(0.05)

    # Keep draining remaining stderr so child exits cleanly
    for _ in proc.stderr:
        pass
    if hasattr(os, "wait4"):
        _, status, rusage = os.wait4(proc.pid, 0)
        rc = os.waitstatus_to_exitcode(status)
        rss_mb = (rusage.ru_maxrss / 1024.0) if sys.platform.startswith("linux") else (rusage.ru_maxrss / (1024.0 * 1024.0))
    else:
        rc = proc.wait(timeout=15)
        rss_mb = 0.0
    t_out.join(timeout=5)
    total_ms = (time.perf_counter_ns() - t0) / 1e6
    return {
        "workload": f"apksim-specific: {os.path.basename(apk)} (30 MB AndroidX/Compose)",
        "markers_ms": markers,
        "ui_query_after_ready_ms": round(ui_latency_ms, 2) if ui_latency_ms is not None else None,
        "ui_reply_len": len(ui_reply),
        "total_wall_ms": round(total_ms, 2),
        "peak_rss_mb": round(rss_mb, 2),
        "returncode": rc,
    }


def bench_bloodsim_headless_mcp(bloodsim: str, apk_arg: str, label: str) -> dict:
    meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": meta}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "ui_tree", "arguments": {}, "_meta": meta}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "screenshot", "arguments": {}, "_meta": meta}},
    ]
    payload = ("\n".join(json.dumps(r, separators=(",", ":")) for r in reqs) + "\n").encode("utf-8")
    dt, rss, out, err, rc = run_wait4_stdin([bloodsim, "run", apk_arg, "--headless", "--mcp"], payload)
    if rc != 0:
        raise RuntimeError(f"bloodsim headless mcp failed: {err.decode(errors='replace')}")
    lines = [ln for ln in out.decode("utf-8").splitlines() if ln.strip()]
    assert len(lines) == 3, f"Expected 3 MCP replies, got {len(lines)}"
    return {
        "workload": label,
        "wall_ms_with_ui_and_png": round(dt, 2),
        "peak_rss_mb": round(rss, 2),
        "mcp_replies": len(lines),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bloodsim", default="/tmp/bloodsim")
    ap.add_argument("--apksim-dir", required=True)
    ap.add_argument("--skia-lib", required=True)
    ap.add_argument("--android-jar", required=True)
    ap.add_argument("--apksim-apk", required=True)
    ap.add_argument("--rn-apk", required=True)
    ap.add_argument("--flutter-apk", default="")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--json-out", default="")
    args = ap.parse_args()

    apksim_dir = pathlib.Path(args.apksim_dir)
    apksim_candidates = list(apksim_dir.rglob("apksim"))
    apksim_bin = next((str(p) for p in apksim_candidates if p.is_file() and os.access(p, os.X_OK)), "")
    if not apksim_bin:
        raise RuntimeError(f"Could not find executable apksim inside {apksim_dir}")

    report: dict = {"host": f"{sys.platform}/{os.uname().machine if hasattr(os, 'uname') else 'unknown'}"}

    # 1. Footprint
    bs_bytes = os.path.getsize(args.bloodsim)
    skia_bytes = os.path.getsize(args.skia_lib)
    apksim_dist_bytes = dir_size_bytes(apksim_dir)
    report["footprint"] = {
        "bloodsim_bin_bytes": bs_bytes,
        "bloodsim_bin_mb": round(bs_bytes / (1024 * 1024), 2),
        "libSkiaSharp_bytes": skia_bytes,
        "libSkiaSharp_mb": round(skia_bytes / (1024 * 1024), 2),
        "apksim_unpacked_bytes": apksim_dist_bytes,
        "apksim_unpacked_mb": round(apksim_dist_bytes / (1024 * 1024), 2),
        "ratio_apksim_vs_bloodsim_x": round(apksim_dist_bytes / bs_bytes, 1),
        "ratio_apksim_vs_bloodsim_plus_skia_x": round(apksim_dist_bytes / (bs_bytes + skia_bytes), 1),
    }

    # 2. Real Skia C-API rasterization
    sk_out = subprocess.run(
        [args.bloodsim, "render-probe", "--skia", args.skia_lib, "--verify-pixels"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert "backend=skia-c " in sk_out and "bytes=16384" in sk_out, sk_out
    assert "px_2_2=26,115,232,255" in sk_out, sk_out
    assert "px_18_18=255,255,255,255" in sk_out, sk_out
    assert "px_32_32=0,200,83,255" in sk_out, sk_out
    fb_out = subprocess.run(
        [args.bloodsim, "render-probe", "--skia", "/nonexistent/libSkiaSharp.so"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert "backend=skia-c bytes=0 fallback=software" in fb_out, fb_out
    report["skia_c"] = {"probe": sk_out, "fail_closed": fb_out}

    # 3. Real AOSP API 36 android.jar ARSC + Ed25519 offline setup
    with tempfile.TemporaryDirectory() as td:
        td_path = pathlib.Path(td)
        info_out = subprocess.run([args.bloodsim, "info", args.android_jar], capture_output=True, text=True, check=True).stdout.strip()
        assert "arsc_strings=180915" in info_out and "arsc_packages=7" in info_out and "pkg0=android" in info_out, info_out
        bundle_zip = td_path / "api36-android-jar.zip"
        cache_dir = td_path / "aosp-cache"
        pack_out = subprocess.run(
            [args.bloodsim, "setup", "--android-jar", args.android_jar, "--out", str(bundle_zip)],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        m_pk = re.search(r"pubkey=([0-9a-f]+)", pack_out)
        assert m_pk, pack_out
        inst_out = subprocess.run(
            [args.bloodsim, "setup", "--offline", str(bundle_zip), "--pubkey", m_pk.group(1), "--cache-dir", str(cache_dir)],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        assert "api=36" in inst_out and "artifacts=3" in inst_out, inst_out
        report["android_jar_api36"] = {
            "info": info_out,
            "pack": pack_out,
            "offline_install": inst_out,
        }

        # 3b. Real libandroidx.graphics.path.so from apksim-testapp in single-lib wrapper
        with zipfile.ZipFile(args.apksim_apk) as z:
            gp_so = z.read("lib/x86_64/libandroidx.graphics.path.so")
        with zipfile.ZipFile(args.rn_apk) as z:
            rn_dex = z.read("classes.dex")
        gp_wrap = td_path / "real_gp.apk"
        with zipfile.ZipFile(gp_wrap, "w") as z:
            z.writestr("classes.dex", rn_dex)
            z.writestr("lib/x86_64/libandroidx.graphics.path.so", gp_so)
        gp_ev = subprocess.run([args.bloodsim, "elf-verify", str(gp_wrap)], capture_output=True, text=True, check=True).stdout.strip()
        gp_json = json.loads(gp_ev)
        assert gp_json["jni_onload_version"] == 65542, gp_json
        assert gp_json["registered_natives"] == 8, gp_json
        assert gp_json["vm_mode"] == "ModeA_Deterministic", gp_json
        report["real_graphics_path_so_load"] = gp_json

    # 4. Head-to-head compat --json benchmark (identical APK inputs)
    testapp_bench = bench_compat_pair(args.bloodsim, apksim_bin, args.apksim_apk, args.runs)
    # Verify real libandroidx.graphics.path.so has 0 unresolved symbols
    ta_raw = json.loads(subprocess.run([args.bloodsim, "compat", args.apksim_apk, "--json"], capture_output=True, text=True, check=True).stdout)
    gp_entries = [l for l in ta_raw["libs"] if l["path"] == "lib/x86_64/libandroidx.graphics.path.so"]
    assert len(gp_entries) == 1 and len(gp_entries[0]["unresolved_symbols"]) == 0, gp_entries
    compat_list = [
        testapp_bench,
        bench_compat_pair(args.bloodsim, apksim_bin, args.rn_apk, args.runs),
    ]
    if args.flutter_apk:
        fl_bench = bench_compat_pair(args.bloodsim, apksim_bin, args.flutter_apk, args.runs)
        fl_raw = json.loads(subprocess.run([args.bloodsim, "compat", args.flutter_apk, "--json"], capture_output=True, text=True, check=True).stdout)
        fl_entries = [l for l in fl_raw["libs"] if l["path"] == "lib/x86_64/libflutter.so"]
        if fl_entries:
            fl_bench["bloodsim"]["libflutter_unresolved"] = len(fl_entries[0]["unresolved_symbols"])
            fl_bench["bloodsim"]["libflutter_remaining_gaps"] = sorted(fl_entries[0]["unresolved_symbols"])
        compat_list.append(fl_bench)
    report["compat_benchmarks"] = compat_list

    # 5. Headless launch benchmark (explicitly labeled tool-specific workloads)
    bs_demo_times, bs_demo_rss = [], []
    for _ in range(3):
        r = bench_bloodsim_headless_mcp(args.bloodsim, "--demo", "bloodsim-specific: --demo (discover + ui_tree + PNG screenshot)")
        bs_demo_times.append(r["wall_ms_with_ui_and_png"])
        bs_demo_rss.append(r["peak_rss_mb"])
    report["headless_launch"] = {
        "apksim_testapp": bench_apksim_headless_launch(apksim_bin, args.apksim_apk),
        "bloodsim_demo_mcp_median": {
            "workload": "bloodsim-specific: --demo (discover + ui_tree + PNG screenshot)",
            "wall_median_ms": round(statistics.median(bs_demo_times), 2),
            "peak_rss_median_mb": round(statistics.median(bs_demo_rss), 2),
        },
        "note": "compat --json runs identical APK inputs; headless launch runs different app payloads (apksim boots 30 MB AndroidX Compose testapp; bloodsim boots built-in --demo) and is shown for architectural comparison only.",
    }

    txt = json.dumps(report, indent=2)
    if args.json_out:
        pathlib.Path(args.json_out).write_text(txt + "\n", encoding="utf-8")
    print(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
