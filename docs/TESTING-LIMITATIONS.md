# Testing Matrix & Known Limitations — `bloodsim`

This document states clearly **what `bloodsim` tests today, where each test runs, and where the exact boundaries and limitations are**. No synthetic fixtures or partial bridges are presented as full Android OS parity.

---

## 1. Test Coverage Matrix (Where Tests Actually Run)

| Test Suite | Where It Runs | Verified Scope | What It Does **Not** Cover |
| :--- | :--- | :--- | :--- |
| **Pure-Blood Workspace Tests (`blood test`)** | GitHub Actions (`linux-x86_64`, `macos-arm64`, `windows-x86_64`) & local dev | **58 tests** across all 8 packages (`ffi-external`, `vm-core`, `elf-abi`, `render-pipeline`, `aosp-bridge`, `mcp-adb`, `gui-shell`, `cli`), including BloodSim Studio UI state & `.simrec` Flight Recorder, `InputArbiter`, WebView bridge hydration, HBC v96 VM, CoW snapshots, ARM64/x86-64 JNI stubs, and MCP/ADB protocol. | Real OS display rendering (X11/Wayland/Win32/Cocoa) and real-world third-party APKs. |
| **DEX Conformance (`scripts/conformance-diff.py`)** | GitHub Actions (`linux-x86_64`, `macos-arm64`, `windows-x86_64`) | **12/12** real `javac` + `d8` DEX bytecode cases diffed against OpenJDK 21 (with built-in fallback when `d8` is absent). | Full Dalvik/ART opcode edge cases (e.g., complex reflection, `MethodHandle`, exotic verifier corner cases). |
| **Compose UI Test Harness (`scripts/compose-conformance.py`)** | GitHub Actions (`linux-x86_64`) | **8/8** API 36 Compose scenarios against the signed clean-room bundle (`aot_verified_methods=46`), Tier-1 AOT cache hit, modal z-order, R-09 zero visual drift. | Full Jetpack Compose Material3 layout/animation/gesture engine on arbitrary production apps. |
| **Phase 2–4 Verification (`scripts/phase2-verify.py`, `phase3-verify.py`, `phase4-verify.py`)** | GitHub Actions (`linux-x86_64`, `macos-arm64`, `windows-x86_64`) | 17-tool MCP + `.simrec` replay, `bloodsim test --parallel auto --repeat 1000`, `bloodsim serve` HTTP/WS, `bloodsim adb` wire bridge + Dart VM Service relay, Tier-2 JIT cache, Mesa `llvmpipe` / ANGLE GLES probe, Win64 ELF64 trampoline + `%fs:` rewriter probe, `libandroidx.graphics.path.so` live load. | Real Flutter/RN/WebView APKs on Windows and macOS; hardware GPU/Vulkan rendering. |
| **Studio E2E & Differential UI Trace (`scripts/studio-e2e-verify.py`, `scripts/ui-trace-diff.py`)** | GitHub Actions (`linux-x86_64`, `macos-arm64`, `windows-x86_64`) | Automated `bloodsim serve` HTTP E2E (`/`, `/state`, `/cmd`, `/simrec/export`, `/simrec/clear`, `/simrec/replay`, `/shutdown`) and 2-run deterministic `.simrec` UI trace replay parity; optional `--emulator <serial>` mode replays identical traces on a live Android Emulator via `adb` + `uiautomator dump`. | Live Android Emulator (`--emulator`) is opt-in locally/nightly and not booted on standard push/PR CI runners. |
| **Real-APK E2E (`scripts/real-apk-e2e-verify.py` + local Gradle APKs)** | **Local Linux `x86_64` only** (binary `.apk` files are prohibited in Git per [ADR-0006](adr/0006-pinned-android-api-and-first-run-artifact-setup.md)) | **9/9 real Gradle-built APKs** across **5 frameworks** (Android XML debug/release, Jetpack Compose debug/release, Flutter 3.24.5 AOT release, React Native 0.74.5 debug + release HBC v96, Android WebView debug/release) executing the identical 5-step interactive MCP flow (`Count: 2`, `Hello, Rizky!`). | Arbitrary complex Play Store apps, multi-screen navigation graphs, background services, and non-Linux hosts. |
| **Documentation & Policy Gates (`scripts/docs-check.py`, ADR-0005/0006)** | GitHub Actions (every PR/push) | Required docs, ADR index integrity, zero broken relative links, zero placeholder markers, zero local `.c`/`.cpp`/`.s`/`.so`/`.apk` files, `std.Unsafe` isolation to `packages/ffi-external/`. | Functional runtime correctness. |

---

## 2. Per-Framework Functional Limitations

