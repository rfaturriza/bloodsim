# Product Requirements Document (PRD) — `bloodsim`

**Version:** 1.0 (Phase 0 Blueprint)  
**Date:** 2026-12-29  
**Status:** Approved for Phase 0 Toolchain Verification  
**License:** Apache-2.0

---

## 1. Executive Summary

`bloodsim` is a **Zero-JVM, deterministic, cross-platform Android APK simulator** written in the [Blood programming language (`anomalyco/blood`)](https://github.com/anomalyco/blood). It is engineered specifically to compete with [`aglose/apksim`](https://github.com/aglose/apksim) and Google's `droidsim` in the **AI coding agent** and **headless CI test automation** niche — while offering a seamless **live-attach interactive desktop GUI** so humans can observe, inspect, rewind, and temporarily take over running agent sessions.

By eliminating the HotSpot JVM and pairing a custom 2-tier Dalvik/DEX virtual machine (`blood-art`) with Blood's static capability system (`needs`/`provide`), `pkg/bsqlite`, and page-aligned Copy-on-Write (CoW) heap snapshots, `bloodsim` targets:
- **`< 50 ms` cold start** (no warm standby JVM daemon required),
- **`< 35 MB` headless RAM** (semantic mode without Skia GPU allocations),
- **`< 1 ms` deterministic state reset / time-travel rewind** across VM heap, virtual filesystem, SQLite, and virtual clock, and
- **Native macOS (Apple Silicon), Linux (`x86_64`/`arm64`), and Windows (`x86_64`)** execution with zero Docker or WSL dependencies.

---

## 2. Problem Statement

Modern Android development and AI coding agent loops face a sharp speed-and-determinism bottleneck:

1. **Android Emulator (QEMU/KVM):** Accurate, yet boots in ~8–18 s, consumes 3–4 GB RAM per instance, requires KVM/virtualization (often unavailable or expensive in CI), and provides no sub-millisecond state rewind for branching AI agent exploration.
2. **JVM-Based Simulators (`aglose/apksim`, `droidsim`):** Dramatically faster than emulators (~0.29–1.0 s warm, 72–290 MB RAM), yet fundamentally constrained by embedding HotSpot/ART:
   - True VM-heap Copy-on-Write snapshot/rewind (`<1 ms`) is practically impossible cleanly on top of a host JVM.
   - Startup requires a pre-booted standby JVM daemon to stay sub-second.
   - Headless CI runs still pay rasterization and JVM GC pause costs when tests only inspect accessibility/semantics trees.
   - Windows support falls back to Docker Desktop (`apksim.ps1`) rather than executing natively.
3. **Human-Agent Visibility Gap:** AI agents operating headless simulators leave humans blind when diagnosing flaky flows, OAuth gates, or visual regressions — forcing manual restarts in a separate GUI simulator.

---

## 3. Target Personas

| Persona | Primary Goal | Core Pain Point Solved |
| :--- | :--- | :--- |
| **AI Coding Agent** (via MCP) | Drive Android APKs in tight verify-edit-retry loops, explore UI branches deterministically, assert semantic trees and screenshots | Eliminates slow boots, nondeterministic clocks/network, and expensive restarts when a UI action fails |
| **Android CI Engineer** | Run thousands of Jetpack Compose, Espresso, and UiAutomator tests quickly on commodity Linux/macOS/Windows runners without KVM | Cuts RAM per worker to `<35 MB` (massive parallelism), skips unused pixel rendering, resets state in `<1 ms` |
| **Local Cross-Platform Dev / Human Observer** | Watch an agent work live, inspect layout bounds and semantics, pause/rewind state, resolve logins/captchas manually, and hand control back | Native desktop window on macOS/Linux/Windows (no Docker) with live attach/detach into running headless sessions |

---

## 4. Functional Requirements

| ID | Category | Requirement | Priority / Phase |
| :--- | :--- | :--- | :--- |
| **FR-01** | Runtime | Execute unmodified Android APKs (and split archives `.apks`/`.xapk`/`.apkm`) on a **Zero-JVM DEX VM (`blood-art`)** running real pinned AOSP `framework.dex` & `core-oj.dex` (API 36/37) without OpenJDK, QEMU, KVM, Docker, or WSL. | P0 / Phase 1–2 |
| **FR-02** | Performance | Deliver a **2-tier execution engine**: Tier-0 register-threaded interpreter for `<50 ms` cold boot, Tier-1 install-time AOT cache for `framework.dex`/`core-oj.dex`, and Tier-2 content-addressed hot-method native cache for APK code. | P0 / Phase 1–3 |
| **FR-03** | Determinism & Time-Travel | Run pure-DEX/Compose/Views workloads in **Mode A (Deterministic Snapshot Mode)** using Blood `std.tasks.Tasks.Deterministic`, `VirtualClock`, `MemFs`, `MockNet` (R8-proof socket-level HAR record/replay), and `pkg/bsqlite`. Provide atomic `checkpoint()` / `rewind()` restoring VM heap + FS + DB + clock in **`<1 ms`**. | P0 / Phase 1–2 |
| **FR-04** | Dual-Mode Escalation | Automatically detect native `.so` `pthread_create` calls and perform a safe, one-way escalation from **Mode A** to **Mode B** (OS threads + Safepoint STW GC + `JNIEnv` HandleTable) so Flutter and React Native engines run reliably. | P1 / Phase 3 |
| **FR-05** | Headless & Live-Attach GUI | Provide a **Unified Offscreen Framebuffer + 3-State Lazy Pixel Render** (`SemanticOnly` ↔ `OnDemandScreenshot` ↔ `LiveAttached`). Support launching directly `--headless` or `--window` (Blood `pkg/ui`), **attaching/detaching a live desktop window to an already-running headless session without restarting the VM**, and optional browser preview (`bloodsim serve`) for remote CI. | P0 / Phase 2 (`serve` Phase 3) |
| **FR-06** | Interactive Human-in-the-Loop GUI | When `LiveAttached`, support window resize, orientation rotation, foldable posture toggle, live dark mode/locale/font-scale switching, **agent action overlay** (virtual cursor, tap ripple, highlighted semantics node bounds), **pause & checkpoint rewind scrubber**, and seamless **Human Takeover ↔ Resume Agent** lease switching via the `InputArbiter`. | P0 / Phase 2 |
| **FR-07** | Agent & CI Interfaces | Ship an **MCP-first JSON-RPC 2.0 server** (`ui_tree`, `tap`, `swipe`, `type_text`, `press_key`, `advance_clock`, `wait_idle`, `checkpoint_*`, `screenshot`, `network_mode`, `attach_status`, `compat_check`) plus a **wire-compatible `adb` & `AndroidJUnitRunner` bridge** for `gradle connectedAndroidTest`. | P0 / Phase 2 (MCP), P1 / Phase 3 (`adb`) |
| **FR-08** | Stack Parity (Phased) | Support **Jetpack Compose + Android Views + Compose UI Test** (Phase 2), **Espresso + UiAutomator + React Native Hermes** (Phase 3), and **Flutter (`libflutter.so` + ANGLE/SwiftShader) + 3-OS Host WebView** (`WKWebView`, `WebKitGTK`, `WebView2` with `@JavascriptInterface`) (Phase 4). | P0→P2 / Phase 2–4 |
| **FR-09** | Cross-Platform Native ABI | Execute host-ABI-matching `.so` NDK libraries natively on **macOS Apple Silicon (`arm64`)**, **Linux (`x86_64`/`arm64`)**, and **Windows (`x86_64`)** without Docker or WSL — including Windows System V ↔ MS x64 dynamic trampolines, `%fs:` TLS/canary binary rewriting, and Bionic-to-Win32 shims. Provide `bloodsim compat` pre-flight diagnostics. | P1 / Phase 3 (Linux/macOS), P1 / Phase 4 (Windows ELF) |
| **FR-10** | Artifact Setup & Integrity | Keep the `bloodsim` binary compact (~10–20 MB) by downloading pinned AOSP DEX archives and prebuilt external C-API wrappers (`skia-c`, `angle-c`, `swiftshader`, `webview-c`) via `bloodsim setup` with mandatory fail-closed SHA-256 verification. | P0 / Phase 0–1 |

---

## 5. Non-Functional Requirements & Benchmark KPIs

| ID | Metric | `aglose/apksim` Baseline | `droidsim` Baseline | `bloodsim` Target | Measurement Method |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **NFR-01** | Cold Launch to First Frame / Tree | 0.69–1.6 s (0.29 s warm standby) | 0.98–1.00 s | **`< 50 ms` cold (Mode A semantic)**; `< 150 ms` with Skia | Interleaved median of 10 runs (`scripts/README.md`) |
| **NFR-02** | Memory Footprint (RSS / Physical) | 72–245 MB | 283–290 MB | **`< 35 MB` headless**; `< 110 MB` live Skia | 10 s post-first-frame physical footprint |
| **NFR-03** | Snapshot Checkpoint / Rewind | N/A (manual reset / restart) | N/A | **`< 1 ms` median** (typical Compose app heap ≤ 32 MB) | Microbenchmark over 1,000 checkpoint/rewind cycles |
| **NFR-04** | Headless→LiveAttach Latency | N/A (fixed at launch) | N/A | **`< 100 ms` first live frame** after `bloodsim attach` | Wall clock from IPC attach ack to first Shm Ring present |
| **NFR-05** | CI Suite Throughput (4,100 tests) | ~4.7 min Mac / ~8.3 min Linux | N/A | **2–4× faster** than `apksim` on equivalent hardware | Parallel worker benchmark (`Compose` + `Espresso` suite) |
| **NFR-06** | Determinism & Replay Fidelity | Simulated clock (known edge cases) | N/A | **100% identical trace** across 1,000 repeated Mode A runs | SHA-256 comparison of `.simrec` output & semantics tree |
| **NFR-07** | Core Binary Size (excl. setup cache) | JVM + runtime bundle | Bundled CLI payload | **`≤ 25 MB`** stripped release binary per OS/arch | CI release artifact check |

---

## 6. Explicit Non-Goals

To keep the 6–18 month roadmap achievable for 1–3 engineers plus AI coding agents, `bloodsim` explicitly **will not** pursue:
1. **Consumer Play Store / Gaming Emulator:** No Google Play Services, DRM/Widevine, SafetyNet/Play Integrity, or AAA 3D gaming compatibility.
2. **Untrusted / Hostile APK Sandboxing:** Matches `apksim`'s dev/CI trust model — DEX is isolated via Blood capabilities, while NDK `.so` runs in-process with host user privileges. OS-level sandboxing (`seccomp`/Seatbelt/AppContainer) is deferred beyond Phase 4.
3. **Cross-ISA CPU Emulation:** Running `arm64-v8a` `.so` libraries on `x86_64` hosts (or vice versa) via QEMU/box64 is out of scope. APKs with native libraries must include binaries matching the host CPU ABI.
4. **Multi-API Matrix:** Supporting Android API 28–37 simultaneously is out of scope; `bloodsim` pins a single current API level (API 36/37).
5. **Rewriting AOSP Java Framework from Scratch:** Real AOSP `framework.dex` and `core-oj.dex` supply framework semantics (`MeasureSpec`, `RecyclerView`, `Compose` host integration, `Spannable`).
6. **Isolated Splits & On-Demand Dynamic Delivery:** Standard base APKs and split sets (`.apks`/`.xapk`/`.apkm`) are targeted; Play Dynamic Feature delivery is out of scope.

---

## 7. Phased Release Acceptance Criteria

- **Phase 0 Gate (Weeks 1–3):** Pure-Blood FFI spike passes Skia C-API render, `mmap`/`VirtualAlloc` RW→RX trampoline execution, and `pkg/ui` Shm window attach/detach on macOS arm64, Linux x64/arm64, and Windows x64 — or formally triggers the [ADR-0005](adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md) escape hatch review.
- **Phase 1 Alpha (Months 1–3):** Headless Views/Kotlin APK boots `<50 ms`, `<35 MB` RSS, executes 100 snapshot/rewind cycles (`<1 ms` each) identically on macOS, Linux, and Windows.
- **Phase 2 Wedge Release (Months 4–6):** Production Jetpack Compose APK + Compose UI Test suite passes headless via MCP, beating `apksim` on RAM (>3× lower) and CI speed (2–4× faster), with live `bloodsim attach` GUI, agent overlays, rewind scrubber, and Human Takeover working natively across all 3 OSes.
- **Phase 3 CI Parity (Months 7–10):** Drop-in `adb` + `gradle connectedAndroidTest` (Espresso + UiAutomator), Tier-2 hot-method native cache, `bloodsim serve` browser preview, and Linux/macOS Mode-B ELF64 loader running a React Native Hermes APK.
- **Phase 4 Full Parity (Months 11–18):** Windows native ELF64 + SysV↔MS64 trampolines + `%fs:` TLS rewriter + Bionic-to-Win32 shim, Flutter (`libflutter.so` + ANGLE/SwiftShader), and 3-OS offscreen Host WebView with `@JavascriptInterface`.
