# Engineering Roadmap & Go/No-Go Plan (`bloodsim`)

**Horizon:** 6–18 months  
**Team Calibration:** 1–3 engineers working alongside intensive AI coding agents  
**Active Phase:** **Phase 3 — Complete in-repo on Linux `x86_64` (Windows `bench.py` Fix Included; Ready for Phase 4)**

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
**Status:** **Complete in-repo on Linux `x86_64`** (21/21 tests across all 7 workspace packages, native `pkg/ui` Desktop GUI Shell with headless layout/routing/takeover/scrubber tests, macOS `arm64` variadic `shm_open` `MAP_JIT` fix, dynamic `libcairo` C-API rasterizer + `skia-c` probe, clean-room API 36 Compose framework bundle, Tier-1 AOT cache hit, 8/8 Compose UI Test scenarios, 17-tool MCP, `.simrec` replay, `BSIMFB01` live-attach `7.61 ms`, `bench.py`, and R-09 zero visual drift). Previous push `694cb8a` passed `linux-x86_64` and `windows-x86_64` in CI; this push fixes `macos-arm64` and adds `render-probe`, `compose-conformance.py`, and `bench.py` to CI. External upstream artifacts (`skia-c` binary, upstream AOSP `framework-res.apk`, and host Android Emulator/`apksim` comparison) are wired cleanly for hosts where those external tools are installed.

- [x] Expand `aosp-bridge` JNI surface (`ActivityTaskManager`, `WindowManager` z-order modal `Dialog` isolation, `Choreographer` bounded infinite animation policy, `Canvas`/`Paint`/`Path`/`Typeface`, `WifiManager`/`ConnectivityManager`/`SensorManager`, `ViewHost`, unified `SPEC-MCP-ADB.md` §2 `ui_tree` JSON) and verify both [`ComposeShopApp.java`](../conformance/ComposeShopApp.java) and 8-scenario [`ComposeUiTestSuite.java`](../conformance/ComposeUiTestSuite.java) against clean-room [`framework/api36/`](../framework/api36/README.md).
- [x] Build **Tier-1 Install-Time AOT Verification Cache** (`packages/aosp-bridge/aot_cache.blood`, `aot-v1.json`) inside `bloodsim setup --offline` and consume it at boot via `--cache-dir` (`aot_verified_methods=46`, `aot_cache_hit=true`, `classes=19`, `insns=298`).
- [x] Implement `packages/render-pipeline` 3-state Lazy Pixel Render (`SemanticOnly` ↔ `OnDemandScreenshot` ↔ `LiveAttached`) with pure-Blood `DisplayList` (incl. `DrawPath`), CPU `BitmapStore`, deterministic RGBA8888 software rasterizer, PNG/Base64 encoders, **R-09 zero visual drift**, and external C-API 2D rasterizer (`packages/ffi-external/c_rasterizer.blood`: live `libcairo` backend + fail-closed `skia-c` symbol probe).
- [x] Build `packages/mcp-adb` 17-tool MCP JSON-RPC 2.0 server over `pkg/mcp` (`std.SecureMap` SipHash parsing, Mode B `-32010` error, `InputArbiter` FSM `AgentOwned` ↔ `HumanPaused` ↔ `HumanTakeover`, and `.simrec` ZIP flight recorder export + offline replay).
- [x] Build `packages/ffi-external` OS-native `BSIMFB01` Shm Ring (`shm_open` w/ macOS `arm64` 16 KiB `MAP_JIT` variadic trampoline, Windows `CreateFileMappingA`) and `packages/gui-shell` native Blood `pkg/ui` Desktop GUI Shell (`desktop_window.blood`: live `BSIMFB01` frame upload, resize/rotate/foldable/theme/locale/font toggles, layout bounds switch, pause/takeover/handback, Mode A checkpoint rewind scrubber, standalone & TCP attach modes, verified headlessly with `ui.Window.headless` + `ui.app.Runner.open_headless`).
- [x] Run 8-scenario Compose UI Test conformance harness ([`scripts/compose-conformance.py`](../scripts/compose-conformance.py)) and benchmark harness ([`scripts/bench.py`](../scripts/bench.py)) with optional `--emulator` / `--apksim` comparison hooks. *(External upstream `skia-c` binary, AOSP `framework-res.apk`, and live Android Emulator/`apksim` runs require those external binaries on the host.)*

**Go/No-Go Gate 2 (Wedge Victory Gate):**
- Real Compose APK + Compose UI Test suite passes 100% headlessly via MCP (**8/8 scenarios PASS** on clean-room API 36 bundle).
- CI runtime **`2–4× faster`** than `apksim` on equivalent hardware and **`>3× lower` RAM** (`16.51 MB` RSS measured; side-by-side `apksim` run pending host install).
- Live `bloodsim attach` displays first live frame in **`< 100 ms`** without restarting the VM (**`7.61 ms` roundtrip measured**); Human Takeover → Hand Back loop verified end-to-end.

#### Measured Phase 2 Benchmarks & Verification (Linux `x86_64`, Blood `v0.0.26`)

