# AGENTS.md — AI Coding Agent Handbook for `bloodsim`

This repository is engineered to be built and maintained collaboratively by **1–3 human engineers and intensive AI coding agents** (Antigravity, OpenCode, Claude Code, etc.). Read this file and [docs/PLAN.md](docs/PLAN.md) before modifying any file.

---

## 1. Authoritative Reading Order

Before starting work on any task, read the minimum relevant documents:
1. [docs/PLAN.md](docs/PLAN.md) — Current active phase, WBS tasks, and Go/No-Go gates.
2. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Module boundaries, dependency DAG, and capability rules.
3. Relevant subsystem spec:
   - DEX VM, GC, JIT/AOT, CoW snapshots → [docs/SPEC-VM.md](docs/SPEC-VM.md)
   - AOSP JNI, `bsqlite`, Lazy Render, Skia/ANGLE, `pkg/ui`, WebView → [docs/SPEC-AOSP-GRAPHICS.md](docs/SPEC-AOSP-GRAPHICS.md)
   - ELF64 loader, Bionic shims, macOS W^X, Windows SysV↔MS64 & `%fs:` TLS → [docs/SPEC-CROSSPLATFORM-ABI.md](docs/SPEC-CROSSPLATFORM-ABI.md)
   - MCP JSON-RPC tools, Semantics Tree, Input Arbiter, `.simrec`, `adb` → [docs/SPEC-MCP-ADB.md](docs/SPEC-MCP-ADB.md)
4. Relevant ADRs in [docs/adr/README.md](docs/adr/README.md) — especially [ADR-0005](docs/adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md).

---

## 2. Non-Negotiable Architectural Invariants

1. **Zero-JVM Rule ([ADR-0001](docs/adr/0001-zero-jvm-blood-dex-vm.md)):** Never add OpenJDK, HotSpot, Robolectric JAR execution on a JVM, or Docker/WSL wrappers as runtime dependencies. All DEX execution lives in `packages/vm-core`.
2. **Strict Capability & FFI Confinement ([ADR-0005](docs/adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md)):**
   - **Zero `std.Unsafe`** and **zero `allow_ffi: true`** outside `packages/ffi-external`.
   - Every core package (`vm-core`, `aosp-bridge`, `render-pipeline`, `mcp-adb`) MUST route filesystem, network, clock, and task scheduling through Blood `needs { ... }` / `provide { ... }` services so Mode A determinism and `<1 ms` snapshots are guaranteed by construction.
   - **No local `.c`/`.S` source files** are permitted unless [ADR-0005](docs/adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md) is formally amended after a documented Phase 0 failure.
3. **No Speculative Code Ahead of Phase Gates:**
   - While in Phase 0 (current), do **not** commit untested `.blood` source stubs across `packages/*`. Phase 0 validates the pinned `anomalyco/blood` toolchain first; module implementations begin only after Phase 0 Go/No-Go passes.
4. **Dual-Mode Integrity ([ADR-0002](docs/adr/0002-dual-mode-threading-gc-and-cow-snapshots.md)):**
   - Mode A (Deterministic Cooperative + CoW Snapshot) is always the default.
   - Escalation to Mode B (OS threads + Safepoint STW GC) is strictly one-way upon native `.so` `pthread_create`. Never silently degrade Mode A determinism for pure-DEX workloads.
5. **Lazy Pixel Render & Live-Attach Invariant ([ADR-0004](docs/adr/0004-unified-offscreen-lazy-render-and-live-attach-gui.md)):**
   - Headless sessions start in `SemanticOnly` (zero Skia rasterization).
   - Promoting `SemanticOnly` → `LiveAttached` via `bloodsim attach` MUST work live without restarting the VM.
   - All human vs. agent input MUST pass through the `InputArbiter` state machine (`AgentOwned` / `HumanPaused` / `HumanTakeover`).
6. **Pinned AOSP & Fail-Closed Artifact Setup ([ADR-0006](docs/adr/0006-pinned-android-api-and-first-run-artifact-setup.md)):**
   - Never check AOSP binaries, Skia libraries, or APK blobs into Git. All external artifacts are fetched via `bloodsim setup` with mandatory SHA-256 verification.

---

## 3. Working with `anomalyco/blood` (Pre-Alpha Hygiene)

- **Pin Compiler Versions:** Always pin the exact `blood` release version and checksum. Expect breaking language/stdlib changes every few days in `0.0.x`.
- **No Upstream PR Assumption:** `anomalyco/blood` does not accept external PRs. If a compiler bug or missing feature blocks a task, document a minimal reproducer in [docs/RISK-REGISTER.md](docs/RISK-REGISTER.md), file an upstream GitHub issue, and evaluate workarounds strictly within ADR-0005 rules.
- **Fast Verification Loop:** Prefer `blood check` (~0.2 s incremental) and targeted `blood test` during inner loops; reserve full release builds/links (which can take ~9–10 s incrementally) for pre-commit verification.
- **Crypto/Map Safety:** Because Blood's `std.Map` uses unseeded deterministic hashing (`swar_mix`), always use `std.SecureMap` for untrusted HTTP/JSON/ADB/APK inputs and never rely on Blood's unaudited `pkg/tls` for security-critical verification without explicit caveats.

---

## 4. Verification & Documentation Sync Rules

- Every behavioral or schema change MUST update the corresponding file in `docs/` in the same commit.
- Never leave placeholder markers (pending/to-be-decided tags) or broken relative links in `docs/` or `packages/*/README.md`.
- Run the repository documentation integrity check (mirroring `.github/workflows/docs-check.yml`) before committing.
- When fixing any VM, JNI, or ABI bug (Phase 1+), add a minimal reproducible fixture and verify parity against a real Android Emulator (API 36/37) before closing the task.
