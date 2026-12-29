# `packages/cli`

- **Specifications:** [docs/PRD.md](../../docs/PRD.md), [docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md), [docs/SPEC-MCP-ADB.md](../../docs/SPEC-MCP-ADB.md)
- **Target Phase:** Phase 1 (basic `setup`/`run`/`replay`), Phase 2 (`attach`/`mcp`), Phase 3 (`compat`/`test`/`serve`)

## Responsibilities
Unified `bloodsim` binary entrypoint wiring root Blood `provide { ... }` capability layers:
- `bloodsim setup [--offline <tarball>]` — Fail-closed SHA-256 + Ed25519 download of pinned AOSP API 36/37 DEX archives and prebuilt C-API wrappers; runs Tier-1 `framework.dex` AOT precompilation (Phase 2).
- `bloodsim compat <apk> [--json]` — Pre-flight native `.so` ABI, alignment, and Bionic symbol audit.
- `bloodsim run <apk> [--headless | --window] [--mcp] [--net ...] [--seed N]` — Launch `bloodsim-core` session.
- `bloodsim attach <session-id>` — Open live Blood `pkg/ui` window attached to a running headless session.
- `bloodsim serve <apk|session-id> [--port 8080]` — Launch optional browser preview server.
- `bloodsim mcp` — Expose stdio MCP server endpoint.
- `bloodsim test --app <apk> --test-apk <test.apk> [--parallel auto]` — Parallel CI runner with `<1 ms` Mode A CoW state reset.
- `bloodsim replay <file.simrec>` — Deterministic offline flight-recording replay.