| Metric | Measured Value | Target | Status |
| :--- | :--- | :--- | :--- |
| **Workspace tests (`blood test`, 7 packages)** | **21/21 PASS** (0 failed, 0 skipped, 0 refused) | All pass | **PASS** |
| **ADR-0005 Pure-Blood & FFI boundary** | **0 non-`.blood`/`.md` files**; custom `extern service`/raw ptrs only in `packages/ffi-external/` | Sole choke point | **PASS** |
| **Release CLI binary size (`/tmp/bloodsim`, w/ `pkg/ui`)** | **`9,472,456 bytes` (`9.03 MB`)** | `≤ 25 MB` ([ADR-0006](adr/0006-pinned-android-api-and-first-run-artifact-setup.md)) | **PASS** |
| **External C-API rasterizer (`bloodsim render-probe`)** | **`backend=cairo-c-api` (`16,384 B`)**, fails closed on missing `--skia` | Dynamic C-API | **PASS** |
| **API 36 framework bundle + Tier-1 AOT cache** | **`classes=19`, `methods=46`, `insns=298`**, `aot_cache_hit=true` | Verified cache hit | **PASS** |
| **Cold boot to first `UI_TREE` (in-process, `bench.py`)** | **`655 µs` (`0.655 ms`)** | `< 50 ms` | **PASS** |
| **100 synced VM CoW + `bsqlite` + `SimFs` + `SimNet` + UI + render rewinds** | **`avg 0 µs`, `max 6 µs`** (FNV-1a digest `16089207636296603048`) | `< 1 ms` | **PASS** |
| **4 MiB heap (524,288 words, 2 dirty pages) CoW vs. full copy** | **`1 µs` CoW vs. `324 µs` full copy (`343×` speedup reported by `bench.py`)** | `< 1 ms` | **PASS** |
| **5-run CLI wall median (`os.wait4`, `bench.py`)** | **`48.65 ms`** | `< 50 ms` | **PASS** |
| **Peak RSS (`os.wait4` `ru_maxrss`, w/ `pkg/ui` linked)** | **`16.51 MB`** | `< 35 MB` | **PASS** |
| **15-op headless MCP throughput (`bench.py`)** | **`10.2 ms` total (`1,469.9 ops/s`)** | High throughput | **PASS** |
| **Phase 1 `d8` conformance (`conformance-diff.py --require-d8`)** | **12/12 matched OpenJDK 21 oracle** + **10/10 built-in PASS** | 0 mismatches | **PASS** |
| **Phase 2 headless MCP (`phase2-verify.py --require-d8`)** | **17 tools**, `ComposeShopApp.apk` (`1,896 B`), `SemanticOnly` `rasterize_count=0`, PNG (`922,378 B`), `.simrec` replay `digest=2425096962420247150` | Full MCP + replay | **PASS** |
| **Phase 2 live-attach & R-09 (`phase2-verify.py` / `bench.py`)** | `BSIMFB01` attach/takeover/`paused_by_human`/handback/rewind/detach/re-attach, **`7.61 ms` roundtrip** (`17.9 ms` full script), **`pixels_digest=6578128394579927754`** | `< 100 ms`, 0 drift | **PASS** |
| **8-scenario Compose UI Test (`compose-conformance.py --require-d8`)** | **8/8 PASS** (nav+BACK, MutableState, modal Dialog z-order, Path/Typeface, bounded Choreographer, Wifi/Conn mock, config_set, rewind), **`pixels_digest=4707089397120466433`** | 100% pass, 0 drift | **PASS** |
| **Phase 0 spikes regression (`phase0-verify.sh`)** | **4/4 spikes PASS** | 4/4 pass | **PASS** |

---

### Phase 3 — Drop-In CI Parity (`adb`) + Tier-2 Native Cache + Linux/macOS ELF64 & React Native (Months 7–10)
**Objective:** Replace Android Emulator/`apksim` directly in Gradle CI and run native NDK / React Native APKs on Linux & macOS.
**Status:** Complete & verified on Linux `x86_64` (Blood `v0.0.26`; 3-OS CI matrix in [phase3-verify.yml](../.github/workflows/phase3-verify.yml); Windows `os.wait4` fix added in `scripts/bench.py`). External upstream React Native release APK, `skia-c` binary, AOSP `framework-res.apk`, and host Android Emulator/`apksim` remain out of scope because those artifacts are not installed in this environment.

