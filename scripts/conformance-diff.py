#!/usr/bin/env python3
"""Differential conformance harness comparing bloodsim against OpenJDK 21 / d8 --min-api 36 / optional Android Emulator."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

METHODS = [
    ("testIntOverflowWrap", "I"),
    ("testLongArithmetic", "J"),
    ("testDivByZeroCatch", "I"),
    ("testTypedCatchHierarchy", "I"),
    ("testReturnInsideTry", "I"),
    ("testVirtualAndInterfaceDispatch", "I"),
    ("testCheckCastAndInstanceOf", "I"),
    ("testSwitches", "I"),
    ("testArraysAndBoundsCatch", "I"),
    ("testClinitStaticFields", "I"),
    ("testReflectionAndSystemArraycopy", "I"),
    ("testLoopHotIc", "I"),
]


def find_d8() -> str | None:
    on_path = shutil.which("d8")
    if on_path:
        return on_path
    candidates = [
        "/opt/android-sdk/build-tools/35.0.0/d8",
        "/opt/android-sdk/build-tools/34.0.0/d8",
        "/opt/android-sdk/cmdline-tools/latest/bin/d8",
    ]
    for c in candidates:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="bloodsim Phase 1 differential conformance harness")
    parser.add_argument("--bloodsim", required=True, help="Path to bloodsim executable")
    parser.add_argument("--require-d8", action="store_true", help="Fail if javac/d8 are unavailable")
    parser.add_argument("--write-oracle", help="Write verified JVM oracle JSON to this path")
    parser.add_argument("--emulator", action="store_true", help="Also run classes.dex via adb shell dalvikvm if device attached")
    args = parser.parse_args()

    repo_root = pathlib.Path(__file__).resolve().parent.parent
    java_src = repo_root / "conformance" / "ConformanceSuite.java"

    # 1. Run built-in Pure-Blood conformance suite
    proc = subprocess.run(
        [args.bloodsim, "conformance", "--json"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        print(f"FAIL: bloodsim conformance exited {proc.returncode}:\n{proc.stdout}\n{proc.stderr}", file=sys.stderr)
        return 1
    builtin = json.loads(proc.stdout.strip())
    if builtin.get("failed", -1) != 0:
        print(f"FAIL: built-in conformance reported failures: {builtin}", file=sys.stderr)
        return 1
    print(f"PASS builtin conformance: passed={builtin.get('passed')} failed={builtin.get('failed')}")

    # 2. Differential javac + d8 --min-api 36 vs OpenJDK oracle
    javac = shutil.which("javac")
    java = shutil.which("java")
    d8 = find_d8()
    if not (javac and java and d8):
        msg = f"SKIP d8 differential (javac={bool(javac)} java={bool(java)} d8={bool(d8)})"
        if args.require_d8:
            print(f"FAIL: {msg}", file=sys.stderr)
            return 1
        print(msg)
        return 0

    with tempfile.TemporaryDirectory(prefix="bloodsim-conf-") as tmp:
        tmp_path = pathlib.Path(tmp)
        classes_dir = tmp_path / "classes"
        dex_dir = tmp_path / "dex"
        classes_dir.mkdir()
        dex_dir.mkdir()

        subprocess.run(
            [javac, "--release", "17", "-d", str(classes_dir), str(java_src)],
            check=True,
        )
        class_files = sorted(str(p) for p in classes_dir.glob("*.class"))
        subprocess.run(
            [d8, "--min-api", "36", "--output", str(dex_dir)] + class_files,
            check=True,
        )
        dex_file = dex_dir / "classes.dex"
        if not dex_file.is_file():
            print("FAIL: d8 did not produce classes.dex", file=sys.stderr)
            return 1
        dex_magic = dex_file.read_bytes()[:8].decode("ascii", errors="replace").replace("\n", "\\n").replace("\x00", "")
        print(f"Compiled real DEX: {dex_file.stat().st_size} bytes, magic={dex_magic}")

        oracle_proc = subprocess.run(
            [java, "-cp", str(classes_dir), "ConformanceSuite"],
            capture_output=True,
            text=True,
            check=True,
        )
        oracle = json.loads(oracle_proc.stdout.strip())
        if args.write_oracle:
            out_path = pathlib.Path(args.write_oracle)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(oracle, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        mismatches = 0
        for method, shorty in METHODS:
            bs_proc = subprocess.run(
                [args.bloodsim, "exec-dex", str(dex_file), "LConformanceSuite;", method, shorty],
                capture_output=True,
                text=True,
                check=False,
            )
            if bs_proc.returncode != 0:
                print(f"FAIL {method}: exit={bs_proc.returncode} stdout={bs_proc.stdout!r} stderr={bs_proc.stderr!r}", file=sys.stderr)
                mismatches += 1
                continue
            actual = json.loads(bs_proc.stdout.strip())
            expected = oracle[method]
            if actual.get("status") != "ok" or actual.get("kind") != expected["kind"] or actual.get("value") != expected["value"]:
                print(f"MISMATCH {method}: expected={expected} actual={actual}", file=sys.stderr)
                mismatches += 1
            else:
                print(f"  OK {method} ({shorty}) -> {actual['value']}")

        if args.emulator:
            adb = shutil.which("adb") or "/opt/android-sdk/platform-tools/adb"
            if os.path.isfile(adb):
                dev = subprocess.run([adb, "devices"], capture_output=True, text=True, check=False)
                lines = [ln for ln in dev.stdout.splitlines()[1:] if ln.strip().endswith("\tdevice")]
                if lines:
                    subprocess.run([adb, "push", str(dex_file), "/data/local/tmp/classes.dex"], check=True)
                    emu_proc = subprocess.run(
                        [adb, "shell", "dalvikvm", "-cp", "/data/local/tmp/classes.dex", "ConformanceSuite"],
                        capture_output=True,
                        text=True,
                        check=True,
                    )
                    emu_out = json.loads(emu_proc.stdout.strip())
                    if emu_out != oracle:
                        print(f"MISMATCH emulator vs oracle: emu={emu_out} oracle={oracle}", file=sys.stderr)
                        mismatches += 1
                    else:
                        print("PASS emulator dalvikvm oracle matches 12/12")
                else:
                    print("SKIP --emulator (no booted adb device attached)")

        if mismatches:
            print(f"FAIL: {mismatches} differential mismatch(es)", file=sys.stderr)
            return 1
        print(f"PASS d8 differential conformance: {len(METHODS)}/{len(METHODS)} matched OpenJDK 21 oracle (magic={dex_magic})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
