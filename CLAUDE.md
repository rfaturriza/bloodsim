# CLAUDE.md

Read [AGENTS.md](AGENTS.md) first — it is the single source of truth for all AI coding agents working on `bloodsim`.

## Quick Reference
- **Active Roadmap & Gates:** [docs/PLAN.md](docs/PLAN.md)
- **System Topology & Boundaries:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Product Requirements & KPIs:** [docs/PRD.md](docs/PRD.md)
- **Architecture Decisions:** [docs/adr/README.md](docs/adr/README.md)
- **Risk Register & Triggers:** [docs/RISK-REGISTER.md](docs/RISK-REGISTER.md)

## Six Invariants Never to Violate
1. **Zero-JVM:** No OpenJDK, HotSpot, Robolectric JVM host, or Docker/WSL fallback.
2. **Pure Blood & FFI Isolation:** `std.Unsafe` and `allow_ffi: true` exist **only** in `packages/ffi-external`; no local `.c`/`.S` source files without an ADR-0005 amendment.
3. **Deterministic by Default:** All FS, clock, network, and SQLite access goes through Blood `needs`/`provide` (`MemFs`, `VirtualClock`, `MockNet`, `pkg/bsqlite`) enabling `<1 ms` Mode A CoW heap snapshots.
4. **Lazy Pixel Render + Live Attach:** Headless runs in `SemanticOnly` until `screenshot` or live `bloodsim attach` promotes to `LiveAttached` without VM restart.
5. **Phase-Gated Code:** Do not commit speculative `.blood` files ahead of Phase 0 toolchain verification.
6. **Docs Stay Synced:** Update `docs/` and ADRs in the same commit as any design or schema change, and verify zero broken links before pushing.
