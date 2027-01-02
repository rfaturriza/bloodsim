#!/usr/bin/env python3
"""
Real Open-Source / F-Droid / GitHub Release APK Smoke Harness (ADR-0006 compliant).

Downloads pinned, publicly released open-source Android APKs into a temporary
directory (never committed to Git) and verifies BloodSim's real-world compatibility:
  1. Android XML / AndroidX: aglose/apksim testapp (v0.109.0)
  2. Flutter (3.24+ x86_64): map-os/map-os-app-flutter (v2.0.2)
  3. Flutter (3.27+ x86_64): Piwigo/piwigo-flutter-app (v2.4.4)
  4. React Native (Hermes release): revtel/react-native-nfc-rewriter (v0.7.0)

Usage:
  python3 scripts/oss-apk-smoke.py --bloodsim /tmp/bloodsim [--only xml,flutter,rn]
"""

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

UA = "Mozilla/5.0 (compatible; BloodSim-CI/1.0)"

OSS_APKS = [
    {
        "id": "xml-androidx",
        "stack": "xml",
        "name": "apksim-testapp v0.109.0 (AndroidX)",
        "url": "https://github.com/aglose/apksim/releases/download/v0.109.0/apksim-testapp-0.109.0.apk",
        "expect_rn": False,
        "min_dex": 1,
    },
    {
        "id": "flutter-mapos",
        "stack": "flutter",
        "name": "map-os-app-flutter v2.0.2 (Flutter x86_64)",
        "url": "https://github.com/map-os/map-os-app-flutter/releases/download/v2.0.2/app-x86_64-release.apk",
        "expect_rn": False,
        "min_dex": 1,
        "expect_libs": ["libapp.so", "libflutter.so"],
    },
    {
        "id": "flutter-piwigo",
        "stack": "flutter",
        "name": "piwigo-flutter-app v2.4.4 (Flutter 3.27+ x86_64)",
        "url": "https://github.com/Piwigo/piwigo-flutter-app/releases/download/v2.4.4/app-x86_64-release.apk",
        "expect_rn": False,
        "min_dex": 1,
        "expect_libs": ["libapp.so", "libflutter.so"],
    },
    {
        "id": "rn-nfc-rewriter",
        "stack": "rn",
        "name": "react-native-nfc-rewriter v0.7.0 (React Native Hermes)",
        "url": "https://github.com/revtel/react-native-nfc-rewriter/releases/download/v0.7.0/app-release.apk",
        "expect_rn": True,
        "min_dex": 1,
    },
]


def host_android_abi() -> str:
    m = platform.machine().lower()
    if m in ("arm64", "aarch64"):
        return "arm64-v8a"
    return "x86_64"


def download(url: str, dst: Path) -> None:
    if dst.exists() and dst.stat().st_size > 1024:
        return
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as resp, open(dst, "wb") as out:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            out.write(chunk)


def main() -> int:
    ap = argparse.ArgumentParser(description="Smoke-test real open-source APKs with bloodsim")
    ap.add_argument("--bloodsim", default="/tmp/bloodsim", help="Path to bloodsim binary")
    ap.add_argument("--cache-dir", default="", help="Optional cache directory for downloaded APKs")
    ap.add_argument("--only", default="", help="Comma-separated stacks to test: xml,flutter,rn")
    args = ap.parse_args()

    wanted = {s.strip().lower() for s in args.only.split(",") if s.strip()} if args.only else None
    abi = host_android_abi()

    def run_all(work: Path) -> int:
        checked = 0
        for spec in OSS_APKS:
            if wanted and spec["stack"] not in wanted:
                continue
            apk_path = work / f"{spec['id']}.apk"
            print(f"[download] {spec['name']} ...")
            download(spec["url"], apk_path)
            size_mb = apk_path.stat().st_size / (1024 * 1024)

            res = subprocess.run(
                [args.bloodsim, "compat", str(apk_path), "--json"],
                capture_output=True, text=True, check=True, timeout=120,
            )
            compat = json.loads(res.stdout)
            assert compat["dex_count"] >= spec["min_dex"], (spec["id"], compat)
            if spec.get("expect_rn"):
                assert compat.get("has_rn_bundle") is True, (spec["id"], "expected RN/Hermes bundle", compat)

            lib_names = [Path(lib["path"]).name for lib in compat.get("libs", [])]
            for req_lib in spec.get("expect_libs", []):
                if abi == "x86_64":
                    assert req_lib in lib_names, (spec["id"], f"missing {req_lib}", lib_names)

            app_libs = [l for l in compat.get("libs", []) if Path(l["path"]).name == "libapp.so"]
            for al in app_libs:
                assert len(al.get("unresolved_symbols", [])) == 0, (spec["id"], al)

            print(
                f"  PASS {spec['id']} ({size_mb:.1f} MB): "
                f"dex={compat['dex_count']} libs={len(compat.get('libs', []))} "
                f"rn_bundle={compat.get('has_rn_bundle')} mode={compat.get('predicted_mode')}"
            )
            checked += 1

        print(f"OK oss-apk-smoke: {checked}/{checked} real open-source APKs verified (host_abi={abi})")
        return 0

    if args.cache_dir:
        cdir = Path(args.cache_dir)
        cdir.mkdir(parents=True, exist_ok=True)
        return run_all(cdir)
    with tempfile.TemporaryDirectory(prefix="bloodsim-oss-apks-", ignore_cleanup_errors=True) as td:
        return run_all(Path(td))


if __name__ == "__main__":
    raise SystemExit(main())
