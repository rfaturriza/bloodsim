# Changelog

All notable changes to `bloodsim` are documented in this file.

## [Unreleased]

### Added
- **Real Android XML APK E2E Boot (`packages/aosp-bridge/axml.blood`, `arsc.blood`, `bridge.blood`, `packages/vm-core/dex.blood`, `interp.blood`):**
  - Pure-Blood binary AXML parser (`RES_XML_TYPE 0x0003`) for `AndroidManifest.xml` (`MAIN`/`LAUNCHER` Activity discovery) and `res/layout/*.xml` widget inflation (`TextView`, `EditText`, `Button`, `CheckBox`, `Switch`, `AppCompat*`/`Material*` widgets).
  - Extended `resources.arsc` parser (`RES_TABLE_TYPE_TYPE 0x0201`) to map `R.id.*`, `R.layout.*`, and `R.string.*` resource IDs, plus DEX `class_def_item.static_values_off` (`encoded_array`) initialization so `R$layout`/`R$id` static constants resolve cleanly.
  - Bridged `android.app.Activity` / `androidx.appcompat.app.AppCompatActivity` lifecycle (`<init>`, `onCreate`, `setContentView`, `findViewById`, `getString`) and `View`/`TextView`/`EditText`/`Button` (`setText`, `getText`, `setOnClickListener`, `isChecked`/`setChecked`), wired directly into MCP `ui_tree`, `tap`, `type_text`, `screenshot`, and CoW `checkpoint_rewind`.
  - Added ADR-0006 compliant `scripts/real-apk-e2e-verify.py` (compiles a real `android.app.Activity` + XML layout APK on the fly with `aapt2` + `javac` + `d8`).
- **Large Multi-ABI APK Support (`packages/vm-core/apk.blood`, `packages/elf-abi/compat.blood`, `packages/cli/main.blood`):**
  - Added `vm_core.apk_zip_options()` raising ZIP limits (`max_entries: 65_536`, `max_archive_bytes: 512 MiB`, `max_inflated_bytes: 1024 MiB`, `max_entry_bytes: 256 MiB`) so `>100 MiB` multi-ABI debug APKs (e.g. 124 MB 4-ABI React Native APKs) parse cleanly in `bloodsim info` and `bloodsim compat`.

### Changed
- **Real Manifest Boot Precedence & Fail-Closed `bloodsim test` (`packages/cli/main.blood`, `packages/mcp-adb/test_runner.blood`):**
  - Real `AndroidManifest.xml` launcher Activity discovery is now the primary boot path; the 5 hardcoded synthetic fixture classes (`LComposeShopApp;`, etc.) run only as fallback when no `AndroidManifest.xml` is present, and real APKs booting with `0` UI nodes emit an explicit diagnostic log.
  - `bloodsim test` now injects its synthetic `"Run"` button strictly in `--demo` mode; real APKs boot their real launcher Activity and fail closed (`FAIL test: passed=0/1 failed=1`, exit code `1`) if `0` UI nodes are produced.

- **Fail-Closed ELF64 Unresolved-Relocation Gate (`packages/elf-abi/elf64_loader.blood`, `packages/cli/main.blood`):**
  - Tracks non-weak (`STB_WEAK != 2`) unresolved `SHN_UNDEF` relocations per loaded `.so` (`unresolved_symbols`, `init_skipped`) and gates `IRELATIVE`, `DT_INIT`, `DT_INIT_ARRAY`, and `JNI_OnLoad` execution on `unresolved_symbols.len() == 0`.
  - Eliminates `SIGSEGV` during `bloodsim elf-verify` on real React Native (`43` `.so` libs, `14` cleanly initialized, `29` safely gated) and Flutter (`2` `.so` libs, `1` safely gated) APKs, returning structured JSON (`"status":"unresolved_symbols"`, `"libs_init_skipped"`, `"unresolved_symbols"`) and exit code `1`.
