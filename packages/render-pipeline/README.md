# `packages/render-pipeline`

- **Specification:** [docs/SPEC-AOSP-GRAPHICS.md](../../docs/SPEC-AOSP-GRAPHICS.md)
- **ADR:** [ADR-0004](../../docs/adr/0004-unified-offscreen-lazy-render-and-live-attach-gui.md)
- **Target Phase:** Phase 2 (DisplayList + Skia Lazy Render), Phase 4 (Flutter ANGLE/SwiftShader + Host WebView)

## Responsibilities
- Canonical `DisplayList` recorder & CPU-backed `Bitmap` store enabling instant rehydration.
- 3-state Lazy Pixel Render state machine:
  1. `SemanticOnly` (headless default — zero Skia calls, zero GPU context).
  2. `OnDemandScreenshot` (one-shot Skia PNG/WebP render).
  3. `LiveAttached` (60/120 fps compositing into the Shared-Memory Triple-Buffer Ring).
- Offscreen compositing coordination for **Skia C-API** (2D/text), **ANGLE + SwiftShader** (Flutter GLES/Impeller), and **Host WebView** (`WKWebView` / `WebKitGTK` / `WebView2` DOM + pixel layer).

## Strict Boundaries
- Never imports `std.Unsafe` or external C libraries directly; invokes prebuilt `skia-c`, `angle-c`, `swiftshader`, and `webview-c` only through typed wrappers exposed by [`packages/ffi-external`](../ffi-external/README.md).
