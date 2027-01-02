# Testing Matrix & Known Limitations — `bloodsim`

This document states clearly **what `bloodsim` tests today, where each test runs, and where the exact boundaries and limitations are**. No synthetic fixtures or partial bridges are presented as full Android OS parity.

---

## 1. Test Coverage Matrix (Where Tests Actually Run)

| Test Suite | Where It Runs | Verified Scope | What It Does **Not** Cover |
| :--- | :--- | :--- | :--- |
| **Pure-Blood Workspace Tests (`blood test`)** | GitHub Actions (`linux-x86_64`, `macos-arm64`, `windows-x86_64`) & local dev | **62 tests** across all 8 packages (`ffi-external`, `vm-core`, `elf-abi`, `render-pipeline`, `aosp-bridge`, `mcp-adb`, `gui-shell`, `cli`), including BloodSim Studio UI & `.simrec` Flight Recorder, Phase 6 multi-Activity/Intent/Fragment/RecyclerView, Compose `NavController`/`AnimatedVisibility`, Flutter 3.27+ semantics & `MethodChannel` mocks, HBC v96 VM builtins, `--timeout-ms` validation, CoW snapshots, ARM64/x86-64 JNI stubs, and MCP/ADB protocol. | Real OS display rendering (X11/Wayland/Win32/Cocoa) and complex third-party Play Store APKs. |
| **DEX Conformance (`scripts/conformance-diff.py`)** | GitHub Actions (`linux-x86_64`, `macos-arm64`, `windows-x86_64`) | **12/12** real `javac` + `d8` DEX bytecode cases diffed against OpenJDK 21 (with built-in fallback when `d8` is absent). | Full Dalvik/ART opcode edge cases (e.g., complex reflection, `MethodHandle`, exotic verifier corner cases). |
| **Compose UI Test Harness (`scripts/compose-conformance.py`)** | GitHub Actions (`linux-x86_64`) | **8/8** API 36 Compose scenarios against the signed clean-room bundle (`aot_verified_methods=46`), Tier-1 AOT cache hit, modal z-order, R-09 zero visual drift. | Full Jetpack Compose Material3 layout/animation/gesture engine on arbitrary production apps. |
| **Phase 2–4 Verification (`scripts/phase2-verify.py`, `phase3-verify.py`, `phase4-verify.py`)** | GitHub Actions (`linux-x86_64`, `macos-arm64`, `windows-x86_64`) | 17-tool MCP + `.simrec` replay, `bloodsim test --parallel auto --repeat 1000`, `bloodsim serve` HTTP/WS, `bloodsim adb` wire bridge + Dart VM Service relay, Tier-2 JIT cache, Mesa `llvmpipe` / ANGLE GLES probe, Win64 ELF64 trampoline + `%fs:` rewriter probe, `libandroidx.graphics.path.so` live load. | Real Flutter/RN/WebView APKs on Windows and macOS; hardware GPU/Vulkan rendering. |
| **Studio E2E & Differential UI Trace (`scripts/studio-e2e-verify.py`, `scripts/ui-trace-diff.py`)** | GitHub Actions (`linux-x86_64`, `macos-arm64`, `windows-x86_64`) | Automated `bloodsim serve` HTTP E2E (`/`, `/state`, `/cmd`, `/simrec/export`, `/simrec/clear`, `/simrec/replay`, `/shutdown`) and 2-run deterministic `.simrec` UI trace replay parity; optional `--emulator <serial>` mode replays identical traces on a live Android Emulator via `adb` + `uiautomator dump`. | Live Android Emulator (`--emulator`) is opt-in locally/nightly and not booted on standard push/PR CI runners. |
| **Phase 7–8 Fuzz, Perf Gate & Packaging (`scripts/fuzz-corpus-verify.py`, `perf-gate.py`, `render-package-manifests.py`)** | GitHub Actions (`linux-x86_64`, `macos-arm64`, `windows-x86_64`) | 8 dynamically generated malformed/adversarial inputs (ZIP, AXML, ARSC, DEX, HBC, ELF64, `.simrec`, `--timeout-ms 0`) failing closed with 0 crashes/hangs; frozen Draft 2020-12 `v1` JSON schemas (`docs/schemas/`); cold-boot + `<1 ms` CoW rewind budget + 200× parallel soak test; Homebrew/Scoop/Winget manifest generation. | Live package-manager install tests require published `rfaturriza/homebrew-tap` and `scoop-bucket` repositories. |
| **Real-APK E2E (`scripts/real-apk-e2e-verify.py` + local Gradle APKs)** | **Local Linux `x86_64` only** (binary `.apk` files are prohibited in Git per [ADR-0006](adr/0006-pinned-android-api-and-first-run-artifact-setup.md)) | **9/9 real Gradle-built APKs** across **5 frameworks** (Android XML debug/release, Jetpack Compose debug/release, Flutter 3.24.5 AOT release, React Native 0.74.5 debug + release HBC v96, Android WebView debug/release) executing the identical 5-step interactive MCP flow (`Count: 2`, `Hello, Rizky!`). | Multi-screen real Gradle APKs, arbitrary Play Store apps, background services, and non-Linux hosts. |
| **Documentation & Policy Gates (`scripts/docs-check.py`, ADR-0005/0006)** | GitHub Actions (every PR/push) | Required docs, ADR index integrity, zero broken relative links, zero placeholder markers, zero local `.c`/`.cpp`/`.s`/`.so`/`.apk` files, `std.Unsafe` isolation to `packages/ffi-external/`. | Functional runtime correctness. |

