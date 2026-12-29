# Engineering Roadmap & Go/No-Go Plan (`bloodsim`)

**Horizon:** 6–18 months  
**Team Calibration:** 1–3 engineers working alongside intensive AI coding agents  
**Active Phase:** **Phase 1 — Complete (Core Foundation GREEN; Ready for Phase 2 Wedge)**

---

## 1. Strategic Sequencing

Because `bloodsim` builds a Zero-JVM DEX VM, hybrid AOSP JNI bridge, and cross-platform native ELF64 loader in pre-alpha `anomalyco/blood`, attempting full parity simultaneously would stall before shipping a usable product. This plan follows a **wedge-first progression**:

1. **Prove Blood toolchain viability** (Phase 0, Weeks 1–3).
2. **Deliver unbeatable cold start & `<1 ms` snapshots** on Views/Kotlin (Phase 1, Months 1–3).
3. **Win the AI agent & Compose CI niche** with MCP + Live-Attach GUI on 3 OSes (Phase 2, Months 4–6).
4. **Match `apksim` CI drop-in parity + React Native Hermes** on Linux/macOS (Phase 3, Months 7–10).
5. **Complete full parity:** Windows native ELF64/SysV↔MS64/`%fs:` TLS, Flutter ANGLE/SwiftShader, and 3-OS Host WebView (Phase 4, Months 11–18).

---

## 2. Phase-by-Phase Work Breakdown Structure (WBS)

### Phase 0 — Toolchain Verification Spike (Weeks 1–3)
**Objective:** De-risk `anomalyco/blood` v0.0.26+ FFI, executable memory, Skia C-API, and `pkg/ui` Shm windowing on **macOS arm64, Linux `x86_64`/`arm64`, and Windows `x86_64`**.  
**Status:** **ALL 3 OS CORE MATRICES GREEN** (`phase0-verify` run `52455565067` on `ubuntu-latest`, `macos-15`, `windows-2025`; [PHASE-0-REPORT.md](PHASE-0-REPORT.md)). Desktop `pkg/ui` (`wgpu-native v29` + Clang 19+ on Linux) and Windows Shm/COM/SEH probes remain scheduled for Phases 2/4.

- [x] Pin exact `anomalyco/blood` release version (`v0.0.26`), binary SHA-256, and fail-closed install automation (`scripts/setup-blood.sh`, `scripts/setup-blood.ps1`).
- [x] Spike 1 (`exec-trampoline`): Allocate RW memory, emit native machine code from pure Blood bytes, flip `RW → RX`, and invoke via `@indirect` on Linux `x86_64` (`mmap`), macOS `arm64` (`MAP_JIT`), and Windows `x86_64` (`VirtualAlloc` MS x64) — CI run `52455565067`.
- [x] Spike 2 (`c-api-canvas`): Dynamically load opaque C-API (`dlopen`/`dlsym`/`@indirect` against `libcairo.so.2` / `libcairo.2.dylib`) and emit a verified offscreen PNG on Linux `x86_64` and macOS `arm64`. *(Prebuilt `skia-c` + Windows still open for Phase 2.)*
- [x] Spike 3 (`shm-ipc`): Multi-process `BSIMFB01` Shared-Memory Triple-Buffer Ring live attach → detach → re-attach without producer restart on Linux `x86_64` and macOS `arm64`. *(Blood `pkg/ui` desktop window requires Clang 19+ and `wgpu-native v29` on Linux; Windows `CreateFileMappingW` pending Phase 2.)*
- [x] Spike 4 (`stdlib-bench`): Verify `std.SecureMap`, `std.tasks.Tasks.Deterministic`, `pkg/bsqlite` + `std.sys.MemFs`, `pkg/zip`, `pkg/mcp`, and `pkg/binfmt` on all 3 OSes (CI run `52455565067`).
- [x] Write Phase 0 verification report ([PHASE-0-REPORT.md](PHASE-0-REPORT.md)); keep [ADR-0005](adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md) Pure-Blood policy unchanged across verified targets.
- [x] Run cross-host Phase 0 spike matrix on **macOS Apple Silicon (`arm64`)**, **Linux (`x86_64`)**, and **Windows (`x86_64`)** (CI run `52455565067` GREEN). *(Windows Shm/COM/SEH & desktop `pkg/ui` tracked in Phases 2/4.)*