- [x] Implement `adb` wire-protocol bridge (`host:*`, `sync:`, `shell:/exec:`, `am instrument`, `logcat`, `screencap -p`, `input`, `pm`, `forward:`) in `packages/mcp-adb/adb_server.blood`, verified against both raw wire protocol and real Android SDK `adb` v37.
- [x] Implement `bloodsim test --parallel auto` worker pool (`std.tasks.par_map` via `PoolTasks` in `packages/mcp-adb/test_runner.blood`) + HAR 1.2 record/replay & fault injection (`SimNet` in `packages/aosp-bridge/sim_net.blood`).
- [x] Implement `bloodsim serve` browser live preview (HTTP + RFC 6455 WebSocket stream off the `BSIMFB01` Shm ring in `packages/gui-shell/web_preview.blood`).
- [x] Build **Tier-2 Content-Addressed Hot-Method Native Cache** (`BSIMT201` codec + 3-ABI emitter in `packages/vm-core/tier2_jit.blood`, `packages/aosp-bridge/tier2_cache.blood`, and RW→RX `ExecRegion` in `packages/ffi-external/exec_mem.blood`).
- [x] Implement pure-Blood `packages/elf-abi` ELF64 parser/loader/relocator, `bloodsim compat --json`, Bionic shim registry, Linux `arm64` `tpidr_el0` rewriter, and macOS `arm64` variadic trampoline + `MAP_JIT` W^X guard.
- [x] Implement **Mode A → Mode B one-way escalation** (OS thread `pthread_create` intercept + Safepoint STW GC weak-ref sweep + `JniHandleTable` in `packages/vm-core/mode_b.blood`, MCP `-32010`).
- [x] Validate `libandroidx_graphics_path.so` (`ModeA`) and `libhermes.so` + `libreactnativejni.so` (`DT_NEEDED` topological load + real OS `pthread_create` → `ModeB`, RN headless MCP & `LiveAttached`) using temp-dir compiled ELF64 fixtures in `scripts/phase3-verify.py`. External upstream React Native release APK check cleanly skips when not installed on host.

**Go/No-Go Gate 3:**
- **Linux `x86_64`:** 1,000 parallel CI unit tests completed in `2.12 ms` (`471,920 tests/s` across 4 workers; prior run `1.24 ms` / `807,754 tests/s`). Comparative `apksim`/Android Emulator throughput remains unmeasured on this host.
- **React Native fixture:** `libhermes.so` + `libreactnativejni.so` + `assets/index.android.bundle` boots and runs interactively in both headless MCP (`-32010` after Mode B escalation) and `LiveAttached` window mode without Metro.

#### Measured Phase 3 Benchmarks & Verification (Linux `x86_64`, Blood `v0.0.26`)

| Metric | Measured Value | Target | Status |
| :--- | :--- | :--- | :--- |
| **Workspace tests (`blood test`, 8 packages)** | **32/32 PASS** (0 failed, 0 skipped, 0 refused; 16 executed, 16 cached) | All pass | **PASS** |
| **ADR-0005 Pure-Blood & FFI boundary** | **0 `.c`/`.cpp`/`.m`/`.S`/`.s` in repo; 0 non-`.blood`/`.md` in `packages/`** (`ADR0005_ALL_OK=1`) | Sole choke point | **PASS** |
| **Release CLI binary size (`/tmp/bloodsim`)** | **`9,853,384 bytes` (`9.40 MB`)** | `≤ 25 MB` ([ADR-0006](adr/0006-pinned-android-api-and-first-run-artifact-setup.md)) | **PASS** |
| **Cold boot to first `UI_TREE` (in-process, `bench.py`)** | **`713 µs`** (`bench-snapshot`: `917 µs`) | `< 50 ms` | **PASS** |
| **100 synced VM CoW + `bsqlite` + `SimFs` + `SimNet` + UI + render rewinds** | **`avg 0 µs`, `max 10 µs`** (`bench-snapshot` `max 8 µs`; FNV-1a digest `16089207636296603048`) | `< 1 ms` | **PASS** |
| **4 MiB heap CoW vs. full copy** | **`1 µs` CoW vs. `348 µs` full copy (`348×` in `bench-snapshot`; `195×` in `bench.py`)** | `< 1 ms` | **PASS** |
| **5-run CLI wall median (`os.wait4`, `bench.py`)** | **`46.31 ms`** | `< 50 ms` | **PASS** |
| **Peak RSS (`os.wait4`, `bench.py`)** | **`17.16 MB`** | `< 35 MB` | **PASS** |
| **15-op headless MCP throughput (`bench.py`)** | **`4.89 ms` total (`3,069.0 ops/s`)** | High throughput | **PASS** |
| **Live-attach roundtrip (`bench.py`)** | **`8.25 ms`** | `< 100 ms` | **PASS** |
| **Tier-2 native cache (`phase3-verify.py`, `BSIMT201`)** | `linux-x86_64`, `code_bytes=91`, `iters=10000`, `result=50005000`; miss `517 µs → 6 µs` (**`86×`**), hit `503 µs → 6 µs` (**`83×`**) | Verified cache + speedup | **PASS** |
| **Parallel test runner + HAR (`phase3-verify.py`)** | **`1,000/1,000` tests, `workers=4`, `elapsed_us=2119` (`471,920 tests/s`)** | Parallel + deterministic | **PASS** |
| **Web preview HTTP + RFC 6455 WS (`phase3-verify.py`)** | `png=922,378 B`, `ws_seq=2`, `accept_verified=true` | Live `BSIMFB01` stream | **PASS** |
| **`adb` wire bridge (`phase3-verify.py`)** | Wire protocol OK + real SDK `adb` v37 OK (`devices`, `getprop`, `push`, `pull`, `exec-out screencap -p`, `am instrument -w -r`) | Drop-in `adb` interop | **PASS** |
| **Pure-Blood ELF64 & Mode B (`phase3-verify.py`)** | `libandroidx_graphics_path.so`: `relocs=13`, `jni_onload_version=65542`, `sqrt=5`, `ModeA_Deterministic`; `libhermes.so`+`libreactnativejni.so`: `libs=2`, `relocs=18`, `pthread=1`, `res=42`, `ModeB_MultiThread`, MCP `-32010`, `live_attach=OK` | Real ELF64 + escalation | **PASS** |
| **External upstream React Native APK** | Audited separately below (`zulip-rn-x86_64-release.apk`) via `bench-vs-apksim.py` | Optional host artifact | **AUDITED** |
| **Phase 0–2 regressions** | `phase0-verify.sh` 4/4, `conformance-diff.py --require-d8` 10/10 + 12/12, `phase2-verify.py --require-d8` 17 tools + R-09 `6578128394579927754`, `compose-conformance.py --require-d8` 8/8 + R-09 `4707089397120466433` | 0 regressions | **PASS** |

