# Phase 0 Verification Report — `anomalyco/blood` v0.0.26

**Date:** 2026-12-29  
**Host Verified:** Ubuntu 24.04 `x86_64` (GLIBC 2.39, Clang 18.1.3, GCC 13.3.0, Intel Xeon Platinum 8581C)  
**Pinned Compiler:** `anomalyco/blood` **`v0.0.26`** (`#9278c48e`, store vintage `#33f2e756`)  
**Archive SHA-256 (`linux-x86_64`):** `48d8559540831112ae35d5699db990eec5176566eee8e3ac29505fd34e62c1e6`  
**Overall Status:** **ALL 3 OS CORE MATRICES GREEN** — Linux `x86_64`, Windows `x86_64`, and macOS `arm64` passed `phase0-verify` (run `52455565067`) and `phase1-verify` (run `52455564966`)

---

## 1. Executive Summary

All **four Phase 0 Pure-Blood toolchain spikes** compiled, passed `blood check` + `blood test`, and ran end-to-end on Linux `x86_64` and macOS `arm64` (`macos-15`) with **zero local `.c`, `.cpp`, `.m`, or `.S` source files** — validating the default [ADR-0005](adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md) Pure-Blood policy and confirming that `anomalyco/blood` v0.0.26 is significantly better equipped for `bloodsim` than originally assumed.

Windows `x86_64` passed `exec-trampoline` (`VirtualAlloc` MS x64 `@indirect`) and `stdlib-bench` (`bsqlite`, `zip`, `mcp`, `binfmt`) on GitHub Actions `windows-2025` (runs `52454178448` and `52455565067`), and all 3 OSes matched the deterministic Phase 1 snapshot digest (`phase1-verify` run `52455564966`). No compiler crashes or soundness blockers were hit across the verified runs.

---

## 2. Spike Results Matrix (Linux `x86_64`)

| Spike | Location | Verification | Result |
| :--- | :--- | :--- | :--- |
| **1. W^X Executable Memory Trampoline** | [`spikes/phase0/exec-trampoline/`](../spikes/phase0/exec-trampoline/main.blood) | Allocates 4 KiB `mmap(RW)`, emits raw `x86_64` SysV machine code (`add3` & register-shuffling thunk) from Blood bytes, flips `mprotect(RX)`, invokes via `@indirect`, verifies `add3=42`, `thunk=40`, `munmap=0` | **PASS** (`blood check`, 1/1 `blood test`, `blood run`) |
| **2. Dynamic C-API Offscreen Canvas → PNG** | [`spikes/phase0/c-api-canvas/`](../spikes/phase0/c-api-canvas/main.blood) | `dlopen("libcairo.so.2")` + `dlsym` + `@indirect` opaque handles (mirrors prebuilt `skia-c` ADR-0003 pattern); renders 128×128 `ARGB32` PNG (`404 bytes`), verifies raw pixel bytes & PNG magic signature | **PASS** (`blood check`, 1/1 `blood test`, `blood run`) |
| **3. `BSIMFB01` Shm Ring + Live Attach/Detach** | [`spikes/phase0/shm-ipc/`](../spikes/phase0/shm-ipc/main.blood) | Multi-process POSIX `shm_open` triple-buffer ring (`BSIMFB01`) + TCP loopback control channel; producer boots `SemanticOnly`, viewer1 attaches (`0 → LiveAttached`, frames 1 & 2) and detaches (`→ SemanticOnly`), viewer2 **re-attaches without restart** (frame 3) and exits cleanly | **PASS** (`blood check`, 1/1 `blood test`, multi-process integration test) |
| **4. Stdlib & First-Party Packages** | [`spikes/phase0/stdlib-bench/`](../spikes/phase0/stdlib-bench/main.blood) | Verifies `std.SecureMap`, `std.tasks.Tasks.Deterministic`, **`pkg/bsqlite` + `std.sys.MemFs`** (open memory DB, `set_clock_wall_ns`, transaction rollback), **`pkg/zip`** (deflated `classes.dex` roundtrip), **`pkg/mcp`** (`2026-07-28` `server/discover`), and **`pkg/binfmt`** (`parse_elf64`) | **PASS** (`blood check`, 6/6 `blood test`, `blood run`) |

