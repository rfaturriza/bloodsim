# Post-v1.0.0 Engineering Roadmap: Tier 2 & Tier 3 Open-Source Reuse Plan

This document defines the concrete engineering plan to close the remaining **Tier 2** and **Tier 3** functional boundaries documented in [TESTING-LIMITATIONS.md](TESTING-LIMITATIONS.md) without reinventing mature subsystems from scratch and while preserving **[ADR-0005](adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md)** (zero local `.c`/`.cpp`/`.s`/`.so` files committed in this repository; `std.Unsafe` and `extern service` isolated strictly to `packages/ffi-external/`).

## 1. Core Reuse Architecture (ADR-0005 Compliant)

Every capability below follows one of three integration tracks already proven in `bloodsim`:

1. **Compact Algorithm Port to Pure Blood (`packages/render-pipeline/`, `packages/aosp-bridge/`)** — Keeps headless CI and AI agent runs single-binary and pixel-deterministic with zero mandatory external dependencies.
2. **Runtime Dynamic Loading via `dlopen` / `LoadLibraryA` + `@indirect` (`packages/ffi-external/`)** — Reuses prebuilt permissive-licensed C-API engines installed on the host or downloaded on demand, matching the existing patterns in `packages/ffi-external/c_rasterizer.blood`, `gles_backend.blood`, `exec_mem.blood`, and `webview_host.blood`.
3. **Out-of-Process Sidecar via IPC (`CDP` WebSocket or `BSIMFB01` `shm_ring.blood`)** — Delegates multi-million-line engines (Chromium/V8, cross-ABI user-mode CPU translators) to isolated child processes with zero C++ linked into `bloodsim`.

## 2. Open-Source Reuse Matrix