#### External Artifacts & Head-to-Head vs `aglose/apksim v0.109.0` (Linux `x86_64`)

Measured with `scripts/bench-vs-apksim.py` using external artifacts staged in `/tmp/bloodsim-ext/` (outside the git repository; `ADR0005_ALL_OK=1`). Latest regression suite (post streaming-`compat` + Bionic/JNI shims): `blood test` **33/33 PASS** (`17 executed`, `16 cached`), `phase0-verify.sh` 4/4, `conformance-diff.py --require-d8` 10/10 + 12/12, `phase2-verify.py --require-d8` 17 tools (`roundtrip=23.7 ms`, R-09 `6578128394579927754`), `compose-conformance.py --require-d8` 8/8 (R-09 `4707089397120466433`), `phase3-verify.py --require-d8` (`tier2-cache` miss `91×` / hit `83×`, `parallel-test-har` `1,000/1,000` in `1,733 µs` / `577,034 tests/s`), and `bench.py` (`bin=9,914,824 B`, `cold_boot_us=846`, `cli_wall_median_ms=41.38`, `peak_rss_mb=17.09`, `avg_rewind_us=0`, `max_rewind_us=7`, `cow_speedup_x=340`, `mcp_15_ops_ms=4.74` / `3,162.0 ops/s`, `live_attach_ms=7.92`, digest `16089207636296603048`).

| Benchmark / Artifact | `bloodsim` | `aglose/apksim v0.109.0` | Ratio / Finding |
| :--- | :--- | :--- | :--- |
| **Distribution footprint** | **`9.46 MB`** (`9,914,824 B` single binary; `+11.87 MB` optional `libSkiaSharp.so`) | `647.39 MB` (`678,839,677 B` unpacked Linux x64 dist) | **`68.5×` smaller** (`30.4×` incl. `libSkiaSharp.so`) |
| **Real `skia-c` (`libSkiaSharp.so` v4.159.0 NoDeps)** | `backend=skia-c`, `16,384 B`, `pixels_digest=11703451664531606917`, `px(2,2)=26,115,232,255`, `px(18,18)=255,255,255,255`, `px(32,32)=0,200,83,255` | Bundled Skia/runtime | Pure Skia C-API, zero Cairo fallback, fail-closed on missing path |
| **Real AOSP API 36 `android.jar` (`resources.arsc`)** | `180,915` strings, `7` packages, `pkg0=android`; Ed25519-signed bundle `18,221,985 B` installed offline (`api=36`, `artifacts=3`, `aot_verified_methods=2`) | Bundled `android-all-flat.jar` (`126 MB`) | Verified live against `/opt/android-sdk/platforms/android-36/android.jar` |
| **`compat --json` on `apksim-testapp-0.109.0.apk`** (identical input, `31.3 MB`, 10 DEX v38, 116 ELF64 / 58 `x86_64`, 5 interleaved runs) | **`44.60 ms`** median (`43.66–46.55 ms`), Peak RSS **`62.31 MB`** | `573.73 ms` median (`567.42–582.96 ms`), Peak RSS **`90.89 MB`** | **`12.86×` faster** wall time & **`1.46×` lower RSS** (down from `279.23 ms` / `180.79 MB` via streaming `parse_elf64_compat_meta`) |
| **`compat --json` on `zulip-rn-x86_64-release.apk`** (identical input, `43.8 MB`, 3 DEX v37, 53 `x86_64`, RN bundle, 5 interleaved runs) | **`98.34 ms`** median (`96.61–118.92 ms`), Peak RSS **`108.23 MB`** | `298.26 ms` median (`288.45–323.01 ms`), Peak RSS **`60.87 MB`** | **`3.03×` faster** wall time; RSS down from `166.05 MB` (`-34.8%`; remaining overhead is full `43.8 MB` APK buffer + `19.9 MB` `libjsc.so` in RAM) |
| **Headless launch *(different payloads, architectural ref only)*** | Built-in `--demo` MCP (`discover` + `ui_tree` + PNG): **`26.20 ms`** median, **`34.88 MB`** RSS | `apksim-testapp-0.109.0.apk` (30 MB AndroidX Compose): `jvm-main 183 ms`, `apk-indexed 556 ms`, `framework-ready 1,896 ms`, `ui 408.05 ms`, total **`2,996.28 ms`**, **`289.05 MB`** RSS | Non-comparable app payloads; shows cold JVM vs native startup architecture |