**Go/No-Go Gate 0:**
- Linux `x86_64`, macOS `arm64`, and Windows `x86_64` core primitives: **PASS** (zero local C/asm source files; CI run `52455565067`).
- On Phase 2/4 desktop features: if Blood FFI blocks COM (`WebView2`) or Windows SEH boundaries, execute the [ADR-0005](adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md) amendment (`<500 LOC` auditable PAL C shim vs. deferring affected platform features).

---

### Phase 1 — Vertical Slice #1: Zero-JVM DEX VM + CoW Snapshot Core (Months 1–3)
**Objective:** Execute Kotlin/Java/Android Views bytecode headlessly in Mode A with deterministic `<1 ms` checkpoint/rewind, fail-closed setup, and differential conformance across macOS, Linux, and Windows.

- [x] Implement `bloodsim setup` (`setup.blood`, ADR-0006) with fail-closed zip-slip rejection, Ed25519 manifest signature verification, and SHA-256 verification (`--init-dev-bundle`, `--offline`, `--status`). *(Hosted upstream AOSP API 36/37 CDN artifact bundle & Roboto/ICU download scheduled with Phase 2 `framework.dex` bootstrapping.)*
- [x] Build `packages/vm-core` foundations: `pkg/zip` fail-closed APK & split-APK loader (`load_apk_splits`), DEX v35–41 parser (incl. `interfaces_off`), payload-aware verifier (`ref_mask` bitsets), classloader tiers, inherited field layout, vtables, and 16-slot Interface Method Table (IMT).
- [x] Build Tier-0 register-threaded interpreter (`interp.blood`): Dalvik wrapping arithmetic, div-by-zero & typed catch hierarchy, `check-cast`/`instance-of`, `const-class`, `packed-switch`/`sparse-switch`, `filled-new-array`/`fill-array-data`, lazy `<clinit>`, monomorphic Call/Field ICs, 4 fused superinstructions, and `invoke-polymorphic`/`invoke-custom`.
- [x] Build Mode A explicit cooperative scheduler (`scheduler.blood`), precise mark-sweep GC (`heap.blood`), and 4 KiB software card-table CoW snapshot engine with nested snapshot truncation and 4 MiB CoW vs. full-copy benchmark (`395×` faster).
- [x] Build core `packages/aosp-bridge`: ARSC/binary-XML decoder (`arsc.blood`), snapshotable `SimFs` (`sim_fs.blood`), R8-proof `SimNet` (`sim_net.blood` with deterministic RTT clock advance), `SimSession` synced `bsqlite` `SAVEPOINT` + VM CoW + UI tree rewind, expanded JNI (`Object`, `Class`, `String`, `StringBuilder`, `System.arraycopy`, `Math`, `Throwable`, `Unsafe`, `libcore.io.Linux`, `SystemClock`, `AssetManager`, `Log`, `SQLiteConnection`, `ViewHost`, `MethodHandle`/`CallSite`), and `packages/cli` (`--version`, `setup`, `info`, `run`, `exec-dex`, `bench-snapshot`, `conformance`).
- [x] Stand up differential conformance harness ([`scripts/conformance-diff.py`](../scripts/conformance-diff.py) + [`conformance/ConformanceSuite.java`](../conformance/ConformanceSuite.java) + [`conformance/oracle-api36.json`](../conformance/oracle-api36.json)): **12/12 real `javac` + `d8` DEX tests match OpenJDK 21 oracle**, plus optional `--emulator` (`adb shell dalvikvm`) hook. *(Live KVM API 36/37 Android Emulator CI check pending emulator runner.)*

**Go/No-Go Gate 1 (vs. `apksim` & `droidsim`):**
- Cold launch to first UI tree **`< 50 ms`** (Mode A semantic).
- Headless RSS **`< 35 MB`**.
- Median `checkpoint_create` + `checkpoint_rewind` **`< 1 ms`** across 100 consecutive cycles with **100% SHA-256 identical outputs** on macOS, Linux, and Windows.

#### Measured Phase 1 Benchmarks (Linux `x86_64`, Blood `v0.0.26`)