---

## 2. Per-Framework Functional Limitations

### Android XML & Views
- **Verified:** Binary `AndroidManifest.xml` launcher discovery, `resources.arsc` ID/string/layout resolution (including AGP 8.x `aapt2`-flattened `res/<hash>.xml`), `Activity`/`AppCompatActivity` lifecycle (`onCreate`, `setContentView`, `findViewById`), `TextView`, `EditText`, `Button`, `CheckBox`, `Switch`, click listeners, MCP `ui_tree`/`tap`/`type_text`/`screenshot`, `<1 ms` Mode A CoW rewind, plus Phase 6 unit-tested `Intent` extras + `startActivity`/`finish` view backstack, `FragmentManager` replace/popBackStack, and virtualized `RecyclerView`/`ListView` scroll windowing.
- **Limitations:**
  - Phase 6 multi-`Activity`, `FragmentManager`, and `RecyclerView` bridges are currently unit/integration tested in Pure Blood (`bridge_tests.blood`) and **not yet validated end-to-end on real multi-screen Gradle APKs**.
  - Complex custom `View.onDraw` GPU shaders, `WindowManager` transitions, IME soft-keyboard layout insets, and multi-window split-screen emulation are unimplemented or partial. (Pure-Blood 2D software rasterizer now covers quadratic/cubic Bezier flattening, even-odd/non-zero scanline `DrawFilledPath`, linear/radial gradients, `DrawArc`, and `Save`/`Restore`/`Translate`/`Scale`/`ClipRect` stack.) (`ConstraintLayout`/`CardView`/`RecyclerView`, `ViewModelProvider`/`ViewModel`, and `LiveData`/`MutableLiveData` observe/setValue/postValue with `<1 ms` CoW rewind are verified end-to-end on real compiled APKs.)