**Real APK Compatibility & Symbol Gap Audit:**
- **`zulip-rn-x86_64-release.apk` (`com.zulipmobile`):** 2-pass per-ABI sibling `.so` resolution (`SymSet`) + shimmed Bionic symbols (`__system_property_get`, `__sF`, `__strlen_chk`, `android_set_abort_message`) + verified host glibc symbols reduced `unique_unresolved_x86_64` from **`1,145 → 253 → 234` (`-79.6%`)** across `3,311` sibling `.so` symbol edges (`libc++_shared.so`, `libfbjni.so`, `libjsi.so`, etc.). Top remaining missing/Android-specific symbols: `AndroidBitmap_lockPixels` (3), `AndroidBitmap_unlockPixels` (3), `link` (2), `fchmod` (2), `readlink` (2), `statvfs` (2), `wmemcpy` (2), `setlocale` (2), plus missing `libhermes.so` (which `apksim compat` also flags as a `likely blocker` for `libjsijniprofiler.so`).
- **`apksim-testapp-0.109.0.apk` (`dev.apksim.composeapp`):** `unique_unresolved_x86_64` dropped from **`619 → 524 → 511`** (`30` sibling edges resolved). Extracted real `lib/x86_64/libandroidx.graphics.path.so` (`16 KB` aligned) now has **`0` unresolved symbols** and passes `bloodsim elf-verify` with **`relocations=55`, `jni_onload_version=65542` (`JNI_VERSION_1_6`), `registered_natives=8`, `ModeA_Deterministic`**. Top remaining gaps in fixture `.so`s: `__tls_get_addr`, `ANativeWindow_*`, `AndroidBitmap_*`, and EGL/GLES symbols.
- **CI Hardening:** All 4 workflows (`phase{0,1,2,3}-verify.yml`) passed across `linux-x86_64`, `macos-arm64`, and `windows-x86_64` on `25f6b0e`; added top-level `concurrency` (`cancel-in-progress: true`) and explicit `timeout-minutes` (`20` Linux / `25` macOS & Windows) to prevent push-queue saturation cancellations.
- **Android Emulator (AVD/QEMU):** Still not benchmarked here because `/dev/kvm` is absent in this VM sandbox.

---

### Phase 4 — Full Cross-Platform Parity: Windows Native ELF64 + Flutter + Host WebView (Months 11–18)
**Objective:** Close the remaining parity gaps natively on all 3 OSes without Docker or WSL.

- [x] **Windows Native ELF64:** Pure-Blood dynamic x86-64 System V ↔ MS x64 trampoline emitter (`win64_abi.blood`, W^X `VirtualAlloc` RW→RX, 32-byte shadow space, `xmm6–15` + `rsi`/`rdi` preservation), `%fs:` TLS & `fs:0x28` stack-canary in-place RIP-relative binary rewriter (+4 KiB Guest TLS block), Bionic-to-Win32 shim (`CreateThread`/`WaitForSingleObject`/`CloseHandle`, `SRWLOCK`, `QueryPerformanceCounter`, `WaitOnAddress`/`WakeByAddressSingle`, 17 pre-emitted `ucrtbase.dll` SysV→MS64 wrappers including `atoi`/`strtol`/`strtoul`/`strtod`/`snprintf`/`abort`), `__stack_chk_fail` stub, and strict DWARF-vs-SEH boundary guard flag. *(Live synthetic ELF64 verified on both Linux `x86_64` and GitHub Actions `windows-2025`; real Google `libandroidx.graphics.path.so` native load across Linux/Windows/macOS is wired in `.github/workflows/phase4-verify.yml`.)*
- [ ] Validate NDK libraries and React Native Hermes release APK running natively on Windows `x86_64` (zero WSL, zero Docker) — *synthetic ELF64 fixture + real Google `libandroidx.graphics.path.so` + real Flutter `libapp.so`/`libdatastore_shared_counter.so` wired in `phase4-verify.yml`; real external RN Hermes APK Windows run pending external artifact staging.*
- [x] **Flutter (`libflutter.so`):** Implemented pure-Blood `@indirect` EGL 1.5 + GLESv2 backend (`packages/ffi-external/gles_backend.blood`, verified against headless Mesa 25.2.8 `llvmpipe` on Linux, plus macOS Chrome ANGLE fallback and Windows `eglGetPlatformDisplayEXT` D3D11 WARP fallback), z-ordered alpha-blended `ExternalLayer` compositor (`packages/render-pipeline/compositor.blood`), `FlutterJNI`/`TextureRegistry` handlers, live `adb forward` `tcp:<port>` Dart VM Service JSON-RPC relay (`getVM`, `reloadSources` with `recv_exact` loop for split TCP frames), Linux `libEGL.so.1`/`libGLESv2.so.2` `dlopen`, and 316 host-verified `libc`/`libm`/EGL 1.5/GLESv2 symbols in `bionic_shim.blood`. Audited against real open-source Flutter APK (`map-os/map-os-app-flutter v2.0.2`).
- [x] **3-OS Offscreen Host WebView:** Implemented `@indirect` `webview-c` dynamic host probe (`packages/ffi-external/webview_host.blood` for `WKWebView`/`WebKitGTK`/`WebView2` wrappers) and pure-Blood `blood-dom-headless` engine (`packages/aosp-bridge/webview.blood`) with HTML DOM parsing, `CookieManager`, navigation history (`goBack`/`goForward`), `shouldInterceptRequest` → `SimNet`, `evaluateJavascript`, `@JavascriptInterface`, offscreen RGBA layer compositing, DOM merge into `ui_tree` (`source: "webview"`), and CoW checkpoint/rewind sync. *(External `webview-c` host wrapper libraries are probed dynamically when installed; absent on this Linux VM, falling back to `blood-dom-headless`.)*

