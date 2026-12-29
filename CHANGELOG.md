# Changelog

All notable changes to `bloodsim` are documented in this file.

## [0.4.0-alpha.1] - 2026-12-29 (Experimental)

> **Experimental Alpha Pre-Release** — Built in pure [`anomalyco/blood v0.0.26`](https://github.com/anomalyco/blood) (`ADR0005_ALL_OK=1`, zero local C/C++/asm source files or vendored binaries). APIs, CLI flags, and ABI shims are still evolving ahead of `v1.0`.

### Added (Phase 0–4 Core Capabilities)
- **Zero-JVM DEX VM (`packages/vm-core`):** 2-tier `blood-art` engine with register-threaded Tier-0 interpreter, Tier-1 AOT cache, and Tier-2 native JIT cache (`BSIMT201` on `linux-x86_64`, `windows-x86_64`, and `macos-arm64`), plus Dual-Mode execution (`ModeA_Deterministic` CoW snapshots with `<1 ms` rewind and `ModeB_MultiThread` OS-thread escalation).
- **AOSP API 36 Bridge & Graphics (`packages/aosp-bridge`, `packages/render-pipeline`, `packages/ffi-external`):** ARSC/binary-XML decoder (verified against real AOSP API 36 `android.jar`: `180,915` strings, `7` packages), Ed25519 offline `setup`, `SimFs` / `SimNet` / `bsqlite` SAVEPOINT-synced rewind, Compose/Views semantics tree (`SemanticOnly` lazy rendering), dynamic `skia-c` C-API (`libSkiaSharp.so`), dynamic EGL 1.5 + GLESv2 (`llvmpipe` surfaceless on Linux, Chrome/Edge ANGLE & D3D11 WARP fallback), and z-ordered alpha-blended `ExternalLayer` compositor.
- **Cross-Platform Native ELF64 ABI (`packages/elf-abi`, `packages/ffi-external`):**
  - Linux `x86_64` & `arm64`, macOS `arm64` (plain `RW -> RX` ELF loader with `sys_icache_invalidate`, segment-relative `tpidr_el0` rewriter, full-page Guest TLS canary block, fixed `stub_javavm_getenv` offset), and Windows `x86_64` (pure-Blood `MS64 <-> SysV` trampolines, `%fs:` TLS/`fs:0x28` stack-canary RIP-relative rewriter, 17 pre-emitted `ucrtbase.dll` wrappers including `atoi`/`strtol`/`strtoul`/`strtod`/`snprintf`/`abort`, Win32 thread/sync/timer shims, DWARF-vs-SEH guard flag).
  - `__stack_chk_fail` stub and 317 host-verified `libc`/`libm`/EGL 1.5/GLESv2 symbols in `bionic_shim.blood` plus Linux `dlopen` of `libEGL.so.1` and `libGLESv2.so.2`.
- **Flutter & WebView Support:** `FlutterJNI`/`TextureRegistry` handlers, live `adb forward` `tcp:<port>` Dart VM Service JSON-RPC relay (`getVM`, `reloadSources`, split-read-safe `recv_exact`), 3-OS `webview-c` dynamic probe, and pure-Blood `blood-dom-headless` engine (`CookieManager`, navigation history, `SimNet` interception, `evaluateJavascript`, `@JavascriptInterface`, CoW rewind).
- **AI Agent, `adb`, GUI & Test Tooling (`packages/mcp-adb`, `packages/gui-shell`, `packages/cli`):** 17-tool MCP stdio server, `.simrec` deterministic replay, `BSIMFB01` triple-buffer shared-memory Live-Attach/Detach GUI, `serve` HTTP + RFC 6455 WebSocket preview, real Android SDK `adb` v37 wire bridge, and `bloodsim test --parallel auto` with HAR replay.
- **CI Consolidation:** `phase{0,1,2,3}-verify.yml` moved to `workflow_dispatch:`; single push/PR 3-OS workflow (`phase4-verify.yml`) covers Phase 0–4 regressions, real `libandroidx.graphics.path.so`, real Flutter APK (`compat` + `elf-verify`), and ANGLE discovery.

### Verified Metrics (`0.4.0-alpha.1`)
- **Binary Footprint:** **`9.62 MB`** local Linux (`9.24 MB` on `ubuntu-latest` CI), **`10.01 MB`** (`10,495,488 B`) on `windows-2025` CI (`<= 25 MB` budget; **`67.3×` smaller** than `apksim v0.109.0` unpacked dist `647.39 MB`).
- **Tests & Conformance:** `blood test` **`38/38` passed** (Linux & Windows CI), **`12/12`** real `d8` conformance vs OpenJDK 21, **`8/8`** API 36 Compose UI Test scenarios, `17` MCP tools, `bench-snapshot` digest **`16089207636296603048`**.
- **Performance:** `541 µs` cold boot (Linux local; `583 µs` on CI), `max 5 µs` CoW rewind (`362×` faster), **`3,542.3 ops/s`** MCP local (`5,078.3 ops/s` CI), `1,000/1,000` parallel tests (`825,082 tests/s` Linux CI, `502,008 tests/s` Windows CI), `tier2-cache` **`76×–156×`** speedup.
- **Real APKs & Head-to-Head vs `aglose/apksim v0.109.0`:**
  - `apksim-testapp-0.109.0.apk`: `compat` **`12.37×` faster** (`45.63 ms` vs `564.21 ms`), `1.45×` lower RSS; real Google `libandroidx.graphics.path.so` (`55` relocations, `jni_onload_version=65542`, **`8` registered natives**, `ModeA_Deterministic`) **passed live on both Linux `x86_64` and Windows `x86_64`**.
  - `zulip-rn-x86_64-release.apk`: `compat` **`3.15×` faster** (`91.07 ms` vs `286.68 ms`), `unique_unresolved_x86_64` reduced `234 -> 127`.
  - `flutter-mapos-x86_64-release.apk` (`map-os/map-os-app-flutter v2.0.2`): `compat` **`4.87×` faster** (`39.98 ms` vs `194.68 ms`, RSS `43.02 MB` vs `44.65 MB`), `libapp.so` + `libdatastore_shared_counter.so` live `elf-verify` **passed on both Linux `x86_64` and Windows `x86_64`**, `libflutter.so` unresolved reduced **`347 -> 31` (`-91.1%`)**.
- **Headless GLESv2:** Verified live on Linux `Mesa 25.2.8` (local) and `Mesa 26.2.4` (`ubuntu-latest` CI via `EGL_PLATFORM_SURFACELESS_MESA`), `pixels_digest=18048694297867866917`.

### Experimental / Known Limitations
- **31 Android NDK/KHR symbols remaining for full `libflutter.so` boot:** `AAsset*` (6), `ALooper_*` (8), `ANativeWindow_*` (7), `AndroidBitmap_*` (3), `OPENSSL_memory_*` (3), `__system_property_find`, `eglCreateImageKHR`, `eglDestroyImageKHR`, `glEGLImageTargetTexture2DOES`.
- **Real React Native Hermes APK on Windows `x86_64`:** Pending external artifact staging (synthetic ELF64, real AndroidX `libandroidx.graphics.path.so`, and real Flutter `libapp.so`/`libdatastore_shared_counter.so` are verified live on `windows-2025`).
- **Prebuilt ANGLE & `webview-c` host wrappers:** Not bundled in-repo; GitHub `windows-2025` runners lack preinstalled Chrome/Edge `libEGL.dll` (falling back cleanly to software renderer), and `webview-c` falls back to `blood-dom-headless`.
- **Android Emulator (AVD/QEMU) comparison:** Not yet benchmarked in CI/VM due to missing `/dev/kvm`.
- **macOS `arm64` GitHub Actions runner queue:** GitHub-hosted `macos-15`/`macos-26` ARM64 pools currently experience extended queue delays, so the macOS release asset is built best-effort (`continue-on-error: true`).
