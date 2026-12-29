# `packages/gui-shell`

- **Specification:** [docs/SPEC-AOSP-GRAPHICS.md](../../docs/SPEC-AOSP-GRAPHICS.md)
- **ADR:** [ADR-0004](../../docs/adr/0004-unified-offscreen-lazy-render-and-live-attach-gui.md)
- **Target Phase:** Phase 2 (Native `pkg/ui` window + live attach/detach), Phase 3 (`bloodsim serve` browser preview)

## Responsibilities
- Native GPU desktop shell built on Blood's `pkg/ui` (macOS, Linux, Windows — zero Electron, zero JVM).
- Connects to any running `bloodsim-core` session over Unix Domain Socket / Windows Named Pipe and maps the Shared-Memory Triple-Buffer Ring (`<100 ms` attach, zero VM restart).
- Controls & observability:
  - Device resize, rotation, and foldable posture switching.
  - Live dark/light theme, locale, and font scale toggles.
  - Toggleable layout bounds & semantics node inspector.
  - AI Agent action overlays (virtual cursor, tap ripple, swipe trail, highlighted target box, last MCP command toast).
  - Human-in-the-loop **Pause / Resume**, **Take Over / Hand Back** (`InputArbiter`), and **Checkpoint Rewind Scrubber**.
- Optional `bloodsim serve` mode reading the same Shm Ring to stream WebSocket frames to remote browsers (binds `127.0.0.1` by default with optional ephemeral token).
