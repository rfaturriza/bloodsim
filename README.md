# bloodsim

> **Status: `v0.9.0-rc.1` (Release Candidate — Phase 0–8 Implemented, Pre-v1.0.0 Blockers Tracked)** — See [CHANGELOG.md](CHANGELOG.md), [docs/TESTING-LIMITATIONS.md](docs/TESTING-LIMITATIONS.md), and [docs/PLAN.md](docs/PLAN.md). All 8 Pure-Blood packages (`ffi-external`, `vm-core`, `elf-abi`, `render-pipeline`, `aosp-bridge`, `mcp-adb`, `gui-shell`, `cli`) pass **62/62 workspace tests**, **12/12 real `d8` conformance vs. OpenJDK 21**, **8/8 API 36 Compose UI Test scenarios**, **17-tool MCP + `.simrec` replay**, **BloodSim Studio UI** (`bloodsim serve` 3-pane live browser IDE + `bloodsim gui` native desktop shell), and **9/9 real Gradle-built APKs across 5 frameworks** locally on Linux `x86_64` (Android XML, Jetpack Compose + Material3, Flutter 3.24.5 AOT, React Native 0.74.5 debug & release HBC v96, Android WebView + non-headless Human Takeover) with **`0` unresolved ELF symbols**, **`< 1 ms` Mode A CoW rewind**, and **`11 MB` Pure-Blood binary** (`ADR0005_ALL_OK=1`, zero local C/asm, zero binary APKs in Git).