### Cross-OS CI Matrix (`phase0-verify` run `52455565067` & `phase1-verify` run `52455564966`, commit `1270376`)

| Target | Runner | Coverage | Result |
| :--- | :--- | :--- | :--- |
| **`linux-x86_64`** | `ubuntu-latest` | All 4 Phase 0 spikes + Phase 1 Vertical Slice #1 (`digest=968943248249704222`) | **PASS** (`success`) |
| **`windows-x86_64`** | `windows-2025` | `exec-trampoline` (`VirtualAlloc` MS x64 `@indirect` + `VirtualProtect`/`VirtualFree`) + `stdlib-bench` + Phase 1 Vertical Slice #1 | **PASS** (`success`) |
| **`macos-arm64`** | `macos-15` | All 4 spikes (Darwin `MAP_JIT`, Homebrew `libcairo.2.dylib`, `O_CREAT=512` `shm_open`, `stdlib-bench`) + Phase 1 Vertical Slice #1 | **PASS** (`success`) |

---

## 3. Measured Benchmarks (Ubuntu 24.04 `x86_64`)

| Metric | Measured Value | Notes |
| :--- | :--- | :--- |
| **`shm_ipc` binary size (stripped)** | **`514,464 bytes` (503 KB)** | Zero C/asm source; includes POSIX Shm + TCP loopback IPC |
| **`stdlib_bench` binary size (stripped)** | **`6,093,216 bytes` (5.81 MB)** | Bundles full `bsqlite` + `zip` + `mcp` + `jsonrpc` + `binfmt` + `SecureMap` |
| **`shm_ipc selftest` cold start** | **`1.12 ms` median** (5 runs: `1.04–1.55 ms`) | Launch → Shm map → 3 frames → verify → unlink → exit |
| **`stdlib_bench` cold start (incl. 40 ms inline sleep)** | **`41.87 ms` median** (`~1.9 ms` excl. sleep) | `std.tasks.sleep(40ms)` blocks inline in native `Tasks.Deterministic` |
| **Peak RSS (`os.wait4` `ru_maxrss`)** | **`9,472 KB` (`shm_ipc`) / `9,600 KB` (`stdlib_bench`)** | Upper-bounded by Python test spawner RSS (~9 MB); actual child footprint is well under the `<35 MB` Phase 1 budget |
| **Incremental `blood check` (1-line comment)** | **`36.6 ms` median** (`34.7–42.1 ms`) | On `stdlib-bench` with 4 external packages locked |
| **Incremental `blood check` (1-line semantic edit)** | **`94.9 ms`** | Changing a literal inside `check_secure_map` |
| **Cached `blood test` (6 tests)** | **`1,334.2 ms`** | End-to-end test driver execution |
| **Warm `blood build` (default release)** | **`1.30 s`** (`2.63 s` after semantic edit) | Much faster than the ~9.5 s figure measured on Blood's 3.6M-line compiler repo |
| **First `blood build --dev`** | **`5.31 s`** | Cold `--dev` backend compilation |

---

## 4. High-Impact Findings in `anomalyco/blood` v0.0.26

