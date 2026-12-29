# `packages/` — Workspace Module Index

> **Phase 0 Notice:** No `.blood` source files are committed inside `packages/*` until Phase 0 Go/No-Go gates pass in [docs/PLAN.md](../docs/PLAN.md). Each folder currently specifies the module's ownership boundary, dependencies, allowed Blood capabilities, and target phase.

| Package | Role | Allowed `deps` | Blood `caps` / FFI Policy | First Active Phase |
| :--- | :--- | :--- | :--- | :--- |
| [`vm-core`](vm-core/README.md) | Zero-JVM `blood-art` DEX VM, 2-tier engine, Dual-Mode GC & CoW snapshots | `ffi-external` (exec-mem & page-protect traits only) | `caps: []` (no FS/Net/Clock) | Phase 1 |
| [`aosp-bridge`](aosp-bridge/README.md) | Pinned API 36/37 AOSP JNI registry, ARSC, System Server, `bsqlite`, `MemFs`/`MockNet` | `vm-core`, `render-pipeline`, `elf-abi` | `needs { SimFs, SimNet, SimClock, SimSql, SimTasks }` | Phase 1 |
| [`render-pipeline`](render-pipeline/README.md) | DisplayList, 3-state Lazy Pixel Render, Skia C-API, ANGLE/SwiftShader, WebView host | `ffi-external` | Pure + delegated FFI traits | Phase 2 |
| [`elf-abi`](elf-abi/README.md) | ELF64 loader, Bionic shims, Pure-Blood ABI trampolines & `%fs:`/`tpidr_el0` rewriters | `ffi-external` | Pure + delegated exec-mem traits | Phase 3 (Linux/macOS), Phase 4 (Windows) |
| [`mcp-adb`](mcp-adb/README.md) | MCP JSON-RPC 2.0 server, UI tree schema, `InputArbiter`, `.simrec`, `adb` wire bridge | `aosp-bridge` (trait interface) | `needs { Ipc, SimClock }` (`std.SecureMap` mandatory) | Phase 2 (MCP), Phase 3 (`adb`) |
| [`gui-shell`](gui-shell/README.md) | Blood `pkg/ui` native desktop shell (live attach/detach, overlays, scrubber) & `serve` | `ffi-external` (Shm only), `mcp-adb` (IPC client) | `pkg/ui`, `pkg/http` (`serve`) | Phase 2 (`serve` Phase 3) |
| [`cli`](cli/README.md) | `bloodsim` entrypoint (`setup`, `compat`, `run`, `attach`, `serve`, `mcp`, `test`, `replay`) | All core packages | Root `provide { ... }` wiring | Phase 1 |
| [`ffi-external`](ffi-external/README.md) | **ONLY** package allowed `allow_ffi: true` and `std.Unsafe` | None | `allow_ffi: true`, `needs { std.Unsafe }` | Phase 0 |

See [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) for the strict downward DAG rules.