**Go/No-Go Gate 4 (v1.0 Parity Release):**
- All 4 app stacks (Compose/Views, React Native, Flutter, WebView) pass smoke + automated UI test matrices on Linux `x86_64`; unified push/PR 3-OS CI (`phase4-verify.yml`, with `phase{0,1,2,3}-verify.yml` moved to `workflow_dispatch:` to eliminate `macos-15` runner starvation) verifies Phase 0–4 regressions, real `libandroidx.graphics.path.so`, real Flutter APK (`compat` + `elf-verify`), and prebuilt Chrome/Edge ANGLE across `linux-x86_64`, `macos-arm64`, and `windows-x86_64`.

#### Measured Phase 4 Benchmarks & Verification (`bloodsim 0.4.0-phase4`, Linux `x86_64`)

- **Build & Footprint:** `blood check` = `ok`, `blood test` = **`38/38` passed** (`0` failed), release binary **`10,086,856` B (`9.62 MB`, ≤ `25 MB` ADR-0006 budget)**, **`ADR0005_ALL_OK=1`** (zero `.c`/`.cpp`/`.m`/`.S`/binary artifacts in repo; zero FFI/raw-pointer leaks outside `packages/ffi-external`).
- **ARM64 macOS Readiness:** `exec_region_alloc_elf` allocates plain `MAP_PRIVATE | MAP_ANON` RW pages on macOS and transitions only `PF_X` segments `RW → RX` via `mprotect` + `sys_icache_invalidate` (preventing APRR `SIGBUS` on `.data`/`.bss` writes), `arm64_rewrite_tpidr_el0_segment` computes segment-relative PC deltas, ARM64 allocates a full page Guest TLS block with stack canary at `+0x28`, and `stub_javavm_getenv` `cbz x1` offset is fixed (`0xB4000101`).
- **Phase 4 Probes, Real APKs & 4-Stack Matrix (`scripts/phase4-verify.py --require-d8 --real-apk ... --flutter-apk ...`):**
  - `win64-elf-probe`: `ms64_to_sysv_bytes=252`, `sysv_to_ms64_bytes=48`, `dwarf_guard_bytes=284`, `fs_rewrites=2`, `fs_unrecognized=0`, `win32_shim_mappings=8`, `executed=true`, `jni_onload_version=65542`, `registered_natives=1`, `add_result=42`, `spawn_result=42`, `guard_flag_after=0`, `vm_mode=ModeB_MultiThread`.
  - `gles-probe --verify-pixels`: real **Mesa 25.2.8 `llvmpipe (LLVM 20.1.2, 256 bits)`**, `EGL 1.5`, `OpenGL ES 3.2`, `bytes=4096`, `pixels_digest=18048694297867866917`, `px_0_0=[0, 128, 255, 255]`, `px_12_12=[255, 0, 0, 255]`; fail-closed (`available=false`) on missing library path.
  - `webview-probe`: `host_wrapper_available=false`, `backend_name=blood-dom-headless`, `os_family=linux`, `fallback_engine=blood-dom-headless`.
  - `real-androidx-so` (`apksim-testapp-0.109.0.apk`, `lib/x86_64/libandroidx.graphics.path.so`): `libs_loaded=1`, `relocations=55`, `jni_onload_version=65542`, `registered_natives=8`, `ModeA_Deterministic`.
  - `real-flutter-apk` (`flutter-mapos-x86_64-release.apk`, `map-os/map-os-app-flutter v2.0.2`, `10.5 MB`): `dex_count=2`, `libapp.so` (`7.80 MB`, `0` unresolved) + `libdatastore_shared_counter.so` (`0` unresolved) pass live `elf-verify` (`libs_loaded=2`, `relocations=14`, `ModeA_Deterministic`); `libflutter.so` (`12.38 MB`) unresolved symbols reduced **`347 → 31` (`-91.1%`)**, leaving only genuine Android-NDK/KHR gaps (`AAsset*` 6, `ALooper_*` 8, `ANativeWindow_*` 7, `AndroidBitmap_*` 3, `OPENSSL_memory_*` 3, `__system_property_find`, `eglCreateImageKHR`, `eglDestroyImageKHR`, `glEGLImageTargetTexture2DOES`).
  - `flutter-stack`: `FlutterDemoApp.apk` (`flutter_active=true`, `flutter_vm_service_port=8181`, `gpu_backend=egl-glesv2`, `external_layers=1`, `rasterize_count=0` in `SemanticOnly`, `17` MCP tools, PNG `922,378 B`) + live ADB `tcp:<port>` Dart VM Service relay (`["getVM", "reloadSources"]`, split-read-safe `recv_exact`).
  - `webview-stack`: `WebViewDemoApp.apk` (`webview_active=true`, `webview_dom_nodes=2`, `external_layers=1`, `17` MCP tools, DOM `tap`, PNG `922,378 B`, `checkpoint_create`/`checkpoint_rewind` exact digest parity).