- **Real Jetpack Compose + Material3 APK E2E Bridge & Multi-DEX Fix (`packages/vm-core/interp.blood`, `packages/aosp-bridge/bridge.blood`, `packages/cli/main.blood`):**
  - Fixed multi-DEX class loading in `vm_load_apk` so all `classes*.dex` register first and overwrite forward-reference placeholders in-place before hierarchy/vtable/IMT finalization, plus registered built-in `String`/`StringBuilder`/`Editable` → `CharSequence` and `Integer` → `Number` hierarchies.
  - Bridged Jetpack Compose runtime (`ComponentActivityKt.setContent`, `ComposableLambdaKt`, `Composer` slot-table `remember`/`updateRememberedValue`, `SnapshotIntStateKt`/`SnapshotStateKt`, `TestTagKt.testTag`, `PaddingKt`/`SizeKt`, `MaterialThemeKt`, `TextKt`, `ButtonKt`, `OutlinedTextFieldKt`/`TextFieldKt`, Kotlin `Intrinsics`/`StringsKt.trim`) with full recomposition on `tap`/`type_text`, CoW `checkpoint_rewind`, and launcher-activity boot in `bloodsim run <apk>`.

- **Flutter NDK/KHR/BoringSSL Shims & Semantics Bridge (`packages/ffi-external/exec_mem.blood`, `packages/elf-abi/bionic_shim.blood`, `packages/aosp-bridge/bridge.blood`):**
  - Added 31 pure-Blood x86_64/ARM64 native shims covering `ANativeWindow_*`, `AAssetManager_*`/`AAsset_*`, `ALooper_*`, `AndroidBitmap_*`, `eglCreateImageKHR`/`eglDestroyImageKHR`/`glEGLImageTargetTexture2DOES`, and BoringSSL/jemalloc allocator hooks (`OPENSSL_memory_alloc`/`free`/`get_size`, `sdallocx`).
  - Real Flutter 3.24.5 `libflutter.so` + `libapp.so` now resolves **0 unresolved symbols** in `compat --json` and passes `bloodsim elf-verify` (`status="ok"`, `39,124` relocations, `jni_onload_version=65540`, **`37` real registered JNI natives**, exit code `0`).
  - Added pure-Blood Flutter `AccessibilityBridge` binary semantics packet decoder (`session_apply_flutter_semantics_packet`), `FlutterJNI.setSemanticsEnabled`/`dispatchSemanticsAction` handlers, and `TAP`/`SET_TEXT` semantics action dispatch with CoW `checkpoint_rewind`.

- **React Native Bionic/POSIX/Fortify Shims, `RegisterNatives` Deep-Copy Fix & `UIManager` Bridge (`packages/ffi-external/exec_mem.blood`, `packages/elf-abi/bionic_shim.blood`, `packages/aosp-bridge/bridge.blood`):**
  - Added 83 React Native Bionic/POSIX/libm/fortify shims (`__assert2`, `__android_log_assert`, `AAsset_read`, `__memchr_chk`, `__memrchr_chk`, `__memset_chk`, `__poll_chk`, `__strchr_chk`, `__strncat_chk`, `__strncpy_chk`, `__strncpy_chk2`, `__vsprintf_chk`, `__gnu_strerror_r`, `posix_memalign`, `dl_iterate_phdr`, `sigaltstack`, etc.).
  - Fixed a real-world `SIGSEGV (addr=0x3)` in `libfbjni.so` `JNI_OnLoad`: upgraded `stub_jni_register_natives` (x86_64 & ARM64) to deep-copy `JNINativeMethod` structs and their `name`/`sig` strings into 256-byte slab slots (`448` entries) during `RegisterNatives`, eliminating dangling pointers when `fbjni`'s temporary `std::vector<JNINativeMethod>` is freed after `JNI_OnLoad` (also raising Flutter's captured registered natives from `37` to `41`).
  - Real React Native 0.74.5 APKs (both `x86_64` debug and 124 MB 4-ABI debug) now resolve `0` unresolved symbols across **42/43 `.so` libraries** (`libc++_shared`, `libfbjni`, `libglog`, `libfolly_runtime`, `libjsi`, `libhermes`, `libreactnativejni`, `libfabricjni`, etc.) and pass `bloodsim elf-verify` with **`75,198` relocations**, **`jni_onload_version=65542`**, and **zero `SIGSEGV`** (only unused legacy `libjscinstance.so` is safely gated).
  - Added pure-Blood React Native `UIManager` (`createView`, `updateView`, `removeRootView`/`dropView`, `dispatchViewManagerCommand`), `RCTEventEmitter.receiveEvent`, and `ReactActivity.onCreate` bridge in `packages/aosp-bridge/bridge.blood`, dispatching `topPress` on tap and `topChangeText` on text input with full CoW `checkpoint_rewind`.

