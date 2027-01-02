#!/usr/bin/env python3
"""Phase 7 Fail-Closed Fuzz Corpus & Frozen v1 Schema Verifier.

Generates adversarial/malformed inputs dynamically in a temp directory (ADR-0006 compliant,
zero binary fixtures committed to Git) and verifies that `bloodsim`:
  1. Never crashes with a fatal signal (SIGSEGV / SIGABRT / SIGILL / SIGBUS) or hangs.
  2. Fails closed (non-zero exit code) on corrupt ZIP/APK, corrupt AXML/ARSC,
     truncated DEX, malformed HBC, adversarial ELF64 headers, and corrupt `.simrec`.
  3. Enforces `--timeout-ms` validation cleanly (rejects invalid/zero timeouts).
  4. Validates all frozen v1 JSON schemas in `docs/schemas/` parse cleanly.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import zipfile


def make_zip(path: pathlib.Path, entries: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)


def run_expect_fail_closed(cmd: list[str], label: str, timeout_s: float = 10.0) -> None:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired as exc:
        raise AssertionError(f"FUZZ HANG ({label}): timed out after {timeout_s}s: {cmd}") from exc

    # Negative returncode on POSIX means killed by signal (e.g., -11 SIGSEGV, -6 SIGABRT)
    if res.returncode < 0:
        raise AssertionError(
            f"FUZZ CRASH ({label}): terminated by signal {-res.returncode}; stderr={res.stderr[:300]!r}"
        )
    # Windows access violation / stack overflow NTSTATUS codes (0xC0000005, 0xC00000FD)
    if res.returncode >= 0xC0000000:
        raise AssertionError(
            f"FUZZ CRASH ({label}): Windows fatal status 0x{res.returncode:08X}; stderr={res.stderr[:300]!r}"
        )
    if res.returncode == 0:
        raise AssertionError(
            f"FUZZ DID NOT FAIL CLOSED ({label}): expected non-zero exit, got 0; stdout={res.stdout[:200]!r}"
        )


def verify_schemas(repo_root: pathlib.Path) -> int:
    schema_dir = repo_root / "docs" / "schemas"
    required = [
        "mcp-tools-v1.schema.json",
        "simrec-v1.schema.json",
        "cli-json-v1.schema.json",
    ]
    for name in required:
        p = schema_dir / name
        assert p.is_file(), f"Missing frozen v1 schema: {p}"
        obj = json.loads(p.read_text(encoding="utf-8"))
        assert obj.get("$schema") == "https://json-schema.org/draft/2020-12/schema", name
        assert obj.get("title"), name
    return len(required)


def main() -> int:
    ap = argparse.ArgumentParser(description="Phase 7 Fail-Closed Fuzz Corpus & Schema Verifier")
    ap.add_argument("--bloodsim", default="", help="Path to bloodsim binary")
    ap.add_argument("--schemas-only", action="store_true", help="Only validate frozen v1 JSON schemas")
    args = ap.parse_args()

    repo_root = pathlib.Path(__file__).resolve().parent.parent
    schema_count = verify_schemas(repo_root)
    if args.schemas_only:
        print(f"OK fuzz-corpus-verify --schemas-only: {schema_count}/3 frozen v1 schemas valid")
        return 0
    if not args.bloodsim:
        print("error: --bloodsim is required unless --schemas-only is set", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory(prefix="bloodsim-fuzz-", ignore_cleanup_errors=True) as tmp:
        td = pathlib.Path(tmp)

        # Case 1: Truncated / corrupt ZIP archive
        c1 = td / "corrupt_zip.apk"
        c1.write_bytes(b"PK\x03\x04\xff\xff\x00\x00CORRUPT_TRUNCATED")
        run_expect_fail_closed([args.bloodsim, "test", str(c1)], "corrupt_zip_test")

        # Case 2: Valid ZIP with corrupt binary AndroidManifest.xml (bogus string pool count)
        c2 = td / "corrupt_axml.apk"
        bad_axml = struct.pack("<HHI", 0x0003, 0x0008, 64) + struct.pack("<HHII", 0x0001, 0x001C, 28, 0x7FFFFFFF)
        make_zip(c2, {"AndroidManifest.xml": bad_axml})
        run_expect_fail_closed([args.bloodsim, "test", str(c2)], "corrupt_axml_test")

        # Case 3: Valid ZIP with truncated resources.arsc
        c3 = td / "corrupt_arsc.apk"
        bad_arsc = struct.pack("<HHII", 0x0002, 0x000C, 0x00FFFFFF, 99)
        make_zip(c3, {"resources.arsc": bad_arsc})
        run_expect_fail_closed([args.bloodsim, "test", str(c3)], "corrupt_arsc_test")

        # Case 4: Valid ZIP with truncated / bad-magic classes.dex
        c4 = td / "corrupt_dex.apk"
        make_zip(c4, {"classes.dex": b"dex\n039\x00" + b"\xff" * 40})
        run_expect_fail_closed([args.bloodsim, "test", str(c4)], "corrupt_dex_test")

        # Case 5: Valid ZIP with truncated Hermes HBC v96 bundle
        c5 = td / "corrupt_hbc.apk"
        bad_hbc = bytes([0xC6, 0x1F, 0xBC, 0x03, 0xC1, 0x03, 0x19, 0x1F, 96, 0, 0, 0]) + b"\xaa" * 24
        make_zip(c5, {"assets/index.android.bundle": bad_hbc})
        run_expect_fail_closed([args.bloodsim, "test", str(c5)], "corrupt_hbc_test")

        # Case 6: Adversarial ELF64 header (e_phnum=9999, truncated file)
        c6 = td / "corrupt_elf.apk"
        bad_elf = b"\x7fELF\x02\x01\x01" + b"\x00" * 9 + struct.pack("<HHIQQQIHHHHHH", 3, 62, 1, 0, 64, 0, 0, 64, 56, 9999, 64, 0, 0)
        make_zip(c6, {"lib/x86_64/libfuzz.so": bad_elf, "lib/arm64-v8a/libfuzz.so": bad_elf})
        run_expect_fail_closed([args.bloodsim, "elf-verify", str(c6)], "corrupt_elf_verify")

        # Case 7: Corrupt .simrec archive passed to `bloodsim replay`
        c7 = td / "corrupt.simrec"
        c7.write_bytes(b"NOT_A_VALID_SIMREC_ARCHIVE")
        run_expect_fail_closed([args.bloodsim, "replay", str(c7), "--demo"], "corrupt_simrec_replay")

        # Case 8: Invalid --timeout-ms flag (0 ms must fail closed)
        run_expect_fail_closed([args.bloodsim, "test", "--demo", "--timeout-ms", "0"], "invalid_timeout_ms")

    print(f"OK fuzz-corpus-verify: 8/8 malformed/adversarial inputs failed closed (0 crashes, 0 hangs) + {schema_count}/3 v1 schemas valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
