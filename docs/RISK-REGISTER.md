# Risk Register — `bloodsim`

This register tracks the highest-impact technical, toolchain, ABI, and schedule risks facing `bloodsim`, along with quantitative triggers and pre-agreed mitigations.

---

## Risk Matrix Summary

| ID | Risk | Likelihood | Impact | Severity | Owner Phase |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **R-01** | `anomalyco/blood` pre-alpha churn, ownership checker gaps & **no outside PRs** policy | High | Critical | **Critical** | Phase 0–4 |
| **R-02** | Strict "0 C/asm files" rule hits Win64 SEH / COM (`WebView2`) / Obj-C (`WKWebView`) walls | High | High | **Critical** | Phase 0 & 4 |
| **R-03** | AOSP API 36/37 JNI bootstrapping cliff before first screen renders | High | High | **High** | Phase 1–2 |
| **R-04** | Windows native ELF64 `%fs:` TLS rewrite & DWARF-vs-SEH unwinding crashes | High | High | **High** | Phase 4 |
| **R-05** | Scope creep from parallel Compose + RN + Flutter + WebView targets | High | Critical | **High** | Phase 1–4 |
| **R-06** | Tier-0 interpreter throughput loses to HotSpot C2 before Tier-1/2 AOT/JIT lands | Medium | High | **Medium-High** | Phase 2–3 |
| **R-07** | Mode A → Mode B escalation races or stale `JNIEnv` handles | Medium | High | **Medium-High** | Phase 3 |
| **R-08** | Blood slow incremental full link (~9.5 s) degrades AI agent edit-run loops | Medium | Medium | **Medium** | Phase 0–2 |
| **R-09** | `SemanticOnly` ↔ `LiveAttached` drift in bitmaps, shaders, or animations | Medium | Medium | **Medium** | Phase 2 |
| **R-10** | Unaudited Blood crypto/`pkg/tls` or `std.Map` HashDoS in IPC/HAR parsing | Low-Med | Medium | **Medium** | Phase 1–3 |
| **R-11** | Real-APK ELF `.init_array` `SIGSEGV` on unresolved C++/Bionic symbols & non-XML UI runtimes | High | High | **High** | Phase 4–5 |

---

## Detailed Mitigation Cards

### R-01: `anomalyco/blood` Pre-Alpha Churn & No-PR Policy
- **Context:** `anomalyco/blood` (v0.0.25/26) explicitly warns of no backward compatibility before 1.0, known ownership-checker soundness gaps, experimental Windows `x86_64` support, and **"We're not taking outside pull requests"**.
- **Trigger:** Any upstream release breaks builds for `> 1 day`, OR a compiler/codegen bug blocks Phase 0/1 with no upstream fix after 14 days.
- **Mitigation:**
  - Pin exact Blood compiler version & SHA-256 checksum; upgrade deliberately via scheduled bumps (never floating `dev`).
  - Wrap volatile Blood stdlib APIs (`std.fs`, `std.net`, `std.tasks`, `pkg/ui`) behind thin internal adapter interfaces.
  - File minimal reproducible issues upstream. Only maintain a minimal internal compiler fork as a last resort if a P0 bug remains unfixed and blocks a Go/No-Go gate.

### R-02: Pure-Blood FFI Limits on COM / Obj-C / Windows SEH
- **Context:** Blood FFI supports `@repr(C)` structs, `extern` functions, and callbacks, yet lacks inline assembly, custom `sysv_abi` annotations, and native COM vtable syntax (`WebView2`). Real-world Blood apps on Windows (`VeinExplorer`) currently use small C helpers for Win32/COM. **Phase 0 update ([PHASE-0-REPORT.md](PHASE-0-REPORT.md)):** `anomalyco/blood` v0.0.26 **does** ship `@indirect` (verified live on Linux `x86_64` for `mmap` RW→RX trampolines and `dlopen`/`dlsym`), `@objc`/`@objc_block` (`pkg/objc`), and `@c_fn(signal_safe: true)` — materially lowering macOS and trampoline risks.
- **Trigger:** macOS/Windows Phase 0 spike fails to call `Skia`, `WebView2`/COM, or `VirtualAlloc` trampolines cleanly without writing C/asm.
- **Mitigation:**
  - Primary design uses **prebuilt external C-API wrappers** (`skia-c`, `angle-c`, `webview-c`) fetched during `bloodsim setup` plus Pure-Blood runtime machine-code emitters invoked via `@indirect`.
  - Pre-agreed escape hatch in [ADR-0005](adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md): if Windows Phase 0 fails on SEH/COM, formally amend ADR-0005 to permit either (a) one strictly isolated `<500 LOC` auditable PAL C shim, or (b) deferring Windows WebView/ELF until Blood compiler support matures.

