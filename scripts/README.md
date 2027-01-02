# `scripts/` — Spikes, Benchmarks & Conformance Harnesses

This directory holds automation scripts for **Phase 0–5+** ([docs/PLAN.md](../docs/PLAN.md)):

| Script | Phase | Status | Purpose |
| :--- | :--- | :--- | :--- |
| [`setup-blood.sh`](setup-blood.sh) | Phase 0 | Ready | Install pinned `anomalyco/blood` v0.0.26 compiler with fail-closed SHA-256 verification (Linux/macOS) |
| [`setup-blood.ps1`](setup-blood.ps1) | Phase 0 | Ready | Install pinned `anomalyco/blood` v0.0.26 compiler with fail-closed SHA-256 verification (Windows) |
| [`phase0-verify.sh`](phase0-verify.sh) | Phase 0 | Ready | Run all 4 Pure-Blood Phase 0 spikes (Linux/macOS) |
| [`phase0-verify.ps1`](phase0-verify.ps1) | Phase 0 | Ready | Run Windows `x86_64` Phase 0 spikes (`exec-trampoline`, `stdlib-bench`) |
| [`docs-check.py`](docs-check.py) | Phase 0+ | Ready | Mirrors `.github/workflows/docs-check.yml` locally (broken links, ADR index, required docs, no placeholders) |
| [`conformance-diff.py`](conformance-diff.py) | Phase 1+ | Ready | Runs built-in conformance, compiles [`conformance/ConformanceSuite.java`](../conformance/ConformanceSuite.java) via `javac` + `d8`, compares `bloodsim exec-dex` against OpenJDK 21 (12/12) and optional `--emulator` (`adb shell dalvikvm`) |
| [`phase2-verify.py`](phase2-verify.py) | Phase 2+ | Ready | Compiles [`conformance/ComposeShopApp.java`](../conformance/ComposeShopApp.java) via `javac` + `d8` (with `--demo` fallback), verifies 17-tool MCP, PNG screenshots, `.simrec` replay, `BSIMFB01` live-attach takeover/handback/rewind/re-attach, and R-09 zero visual drift |
| [`build-api36-bundle.py`](build-api36-bundle.py) | Phase 2+ | Ready | Compiles clean-room `framework/api36/` sources into `core-oj.dex`, `framework.dex`, and minimal `resources.arsc`, then packages an Ed25519-signed ADR-0006 offline bundle via `bloodsim setup --pack-dir` |
| [`compose-conformance.py`](compose-conformance.py) | Phase 2+ | Ready | Installs the signed API 36 bundle (`aot_verified_methods=46`), runs 8 Compose UI Test scenarios ([`conformance/ComposeUiTestSuite.java`](../conformance/ComposeUiTestSuite.java)), checks Tier-1 AOT cache hit, modal Dialog z-order, Path/Typeface, bounded Choreographer, R-09 zero drift, and optional `--emulator`/`--apksim` hooks |
| [`bench.py`](bench.py) | Phase 2+ | Ready | Measures cold boot, Peak RSS (`os.wait4` on POSIX, `subprocess.run` fallback on Windows), 100× CoW rewind, 4 MiB CoW speedup, 15-op MCP throughput, live-attach `BSIMFB01` roundtrip, and optional `--apksim` comparison |
| [`phase3-verify.py`](phase3-verify.py) | Phase 3+ | Ready | Verifies Tier-2 native cache (miss→hit), `bloodsim test --parallel auto --repeat 1000 --har`, `bloodsim serve` HTTP + RFC 6455 WebSocket, `bloodsim adb` wire protocol + real SDK `adb`, and Linux GCC/Clang ELF64 `libandroidx_graphics_path.so` & `libhermes.so`/`libreactnativejni.so` Mode B escalation |
| [`bench-vs-apksim.py`](bench-vs-apksim.py) | Phase 3+ | Ready | Verifies external `libSkiaSharp.so` (`skia-c` exact pixels), real API 36 `android.jar` `resources.arsc` + Ed25519 offline setup, real `libandroidx.graphics.path.so` load, and interleaved `compat --json` + headless launch benchmarks against `aglose/apksim` |
| [`phase4-verify.py`](phase4-verify.py) | Phase 4+ | Ready | Verifies `win64-elf-probe` (MS64↔SysV trampolines, `%fs:` rewriter, synthetic ELF64 execution), `gles-probe --verify-pixels` (Mesa `llvmpipe` / fallback), `webview-probe`, live ADB `tcp:<port>` Dart VM Service relay (`getVM`, `reloadSources`), and `FlutterDemoApp.apk` / `WebViewDemoApp.apk` stacks with CoW rewind |
| [`real-apk-e2e-verify.py`](real-apk-e2e-verify.py) | Phase 4+ | Ready | Compiles a real Android XML `Activity` APK on the fly (`aapt2` + `javac` + `d8`, ADR-0006 compliant) and verifies full `bloodsim test` + interactive MCP E2E |
| [`studio-e2e-verify.py`](studio-e2e-verify.py) | Phase 5+ | Ready | Automated HTTP E2E smoke test for BloodSim Studio (`bloodsim serve`): verifies `/`, `/state`, `/cmd`, `/simrec/export`, `/simrec/clear`, `/simrec/replay`, and `/shutdown` |
| [`ui-trace-diff.py`](ui-trace-diff.py) | Phase 5+ | Ready | Differential `.simrec` UI trace replay harness: verifies 2-run deterministic BloodSim parity and optionally replays the identical trace on a live Android Emulator (`--emulator <serial>` via `adb` + `uiautomator dump`) to detect behavioral drift |
| [`fuzz-corpus-verify.py`](fuzz-corpus-verify.py) | Phase 7+ | Ready | Generates malformed/adversarial ZIP, AXML, ARSC, DEX, HBC, ELF64, `.simrec`, and `--timeout-ms` inputs and verifies fail-closed exit (0 crashes, 0 hangs) + frozen `v1` JSON schemas |
| [`perf-gate.py`](perf-gate.py) | Phase 7+ | Ready | Enforces cold-boot and `<1 ms` CoW rewind performance budgets plus a 200x parallel CoW soak test in CI |
| [`render-package-manifests.py`](render-package-manifests.py) | Phase 8+ | Ready | Renders verified Homebrew (`bloodsim.rb`), Scoop (`bloodsim.json`), and Winget (`rfaturriza.bloodsim.yaml`) manifests with release SHA-256 checksums |

All benchmark runs must interleave baseline and candidate executions to eliminate machine-load bias.
- `oss-apk-smoke.py`: Downloads pinned open-source AndroidX, Flutter 3.24+/3.27+, and React Native Hermes APKs to temp storage (ADR-0006 compliant) and verifies `bloodsim compat` + native ABI symbol checks.
