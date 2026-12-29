# ADR-0004: Unified Offscreen Framebuffer, Lazy Render & Live-Attach GUI

- **Status:** Accepted
- **Date:** 2026-12-29
- **Context:** Headless CI runs and AI coding agents frequently inspect only semantic/accessibility trees (`ui_tree`) where rasterizing 60–120 fps frames wastes CPU/GPU and RAM. Yet humans still need to **watch agents live, inspect layout bounds, scrub checkpoints, and take over manually** (e.g., OAuth screens or tricky gestures) without restarting the VM in a different mode.

## Decision

1. **Process-Decoupled Core & Shm Triple-Buffer Ring:** `bloodsim-core` always runs independently of any GUI toolkit and publishes a cache-line-aligned Shared-Memory Framebuffer Ring + Overlay Ring (Unix socket + `shm_open` on macOS/Linux; Named Pipe + `CreateFileMappingW` on Windows).
2. **3-State Lazy Pixel Render (`packages/render-pipeline`):**
   - `SemanticOnly` (headless default): Record DisplayList + retain CPU-backed `Bitmap` data; zero Skia rasterization, zero GPU context.
   - `OnDemandScreenshot`: One-shot Skia rasterization for MCP `screenshot` or visual tests, then revert to `SemanticOnly`.
   - `LiveAttached`: Real-time 60/120 fps Skia/ANGLE/WebView compositing into the Shm Ring whenever a human attaches a viewer (`--window`, `bloodsim attach <id>`, or optional `bloodsim serve` browser preview).
3. **Zero-Restart Live Attach/Detach:** Promoting `SemanticOnly` → `LiveAttached` rehydrates the latest DisplayList in `<100 ms`; closing the window drops back to `SemanticOnly` while the VM and AI agent keep running.
4. **Interactive `InputArbiter` FSM:** Explicit `AgentOwned` / `HumanPaused` / `HumanTakeover` states inside `SessionController` govern whether agent MCP mutations or human desktop clicks drive the app, paired with live agent action overlays (cursor, tap ripple, node highlight) and a checkpoint rewind scrubber inside the Blood `pkg/ui` shell.

## Alternatives Considered

- **Separate Headless vs. GUI Modes (fixed at launch):** Simpler IPC, rejected because humans cannot attach mid-session to rescue or observe a stuck AI agent.
- **Always-On Full Rasterization:** Identical rendering paths, rejected because it sacrifices headless CI speed and forces GPU/SwiftShader memory overhead onto pure-semantic runs.
- **Electron/Web-Only Viewer:** Easier UI tooling, rejected in favor of native Blood `pkg/ui` (zero Chromium overhead, `<100 ms` attach, unified single-language stack) plus optional `bloodsim serve` for remote CI.

## Consequences

- **Positive:** Maximum CI speed in headless mode AND rich human-in-the-loop observability with zero VM restarts.
- **Negative:** Requires strict bitmap/DisplayList parity tests comparing `--window` vs. `--headless` → `attach` screenshots (`R-09` in [RISK-REGISTER.md](../RISK-REGISTER.md)).