### R-03: AOSP API 36/37 JNI Bootstrapping Cliff
- **Context:** Booting `ActivityThread`, `Resources`, and `ComposeView` triggers hundreds of undocumented/subtle native calls (`java.lang.Class`, `MethodHandle`, `sun.misc.Unsafe`, `ICU`, `AssetManager`, `Paint`/`FontMetrics`).
- **Trigger:** Phase 1 takes `> 6 weeks` without reaching a non-trivial Views screen.
- **Mitigation:**
  - Stand up a **differential JNI conformance harness** against a real API 36/37 Android Emulator in Month 1.
  - Prioritize call-graph tracing (implement JNI methods strictly driven by real boot stack traces rather than speculatively implementing all of AOSP).

### R-04: Windows Native ELF64 `%fs:` TLS & DWARF/SEH Unwinding
- **Context:** Linux `x86_64` `.so` libraries heavily use `%fs:0x28` stack canaries and `%fs:` TLS; Windows reserves `GS` for the TEB and forbids user-mode `FS` base changes. C++ DWARF `.eh_frame` unwinding conflicts with Windows SEH `.pdata`. **Phase 0 update ([PHASE-0-REPORT.md](PHASE-0-REPORT.md)):** Blood v0.0.26's first-party `pkg/binfmt` already provides `elf64.blood`, `pe.blood`, `x86_isa_scan.blood`, and `patch.blood` (verified parsing ELF64 headers on Linux `x86_64`), giving `packages/elf-abi` a pure-Blood starting point.
- **Trigger:** `libhermes.so` or `libflutter.so` fails binary rewrite coverage or crashes during C++ exception throw across JNI.
- **Mitigation:**
  - Build a dedicated ELF rewrite verification test suite (`bloodsim compat` reports every unhandled `0x64` instruction pattern before launch).
  - Allocate RX rewrite caves within ±2 GiB of `.text` for safe `rel32` jump patching.
  - Enforce hard DWARF-stays-inside-ELF boundaries at every `MS64 → SysV` JNI trampoline.

### R-05: Multi-Stack Scope Creep
- **Context:** Combining Zero-JVM VM + Compose + RN + Flutter + WebView + Windows ELF64 for 1–3 engineers (plus AI agents) in 6–18 months carries high execution risk.
- **Trigger:** Work begins on Flutter, WebView, or Windows ELF64 before Phase 2 Compose Wedge Gate passes.
- **Mitigation:** Enforce strict phase gating in [AGENTS.md](../AGENTS.md) and [docs/PLAN.md](PLAN.md). Phase 2 alone already delivers a differentiated, shippable product that beats `apksim`/`droidsim` in AI agent & CI workflows.

### R-06: Tier-0 Interpreter Performance Gap vs. HotSpot C2
- **Context:** Pure bytecode interpretation can run 10–30× slower than HotSpot C2 on heavy Compose recomposition or computation.
- **Trigger:** Phase 2 Compose UI Test suite fails to beat `apksim` CI wall-clock time despite Lazy Pixel Render and `<1 ms` snapshots.
- **Mitigation:** Land **Tier-1 Install-Time AOT Cache** for `framework.dex`/`core-oj.dex` in Phase 2 (eliminating 70–80% of interpreted calls) and **Tier-2 Hot-Method Native Cache** in Phase 3.