**`bloodsim`** is a **Zero-JVM, deterministic, cross-platform Android APK simulator** designed to be written in [Blood (`anomalyco/blood`)](https://github.com/anomalyco/blood) for **AI coding agents**, **headless CI test runners**, and **interactive human-in-the-loop desktop debugging**.

Unlike traditional Android Emulators (which boot a full Linux kernel and guest OS inside a VM using 3–4 GB of RAM) or JVM-based simulators (which embed HotSpot and require warm standby daemons or Docker Desktop on Windows), `bloodsim` pairs a custom **2-tier Dalvik/DEX VM (`blood-art`)** running real pinned AOSP `framework.dex` with Blood's compile-time capability system (`needs`/`provide`), `pkg/bsqlite`, and a **Unified Offscreen Framebuffer + Lazy Pixel Render** pipeline.

---

## Why `bloodsim`? (Target Positioning vs. `apksim` & `droidsim`)

| Dimension | `aglose/apksim` (JVM + C) | Google `droidsim` | `bloodsim` Target (Phased) |
| :--- | :--- | :--- | :--- |
| **Cold Start (First Frame)** | ~0.69–1.6 s (~0.29 s warm standby) | ~0.98–1.00 s | **`< 50 ms` cold** (no standby JVM daemon) |
| **Memory Footprint** | 72–245 MB (JVM heap + standby) | 283–290 MB | **`< 35 MB` headless semantic** / ~60–110 MB with Skia |
| **Test Reset & AI Time-Travel** | Process/state reset | Instance restart | **`< 1 ms` CoW VM-Heap Snapshot + `MemFs` + `bsqlite` rewind** |
| **Headless CI Rendering** | Full frame rasterization | Full frame rasterization | **Lazy Pixel Render** (`SemanticOnly` default; rasterize on demand) |
| **Native Windows Desktop** | Docker Desktop wrapper (`apksim.ps1`) | macOS / Linux preview | **Native Windows x86_64** (zero Docker, zero WSL) |
| **Human-in-the-Loop GUI** | Native Mac window + `serve` | Limited preview | **Headless ↔ Native `pkg/ui` Live Attach/Detach** + agent overlays + rewind scrubber |
| **Agent & CI Automation** | MCP, `adb`, UI tree, `.apkrec` | Control socket | **MCP-first** (`checkpoint`/`rewind`/`advance_clock`) + `adb` wire drop-in |

> **Honest Engineering Scope:** `bloodsim` wins first via a focused **Phase 1–2 wedge** (Jetpack Compose, Android Views, Compose/Espresso UI tests, `<50 ms` boot, `<1 ms` CoW snapshots, MCP + Live-Attach GUI on macOS/Linux/Windows). Full stack parity — including React Native (Hermes), Flutter (`libflutter.so` + ANGLE/SwiftShader), 3-OS offscreen Host WebView, and native Windows ELF64 System V ↔ MS x64 ABI trampolines — is explicitly phased across Phases 3–4 over a 6–18 month horizon. See [docs/PLAN.md](docs/PLAN.md) and [docs/RISK-REGISTER.md](docs/RISK-REGISTER.md).

---

## High-Level Architecture

```text
+======================================================================================+
|                        CONTROL, AUTOMATION & VIEWER PLANE                            |
|  [ AI Coding Agent (MCP) ]      [ adb / Gradle CI ]      [ Human Observer / Dev ]    |
|              |                           |                           |               |
|    MCP Server (stdio/IPC)         ADB Wire Bridge          Live Attach / Detach      |
|  (ui_tree, tap, advance_clock,  (connectedAndroidTest,    (Shm Framebuffer Ring +    |
|   checkpoint, rewind, screen)    logcat, install)          Input Arbiter)            |
|              +-------------+-------------+               +-----------+-----------+   |
|                            v                             v                       v   |
|                   [ Session Controller ]        [ Blood pkg/ui GUI ]     [ serve ]   |
|                   (AgentOwned / HumanPaused     (Resize/Fold/Theme +     (Browser    |
|                    / HumanTakeover)              Agent Overlay + Rewind)  WS/MJPEG)  |
+============================|=============================^=======================|===+
                             v                             | Shm Ring              |
+==========================================================|=======================|===+
|                     CORE SIMULATOR ENGINE (Pure Blood)   |                       |   |
|                                                          |                       |   |
|  [ Deterministic Capabilities: VirtualClock | MemFs | pkg/bsqlite | MockNet/HAR ]    |
|                                       ^                                              |
|  [ AOSP Framework Bridge (Pinned API 36/37 framework.dex + core-oj.dex) ]            |
|    - APK/ARSC Engine   - Single-Process System Server   - Blood JNI Registry         |
|    - Unified Offscreen Framebuffer + Lazy Render (SemanticOnly/OnDemand/LiveAttached)|
|                                       ^                                              |
|  [ Zero-JVM DEX VM (`blood-art`) ]                                                   |
|    - 2-Tier Engine: Tier-0 Register-Threaded Interpreter + Tier-1/2 AOT/JIT Cache    |
|    - Dual-Mode VM: Mode A (Deterministic CoW Snapshot) -> Mode B (OS Threads + GC)   |
+=======================================|==============================================+
                                        v
+======================================================================================+
|               LOCAL `ffi` BOUNDARY (`packages/ffi-external`, `std.Unsafe`)           |
|  [ Prebuilt C-API: Skia, ANGLE+SwiftShader, Host WebView ]  [ Dynamic ABI Emitter ]  |
|  [ Cross-Platform ELF64 Loader & Bionic Shims: Linux | macOS arm64 | Windows x64 ]   |
+======================================================================================+
```

---

## Planned CLI Experience

```bash
# 1. One-time fail-closed download of pinned AOSP API 36/37 framework.dex + Skia/ANGLE/WebView wrappers
bloodsim setup

# 2. Check APK compatibility & native .so ABI match against host CPU
bloodsim compat app-debug.apk --json

# 3. Headless AI-agent / CI mode (SemanticOnly default, zero GPU overhead)
bloodsim run app-debug.apk --headless --mcp

# 4. Interactive desktop GUI mode (Blood pkg/ui native window on macOS/Linux/Windows)
bloodsim run app-debug.apk --window

# 5. Attach a live human desktop window to an already-running headless AI-agent session
bloodsim attach <session-id>

# 6. Stream an interactive browser preview from remote CI
bloodsim serve app-debug.apk --port 8080

# 7. Run Espresso / Compose / UiAutomator instrumented tests with <1 ms CoW heap reset
bloodsim test --app app-debug.apk --test-apk app-debug-androidTest.apk --parallel auto
```

---

## Test Coverage & Known Limitations

`bloodsim` is an **experimental user-space deterministic simulator**, not a full Linux-kernel Android emulator. Full details, per-framework boundaries, and local reproduction commands live in **[docs/TESTING-LIMITATIONS.md](docs/TESTING-LIMITATIONS.md)**.

| Area | What Is Verified Today | Key Limitations |
| :--- | :--- | :--- |
| **CI Automation (`linux-x86_64`, `macos-arm64` & `windows-x86_64`)** | 62/62 Pure-Blood workspace tests, 12/12 `d8` DEX conformance, 8/8 Compose scenarios, Phase 2–5 harnesses (`studio-e2e-verify.py`, `ui-trace-diff.py`), Win64 ELF64 trampoline/TLS probe, Mesa `llvmpipe`/ANGLE GLES probe, ADR-0005/0006 gates. | Native `bloodsim gui` window rendering (X11/Wayland/Win32/Cocoa) is unit-tested only, not visually diffed in headless CI; `--emulator` live Android diff is opt-in locally/nightly. |
| **Real Gradle-Built APKs (Local Linux `x86_64`)** | 9/9 real APKs across 5 frameworks (XML, Compose, Flutter 3.24.5 AOT, RN 0.74.5 Debug + Release HBC v96, WebView) passing `bloodsim test` + 5-step interactive MCP (`Count: 2`, `Hello, Rizky!`). | Not committed to Git (ADR-0006); validated on focused interactive APKs on Linux `x86_64` only — not yet verified on native Windows/macOS or arbitrary Play Store apps. |
| **Flutter & React Native Runtimes** | Live `libflutter.so` + `libapp.so` AOT boot (`0` unresolved, software framebuffer, wire `updateSemantics`); `43/43` RN `.so` libs clean + Pure-Blood Metro JS & Hermes HBC v96 VM (`hbc_vm.blood`). | Flutter: software raster only (no Vulkan/Impeller), pinned to 3.24.5 wire format, no `PlatformViews`. RN: `hbc_vm.blood` implements a focused opcode subset, not full C++ JSI/TurboModules/Fabric. |
| **Android WebView** | Real DEX `@JavascriptInterface` + `assets/*.html` + non-headless Human Takeover iframe (`bloodsim serve` `/webview` + `/webview/bridge`). | Headless mode uses a Pure-Blood DOM/`onclick` evaluator (not Chromium/V8), so complex client-side SPAs require non-headless `bloodsim serve`. |
| **Android OS & Hardware** | Deterministic `VirtualClock`, `MemFs`, `bsqlite`, `MockNet`/HAR, fail-closed ELF & UI gates. | No QEMU/KVM kernel, no Google Play Services (GMS/Firebase), no camera/GPS/Bluetooth/NFC, and no `arm64-v8a`-only APK execution on `x86_64` hosts. |

---

## Documentation Map

### Core Specifications & Plans
| Document | Purpose |
| :--- | :--- |
| [docs/PRD.md](docs/PRD.md) | Product vision, personas, functional & non-functional requirements, KPI benchmarks, non-goals |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | End-to-end topology, module DAG, capability graph, Shm Ring & Input Arbiter, security boundary |
| [docs/SPEC-VM.md](docs/SPEC-VM.md) | `blood-art` DEX VM: loader, verifier, 2-tier interpreter/AOT-JIT, Dual-Mode GC & CoW snapshots |
| [docs/SPEC-AOSP-GRAPHICS.md](docs/SPEC-AOSP-GRAPHICS.md) | Pinned AOSP API 36/37 setup, Blood JNI bridge, Lazy Pixel Render, Skia/ANGLE/SwiftShader, `pkg/ui`, WebView |
| [docs/SPEC-CROSSPLATFORM-ABI.md](docs/SPEC-CROSSPLATFORM-ABI.md) | Native Linux/macOS/Windows ELF64 loader, Bionic shims, dynamic SysV↔MS64 trampolines, `%fs:` TLS rewriter |
| [docs/SPEC-MCP-ADB.md](docs/SPEC-MCP-ADB.md) | MCP JSON-RPC 2.0 tool schemas, Semantics Tree JSON, Input Arbiter FSM, `.simrec`, `adb` wire protocol |
| [docs/PLAN.md](docs/PLAN.md) | 6–18 month Phase 0–4 WBS, task checklists, Go/No-Go benchmark gates, conformance harness |
| [docs/RISK-REGISTER.md](docs/RISK-REGISTER.md) | Ranked technical, Blood pre-alpha/no-PR, ABI, and schedule risks with quantitative triggers & mitigations |
| [docs/TESTING-LIMITATIONS.md](docs/TESTING-LIMITATIONS.md) | Exact test matrix (CI vs. local Linux), per-framework boundaries, platform gaps, and non-goals |
| [docs/ROADMAP-TIER2-TIER3.md](docs/ROADMAP-TIER2-TIER3.md) | Post-`v1.0.0` Tier 2 & Tier 3 open-source reuse plan (CDP headless WebView, PlatformViews, 2D Canvas/DrawScope, `libhermes.so`, cross-ABI `.so`) |
| [docs/PRODUCTION-GUIDE.md](docs/PRODUCTION-GUIDE.md) | Installation (Homebrew/Scoop/Winget), 5-framework quickstarts, GitHub Actions/GitLab CI recipes, MCP client configs, and code signing |
| [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md) | SemVer 2.0.0 guarantees, frozen `v1` JSON schemas (`docs/schemas/`), deprecation window, and Tier-1 host platforms |
| [docs/PHASE-0-REPORT.md](docs/PHASE-0-REPORT.md) | Verified Linux `x86_64` Phase 0 spike results, real Blood v0.0.26 benchmarks, and remaining cross-host gates |

### Architecture Decision Records (ADRs)
See [docs/adr/README.md](docs/adr/README.md) for the complete index:
- [ADR-0001: Zero-JVM DEX VM in Blood](docs/adr/0001-zero-jvm-blood-dex-vm.md)
- [ADR-0002: Dual-Mode Threading, GC, and CoW Snapshots](docs/adr/0002-dual-mode-threading-gc-and-cow-snapshots.md)
- [ADR-0003: Hybrid Blood-First AOSP JNI Bridge and Skia FFI](docs/adr/0003-hybrid-blood-aosp-jni-and-skia-ffi.md)
- [ADR-0004: Unified Offscreen Framebuffer, Lazy Render, and Live-Attach GUI](docs/adr/0004-unified-offscreen-lazy-render-and-live-attach-gui.md)
- [ADR-0005: Pure-Blood Policy and Phase 0 Go/No-Go Escape Hatch](docs/adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md)
- [ADR-0006: Pinned Single Android API Level and First-Run Artifact Setup](docs/adr/0006-pinned-android-api-and-first-run-artifact-setup.md)

### Workspace Modules & Agent Governance
- [packages/README.md](packages/README.md) — Planned Blood workspace package boundaries (`vm-core`, `aosp-bridge`, `render-pipeline`, `elf-abi`, `mcp-adb`, `gui-shell`, `cli`, `ffi-external`)
- [scripts/README.md](scripts/README.md) — Phase 0 spike scripts, benchmark runners, and Android Emulator conformance harnesses
- [AGENTS.md](AGENTS.md) & [CLAUDE.md](CLAUDE.md) — AI coding agent rules, capability discipline, and verification gates
- [CONTRIBUTING.md](CONTRIBUTING.md) — Contribution workflow, toolchain pinning, and conformance policy

---

## License

Licensed under the **Apache License, Version 2.0**. See [LICENSE](LICENSE) and [NOTICE](NOTICE). `bloodsim` is an independent open-source project and is not affiliated with Google LLC, Apple Inc., or Anomaly.