| Metric | Measured Value | Gate 1 Target | Status |
| :--- | :--- | :--- | :--- |
| **Workspace tests (`blood test`)** | **13/13 PASS** (0 failed, 0 refused) | All pass | **PASS** |
| **3-OS Vertical Slice #1 CI (`phase1-verify` run `52455564966`)** | **`linux-x86_64`, `macos-arm64`, `windows-x86_64` all PASS** | Cross-OS identical digest | **PASS** |
| **Differential `d8` conformance (`scripts/conformance-diff.py`)** | **12/12 matched OpenJDK 21 oracle** + **10/10 built-in PASS** | 0 mismatches | **PASS** |
| **Release CLI binary size (`/tmp/bloodsim`)** | **`6,420,896 bytes` (6.2 MB)** | `≤ 25 MB` ([ADR-0006](adr/0006-pinned-android-api-and-first-run-artifact-setup.md)) | **PASS** |
| **Cold boot to first `UI_TREE` (in-process)** | **`784 µs` (`0.784 ms`)** | `< 50 ms` | **PASS** |
| **100 synced VM CoW + `bsqlite` + `SimFs` + `SimNet` + UI rewinds** | **`avg 0 µs`, `max 4 µs`** (FNV-1a digest `9312176181535518649`) | `< 1 ms` | **PASS** |
| **4 MiB heap (524,288 words, 2 dirty pages) CoW vs. full copy** | **`1 µs` CoW vs. `395 µs` full copy (`395×` faster)** | `< 1 ms` | **PASS** |
| **5-run CLI wall median (incl. 100× 4 MiB full-copy bench)** | **`45.06 ms`** (range `43.60–49.54 ms`; ~39.5 ms spent in full-copy baseline) | `< 50 ms` | **PASS** |
| **Peak RSS (`os.wait4` `ru_maxrss`, incl. 4 MiB bench arena)** | **`14,612 KB` (`14.27 MB`)** | `< 35 MB` | **PASS** |

> *Note: Local SDK `build-tools/35.0.0/d8` warned that API level 36 exceeds its max supported API 34 and emitted DEX `039`; `dex.blood` parses DEX `035`–`041`. Real AOSP `framework.dex` + `core-oj.dex` numbers will be re-measured once the hosted API 36/37 artifact bundle lands in Phase 2.*

---

### Phase 2 — Vertical Slice #2: Jetpack Compose + MCP + Live-Attach GUI ("Wedge Release", Months 4–6)
**Objective:** Make `bloodsim` decisively better than `apksim` & `droidsim` for Jetpack Compose AI coding agent workflows and headless CI.

- [ ] Expand `aosp-bridge` JNI surface (`ActivityStack`, `WindowManager`, `InputRouter`, `Choreographer`, `Canvas`/`Paint`/`Path`/`Typeface`, Coroutines/Unsafe) until a real multi-screen **Jetpack Compose** app renders cleanly.
- [ ] Build **Tier-1 Install-Time AOT Cache** for `framework.dex` & `core-oj.dex` inside `bloodsim setup`.
- [ ] Implement `packages/render-pipeline` 3-state Lazy Pixel Render (`SemanticOnly` ↔ `OnDemandScreenshot` ↔ `LiveAttached`) with DisplayList capture & Skia C-API rasterizer.
- [ ] Build `packages/mcp-adb` MCP JSON-RPC 2.0 server (`ui_tree`, `tap`, `swipe`, `type_text`, `press_key`, `advance_clock`, `wait_idle`, `checkpoint_*`, `screenshot`, `network_mode`, `config_set`, `recording_export`) + `InputArbiter` FSM + `.simrec`.
- [ ] Build `packages/gui-shell` native Blood `pkg/ui` window: Shm Ring viewer, live attach/detach, resize/rotate/foldable, dark/locale/font live toggles, agent action overlay (cursor, ripple, highlighted node box), pause/takeover controls, and checkpoint rewind scrubber.
- [ ] Run Compose UI Test conformance suite against Android Emulator and `aglose/apksim`.

**Go/No-Go Gate 2 (Wedge Victory Gate):**
- Real Compose APK + Compose UI Test suite passes 100% headlessly via MCP.
- CI runtime **`2–4× faster`** than `apksim` on equivalent hardware and **`>3× lower` RAM**.
- Live `bloodsim attach` displays first live frame in **`< 100 ms`** without restarting the VM; Human Takeover → Hand Back loop verified end-to-end on macOS, Linux, and Windows.