### Android XML & Views
- **Verified:** Binary `AndroidManifest.xml` launcher discovery, `resources.arsc` ID/string/layout resolution (including AGP 8.x `aapt2`-flattened `res/<hash>.xml`), `Activity`/`AppCompatActivity` lifecycle (`onCreate`, `setContentView`, `findViewById`), `TextView`, `EditText`, `Button`, `CheckBox`, `Switch`, click listeners, MCP `ui_tree`/`tap`/`type_text`/`screenshot`, and `<1 ms` Mode A CoW rewind.
- **Limitations:**
  - Complex `ConstraintLayout`, `RecyclerView` view-holder recycling, `FragmentManager` backstacks, custom `View.onDraw` Canvas shaders, and `ViewModel`/`LiveData` lifecycle edge cases are only partially modeled or unimplemented.
  - No `WindowManager` transitions, IME soft-keyboard layout insets, or multi-window split-screen emulation.

### Jetpack Compose + Material3
- **Verified:** Multi-DEX class loading, `ComponentActivityKt.setContent`, `Composer` slot-table `remember`/`updateRememberedValue`, `SnapshotIntStateKt`/`SnapshotStateKt`, `Modifier.testTag`, `Text`, `Button`, `OutlinedTextField`/`TextField`, Kotlin `Intrinsics`/`StringsKt`, live recomposition on `tap`/`type_text`, and CoW rewind.
- **Limitations:**
  - Bridges the Compose runtime at the Kotlin/DEX API boundary rather than running full AOSP Skia/Compose `LayoutNode` measurement passes.
  - Advanced Compose features (`LazyColumn`/`LazyGrid` scrolling physics, `AnimatedVisibility`/transition specs, `Navigation-Compose` deep links, custom `DrawScope` graphics, `AndroidView` interop) are not yet supported.

### Flutter (3.24.5 AOT)
- **Verified:** Live Linux `x86_64` boot of real `libflutter.so` + `libapp.so` (`0` unresolved ELF symbols, `ANativeWindow_lock` 360×640 RGBA8888 software framebuffer, per-thread `ALooper`, `JNIEnv` upcalls, wire `updateSemantics` decoding, and multi-turn MCP `tap`/`setText`).
- **Limitations:**
  - Validated specifically against **Flutter 3.24.5 release `x86_64`**. Other Flutter engine versions may alter `SemanticsNode.updateWith` wire encoding or JNI method signatures.
  - Software rasterization only — no hardware Vulkan/Impeller GPU acceleration.
  - `PlatformViews`, camera/video/audio plugins, and `MethodChannel` plugins requiring Android OS system services are not implemented.
  - Requires host font root auto-provisioning (`/tmp/bloodsim_android_root/etc/fonts.xml` + `Roboto-Regular.ttf`) for `SkFontMgr_Android`.

### React Native (0.74.5 Debug & Release HBC v96)
- **Verified:** All `43/43` `.so` libraries load with `0` unresolved symbols (`elf-verify` clean). Debug APKs execute via the Pure-Blood Metro JS bundle evaluator (`rn_bundle.blood`), and release APKs (`HBC v84..v96`) execute via the Pure-Blood Hermes Bytecode register VM (`hbc_vm.blood`) with persistent `useState` slots and live closure dispatch.
- **Limitations:**
  - **Does not run full C++ `libhermes.so` / JSI / TurboModules / Fabric native UI threads end-to-end.**
  - `hbc_vm.blood` implements a focused subset of Hermes opcodes (`CreateEnvironment`, `CreateClosure`, `Call1`–`Call4`, `NewObjectWithBuffer`, `NewArrayWithBuffer`, `Add`/`Sub`, `JmpTrue`/`JmpFalse`, `String.prototype.trim`). Production RN apps relying on full ES2023 runtime features, `Reanimated` worklets, `react-native-gesture-handler`, or custom C++/Java TurboModules will fail or hit unimplemented opcodes.

