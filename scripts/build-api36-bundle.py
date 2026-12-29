#!/usr/bin/env python3
"""Compile BloodSim's clean-room API 36 framework sources (framework/api36/) into
core-oj.dex, framework.dex, and minimal resources.arsc, then package an Ed25519-signed
ADR-0006 offline bundle via `bloodsim setup --pack-dir ... --out ...`.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile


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


def make_minimal_arsc(strings: list[str]) -> bytes:
    """Build a valid minimal Android ResTable + UTF-8 ResStringPool matching aosp_bridge/arsc.blood."""
    offsets = []
    str_data = bytearray()
    for s in strings:
        b = s.encode("utf-8")
        offsets.append(len(str_data))
        str_data.append(len(s) & 0x7F)
        str_data.append(len(b) & 0x7F)
        str_data.extend(b)
        str_data.append(0)
    while len(str_data) % 4 != 0:
        str_data.append(0)

    sp_header_size = 28
    strings_start = sp_header_size + 4 * len(strings)
    sp_size = strings_start + len(str_data)
    table_header_size = 12
    total_size = table_header_size + sp_size

    out = bytearray()
    out.extend(struct.pack("<HHI", 0x0002, table_header_size, total_size))
    out.extend(struct.pack("<I", 1))
    out.extend(struct.pack("<HHI", 0x0001, sp_header_size, sp_size))
    out.extend(struct.pack("<IIIII", len(strings), 0, 1 << 8, strings_start, 0))
    for off in offsets:
        out.extend(struct.pack("<I", off))
    out.extend(str_data)
    return bytes(out)


def compile_dex(javac: str, d8: str, src_root: pathlib.Path, out_dex: pathlib.Path, cp: str | None = None) -> pathlib.Path:
    java_files = sorted(str(p) for p in src_root.rglob("*.java"))
    if not java_files:
        raise RuntimeError(f"No .java files under {src_root}")
    with tempfile.TemporaryDirectory(prefix="bsim-dex-") as tmp_s:
        tmp = pathlib.Path(tmp_s)
        cls_dir = tmp / "classes"
        dex_dir = tmp / "dex"
        cls_dir.mkdir()
        dex_dir.mkdir()
        cmd = [javac, "--release", "17", "-d", str(cls_dir)]
        if cp:
            cmd += ["-cp", cp]
        cmd += java_files
        subprocess.run(cmd, check=True)
        class_files = sorted(str(p) for p in cls_dir.rglob("*.class"))
        subprocess.run([d8, "--min-api", "34", "--output", str(dex_dir)] + class_files, check=True)
        shutil.copyfile(dex_dir / "classes.dex", out_dex)
    return out_dex


def build_bundle(bloodsim: str, out_zip: pathlib.Path, require_d8: bool = True) -> dict:
    javac = shutil.which("javac")
    d8 = find_d8()
    if not (javac and d8):
        if require_d8:
            raise RuntimeError(f"javac/d8 required but missing (javac={bool(javac)} d8={bool(d8)})")
        return {"skipped": True}

    repo = pathlib.Path(__file__).resolve().parent.parent
    core_src = repo / "framework" / "api36" / "core"
    fw_src = repo / "framework" / "api36" / "android"

    with tempfile.TemporaryDirectory(prefix="bsim-fw-") as stage_s:
        stage = pathlib.Path(stage_s)
        core_dex = compile_dex(javac, d8, core_src, stage / "core-oj.dex")
        fw_dex = compile_dex(javac, d8, fw_src, stage / "framework.dex")
        arsc_bytes = make_minimal_arsc(["android", "bloodsim", "OK", "Cancel", "Checkout"])
        (stage / "resources.arsc").write_bytes(arsc_bytes)

        proc = subprocess.run(
            [bloodsim, "setup", "--pack-dir", str(stage), "--out", str(out_zip)],
            capture_output=True,
            text=True,
            check=True,
        )
        stdout = proc.stdout.strip()
        pubkey = ""
        for tok in stdout.split():
            if tok.startswith("pubkey="):
                pubkey = tok.split("=", 1)[1]
        if not pubkey:
            raise RuntimeError(f"Missing pubkey in setup output: {stdout}")
        return {
            "skipped": False,
            "bundle_path": str(out_zip),
            "bundle_bytes": out_zip.stat().st_size,
            "core_oj_bytes": core_dex.stat().st_size,
            "framework_bytes": fw_dex.stat().st_size,
            "arsc_bytes": len(arsc_bytes),
            "pubkey": pubkey,
            "setup_line": stdout,
        }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bloodsim", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--require-d8", action="store_true")
    args = parser.parse_args()
    info = build_bundle(args.bloodsim, pathlib.Path(args.out), require_d8=args.require_d8)
    if info.get("skipped"):
        print("SKIP build-api36-bundle: javac or d8 missing on host")
        return 0
    print(info["setup_line"])
    print(
        f"Artifacts: core-oj.dex={info['core_oj_bytes']}B "
        f"framework.dex={info['framework_bytes']}B "
        f"resources.arsc={info['arsc_bytes']}B "
        f"bundle={info['bundle_bytes']}B"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
