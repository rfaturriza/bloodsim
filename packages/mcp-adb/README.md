# `packages/mcp-adb`

- **Specification:** [docs/SPEC-MCP-ADB.md](../../docs/SPEC-MCP-ADB.md)
- **ADR:** [ADR-0004](../../docs/adr/0004-unified-offscreen-lazy-render-and-live-attach-gui.md)
- **Target Phase:** Phase 2 (MCP, UI Tree, Input Arbiter, `.simrec`), Phase 3 (`adb` wire bridge & `AndroidJUnitRunner`)

## Responsibilities
- Native MCP JSON-RPC 2.0 server over `stdio`, Unix Domain Socket, and Windows Named Pipe.
- Unified Semantics Tree builder merging Android Views, Jetpack Compose `SemanticsNode`, and WebView DOM accessibility subtrees into stable `node_id` JSON.
- `SessionController` & `InputArbiter` finite-state machine (`AgentOwned` / `HumanPaused` / `HumanTakeover`), publishing overlay events to the Shm Overlay Ring.
- Deterministic `.simrec` flight recorder export & offline replay driver.
- Phase 3 wire-compatible `adb` daemon subset (`install`, `sync`, `shell:am instrument`, `logcat`, `input`, `screencap`, `forward`) for `gradle connectedAndroidTest`.

## Strict Boundaries
- Mandatory use of **`std.SecureMap`** (SipHash) for all untrusted JSON-RPC, HAR, and ADB payloads — never `std.Map`.
- Zero `std.Unsafe` and zero `allow_ffi: true`.