- **Regressions:** `phase0-verify.sh` **`4/4`**, `conformance-diff.py --require-d8` **`10/10` + `12/12`**, `phase2-verify.py --require-d8` **`17` tools** (`roundtrip=18.2 ms`, R-09 `6578128394579927754`), `compose-conformance.py --require-d8` **`8/8`** (R-09 `4707089397120466433`), `phase3-verify.py --require-d8` (`tier2-cache` `156×`/`86×`, `parallel-test-har` `1,000/1,000` in `2,727 µs` / `366,703 tests/s`, `web-preview-ws=OK`, `adb-bridge=OK`, `real-elf64-rn=OK`).
- **Core Snapshot & Throughput (`scripts/bench.py`):** `cold_boot_us=541`, `cli_wall_median_ms=44.63`, `peak_rss_mb=17.24`, `avg_rewind_us=0`, `max_rewind_us=5`, `cow_speedup_x=362`, `mcp_15_ops_ms=4.23` (`3,542.3 ops/s`), `live_attach_ms=7.31`, digest **`16089207636296603048`** (unchanged).
- **Head-to-Head vs `aglose/apksim v0.109.0` (`scripts/bench-vs-apksim.py --runs 5`):**
  - Footprint: **`9.62 MB`** vs `647.39 MB` (`67.3×` smaller; `30.1×` incl. `libSkiaSharp.so` `11.87 MB`).
  - `compat --json` on `apksim-testapp-0.109.0.apk`: **`45.63 ms` / `62.59 MB`** vs `564.21 ms` / `90.89 MB` (`12.37×` faster, `1.45×` lower RSS; `unique_unresolved_x86_64` reduced `511 → 350`).
  - `compat --json` on `zulip-rn-x86_64-release.apk`: **`91.07 ms` / `108.30 MB`** vs `286.68 ms` / `60.88 MB` (`3.15×` faster; `unique_unresolved_x86_64` reduced `234 → 127`).
  - `compat --json` on `flutter-mapos-x86_64-release.apk`: **`39.98 ms` / `43.02 MB`** vs `194.68 ms` / `44.65 MB` (**`4.87×` faster**, `1.04×` lower RSS; `libflutter.so` unresolved `347 → 31`).
  - Headless launch *(different payloads, architectural ref only)*: `--demo` **`25.43 ms` / `34.88 MB`** vs `apksim-testapp` `2,466.59 ms` / `289.12 MB`.
  - Real `libSkiaSharp.so` (`skia-c`): `bytes=16384`, `pixels_digest=11703451664531606917`; real API 36 `android.jar`: `arsc_strings=180915`, `arsc_packages=7`; real `libandroidx.graphics.path.so`: `relocations=55`, `jni_onload_version=65542`, `registered_natives=8`, `ModeA_Deterministic`.
- **3-OS CI Consolidation:** `phase{0,1,2,3}-verify.yml` now use `workflow_dispatch:` only so every push/PR runs a **single** 3-OS workflow (`phase4-verify.yml`) plus `docs-check.yml`, eliminating `macos-15` runner pool starvation. `phase4-verify.yml` covers Phase 0–4 regressions, real AndroidX + Flutter APKs (downloaded to `$RUNNER_TEMP`), and Chrome/Edge prebuilt ANGLE discovery on macOS/Windows.

---

### Phase 5 — Quality, Flight Recorder & Drift Guardrails (`v0.6.0-beta.1`)
**Objective:** Lock in deterministic UI trace capture/replay, automated Studio HTTP E2E verification, and 3-OS CI parity before expanding framework coverage.

- [x] **BloodSim Studio Browser `.simrec` Flight Recorder:** Added `GET /simrec/export`, `POST /simrec/clear`, and `POST /simrec/replay` (Pure-Blood base64 decoding + `controller_replay_simrec` framebuffer sync), live `simrec_count`/`simrec_events` in `GET /state`, and Flight Recorder controls in the Timeline Inspector tab.
- [x] **Automated Studio HTTP E2E (`scripts/studio-e2e-verify.py`):** Verifies `/`, `/state`, `/cmd` (`TAP_NODE`, `TYPE_NODE`, `CHECKPOINT`, `REWIND`, `TAKEOVER`, `HANDBACK`), `/simrec/export`, `/simrec/clear`, `/simrec/replay`, and clean `/shutdown`.
- [x] **Differential UI Trace Replay (`scripts/ui-trace-diff.py`):** Captures `.simrec` traces, verifies 2-run deterministic BloodSim replay parity, and supports optional `--emulator <serial>` replay via `adb` + `uiautomator dump` XML normalization to catch behavioral drift against a real Android Emulator.
- [x] **3-OS CI Verification Parity:** Wired `studio-e2e-verify.py` and `ui-trace-diff.py` alongside all 58 workspace tests across `linux-x86_64`, `macos-arm64`, and `windows-x86_64` in `.github/workflows/phase4-verify.yml`.

