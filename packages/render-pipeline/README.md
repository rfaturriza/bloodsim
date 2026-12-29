# `packages/render-pipeline`

- **Specification:** [docs/SPEC-AOSP-GRAPHICS.md](../../docs/SPEC-AOSP-GRAPHICS.md)
- **ADR:** [ADR-0004](../../docs/adr/0004-unified-offscreen-lazy-render-and-live-attach-gui.md)
- **Target Phase:** Phase 2 (DisplayList + Skia Lazy Render), Phase 4 (ExternalLayer Compositor for Flutter EGL/GLESv2 + Headless/Host WebView)

## Responsibilities
- Canonical `DisplayList` recorder & CPU-backed `Bitmap` store enabling instant rehydration.
- 3-state Lazy Pixel Render state machine:
  1. `SemanticOnly` (headless default — zero Skia/compositor calls, zero GPU context).
  2. `OnDemandScreenshot` (one-shot PNG render with external layer compositing).
  3. `LiveAttached` (60/120 fps compositing into the Shared-Memory Triple-Buffer Ring).
- Z-ordered alpha-blended `ExternalLayer` compositor (`compositor.blood`) with checkpoint/rewind snapshots coordinating **Skia C-API** (2D/text), **EGL/GLESv2** (Flutter / Mesa `llvmpipe` / ANGLE / SwiftShader), and **WebView** (`blood-dom-headless` or optional host `webview-c` pixel layer).

## Strict Boundaries
- Never imports `std.Unsafe` or external C libraries directly; invokes prebuilt `skia-c`, EGL/GLESv2, `angle-c`, `swiftshader`, and `webview-c` only through typed wrappers exposed by [`packages/ffi-external`](../ffi-external/README.md).