### Jetpack Compose + Material3
- **Verified:** Multi-DEX class loading, `ComponentActivityKt.setContent`, `Composer` slot-table `remember`/`updateRememberedValue`, `SnapshotIntStateKt`/`SnapshotStateKt`, `Modifier.testTag`, `Text`, `Button`, `OutlinedTextField`/`TextField`, Kotlin `Intrinsics`/`StringsKt`, live recomposition on `tap`/`type_text`, CoW rewind, plus Phase 6 unit-tested `NavController` route stack, virtualized `LazyColumn` scroll windowing, and settled `AnimatedVisibility`.
- **Limitations:**
  - Bridges the Compose runtime at the Kotlin/DEX API boundary rather than running full AOSP Skia/Compose `LayoutNode` measurement passes.
  - Phase 6 `NavController`, `LazyColumn`, and `AnimatedVisibility` support has **not yet been validated on real multi-screen Compose Gradle APKs**.
  - Complex `DrawScope` shaders/blend modes, `LazyGrid` fling physics, and deep-link URI navigation graphs are not yet supported. (`CanvasKt.Canvas` and `DrawScope` `drawRect`/`drawCircle`/`drawLine`/`drawArc` bridge into the deterministic 2D rasterizer.) (`LazyColumn`/`LazyRow`, `LazyVerticalGrid`/`LazyHorizontalGrid`, `Column`/`Row`/`Card`, `NavController`, and `AndroidView` factory/update interop are verified end-to-end on real compiled APKs.)

### Flutter (3.24.x–3.29.x AOT)
- **Verified:** Live Linux `x86_64` boot of real Flutter 3.24.5 `libflutter.so` + `libapp.so` (`0` unresolved ELF symbols, `ANativeWindow_lock` 360×640 RGBA8888 software framebuffer, per-thread `ALooper`, `JNIEnv` upcalls, wire `updateSemantics` decoding, and multi-turn MCP `tap`/`setText`), plus Phase 6 unit-tested Flutter 3.27+ (`flags2`/`tooltip_idx`) wire decoder and deterministic `MethodChannel` mock registry.
- **Limitations:**
  - Real-APK boot is validated specifically against **Flutter 3.24.5 release `x86_64`**; Flutter 3.27+ wire decoding and `MethodChannel` mocks are unit-tested on synthetic wire packets and not yet validated on a live Flutter 3.27+ APK.
  - Software rasterization is the pixel-deterministic default; `gles_backend.blood` now exposes an opt-in `vk_probe_software_driver` hook (`swiftshader`/`lavapipe`), while hardware Vulkan/Impeller GPU acceleration is not enabled.
  - Camera/video/audio plugins and real Android system-service plugins are not implemented (`flutter/platform_views` `create`/`resize`/`touch`/`dispose` routed into `ExternalLayer` compositing with `<1 ms` CoW rewind is unit-tested in `bridge_tests.blood`).
  - Requires host font root auto-provisioning (`/tmp/bloodsim_android_root/etc/fonts.xml` + `Roboto-Regular.ttf`) for `SkFontMgr_Android`.

### React Native (0.74.5 Debug & Release HBC v96)
- **Verified:** All `43/43` `.so` libraries load with `0` unresolved symbols (`elf-verify` clean). Debug APKs execute via the Pure-Blood Metro JS bundle evaluator (`rn_bundle.blood`), and release APKs (`HBC v84..v96`) execute via the Pure-Blood Hermes Bytecode register VM (`hbc_vm.blood`) with persistent `useState` slots, live closure dispatch, Phase 6 expanded arithmetic/comparison/dynamic-index opcodes, `Array`/`String` builtins, and `FlatList` rendering.
- **Limitations:**
  - **Phase 3 foundations added (`jsi_fabric.blood`, expanded `bionic_shim.blood` / `exec_mem.blood`):** ICU/POSIX/Hermes/JSI C-API symbol shims, Pure-Blood JSI host bridge (`evaluateJavaScript`, `createHostFunction`, `createHostObject`), TurboModule registry, and Fabric ShadowTree (`measureText`, `commit`, `mount`, `unmount` → `ViewNode` with `source = "react_native_fabric"`) are implemented with `hbc_vm.blood` preserved as the zero-native fallback. Full multi-threaded C++ `libhermes.so` / Fabric native UI execution end-to-end is not yet validated on production RN APKs.
  - Production RN apps relying on full ES2023 runtime features, `Reanimated` worklets, `react-native-gesture-handler`, or custom C++/Java TurboModules will fail or hit unimplemented opcodes.

