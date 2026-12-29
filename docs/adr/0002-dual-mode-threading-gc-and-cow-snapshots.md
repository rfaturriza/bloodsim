# ADR-0002: Dual-Mode Threading, GC, and CoW Snapshots

- **Status:** Accepted
- **Date:** 2026-12-29
- **Context:** AI coding agents and CI test suites require **100% determinism** and **sub-millisecond checkpoint/rewind** (`<1 ms` state reset between Compose/Espresso tests or branching exploration). However, full stack parity requires running `libflutter.so` and `libhermes.so` (React Native), which spawn real OS pthreads and invoke JNI callbacks asynchronously from arbitrary threads.

## Decision

`blood-art` uses a **Dual-Mode Threading & GC architecture**:
1. **Mode A — Deterministic Snapshot Mode (Default):**
   - All Dalvik threads, Kotlin coroutines, and `Looper` queues execute cooperatively on a single scheduler backed by Blood `std.tasks.Tasks.Deterministic` and a single `VirtualClock`.
   - Precise mark-sweep GC runs on deterministic allocation counters (never wall-clock timers).
   - Object identity hashes derive from a monotonic deterministic counter (never raw pointers).
   - Page-aligned VM heap arenas enable `<1 ms` CoW snapshots synced atomically with `MemFs`, `pkg/bsqlite`, `MockNet`, and `VirtualClock`.
2. **Mode B — Native Multi-Thread Mode (Auto-Escalate):**
   - When `packages/elf-abi` intercepts `pthread_create` from a loaded `.so`, the VM pauses at a safepoint and performs a **strictly one-way escalation** to OS threads, Safepoint STW GC, and an indirect `JNIEnv` `HandleTable` (`LocalRef`/`GlobalRef`/`WeakGlobalRef`).
   - Mode A CoW heap checkpoints are cleanly disabled (`unsupported_in_mode_b`); process-level `fork()` CoW remains an optional Linux/macOS CI optimization in Phase 3.

## Alternatives Considered

- **Always OS Threads + STW GC:** Simpler uniform model for Flutter/RN, rejected because it sacrifices deterministic replay and `<1 ms` intra-process VM-heap snapshots for Compose/Views workloads.
- **Process `fork()` CoW Only:** Works well on Linux/macOS, rejected as primary mechanism because Windows lacks cheap POSIX `fork()` semantics and `bloodsim` targets native Windows without Docker/WSL.

## Consequences

- **Positive:** Compose/Views CI and AI agents gain unmatched `<1 ms` rewind and 100% determinism across all 3 OSes, while Flutter/RN still run seamlessly on native OS threads.
- **Negative:** Two scheduler/GC execution paths increase testing surface; escalation boundary must be verified with Blood `pkg/verify` model checking (`R-07` in [RISK-REGISTER.md](../RISK-REGISTER.md)).
