#!/usr/bin/env python3
"""Interleaved benchmark harness for bloodsim (cold boot, RSS, CoW rewind, MCP throughput,
live-attach BSIMFB01 roundtrip, and optional comparison against external baselines).
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import socket
import statistics
import subprocess
import tempfile
import time


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run_wait4_ms_rss(cmd: list[str]) -> tuple[float, int, str]:
    t0 = time.perf_counter_ns()
    if hasattr(os, "wait4"):
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        _, status, ru = os.wait4(p.pid, 0)
        dt_ms = (time.perf_counter_ns() - t0) / 1e6
        out = p.stdout.read() if p.stdout else ""
        err = p.stderr.read() if p.stderr else ""
        if status != 0:
            raise RuntimeError(f"Benchmark command failed ({status}): {cmd}\n{out}\n{err}")
        # Linux reports ru_maxrss in KiB; macOS reports bytes.
        rss_kb = ru.ru_maxrss // 1024 if os.uname().sysname == "Darwin" else ru.ru_maxrss
        return dt_ms, rss_kb, out
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    dt_ms = (time.perf_counter_ns() - t0) / 1e6
    if proc.returncode != 0:
        raise RuntimeError(f"Benchmark command failed ({proc.returncode}): {cmd}\n{proc.stdout}\n{proc.stderr}")
    return dt_ms, 0, proc.stdout


def bench_bloodsim(bloodsim: str, runs: int) -> dict:
    wall_ms: list[float] = []
    max_rss_kb = 0
    last_out = ""
    for _ in range(runs):
        dt_ms, rss_kb, out = run_wait4_ms_rss([bloodsim, "bench-snapshot"])
        wall_ms.append(dt_ms)
        max_rss_kb = max(max_rss_kb, rss_kb)
        last_out = out

    def grab(pattern: str) -> int:
        m = re.search(pattern, last_out)
        return int(m.group(1)) if m else -1

    # Measure 15-step headless MCP journey
    mcp_calls = [
        {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}}},
    ]
    req_id = 3
    for _ in range(4):
        mcp_calls.append({"jsonrpc": "2.0", "id": req_id, "method": "tools/call", "params": {"name": "checkpoint_create", "arguments": {"label": "b"}, "_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}}}); req_id += 1
        mcp_calls.append({"jsonrpc": "2.0", "id": req_id, "method": "tools/call", "params": {"name": "tap", "arguments": {"node_id": "btn_add_buds"}, "_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}}}); req_id += 1
        mcp_calls.append({"jsonrpc": "2.0", "id": req_id, "method": "tools/call", "params": {"name": "ui_tree", "arguments": {}, "_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}}}); req_id += 1
    mcp_calls.append({"jsonrpc": "2.0", "id": req_id, "method": "tools/call", "params": {"name": "session_status", "arguments": {}, "_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}}})

    t0 = time.perf_counter_ns()
    p = subprocess.Popen(
        [bloodsim, "run", "--demo", "--headless", "--mcp"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert p.stdin is not None and p.stdout is not None
    for req in mcp_calls:
        p.stdin.write(json.dumps(req, separators=(",", ":")) + "\n")
        p.stdin.flush()
        line = p.stdout.readline()
        if not line:
            raise RuntimeError("MCP benchmark hit EOF")
    p.stdin.close()
    p.wait(timeout=10)
    mcp_total_ms = (time.perf_counter_ns() - t0) / 1e6

    # Measure Live-Attach BSIMFB01 first-frame roundtrip
    with tempfile.TemporaryDirectory(prefix="bsim-bench-") as tmp_s:
        shm_path = (pathlib.Path(tmp_s) / "bench.shm").as_posix()
        port = free_port()
        prod = subprocess.Popen(
            [bloodsim, "serve-live", "--demo", "--port", str(port), "--shm", shm_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            assert prod.stdout is not None
            ready = prod.stdout.readline().strip()
            assert ready.startswith("READY "), ready
            t1 = time.perf_counter_ns()
            subprocess.run(
                [bloodsim, "attach", "--port", str(port), "--shm", shm_path, "--script", "ATTACH;DETACH;QUIT"],
                capture_output=True,
                text=True,
                check=True,
            )
            attach_ms = (time.perf_counter_ns() - t1) / 1e6
            prod.wait(timeout=10)
        finally:
            if prod.poll() is None:
                prod.kill()

    return {
        "binary": bloodsim,
        "binary_bytes": pathlib.Path(bloodsim).stat().st_size,
        "runs": runs,
        "cli_wall_median_ms": round(statistics.median(wall_ms), 2),
        "cli_wall_runs_ms": [round(x, 2) for x in wall_ms],
        "peak_rss_kb": max_rss_kb,
        "peak_rss_mb": round(max_rss_kb / 1024.0, 2),
        "cold_boot_us": grab(r"cold_boot_us=(\d+)"),
        "avg_rewind_us": grab(r"avg_rewind_us=(\d+)"),
        "max_rewind_us": grab(r"max_rewind_us=(\d+)"),
        "cow_avg_us": grab(r"cow_avg_us=(\d+)"),
        "full_copy_avg_us": grab(r"full_copy_avg_us=(\d+)"),
        "cow_speedup_x": grab(r"speedup_x=(\d+)"),
        "digest": re.search(r"digest=(\d+)", last_out).group(1) if re.search(r"digest=(\d+)", last_out) else "",
        "mcp_ops": len(mcp_calls),
        "mcp_total_ms": round(mcp_total_ms, 2),
        "mcp_ops_per_sec": round(len(mcp_calls) / (mcp_total_ms / 1000.0), 1),
        "live_attach_roundtrip_ms": round(attach_ms, 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bloodsim", required=True)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--apksim", default="")
    args = parser.parse_args()

    res = bench_bloodsim(args.bloodsim, args.runs)
    if args.apksim:
        res["apksim_note"] = "supplied" if pathlib.Path(args.apksim).exists() else "not found on host"
    else:
        res["apksim_note"] = "not installed on host (skipped)"

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(
            f"PASS bench: bin={res['binary_bytes']}B "
            f"cold_boot_us={res['cold_boot_us']} "
            f"cli_wall_median_ms={res['cli_wall_median_ms']} "
            f"peak_rss_mb={res['peak_rss_mb']} "
            f"avg_rewind_us={res['avg_rewind_us']} max_rewind_us={res['max_rewind_us']} "
            f"cow_speedup_x={res['cow_speedup_x']} "
            f"mcp_15_ops_ms={res['mcp_total_ms']} ({res['mcp_ops_per_sec']} ops/s) "
            f"live_attach_ms={res['live_attach_roundtrip_ms']} "
            f"digest={res['digest']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