### Android WebView & Non-Headless Human Takeover
- **Verified:** `assets/*.html` (`file:///android_asset/...`), `loadData`/`loadDataWithBaseURL`, `WebSettings`, `WebViewClient`, `WebChromeClient`, `CookieManager`, real DEX `@JavascriptInterface` execution, and live non-headless Human Takeover in `bloodsim serve` (`GET /webview` iframe + synchronous `window.<obj>` `Proxy` → `POST /webview/bridge` + `POST /webview/sync`).
- **Limitations:**
  - **Headless mode (`bloodsim test`, `bloodsim run --mcp`) defaults to `blood-dom-headless` (not an embedded Chromium/V8 engine).** For complex client-side SPAs in headless mode, `packages/mcp-adb/webview_cdp.blood` provides a Pure-Blood RFC 6455 WebSocket + Chrome DevTools Protocol (CDP) client (`bloodsim cdp-probe`) that connects to a host Chrome/Chromium `--headless=new` or `lightpanda-io/browser` sidecar, or use non-headless `bloodsim serve`.
  - In `bloodsim serve`, remote HTTPS URLs that send `X-Frame-Options: DENY` or restrictive `Content-Security-Policy: frame-ancestors` cannot render inside the embedded takeover `<iframe>` and require opening in a standalone browser tab.

---

## 3. Platform & Host Environment Limitations

| Host Platform | Current CI Status | Real-APK & Native Limitations |
| :--- | :--- | :--- |
| **Linux `x86_64`** | **Primary CI Green + Local Verified** | All 62 workspace tests, Phase 0–8 harnesses, and all 9/9 single-screen real APKs verified here. Native `.so` execution requires matching `x86_64` ABI directly; Phase 4 cross-ABI worker planning (`cross_abi.blood`, `bloodsim cross-abi-probe` for `qemu-aarch64-static`/`box64`/`FEX`/`Rosetta 2` over `BSIMFB01` `shm_ring.blood`) and optional `libunicorn` `dlopen` probing (`unicorn_plugin.blood`) are implemented, and `scripts/cross-abi-verify.py` verifies `qemu-aarch64-static` user-mode AArch64 ELF64 execution, `bloodsim cross-abi-probe` planning, and `arm64-v8a`-only APK compat detection in `linux-x86_64` CI (full guest-ABI `bloodsim` worker frame streaming still requires a prebuilt `linux-aarch64` worker binary). |
| **macOS `arm64`** | **CI Green (`macos-26` + Release Verified)** | All 62 workspace tests, ARM64 JNI stubs, Phase 0–8 harnesses, and release builds pass natively on Apple Silicon. `WKWebView`, `pkg/ui` Cocoa windowing, and full `arm64-v8a` real Flutter/RN APKs are not yet end-to-end verified in CI. |
| **Windows `x86_64`** | **CI Green (`windows-2025` + Release Verified)** | Release builds, 62 workspace tests, `win64-elf-probe`, and `libandroidx.graphics.path.so` pass; `studio-e2e-verify.py` and `ui-trace-diff.py` Windows path/cleanup fixes are pending final Windows runner verification. Real Flutter AOT, React Native, and `WebView2` end-to-end APKs have **not** yet been validated on native Windows. |
| **Interactive Desktop GUI (`bloodsim gui`)** | **Unit-Tested Only** | Layout, theme toggle (`Theme.Dark`/`Theme.Light`), `ShellMsg.LoadApk` path/URI quick-load normalization, and `InputArbiter` routing are verified in `packages/gui-shell/gui_tests.blood`, but real X11/Wayland/Win32/Cocoa window rendering is not covered by automated headless CI visual tests. |

---

## 4. Open Blockers Before Tagging `v1.0.0` Stable