### R-07: Mode A → Mode B Escalation Races & GC Handle Leaks
- **Context:** Promoting an active VM heap from cooperative single-thread Mode A to OS-threaded Mode B with Safepoint STW GC can trigger subtle deadlocks or use-after-free bugs if native `.so` holds raw pointers.
- **Trigger:** Flaky crashes or deadlocks under multi-threaded JNI stress tests in Phase 3.
- **Mitigation:** Enforce one-way escalation at a clean safepoint, verify `HandleTable` (`LocalRef`/`GlobalRef`/`WeakGlobalRef`) lifetimes with property-based tests & Blood `pkg/verify` finite-state model checking, and detect `pthread_create` before spawning any host thread.

### R-08: Slow Full Build/Link Loop in Blood
- **Context:** Benchmarks of `anomalyco/blood` show fast incremental `blood check` (~0.2 s) but slower incremental full build/link (~9.5 s vs. ~0.7 s in Rust).
- **Trigger:** AI agent edit-test iteration times average `> 15 s` per change.
- **Mitigation:** Run `blood check` and targeted `blood test` (which skips unaffected tests) inside agent inner loops; keep packages small and modular; reserve full release links for pre-merge CI.

### R-09: `SemanticOnly` ↔ `LiveAttached` Visual Drift
- **Context:** Skipping Skia work in `SemanticOnly` risks losing texture/shader state or showing stale frames when a human attaches live.
- **Trigger:** First live frame after `bloodsim attach` differs pixel-wise from an uninterrupted `--window` launch.
- **Mitigation:** Keep canonical DisplayList + CPU-backed `Bitmap` pixels inside the VM/render state regardless of mode; add automated differential CI tests comparing `--window` vs. `--headless` → `attach` screenshots.

### R-10: Blood Default Map HashDoS & Unaudited Crypto
- **Context:** `std.Map` uses deterministic unseeded hashing (`swar_mix`), and Blood's `std.crypto`/`pkg/tls` are explicitly unaudited pre-alpha.
- **Trigger:** Untrusted JSON/ADB/APK inputs cause hash collisions or security checks depend on unaudited TLS verification.
- **Mitigation:** Mandate `std.SecureMap` across `packages/mcp-adb`, APK/ZIP parsers, and HAR parsing; use OS/audited TLS roots or explicit user trust flags for live networking.

### R-11: Real-APK Native Unresolved Symbols & Cross-Platform UI Runtimes (Flutter / React Native)
- **Context:** Empirical 4-stack validation confirms that **3 of 4 real production stacks pass full interactive E2E (`bloodsim test` `1/1` PASS + MCP `tap`/`type_text`/`screenshot`/`checkpoint_rewind`)**: Android XML, Gradle Jetpack Compose + Material3, and React Native 0.74.5 (both `x86_64` debug and 124 MB 4-ABI debug via the pure-Blood Metro JS bundle evaluator, plus `42/43` `.so` libs initialized cleanly with zero `SIGSEGV`). Real Flutter 3.24.5 (`2/2` libs, `39,124` relocations, `41` registered natives, `15` JNI classes, `40` JNI methods) passes live `elf-verify` with `0` unresolved symbols and has a stateful `ALooper` + bidirectional `JNIEnv` upcall bridge; live Dart AOT isolate execution (`libflutter.so` `nativeInit`/`nativeAttach` running `libapp.so` `_kDartIsolateSnapshotInstructions`) remains tracked and fails closed honestly (`0/1`) without fabricating UI nodes.
- **Trigger:** Running real Flutter release APKs (`libapp.so` Dart AOT) before full `libflutter.so` `nativeInit`/`nativeAttach` DartVM isolate boot is wired.
- **Mitigation:**
  - **ELF Safety & Native Init (Mitigated):** Fail-closed unresolved-relocation gate in `packages/elf-abi/elf64_loader.blood` plus deep-copied `RegisterNatives` slots in `packages/ffi-external/exec_mem.blood` eliminate `SIGSEGV` on all 4 real-world stacks.
  - **Remaining Live Engine Wiring:** Keep `bloodsim test` fail-closed on `0` UI nodes; next phase wires stateful `ALooper` + full 240-slot bidirectional `JNIEnv` callbacks so live Dart AOT / Hermes JS threads drive the existing `FlutterJNI` and `UIManager` bridges.