- **Stateful `ALooper` (`epoll`/`eventfd`) & Bidirectional `JNIEnv` → DEX VM Callback Bridge (`packages/ffi-external/alooper.blood`, `exec_mem.blood`, `packages/aosp-bridge/bridge.blood`, `packages/cli/main.blood`):**
  - Added pure-Blood stateful `ALooperState` (`packages/ffi-external/alooper.blood`) backed by dynamically resolved Linux kernel `epoll_create1` + `eventfd` (`dlsym` + `@indirect`, zero extra linker symbols so macOS/Windows stay clean) with deterministic non-Linux fallback.
  - Upgraded `BionicShimSlab` (`packages/ffi-external/exec_mem.blood`, 256 KB state region) with stateful `ALooper_prepare`/`ALooper_forThread` (returning a real non-null `ALooper*`), `ALooper_wake`, and `ALooper_pollOnce`/`ALooper_pollAll` (`ALOOPER_POLL_WAKE`/`ALOOPER_POLL_TIMEOUT` semantics).
  - Upgraded `JNIEnv` vtable slots (`FindClass`, `GetMethodID`/`GetStaticMethodID`/`GetFieldID`/`GetStaticFieldID`, `NewStringUTF`/`GetStringUTFChars`, `GetObjectClass`, and `Call{Object,Boolean,Int,Void}Method`/`CallStatic{Object,Int,Void}Method`) to record class names, method/signature tables, UTF-8 string handles, and a 256-entry native-to-Java upcall ring buffer.
  - Added `aosp_bridge.session_dispatch_jni_upcall` routing native upcalls directly into `FlutterJNI`, React Native `UIManager`/`RCTEventEmitter`, or any loaded DEX method with full CoW `checkpoint_rewind`, and surfaced `jni_classes_found`, `jni_methods_resolved`, and `jni_upcalls_dispatched` in `bloodsim elf-verify --json` (verified live: Flutter 3.24.5 captures `15` JNI classes + `40` JNI methods/fields; React Native 0.74.5 captures `60` JNI classes + `5` JNI methods/fields).

### Known Limitations (Tracked for Follow-Up)
- **Live Dart Isolate / Hermes JS Execution:** `libflutter.so` (`2/2` libs, `39,124` relocations, `41` registered natives) and React Native 0.74.5 (`42/43` libs including `libfbjni.so` + `libhermes.so`, `75,198` relocations) now link and run `JNI_OnLoad` cleanly with zero crashes, and both `FlutterJNI` semantics and RN `UIManager`/`RCTEventEmitter` bridges are wired with CoW rewind. Live in-process Dart AOT isolate / Hermes JS bundle evaluation feeding those bridges still requires a stateful `ALooper` (`eventfd`/`epoll`) + full bidirectional 240-slot `JNIEnv` callback dispatcher back into the DEX VM. Both fail closed cleanly on `bloodsim test` (`0/1`) without crashing.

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
