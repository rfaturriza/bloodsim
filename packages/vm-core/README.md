# `packages/vm-core` (`blood-art`)

- **Specification:** [docs/SPEC-VM.md](../../docs/SPEC-VM.md)
- **ADRs:** [ADR-0001](../../docs/adr/0001-zero-jvm-blood-dex-vm.md), [ADR-0002](../../docs/adr/0002-dual-mode-threading-gc-and-cow-snapshots.md)
- **Target Phase:** Phase 1 (Tier-0 + Mode A CoW), Phase 2 (Tier-1 AOT), Phase 3 (Tier-2 + Mode B)

## Responsibilities
- APK / split archive loading via `pkg/zip` (fail-closed limits).
- DEX `035`–`041` parser, verifier, and per-PC `ref_mask` generator.
- Managed object/array/class/vtable/IMT memory layout in page-aligned VM Heap Arenas.
- 2-Tier Execution Engine: Tier-0 register-threaded interpreter + superinstructions + inline caches, Tier-1 install-time AOT cache for `framework.dex`/`core-oj.dex`, Tier-2 content-addressed hot-method native cache.
- Dual-Mode GC & Threading: Mode A deterministic cooperative scheduler (`std.tasks.Tasks.Deterministic`) + `<1 ms` CoW heap snapshot/rewind; one-way auto-escalation to Mode B (OS threads + Safepoint STW GC + `JNIEnv` `HandleTable`).

## Strict Boundaries
- **Zero `std.Unsafe`** and **zero `allow_ffi: true`** — delegates executable page allocation and page-protection flips solely through typed traits supplied by [`packages/ffi-external`](../ffi-external/README.md).
- Must never import `aosp-bridge`, `mcp-adb`, or `gui-shell`.
