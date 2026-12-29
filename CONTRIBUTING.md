# Contributing to `bloodsim`

Thank you for your interest in `bloodsim`. Because this project builds a **Zero-JVM Android DEX VM, AOSP bridge, and cross-platform ELF64 runtime** in a pre-alpha systems language (`anomalyco/blood`), discipline around phase gating, conformance testing, and architectural decisions is essential.

---

## Core Engineering Principles

1. **Phase-Gated Execution:** Every pull request must map directly to the active phase in [docs/PLAN.md](docs/PLAN.md). Do not introduce speculative abstractions for Phase 3/4 features (e.g., Flutter, Windows ELF rewriter) while Phase 0 or Phase 1 gates remain open.
2. **Conformance Before Guessing:** Whenever `bloodsim` diverges from Android behavior, isolate a minimal APK/test fixture, verify expected behavior against a real Android Emulator (API 36/37) and `aglose/apksim`, and commit the fixture alongside the fix. Never guess AOSP internals without tracing.
3. **Measure, Then Keep or Drop:** Every optimization (interpreter dispatch, AOT cache, CoW page tracking, Skia display list) must be backed by interleaved wall-clock and physical memory benchmarks ([scripts/README.md](scripts/README.md)). Startup and memory regressions fail CI.
4. **Pure-Blood & Capability Discipline:** Follow [ADR-0005](docs/adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md). Normal packages must declare minimal `caps` and zero `std.Unsafe`. All external FFI symbols and unsafe memory primitives live exclusively in `packages/ffi-external`.
5. **Respect Upstream `anomalyco/blood` Reality:** `anomalyco/blood` is pre-alpha with frequent breaking changes and **does not accept outside pull requests**. Always pin exact Blood compiler releases in project metadata, keep Blood stdlib usage behind thin internal adapters, and never assume an upstream compiler PR can unblock a feature.

---

## Architecture Decision Records (ADRs)

Any change that alters a core invariant (VM memory model, execution tiering, Pure-Blood FFI policy, rendering state machine, supported Android API level, or MCP/ADB protocol contract) **must** include an ADR update or new numbered ADR in [docs/adr/](docs/adr/README.md) before code is merged.

---

## Commit & Pull Request Conventions

- Use **Conventional Commits**:
  - `feat(vm): ...`
  - `fix(aosp): ...`
  - `perf(render): ...`
  - `docs(spec): ...`
  - `chore(ci): ...`
- Keep PRs narrowly scoped to a single milestone task or bug fixture.
- Before opening a PR, verify:
  1. Documentation checks pass (`.github/workflows/docs-check.yml` — zero broken links, all ADRs indexed).
  2. Relevant specs in `docs/` are updated if behavior or schemas changed.
  3. Phase-specific unit, property, model-checking (`pkg/verify`), and conformance tests pass.
  4. For Phase 1+ PRs, startup latency and RSS memory stay within the current phase budget in [docs/PLAN.md](docs/PLAN.md).

---

## Security Boundary Reminder

`bloodsim` is a **developer and CI simulator for trusted APKs**, matching the trust model of `aglose/apksim`. While DEX and AOSP calls are strictly confined by Blood capabilities (`MemFs`, `MockNet`, `VirtualClock`), native NDK `.so` libraries loaded via FFI execute in-process with host user privileges. Do not open issues treating in-process `.so` execution as a hostile-code sandbox bypass unless scoped to an explicit future OS-sandbox milestone.

---

## License

By contributing to `bloodsim`, you agree that your contributions will be licensed under the [Apache License, Version 2.0](LICENSE).