`bloodsim` will remain in **`0.9.x-rc`** until all of the following real limitations are closed and verified:
1. ~~**100% Green 3-OS CI (`phase4-verify.yml`)**~~ — **Cleared** (`linux-x86_64`, `macos-arm64`, and `windows-x86_64` all green).
2. ~~**Multi-Screen & Complex Real-APK Validation**~~ — **Cleared**: 3/3 OS CI (`linux-x86_64`, `macos-arm64`, `windows-x86_64`) and local Apple Silicon verification pass on-the-fly real APKs covering 3-screen `CatalogActivity -> DetailActivity -> CheckoutActivity` (`Intent` extras + cross-screen CoW rewind + double `finish()`), `ConstraintLayout` + `CardView` + `RecyclerView` (`scrollToPosition`), Jetpack Compose `Column`/`Row`/`Card`/`LazyColumn`/`NavController`, plus real open-source Flutter 3.27+ (`Piwigo`) and React Native Hermes (`revtel/react-native-nfc-rewriter`) APK smoke checks (`scripts/oss-apk-smoke.py`).
3. **Live Package Manager Verification**: Publish `rfaturriza/homebrew-tap` and `scoop-bucket` with real release SHA-256 checksums and smoke-test clean installs on fresh macOS, Linux, and Windows hosts.

Post-`v1.0.0` engineering plans for closing remaining Tier 2 and Tier 3 boundaries via ADR-0005-compliant open-source reuse (CDP headless WebView, Flutter PlatformViews, full 2D Canvas/DrawScope, native `libhermes.so` JSI/Fabric, desktop `FileDrop`, and cross-ABI `.so` workers) are tracked in **[ROADMAP-TIER2-TIER3.md](ROADMAP-TIER2-TIER3.md)**.

---

## 5. Android System & Non-Goal Boundaries (Permanent By Design)

By design (see [PRD.md](PRD.md) and [ARCHITECTURE.md](ARCHITECTURE.md)), `bloodsim` is a **user-space deterministic simulator**, not a full Linux-kernel Android emulator:
- **No QEMU / KVM / Linux Kernel:** Kernel drivers, SELinux policies, binder IPC across separate OS processes, and root/system daemons are not emulated.
- **No Google Play Services (GMS):** Maps, Firebase Auth/FCM push, Play Billing, SafetyNet/Play Integrity, and AdMob SDKs are not bundled.
- **No Hardware Peripherals:** Camera, microphone, GPS/GNSS, Bluetooth, NFC, biometrics, accelerometer/gyroscope, and telephony/SMS hardware are stubbed or absent.
- **Deterministic Networking Only:** Live TLS/HTTP is intentionally gated behind deterministic `MockNet`/HAR replay in test mode; Blood's `std.crypto`/`pkg/tls` are pre-alpha and unaudited (see [R-10 in RISK-REGISTER.md](RISK-REGISTER.md)).
- **Fail-Closed Policy:** When a real APK boots with `0` UI nodes or an `.so` library has non-weak unresolved ELF symbols, `bloodsim test` and `bloodsim elf-verify` intentionally fail closed (non-zero exit code) instead of fabricating UI or risking a `SIGSEGV`.

---

## 6. Reproducing Tests Locally

```bash
# 1. Documentation, ADR index, link & placeholder checks
python3 scripts/docs-check.py

# 2. All 62 Pure-Blood unit & integration tests across all 8 packages
blood test

# 3. Real DEX bytecode conformance (requires javac + Android SDK d8)
python3 scripts/conformance-diff.py

# 4. Phase 2–4 end-to-end verification suites
python3 scripts/phase2-verify.py
python3 scripts/phase3-verify.py
python3 scripts/phase4-verify.py

# 5. Phase 5–8 Studio E2E, Differential UI Trace, Fuzz Corpus, Perf Gate & Packaging
python3 scripts/studio-e2e-verify.py --bloodsim /tmp/bloodsim
python3 scripts/ui-trace-diff.py --self-test
python3 scripts/ui-trace-diff.py --bloodsim /tmp/bloodsim
python3 scripts/fuzz-corpus-verify.py --bloodsim /tmp/bloodsim
python3 scripts/perf-gate.py --bloodsim /tmp/bloodsim
python3 scripts/render-package-manifests.py --self-test

# 6. Real on-the-fly Android XML APK E2E (requires aapt2 + javac + d8)
python3 scripts/real-apk-e2e-verify.py
```