| Capability | Tier | Reference Open-Source Projects | License / Isolation Note | Reuse Strategy | Target Integration Points |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Custom `View.onDraw` Canvas & Compose `DrawScope`** | Tier 2 | [`gogpu/gg`](https://pkg.go.dev/github.com/gogpu/gg), [`thorvg/thorvg`](https://github.com/thorvg/thorvg), `SkiaSharp` C-API | MIT / BSD (safe for port & dynamic C-API) | Port quadratic/cubic Bezier flattening, scanline winding fill, gradients, 2D matrix, and clip stack to Pure Blood; extend existing Cairo/Skia `@indirect` bindings + optional `libthorvg` probe | `packages/render-pipeline/rasterizer.blood`, `packages/ffi-external/c_rasterizer.blood`, `packages/aosp-bridge/bridge.blood` |
| **Full React Native `libhermes.so` + JSI / Fabric** | Tier 2 | [`facebook/hermes`](https://github.com/facebook/hermes), [`formatjs/hermes`](https://github.com/formatjs/hermes), `libhybris` | MIT / Apache-2.0 (prebuilt `.so` from APK + shim table) | Boot APK's `libhermes.so` through existing ELF64 loader; expand Bionic/C++ symbol shims; map JSI/Fabric mutations to `ViewNode` while retaining Pure-Blood HBC VM as fast-path fallback | `packages/ffi-external/exec_mem.blood`, `packages/aosp-bridge/hbc_vm.blood` |
| **Flutter PlatformViews & Optional Vulkan/Impeller** | Tier 2 | `flutter/engine` Embedder API, **Google SwiftShader** / **Mesa Lavapipe** | BSD-3 / Apache-2.0 / MIT | Route `flutter/platform_views` `MethodChannel` (`create`/`resize`/`dispose`/`touch`) into `ExternalLayer` compositing; add opt-in `BLOODSIM_VK_DRIVER=swiftshader` probe while keeping software rasterizer default for deterministic CI | `packages/render-pipeline/compositor.blood`, `packages/ffi-external/gles_backend.blood`, `packages/aosp-bridge/bridge.blood` |
| **OS FileDrop in Desktop GUI (`bloodsim gui`)** | Tier 2 | Cocoa `NSDraggingDestination`, Win32 `WM_DROPFILES`, X11 `XdndDrop` | Native OS APIs via Blood `pkg/ui` | Ship immediate `LoadApk` (`Cmd/Ctrl+O` native picker + `Cmd/Ctrl+V` path paste) in `desktop_window.blood`; upstream `FileDrop` event support to Blood `pkg/ui` | `packages/gui-shell/desktop_window.blood` |
| **Headless WebView Full JS / SPA** | Tier 3 | [`lightpanda-io/browser`](https://github.com/lightpanda-io/browser), host Chrome / Chromium / Edge (CDP) | Out-of-process CDP over localhost WebSocket | Pure-Blood WebSocket + CDP client (`Page.navigate`, `Page.captureScreenshot`, `Runtime.evaluate`, `Input.dispatchMouseEvent`) talking to host Chrome `--headless=new` or Lightpanda sidecar; falls back cleanly to `blood-dom-headless` and `webview_host.blood` | `packages/aosp-bridge/bridge.blood`, `packages/ffi-external/webview_host.blood` |
| **Cross-ABI `.so` Execution (`arm64-v8a` ↔ `x86_64`)** | Tier 3 | `qemu-aarch64-static`, [`ptitSeb/box64`](https://github.com/ptitseb/box64), [`FEX-Emu/FEX`](https://github.com/FEX-Emu/FEX), Rosetta 2, [`unicorn-engine/unicorn`](https://github.com/unicorn-engine/unicorn) | Process isolation for QEMU/Box64/FEX; Unicorn is **GPL-2.0** (runtime `dlopen` plugin only, never static link) | Spawn a guest-ABI `bloodsim` worker under `qemu-aarch64` / Box64 / FEX / Rosetta reusing `exec_mem.blood` unchanged and streaming RGBA frames + input over `BSIMFB01` `shm_ring.blood`; optional `dlopen` Unicorn plugin for isolated single JNI calls | `packages/ffi-external/shm_ring.blood`, `packages/ffi-external/exec_mem.blood` |

## 3. Phased Execution Plan

### Phase 1 — High-ROI Sidecars & Interop (`v1.1-alpha`)
- **Headless WebView via CDP Sidecar:**
  - Implement a minimal Pure-Blood WebSocket + CDP client inside `packages/aosp-bridge/`.
  - Auto-discover `google-chrome`, `chromium`, `msedge`, or `lightpanda` when `bloodsim test` / `--mcp` runs a WebView APK with SPA scripts; bridge `@JavascriptInterface` via `Runtime.addBinding` and capture frames via `Page.captureScreenshot`.
  - Keep `blood-dom-headless` as zero-dependency fallback when no browser binary is present.
- **Flutter PlatformViews:**
  - Handle `flutter/platform_views` channel messages (`create`, `resize`, `dispose`, `touch`) in `packages/aosp-bridge/`.
  - Composite Android/WebView child nodes into `packages/render-pipeline/compositor.blood` via existing `ExternalLayer` z-order, alpha, and `<1 ms` CoW rewind support.
  - Expose opt-in Vulkan software driver probing (`BLOODSIM_VK_DRIVER=swiftshader`) in `packages/ffi-external/gles_backend.blood` without changing the pixel-deterministic default.
- **Desktop GUI Quick-Load (`bloodsim gui`):**
  - Add `ShellMsg.LoadApk` (`Cmd/Ctrl+O` native file dialog + `Cmd/Ctrl+V` `.apk` path paste) in `packages/gui-shell/desktop_window.blood`, followed by native `FileDrop` wiring once Blood `pkg/ui` exposes OS drop events.
- **Verification Gate:** New E2E cases in `scripts/real-apk-e2e-verify.py` covering a WebView SPA under headless CDP and a Flutter PlatformView composite layer.

### Phase 2 — Full 2D Vector Graphics: `Canvas.onDraw` & Compose `DrawScope` (`v1.1`)
- **Pure-Blood Deterministic Rasterizer (`packages/render-pipeline/rasterizer.blood`):**
  - Port `gogpu/gg`-style forward-differenced quadratic/cubic Bezier edge flattening, even-odd and non-zero winding scanline fill, linear/radial gradient shaders, 2D affine transform stack (`translate`/`scale`/`rotate`), and clip stack (`save`/`clipRect`/`clipPath`/`restore`).
  - Wire `android.graphics.Canvas`, `android.graphics.Path`, `LinearGradient`/`RadialGradient`, and Compose `DrawScope` (`drawPath`, `drawArc`, `drawRoundRect`, `Brush.linearGradient`) in `packages/aosp-bridge/bridge.blood`.
- **Optional External C-API Acceleration (`packages/ffi-external/c_rasterizer.blood`):**
  - Extend existing `@indirect` Cairo and `libSkiaSharp` bindings to path/gradient/clip operations and add an optional `libthorvg` (`thorvg/thorvg`) probe for SVG/Lottie playback.
- **Verification Gate:** Pixel-hash determinism tests across 3 OSes in `render_tests.blood` plus a custom `View.onDraw` + Compose `Canvas` APK test.

### Phase 3 — Full React Native `libhermes.so` + JSI / Fabric (`v1.2`)
- **Native `libhermes.so` Boot (`packages/ffi-external/exec_mem.blood`):**
  - Expand the Bionic / `libc++_shared` / `pthread` / ICU symbol shim table using `facebook/hermes` Android export lists and `libhybris` compatibility patterns.
  - Expose a thin JSI host bridge (`evaluateJavaScript`, `createHostFunction`, `createHostObject`) to `packages/aosp-bridge/`.
- **Fabric ShadowTree & TurboModules:**
  - Map Fabric tree mutations (`commit`, `mount`, `measureText`) onto BloodSim `ViewNode`s while preserving the Pure-Blood `hbc_vm.blood` evaluator as the zero-native fallback when host/APK ABIs do not match.
- **Verification Gate:** Boot a real React Native APK using native `libhermes.so` + JSI host callbacks with `0` unresolved ELF symbols in `elf-verify`.

### Phase 4 — Cross-ABI `.so` Execution (`v1.2+`)
- **Guest-ABI Worker over `shm_ring.blood`:**
  - When an APK ships only non-host ABIs (e.g., `arm64-v8a` on Linux `x86_64`, or `x86_64` on `arm64`), spawn a matching guest-ABI `bloodsim` worker under `qemu-aarch64-static`, `box64`, `FEX`, or Rosetta 2.
  - Reuse `packages/ffi-external/exec_mem.blood` unchanged inside the worker and stream `BSIMFB01` RGBA frames + input events back to the host session via `packages/ffi-external/shm_ring.blood`.
- **Optional `libunicorn` Plugin (`dlopen` only):**
  - Provide an opt-in runtime `dlopen` hook for `libunicorn` (strictly isolated as an optional host library due to GPL-2.0 licensing) for single-function JNI `.so` invocation without spawning a worker process.
- **Verification Gate:** Run an `arm64-v8a`-only native APK on `linux-x86_64` CI with `qemu-aarch64-static` and verify identical `ui_tree` + screenshot output.

## 4. Sequencing Relative to `v1.0.0`

`v1.0.0` remains gated solely on **Blocker #3** (live Homebrew tap and Scoop bucket smoke verification in [TESTING-LIMITATIONS.md](TESTING-LIMITATIONS.md)). Once `v1.0.0` is tagged, Phase 1 opens the `v1.1` cycle.