1. **`@indirect` Native Trampolines Work Out of the Box:** Listing `"@indirect"` explicitly in `ffi: Ffi { symbols: [...] }` (it is not matched by `"*"`) lets Pure Blood invoke runtime-emitted `mmap` machine-code pointers directly — dramatically lowering risk for macOS `arm64` variadic thunks and Windows `x86_64` SysV ↔ MS x64 trampolines (`R-02`).
2. **Rich First-Party Ecosystem Already Ships in v0.0.26:**
   - **`pkg/bsqlite`:** Supports `Database.open_memory_rw()` and `set_clock_wall_ns(...)` for deterministic Mode A SQLite snapshotting.
   - **`pkg/zip`:** Fail-closed APK archive reader/writer with explicit entry/archive/inflated caps (`Options`).
   - **`pkg/mcp`:** Sans-I/O MCP server supporting both `2026-07-28` stateless discovery and handshake-era sessions (`2025-06-18` / `2025-11-25`) — saves substantial engineering time in `packages/mcp-adb`.
   - **`pkg/binfmt`:** Already ships `elf64.blood`, `macho64.blood`, `pe.blood`, `dwarf_line.blood`, `x86_isa_scan.blood`, and `patch.blood` — direct foundation for `packages/elf-abi` (`R-04`).
   - **`pkg/jni`**, **`pkg/objc`** (`@objc`, `@objc_super`, `@objc_class`, `@objc_block`), and **`@c_fn(signal_safe: true)`** are also present in v0.0.26.
3. **Critical Mode A Discovery (`Tasks.Deterministic`):**
   - Compiler warning confirmed: *"Tasks.Deterministic runs forks inline in native builds. `std.tasks.sleep` can block and `race` can pick a different winner. Use `blood test --engine vm` for simulation or `PoolTasks` for native concurrency."*
   - **Design impact for Phase 1:** `packages/vm-core` (`blood-art`) **must** implement its own deterministic cooperative fiber/task queue over a single OS thread in native builds rather than relying on `std.tasks.Tasks.Deterministic` for Dalvik multi-thread interleaving.
4. **Verified Blood v0.0.26 Syntax Rules (for `AGENTS.md` / Phase 1):**
   - `let mut` has been removed; `let` locals are mutable until borrowed.
   - No `as` cast operator; use `.to_u64()`, `.to_u32()`, `.to_i64()`, `.to_u16()`.
   - Linear resources (`std.os.Fd`, `bsqlite.Database`) must be consumed on every exit path via `defer { ... }`.
   - `std.sys.Env.arg(0)` returns the first CLI argument (`argv[1]`); `argv[0]` is `arg0_bytes()`.
   - `provide { std.Unsafe } { provide { S } { ... } }` must be nested, not combined in one `provide` block.
   - `str` has no `.as_bytes()`; use `std.bytes.of_str(s)`. `std.bytes.Bytes` uses `.byte(i)` / `.len()`.

---

## 5. Remaining Phase 0 Items (Honest Status)

- **Linux Desktop `pkg/ui`:** Not tested on this headless CI VM because `wgpu-native v29` is not installed and the VM runs Clang `18.1.3` (Blood's README specifies **Clang 19+** and `wgpu-native v29` in `/usr/local` for Linux desktop GPU windows, plus Wayland/XCB/xkbcommon/FreeType/HarfBuzz/Fontconfig). Scheduled for Phase 2 (`packages/gui-shell`).
- **macOS Apple Silicon (`arm64`):** All 4 Pure-Blood spikes (`MAP_JIT`, Homebrew `libcairo.2.dylib`, `O_CREAT=512` `shm_open`, `stdlib-bench`) **PASSED** on `macos-15` (CI run `52455565067`). Remaining macOS desktop checks (`pkg/ui` Metal window, `@objc_block` `WKWebView` probe) are scheduled for Phases 2/4.
- **Windows (`x86_64`):** `VirtualAlloc`/`VirtualProtect`/`VirtualFree` RW→RX MS x64 trampolines (`@indirect`) and `stdlib-bench` (`bsqlite`, `zip`, `mcp`, `binfmt`) **PASSED** on `windows-2025` (CI runs `52454178448` and `52455565067`). Remaining Windows checks (`CreateFileMappingW` Shm Ring, COM `WebView2`, SEH boundary behavior) are scheduled for Phases 2/4.

### Gate 0 Conclusion
- **Linux `x86_64`, macOS `arm64`, and Windows `x86_64` Core Matrices:** **ALL 3 OSes GREEN** (CI run `52455565067`; Phase 1 Vertical Slice #1 also GREEN on all 3 OSes in run `52455564966`).
- **[ADR-0005](adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md):** Default Pure-Blood policy holds without amendment across all verified Linux, macOS, and Windows core targets.
