# ADR-0005: Pure-Blood Policy & Phase 0 Go/No-Go Escape Hatch

- **Status:** Accepted (Subject to Phase 0 Gate Review)
- **Date:** 2026-12-29
- **Context:** `bloodsim` enforces a strict **Pure-Blood architecture** to maximize Blood capability safety, single-toolchain builds, and minimal audit surface. However, `anomalyco/blood` (v0.0.25/26) is early pre-alpha, experimental on Windows `x86_64`, lacks inline assembly / custom `sysv_abi` calling-convention annotations / native COM (`WebView2`) / Obj-C (`WKWebView`) ergonomics, and **explicitly states it does not accept outside pull requests**.

## Decision

1. **Default Policy (100% Pure Blood Source Tree):**
   - **Zero local `.c`, `.cpp`, `.m`, or `.S` source files** are permitted in the `bloodsim` repository.
   - All custom `extern service` declarations, non-empty `ffi: Ffi { symbols: [...] }` lists, and `std.Unsafe` pointer operations are **strictly confined** to `packages/ffi-external`. *(First-party Blood stdlib/toolkit packages such as `pkg/ui` may propagate `Dep { source: .Blood, allow_ffi: true, allow_callbacks: [...] }` in `packages/gui-shell` and `packages/cli`, and the root CLI entry manifest carries an empty `ffi: Ffi { symbols: [] }` solely so `main()` can call `provide { std.Unsafe } { provide { ffi_external.CApiDynLib } { ... } }` as required by Blood `v0.0.26`.)*
   - Runtime ABI trampolines (macOS `arm64` variadic thunks, Windows `x86_64` System V ↔ MS x64 thunks, and `%fs:` TLS rewrite caves) are emitted dynamically by pure Blood bytes into `mmap`/`VirtualAlloc` (`RW → RX` / `MAP_JIT`) pages.
   - Third-party C/C++/COM/Obj-C engines (`skia-c`, `angle-c`, `swiftshader`, `webview-c`) are linked strictly as **prebuilt external C-API wrappers** fetched and SHA-256-verified during `bloodsim setup`.
2. **Formal Phase 0 Go/No-Go Escape Hatch:**
   - Because upstream `anomalyco/blood` does not accept external PRs, Phase 0 (Weeks 1–3) explicitly validates executable trampoline invocation, Skia C-API FFI, `pkg/ui` Shm window attach/detach, and Windows `x86_64` compiler readiness.
   - If Phase 0 demonstrates a hard compiler/FFI blocker (e.g., Windows SEH `.pdata` unwind registration, COM vtable invocation for `WebView2`, or Obj-C runtime dispatch for `WKWebView`), **contributors must NOT silently fork the 3.6M-line Blood compiler or sneak C files into random packages**. Instead, a formal amendment to this ADR must choose between:
     - **Option A:** Allowing **one strictly bounded, auditable `<500 LOC` PAL C shim** isolated exclusively under `packages/ffi-external`, OR
     - **Option B:** Deferring the blocked platform feature until an upstream `anomalyco/blood` release adds native support.

## Alternatives Considered

- **Allow Arbitrary C/C++/Obj-C Helpers From Day One:** Easiest short-term ergonomics, rejected because it fractures the build matrix and weakens the Pure-Blood engineering goal.
- **Unconditional Pure-Blood Forever (No Escape Hatch):** Purest principle, rejected as operationally brittle given Blood's pre-alpha maturity and no-PR governance.

## Consequences

- **Positive:** Preserves a clean Pure-Blood codebase and strict FFI audit boundary while guaranteeing Phase 0 cannot spiral into an unbounded compiler-fork maintenance trap.
- **Negative:** Requires upfront runtime machine-code emitter work for ABI trampolines in Phases 3–4 and disciplined Phase 0 benchmarking (`R-01`, `R-02` in [RISK-REGISTER.md](../RISK-REGISTER.md)).
