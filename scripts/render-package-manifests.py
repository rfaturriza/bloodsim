#!/usr/bin/env python3
"""Render Homebrew, Scoop, and Winget package manifests with verified release SHA-256 checksums."""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import tempfile


def render_manifests(
    out_dir: pathlib.Path,
    version: str,
    sha_macos_arm64: str,
    sha_linux_x86_64: str,
    sha_windows_x86_64: str,
) -> None:
    ver = version.lstrip("v")
    for label, digest in (
        ("macos-arm64", sha_macos_arm64),
        ("linux-x86_64", sha_linux_x86_64),
        ("windows-x86_64", sha_windows_x86_64),
    ):
        if not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            raise ValueError(f"Invalid SHA-256 for {label}: {digest!r}")

    hb_dir = out_dir / "homebrew"
    sc_dir = out_dir / "scoop"
    wg_dir = out_dir / "winget"
    for d in (hb_dir, sc_dir, wg_dir):
        d.mkdir(parents=True, exist_ok=True)

    hb = f'''class Bloodsim < Formula
  desc "Zero-JVM, deterministic, cross-platform Android APK simulator written in Pure Blood"
  homepage "https://github.com/rfaturriza/bloodsim"
  version "{ver}"
  license "Apache-2.0"

  on_macos do
    on_arm do
      url "https://github.com/rfaturriza/bloodsim/releases/download/v#{{version}}/bloodsim-v#{{version}}-macos-arm64.tar.gz"
      sha256 "{sha_macos_arm64.lower()}"
    end
  end

  on_linux do
    on_intel do
      url "https://github.com/rfaturriza/bloodsim/releases/download/v#{{version}}/bloodsim-v#{{version}}-linux-x86_64.tar.gz"
      sha256 "{sha_linux_x86_64.lower()}"
    end
  end

  def install
    bin.install "bloodsim"
    doc.install "README.md", "CHANGELOG.md", "LICENSE", "NOTICE"
  end

  test do
    assert_match "bloodsim", shell_output("#{{bin}}/bloodsim --version")
    assert_match "digest=", shell_output("#{{bin}}/bloodsim bench-snapshot")
  end
end
'''
    (hb_dir / "bloodsim.rb").write_text(hb, encoding="utf-8")

    scoop = {
        "version": ver,
        "description": "Zero-JVM, deterministic, cross-platform Android APK simulator written in Pure Blood",
        "homepage": "https://github.com/rfaturriza/bloodsim",
        "license": "Apache-2.0",
        "architecture": {
            "64bit": {
                "url": f"https://github.com/rfaturriza/bloodsim/releases/download/v{ver}/bloodsim-v{ver}-windows-x86_64.zip",
                "hash": sha_windows_x86_64.lower(),
            }
        },
        "bin": "bloodsim.exe",
        "checkver": {"github": "https://github.com/rfaturriza/bloodsim"},
        "autoupdate": {
            "architecture": {
                "64bit": {
                    "url": "https://github.com/rfaturriza/bloodsim/releases/download/v$version/bloodsim-v$version-windows-x86_64.zip",
                    "hash": {"url": "$url.sha256"},
                }
            }
        },
    }
    (sc_dir / "bloodsim.json").write_text(json.dumps(scoop, indent=2) + "\n", encoding="utf-8")

    winget = f'''PackageIdentifier: rfaturriza.bloodsim
PackageVersion: {ver}
PackageLocale: en-US
Publisher: Rizky Faturriza
PublisherUrl: https://github.com/rfaturriza/bloodsim
PackageName: bloodsim
PackageUrl: https://github.com/rfaturriza/bloodsim
License: Apache-2.0
LicenseUrl: https://github.com/rfaturriza/bloodsim/blob/main/LICENSE
ShortDescription: Zero-JVM, deterministic, cross-platform Android APK simulator written in Pure Blood.
Moniker: bloodsim
Tags:
  - android
  - simulator
  - emulator
  - mcp
  - testing
  - ci
Installers:
  - Architecture: x64
    InstallerType: zip
    NestedInstallerType: portable
    NestedInstallerFiles:
      - RelativeFilePath: bloodsim.exe
        PortableCommandAlias: bloodsim
    InstallerUrl: https://github.com/rfaturriza/bloodsim/releases/download/v{ver}/bloodsim-v{ver}-windows-x86_64.zip
    InstallerSha256: {sha_windows_x86_64.upper()}
ManifestType: singleton
ManifestVersion: 1.6.0
'''
    (wg_dir / "rfaturriza.bloodsim.yaml").write_text(winget, encoding="utf-8")


def run_self_test() -> int:
    dummy_mac = "a" * 64
    dummy_lin = "b" * 64
    dummy_win = "c" * 64
    with tempfile.TemporaryDirectory(prefix="bloodsim-pkg-", ignore_cleanup_errors=True) as tmp:
        out = pathlib.Path(tmp)
        render_manifests(out, "v1.0.0", dummy_mac, dummy_lin, dummy_win)
        hb = (out / "homebrew" / "bloodsim.rb").read_text(encoding="utf-8")
        sc = json.loads((out / "scoop" / "bloodsim.json").read_text(encoding="utf-8"))
        wg = (out / "winget" / "rfaturriza.bloodsim.yaml").read_text(encoding="utf-8")
        assert 'version "1.0.0"' in hb and dummy_mac in hb and dummy_lin in hb
        assert sc["version"] == "1.0.0" and sc["architecture"]["64bit"]["hash"] == dummy_win
        assert "PackageVersion: 1.0.0" in wg and dummy_win.upper() in wg
    print("OK render-package-manifests --self-test: Homebrew + Scoop + Winget verified")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Render Homebrew/Scoop/Winget manifests for a bloodsim release")
    ap.add_argument("--version", default="", help="Release version (e.g. 1.0.0 or v1.0.0)")
    ap.add_argument("--sha-macos-arm64", default="", help="64-hex SHA-256 of macOS arm64 tarball")
    ap.add_argument("--sha-linux-x86-64", default="", help="64-hex SHA-256 of Linux x86_64 tarball")
    ap.add_argument("--sha-windows-x86-64", default="", help="64-hex SHA-256 of Windows x86_64 zip")
    ap.add_argument("--out-dir", default="packaging", help="Output directory (default: packaging)")
    ap.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()
    if not (args.version and args.sha_macos_arm64 and args.sha_linux_x86_64 and args.sha_windows_x86_64):
        print("error: --version and all three --sha-* flags are required unless --self-test is set", file=sys.stderr)
        return 2
    render_manifests(
        pathlib.Path(args.out_dir),
        args.version,
        args.sha_macos_arm64,
        args.sha_linux_x86_64,
        args.sha_windows_x86_64,
    )
    print(f"Rendered Homebrew, Scoop, and Winget manifests for v{args.version.lstrip('v')} in {args.out_dir}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