---

### Phase 3 — Drop-In CI Parity (`adb`) + Tier-2 Native Cache + Linux/macOS ELF64 & React Native (Months 7–10)
**Objective:** Replace Android Emulator/`apksim` directly in Gradle CI and run native NDK / React Native APKs on Linux & macOS.

- [ ] Implement `adb` wire-protocol bridge (`install`, `sync`, `shell:am instrument`, `logcat`, `screencap`, `input`) for `gradle connectedAndroidTest` (Espresso + UiAutomator).
- [ ] Implement `bloodsim test --parallel auto` worker pool + R8-proof HAR network record/replay & fault injection.
- [ ] Implement `bloodsim serve` browser live preview (WebSocket stream off the Shm Ring).
- [ ] Build **Tier-2 Content-Addressed Hot-Method Native Cache** for APK DEX methods.
- [ ] Implement `packages/elf-abi` ELF64 loader, `bloodsim compat --json`, Linux Bionic-to-glibc shim (+ `arm64` `tpidr_el0` rewrite), macOS 16 KB W^X `MAP_JIT` + `pthread_cond_timedwait` fix + `arm64` variadic trampolines.
- [ ] Implement **Mode A → Mode B auto-escalation** (OS threads + Safepoint STW GC + `JNIEnv` `HandleTable`).
- [ ] Validate `androidx.graphics.path.so` through a production **React Native release APK (`libhermes.so`)**.

**Go/No-Go Gate 3:**
- 1,000–4,000 Espresso/Compose/UiAutomator CI tests match or beat `apksim` throughput on macOS & Linux headless.
- React Native release APK boots and runs interactively in both headless MCP and `LiveAttached` window mode without Metro.

---

### Phase 4 — Full Cross-Platform Parity: Windows Native ELF64 + Flutter + Host WebView (Months 11–18)
**Objective:** Close the remaining parity gaps natively on all 3 OSes without Docker or WSL.

- [ ] **Windows Native ELF64:** Pure-Blood dynamic x86-64 System V ↔ MS x64 trampoline emitter (`VirtualAlloc` RW→RX, 32-byte shadow space, `xmm6–15` preservation), `%fs:` TLS & `fs:0x28` stack-canary binary rewriter, Bionic-to-Win32 shim (`epoll`/IOCP, `futex`/`WaitOnAddress`, `pthread`/`SRWLOCK`), and strict DWARF-vs-SEH exception boundary.
- [ ] Validate NDK libraries and React Native Hermes release APK running natively on Windows `x86_64` (zero WSL, zero Docker).
- [ ] **Flutter (`libflutter.so`):** Integrate prebuilt **ANGLE** (Metal/Vulkan/D3D11) and **SwiftShader** (CPU fallback for GPU-less CI) compositing into the Unified Offscreen Framebuffer; verify debug hot reload port forwarding (`adb forward`).
- [ ] **3-OS Offscreen Host WebView:** Integrate prebuilt `webview-c` wrappers (`WKWebView` macOS, `WebKitGTK` Linux, `WebView2` Windows) with JS evaluation, `@JavascriptInterface`, cookies, history, `shouldInterceptRequest` → `SimNet`, and DOM accessibility merge into `ui_tree`.

**Go/No-Go Gate 4 (v1.0 Parity Release):**
- All 4 app stacks (Compose/Views, React Native, Flutter, WebView) pass smoke + automated UI test matrices natively on macOS `arm64`, Linux `x86_64`/`arm64`, and Windows `x86_64`.

---

## 3. Conformance & Regression Strategy

1. **Every Bug Becomes a Fixture:** Mirror `aglose/apksim`'s discipline — every DEX miscompile, JNI divergence, or ELF loader edge case gets a minimal fixture APK/unit test.
2. **Differential Oracle:** Compare `bloodsim` return values, exceptions, and Skia screenshot pixels against a pinned API 36/37 Android Emulator (and `apksim` where useful) before changing framework behavior.
3. **CI Startup & Memory Gate:** Starting in Phase 1, run interleaved launch-time and RSS benchmarks on every PR; regressions exceeding `+10%` cold boot or `+5 MB` RSS fail CI unless backed by a documented ADR trade-off.
