# ADR-0001: Zero-JVM 2-Tier DEX VM in Blood

- **Status:** Accepted
- **Date:** 2026-12-29
- **Context:** `aglose/apksim` and Google's `droidsim` run Android APKs fast by embedding a host JVM (HotSpot) and translating DEX bytecode to JVM bytecode on class load. While that delivers strong compatibility quickly, it imposes fundamental limits that block `bloodsim`'s core wedge for AI coding agents and headless CI: ~72–290 MB memory footprint, standby daemon requirement for sub-second launches, complex union-find Dalvik-to-JVM type inference bugs, and inability to perform sub-millisecond deterministic VM-heap snapshots cleanly.

## Decision

`bloodsim` will implement a **Zero-JVM, custom 2-tier Dalvik/DEX virtual machine (`blood-art`)** inside `packages/vm-core` using `anomalyco/blood`:
1. **No OpenJDK, HotSpot, or Robolectric JVM host** at runtime or build time.
2. **Direct Register-Model Execution:** Execute Dalvik registers directly with verifier-generated `ref_mask` bitsets for precise GC (no stack-machine translation).
3. **2-Tier Execution:**
   - **Tier 0:** Register-threaded interpreter with superinstructions & inline caches for `<50 ms` cold boot.
   - **Tier 1:** Install-time AOT cache of pinned AOSP `framework.dex` & `core-oj.dex` (eliminating 70–80% of interpreted traffic immediately).
   - **Tier 2 (Phase 3):** Content-addressed hot-method native cache for APK DEX code.

## Alternatives Considered

- **Hybrid JVM Runtime (like `apksim`):** Fastest route to APK compatibility, rejected because it cannot beat `apksim` structurally on cold RAM, zero-daemon boot, or `<1 ms` deterministic CoW snapshots.
- **Pure AOT-Only (no interpreter):** Eliminates JIT runtime complexity, rejected because compiling arbitrary APKs ahead of first launch hurts agent edit-test latency.
- **Clean-Room Rewrite of Android UI/SDK (no `framework.dex`):** Tiny binary, rejected because re-implementing tens of thousands of subtle AOSP/Compose framework behaviors is infeasible for a small team.

## Consequences

- **Positive:** Targets `<50 ms` cold start, `<35 MB` headless RAM, direct Dalvik register semantics, and full control over heap pages for `<1 ms` time-travel snapshots.
- **Negative:** Multi-month VM engineering effort (reflection, `MethodHandles`, `sun.misc.Unsafe`, Tier-1/2 codegen) and slower sustained compute until Tier-1/2 mature. Tracked in [RISK-REGISTER.md](../RISK-REGISTER.md) (`R-03`, `R-06`).