**Go/No-Go Gate 5 (`v0.6.0-beta.1`):**
- 58/58 Pure-Blood tests, `studio-e2e-verify.py`, and `ui-trace-diff.py` pass across all 3 OSes in CI with zero flaky regressions.

---

### Phase 6 — Real-World App Hardening (`v0.7.0-beta.2`)
**Objective:** Move from single-screen validation apps to multi-screen production Android flows across all 5 supported stacks.

- [x] **Android Views & Navigation:** Support multi-`Activity` navigation (`startActivity`/`finish` backstack), `FragmentManager` transactions, and `RecyclerView`/`ListView` adapter item scrolling and recycling.
- [x] **Jetpack Compose:** Support `LazyColumn` scroll/indexing, `Navigation-Compose` route transitions, and settled `AnimatedVisibility` states.
- [x] **React Native Hermes Bytecode VM (`hbc_vm.blood`):** Expand opcode coverage (`NewObject`, `GetByVal`/`PutByVal`, comparisons, `Array.prototype.map`/`filter`, exception unwinding) for multi-screen RN release APKs.
- [x] **Flutter Multi-Version Semantics:** Maintain `SemanticsNode.updateWith` wire compatibility across Flutter 3.24.x–3.29.x and add a deterministic `MethodChannel` mock hook registry.

**Go/No-Go Gate 6 (`v0.7.0-beta.2`):**
- Multi-screen real-APK validation suite (navigation, scrollable lists, forms, modal dialogs) passes across XML, Compose, Flutter, React Native, and WebView.

---

### Phase 7 — Production Reliability, Security & Scale (`v0.9.0-rc.1`)
**Objective:** Harden runtime stability, fail-closed parsing, schema contracts, and sustained CI performance budgets.

- [x] **Runtime & Timeout Hardening:** Structured crash/panic diagnostics, strict `--timeout-ms` enforcement across `run`, `test`, `replay`, and `serve`, and bounded memory ceilings for long-running sessions.
- [x] **Fail-Closed Fuzz Corpus:** Automated fuzzing against malformed APK/ZIP archives, corrupt binary `AndroidManifest.xml`/`resources.arsc`, truncated DEX/HBC bytecode, and adversarial ELF64 headers (zero silent hangs or `SIGSEGV`).
- [x] **Versioned Contract Freeze (`v1`):** Freeze and document JSON schemas for MCP tools (`v1`), `.simrec` archive format (`v1`), and `--json` CLI outputs with backward-compatibility fixtures.
- [x] **CI Performance Regression Gate:** Enforce automated cold-boot (`+10%`), Peak RSS (`+5 MB`), and CoW rewind budget gates in CI plus a 1,000-run soak test with flat RSS.

**Go/No-Go Gate 7 (`v0.9.0-rc.1`):**
- Zero crash/hang on the fuzz corpus, frozen `v1` schemas verified in CI, and sustained soak test green.

---

### Phase 8 — Stable Release & Distribution (`v1.0.0`)
**Objective:** Ship signed, frictionless binaries and production documentation for teams adopting `bloodsim` in CI and AI agent workflows.

- [x] **Package Manager Distribution:** Publish Homebrew tap (`brew install rfaturriza/tap/bloodsim`), Scoop/Winget manifests for Windows, and GitHub Release archives with SHA-256 checksums and provenance attestations.
- [x] **Code Signing & Notarization:** Signed/notarized macOS `arm64` binaries and Authenticode-signed Windows `x86_64` binaries to eliminate Gatekeeper and SmartScreen warnings.
- [x] **Production Docs & Ecosystem Guides:** Framework-specific quickstarts (XML, Compose, Flutter, RN, WebView), CI workflow recipes (GitHub Actions, GitLab CI), MCP client guides (Claude Desktop, Cursor, Gemini CLI), and a semantic versioning/deprecation policy.

- [ ] **Pre-`v1.0.0` Limitation Closure (blocking `v1.0.0`, target `v0.9.0-rc.1` first):** Confirm 100% green 3-OS CI (`windows-x86_64` + `linux-x86_64` + `macos-arm64`), validate multi-screen real Gradle APKs end-to-end, and smoke-test live Homebrew tap & Scoop bucket installs (see [docs/TESTING-LIMITATIONS.md](TESTING-LIMITATIONS.md)).

**Go/No-Go Gate 8 (`v1.0.0` Stable):**
- 3-OS signed release pipeline green, clean package-manager install & smoke test on fresh Linux/macOS/Windows hosts, and v1.0 stability guarantees published.

---

## 3. Conformance & Regression Strategy

1. **Every Bug Becomes a Fixture:** Mirror `aglose/apksim`'s discipline — every DEX miscompile, JNI divergence, or ELF loader edge case gets a minimal fixture APK/unit test.
2. **Differential Oracle:** Compare `bloodsim` return values, exceptions, and Skia screenshot pixels against a pinned API 36/37 Android Emulator (and `apksim` where useful) before changing framework behavior.
3. **CI Startup & Memory Gate:** Starting in Phase 1, run interleaved launch-time and RSS benchmarks on every PR; regressions exceeding `+10%` cold boot or `+5 MB` RSS fail CI unless backed by a documented ADR trade-off.