### Android WebView & Non-Headless Human Takeover
- **Verified:** `assets/*.html` (`file:///android_asset/...`), `loadData`/`loadDataWithBaseURL`, `WebSettings`, `WebViewClient`, `WebChromeClient`, `CookieManager`, real DEX `@JavascriptInterface` execution, and live non-headless Human Takeover in `bloodsim serve` (`GET /webview` iframe + synchronous `window.<obj>` `Proxy` → `POST /webview/bridge` + `POST /webview/sync`).
- **Limitations:**
  - **Headless mode (`bloodsim test`, `bloodsim run --mcp`) is NOT a full Chromium/V8 engine.** It uses a Pure-Blood HTML/DOM parser and `onclick` evaluator wired to DEX `@JavascriptInterface`. Complex client-side SPAs (bundled React/Vue/Angular apps loaded inside a WebView) require non-headless `bloodsim serve` (which uses the user's real browser engine) rather than headless DOM evaluation.
  - In `bloodsim serve`, remote HTTPS URLs that send `X-Frame-Options: DENY` or restrictive `Content-Security-Policy: frame-ancestors` cannot render inside the embedded takeover `<iframe>` and require opening in a standalone browser tab.

---

## 3. Platform & Host Environment Limitations

| Host Platform | Current CI Status | Real-APK & Native Limitations |
| :--- | :--- | :--- |
| **Linux `x86_64`** | **Primary CI + Local Verified** | All 58 workspace tests, Phase 0–5 harnesses, and all 9/9 real APKs verified here. Requires `x86_64` ABI in APKs that ship native `.so` libraries (`arm64-v8a`-only APKs cannot run natively on `x86_64`). |
| **macOS `arm64`** | **CI Green (`macos-26` + Release Verified)** | All 58 workspace tests, ARM64 JNI stubs (`FindClass`/`GetMethodID`/`NewStringUTF`/`GetStringUTFChars`), Phase 0–5 harnesses, and `v0.5.0-alpha.1` release builds pass natively on Apple Silicon. `WKWebView`, `pkg/ui` Cocoa windowing, and full `arm64-v8a` real Flutter/RN APKs are not yet end-to-end verified in CI. |
| **Windows `x86_64`** | **CI Green (`windows-2025` + Release Verified)** | All 58 workspace tests, `win64-elf-probe` (MS64↔SysV trampolines + `%fs:` rewriter), Phase 0–5 harnesses, and `libandroidx.graphics.path.so` pass in CI. Real Flutter AOT, React Native, and `WebView2` end-to-end APKs have **not** yet been validated on native Windows. |
| **Interactive Desktop GUI (`bloodsim gui`)** | **Unit-Tested Only** | Layout, theme toggle (`Theme.Dark`/`Theme.Light`), and `InputArbiter` routing are verified in `packages/gui-shell/gui_tests.blood`, but real X11/Wayland/Win32/Cocoa window rendering is not covered by automated headless CI visual tests. |

---

## 4. Android System & Non-Goal Boundaries

By design (see [PRD.md](PRD.md) and [ARCHITECTURE.md](ARCHITECTURE.md)), `bloodsim` is a **user-space deterministic simulator**, not a full Linux-kernel Android emulator:
- **No QEMU / KVM / Linux Kernel:** Kernel drivers, SELinux policies, binder IPC across separate OS processes, and root/system daemons are not emulated.
- **No Google Play Services (GMS):** Maps, Firebase Auth/FCM push, Play Billing, SafetyNet/Play Integrity, and AdMob SDKs are not bundled.
- **No Hardware Peripherals:** Camera, microphone, GPS/GNSS, Bluetooth, NFC, biometrics, accelerometer/gyroscope, and telephony/SMS hardware are stubbed or absent.
- **Deterministic Networking Only:** Live TLS/HTTP is intentionally gated behind deterministic `MockNet`/HAR replay in test mode; Blood's `std.crypto`/`pkg/tls` are pre-alpha and unaudited (see [R-10 in RISK-REGISTER.md](RISK-REGISTER.md)).
- **Fail-Closed Policy:** When a real APK boots with `0` UI nodes or an `.so` library has non-weak unresolved ELF symbols, `bloodsim test` and `bloodsim elf-verify` intentionally fail closed (non-zero exit code) instead of fabricating UI or risking a `SIGSEGV`.

---

## 5. Reproducing Tests Locally

```bash
# 1. Documentation, ADR index, link & placeholder checks
python3 scripts/docs-check.py

# 2. All 58 Pure-Blood unit & integration tests across all 8 packages
blood test

# 3. Real DEX bytecode conformance (requires javac + Android SDK d8)
python3 scripts/conformance-diff.py

# 4. Phase 2–4 end-to-end verification suites
python3 scripts/phase2-verify.py
python3 scripts/phase3-verify.py
python3 scripts/phase4-verify.py

# 5. Phase 5 BloodSim Studio HTTP E2E & Differential UI Trace Replay
python3 scripts/studio-e2e-verify.py --bloodsim /tmp/bloodsim
python3 scripts/ui-trace-diff.py --self-test
python3 scripts/ui-trace-diff.py --bloodsim /tmp/bloodsim
# Optional: diff the identical .simrec trace against a running Android Emulator
python3 scripts/ui-trace-diff.py --bloodsim /tmp/bloodsim --emulator emulator-5554

# 6. Real on-the-fly Android XML APK E2E (requires aapt2 + javac + d8)
python3 scripts/real-apk-e2e-verify.py
```
