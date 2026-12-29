---
name: Phase Task
about: Propose or track a scoped task tied to an active phase in docs/PLAN.md
title: "[Phase X] "
labels: enhancement
---

## Phase & Gate Mapping
- **Phase:** (e.g., Phase 0, Phase 1, Phase 2)
- **Target Package:** (`vm-core` / `aosp-bridge` / `render-pipeline` / `elf-abi` / `mcp-adb` / `gui-shell` / `cli` / `ffi-external`)
- **Related Spec / ADR:**

## Scope
Clear description of what is in scope and explicitly out of scope.

## Acceptance Criteria & Benchmark Gate
- [ ] Meets spec contract and updates `docs/` if behavior changed.
- [ ] Zero `std.Unsafe` / `allow_ffi: true` outside `packages/ffi-external`.
- [ ] Conformance fixture verified against API 36/37 Android Emulator (Phase 1+).
- [ ] Interleaved startup/RSS benchmark within phase budget (Phase 1+).
