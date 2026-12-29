# Architecture Decision Records (ADRs)

All foundational architectural choices for `bloodsim` are documented as numbered, immutable ADRs. Changes that alter any core invariant require a superseding ADR before implementation merges.

## Index

| ID | Title | Status | Summary |
| :--- | :--- | :--- | :--- |
| [ADR-0001](0001-zero-jvm-blood-dex-vm.md) | Zero-JVM 2-Tier DEX VM in Blood | Accepted | Build custom `blood-art` DEX VM instead of embedding HotSpot/ART to unlock `<50 ms` cold boot and `<35 MB` headless RAM |
| [ADR-0002](0002-dual-mode-threading-gc-and-cow-snapshots.md) | Dual-Mode Threading, GC, and CoW Snapshots | Accepted | Default to Mode A deterministic cooperative scheduler + `<1 ms` CoW heap snapshots; auto-escalate one-way to Mode B OS threads + STW GC on `pthread_create` |
| [ADR-0003](0003-hybrid-blood-aosp-jni-and-skia-ffi.md) | Hybrid Blood-First AOSP JNI Bridge and Skia FFI | Accepted | Execute real AOSP `framework.dex`, implement IO/Clock/`bsqlite`/Binder in Blood, and link Skia C-API only for pixel-accurate rendering |
| [ADR-0004](0004-unified-offscreen-lazy-render-and-live-attach-gui.md) | Unified Offscreen Framebuffer, Lazy Render & Live-Attach GUI | Accepted | Default headless runs to `SemanticOnly`; support zero-restart live `bloodsim attach` into Blood `pkg/ui` window with `InputArbiter` human takeover |
| [ADR-0005](0005-pure-blood-policy-and-phase-0-escape-hatch.md) | Pure-Blood Policy & Phase 0 Go/No-Go Escape Hatch | Accepted | No local `.c`/`.S` source files; isolate `std.Unsafe`/`allow_ffi` in `packages/ffi-external` with prebuilt external C-API wrappers and a formal Phase 0 review gate |
| [ADR-0006](0006-pinned-android-api-and-first-run-artifact-setup.md) | Pinned Single Android API Level & First-Run Artifact Setup | Accepted | Pin one current AOSP API level (API 36/37) and fetch verified artifacts via `bloodsim setup` to keep binaries `≤ 25 MB` |

## ADR Template

When proposing a new ADR (`docs/adr/NNNN-short-kebab-title.md`), include:
1. **Status** (`Proposed` / `Accepted` / `Superseded by ADR-XXXX`), **Date**, and **Context**.
2. **Decision** (concise, testable engineering rule).
3. **Alternatives Considered** (with explicit reasons rejected).
4. **Consequences** (positive outcomes, trade-offs, and mitigation links in [RISK-REGISTER.md](../RISK-REGISTER.md)).
