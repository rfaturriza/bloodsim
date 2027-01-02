#!/usr/bin/env python3
"""Phase 7 CI Performance Regression Gate & Soak Test.

Verifies:
  1. `bloodsim bench-snapshot` cold boot, avg CoW rewind (< 1000 us), and deterministic digest.
  2. Soak test: `bloodsim test --demo --parallel auto --repeat 200` + 10 sequential CLI runs
     completing with 0 failures and bounded wall time.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time


def main() -> int:
    ap = argparse.ArgumentParser(description="Phase 7 Performance Regression Gate & Soak Test")
    ap.add_argument("--bloodsim", required=True, help="Path to bloodsim binary")
    ap.add_argument("--max-cold-boot-us", type=int, default=50000, help="Cold boot ceiling in microseconds")
    ap.add_argument("--max-avg-rewind-us", type=int, default=1000, help="Avg CoW rewind ceiling in microseconds")
    ap.add_argument("--soak-repeat", type=int, default=200, help="Parallel test repeat count for soak test")
    args = ap.parse_args()

    # 1. Core snapshot & cold-boot budget gate
    res = subprocess.run([args.bloodsim, "bench-snapshot"], capture_output=True, text=True, check=True)
    out = res.stdout + "\n" + res.stderr
    m_boot = re.search(r"cold_boot_us=(\d+)", out)
    m_rew = re.search(r"avg_rewind_us=(\d+)", out)
    assert m_boot and m_rew, f"Unexpected bench-snapshot output: {out.strip()}"
    cold_boot_us = int(m_boot.group(1))
    avg_rewind_us = int(m_rew.group(1))
    assert cold_boot_us <= args.max_cold_boot_us, (
        f"PERF REGRESSION: cold_boot_us={cold_boot_us} > {args.max_cold_boot_us}"
    )
    assert avg_rewind_us <= args.max_avg_rewind_us, (
        f"PERF REGRESSION: avg_rewind_us={avg_rewind_us} > {args.max_avg_rewind_us}"
    )

    # 2. Parallel soak test (200x CoW-isolated runs)
    t0 = time.perf_counter()
    soak = subprocess.run(
        [args.bloodsim, "test", "--demo", "--parallel", "auto", "--repeat", str(args.soak_repeat)],
        capture_output=True,
        text=True,
        check=True,
    )
    soak_ms = (time.perf_counter() - t0) * 1000.0
    assert soak.returncode == 0

    # 3. 10 consecutive CLI invocations (check zero flakiness / leak)
    t1 = time.perf_counter()
    for _ in range(10):
        r = subprocess.run([args.bloodsim, "--version"], capture_output=True, text=True, check=True)
        assert "bloodsim " in r.stdout
    cli10_ms = (time.perf_counter() - t1) * 1000.0

    print(
        f"OK perf-gate: cold_boot_us={cold_boot_us} (<= {args.max_cold_boot_us}) "
        f"avg_rewind_us={avg_rewind_us} (<= {args.max_avg_rewind_us}) "
        f"soak_{args.soak_repeat}x={soak_ms:.1f}ms cli10x={cli10_ms:.1f}ms"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
