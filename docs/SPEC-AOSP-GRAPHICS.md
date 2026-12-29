# Specification: AOSP Bridge, Lazy Render Pipeline, GUI Shell & WebView

**Modules:** `packages/aosp-bridge`, `packages/render-pipeline`, `packages/gui-shell`, `packages/ffi-external`  
**Related ADRs:** [ADR-0003](adr/0003-hybrid-blood-aosp-jni-and-skia-ffi.md), [ADR-0004](adr/0004-unified-offscreen-lazy-render-and-live-attach-gui.md), [ADR-0006](adr/0006-pinned-android-api-and-first-run-artifact-setup.md)

---

## 1. Pinned AOSP Artifact Setup (`bloodsim setup`)

To keep the `bloodsim` binary small (`≤ 25 MB`) and free of vendored third-party blobs in Git, `bloodsim setup` downloads a **pinned manifest of Android API 36/37 artifacts** and prebuilt external C-API wrappers into `~/.cache/bloodsim/artifacts/<manifest-version>/` (or `%LOCALAPPDATA%\bloodsim\artifacts\` on Windows):

| Artifact | License | Verification | Purpose |
| :--- | :--- | :--- | :--- |
| `core-oj.dex`, `core-libart.dex`, `framework.dex`, `framework-res.apk` | Apache-2.0 | Mandatory SHA-256 + Ed25519 manifest signature | Real AOSP Java/Android framework bytecode |
| `skia-c-<os>-<arch>` (prebuilt C-API wrapper) | BSD-3-Clause | Mandatory SHA-256 | Pixel-accurate 2D Canvas, text shaping (HarfBuzz/FreeType), AGSL fallback |
| `angle-c-<os>-<arch>` (Phase 4) | BSD-3-Clause | Mandatory SHA-256 | OpenGL ES 2/3 → Metal (macOS) / Vulkan (Linux) / D3D11 (Windows) for Flutter |
| `swiftshader-<os>-<arch>` (Phase 4) | Apache-2.0 | Mandatory SHA-256 | CPU Vulkan/GLES fallback for GPU-less CI runners |
| `webview-c-<os>-<arch>` (Phase 4) | Platform / MIT | Mandatory SHA-256 | Thin C-API bridge for `WKWebView` / `WebKitGTK` / `WebView2` |
| `icu-data.dat` & bundled Roboto/Noto fonts | Unicode / Apache-2.0 | Mandatory SHA-256 | Locale formatting & deterministic text metrics |

**Fail-Closed Rules:** Checksum mismatches, zip-slip paths (`..`, absolute paths, symlinks), or oversized archives abort setup before unpacking. `bloodsim setup --offline <tarball>` supports air-gapped CI environments.

---

## 2. Hybrid Blood-First AOSP JNI Bridge

`bloodsim` runs **real AOSP Java framework classes** while implementing the underlying **native JNI methods and single-process system server** in pure Blood (`packages/aosp-bridge`):

### 2.1 System Server (Single-Process Default)
Unlike Robolectric (which records intents without running a real Activity stack or touch router), `bloodsim` implements AOSP-faithful system services in Blood:
- **`ActivityTaskManager` / Activity Stack:** Full lifecycle (`onCreate`, `onStart`, `onResume`, `onPause`, `onStop`, `onDestroy`, `onSaveInstanceState`), back stack, launch modes, task affinity, and result delivery.
- **`WindowManager` & Input Router:** Window z-ordering (Activity, Dialog, PopupWindow, IME, Toast), hit-testing, multi-touch pointer dispatch, and accessibility window visibility list.
- **`PackageManager` & `Resources` (ARSC):** Binary XML & `resources.arsc` resolver handling density (`mdpi`–`xxxhdpi`), locale, night mode, font scale, orientation, and foldable screen-size qualifiers with **live configuration-change dispatch**.
- **`ConnectivityManager`, `WifiManager`, `SensorManager`, `Camera`, `Bluetooth` (Mockable):** Safe non-zero realistic defaults (e.g., `WifiManager.getMaxSignalLevel()` returns `4`, avoiding divide-by-zero coroutine hangs) plus scriptable overrides via MCP.
- **`Looper` / `Choreographer` / Test Synchronization:**
  - `Choreographer` schedules frame ticks on `VirtualClock` in Mode A (16.67 ms / 8.33 ms for 60 / 120 Hz) and host vsync in `LiveAttached` real-time mode.
  - Infinite Compose animations (`rememberInfiniteTransition`) expose a bounded test frame policy so `wait_idle` advances deterministically without spinning forever.

### 2.2 Core JNI Subsystems Implemented in Pure Blood
| AOSP Native Class Family | Blood Backing Implementation | Mode A Snapshotable? |
| :--- | :--- | :--- |
| `libcore.io.Linux`, `java.io.*`, `java.nio.*` | `SimFs` (`MemFs` CoW radix tree or sandboxed overlay) | Yes |
| `java.net.Socket`, `SSLSocket`, `OkHttp` leaf calls | `SimNet` (`MockNet` + HAR recorder/replayer) — **R8-proof** | Yes |
| `android.os.SystemClock`, `System.nanoTime/currentTimeMillis` | `SimClock` (`VirtualClock`) | Yes |
| `android.database.sqlite.SQLiteConnection` | **`pkg/bsqlite`** (pure Blood SQLite engine, zero C FFI) | Yes |
| `android.content.res.AssetManager` | Pure-Blood ARSC & APK zip reader | Yes |
| `android.os.Binder`, `Parcel` | In-process synchronous Blood serializer | Yes |
| `android.graphics.{Canvas,Paint,Path,Bitmap,Typeface}` | `DisplayList` recorder + on-demand **Skia C-API** (`ffi-external`) | Yes (backing pixels + DL) |
| `android.util.Log` | Structured ring buffer (accessible via MCP & `adb logcat`) | Yes |

### 2.3 R8-Proof Network Record/Replay
Because R8 obfuscates libraries like OkHttp and Retrofit, `bloodsim` never hooks app-level HTTP classes. Instead, interception lives at the **`libcore.io` socket & TLS boundary**:
- Supports `--net live`, `--net offline`, `--net record=out.har`, `--net replay=in.har`, and fault/latency injection (`rtt_ms`, `jitter_ms`, `loss_pct`, `bandwidth_kbps`).
- During HAR replay/TLS inspection, a simulated TLS socket presents the recorded certificate chain so hostname checks and certificate pins pass inside test suites without modifying the APK.

---

## 3. Unified Offscreen Framebuffer & 3-State Lazy Pixel Render

All rendering backends (Skia 2D, Flutter GLES/Impeller via ANGLE/SwiftShader, and Host WebView) composite into a single logical **Offscreen Display Surface** with three explicit states:

```text
   +------------------+   MCP screenshot()   +----------------------+
   |   SemanticOnly   | -------------------> |  OnDemandScreenshot  |
   | (Headless Dflt.) | <------------------- |  (1-Shot Skia PNG)   |
   |  0 GPU / 0 Skia  |    frame returned    |  rehydrates bitmaps  |
   +--------+---------+                      +----------------------+
            |  ^
  attach    |  |  detach
  (IPC ACK) |  |  (window closed)
            v  |
   +------------------+
   |   LiveAttached   |
   | (60/120fps VSync |
   |  -> Shm Ring)    |
   +------------------+
```

1. **`SemanticOnly` (Headless Default):**
   - `Canvas` draw calls append compact vector commands to a per-frame **DisplayList** (retained only for the latest committed frame) instead of invoking Skia rasterization.
   - `Bitmap` pixel buffers stay in compact CPU memory (lazy-decoded only when inspected or needed by `LiveAttached` / `screenshot`).
   - Zero GPU context, zero ANGLE/SwiftShader initialization, zero Shm pixel writes → **maximum CI throughput and `<35 MB` RSS**.
2. **`OnDemandScreenshot`:**
   - Triggered by MCP `screenshot` or screenshot test assertions.
   - Lazily initializes the Skia CPU surface on first request, rehydrates active `Bitmap` buffers, replays the latest committed DisplayList (plus any active WebView/Flutter offscreen texture), encodes PNG/WebP bytes, and drops back to `SemanticOnly`.
3. **`LiveAttached`:**
   - Triggered dynamically when a human runs `bloodsim attach <session-id>` or launches with `--window` (or connects via `bloodsim serve`).
   - Rehydrates the current DisplayList immediately (`<100 ms` to first live frame) without restarting the VM, then composites every committed frame at 60/120 fps into the **Shm Triple-Buffer Ring** ([ARCHITECTURE.md](ARCHITECTURE.md)).
   - When the last viewer detaches, the core cleanly transitions back to `SemanticOnly`.

---

## 4. Interactive Desktop GUI Shell (`packages/gui-shell`, Blood `pkg/ui`)

Humans observe and interact with any running session through a native GPU-rendered desktop app built with Blood's `pkg/ui` (macOS, Linux, Windows — zero Electron, zero JVM):

- **Display Viewport:** Renders the Shm Framebuffer Ring at native DPR scaling up to 120 fps, translating host mouse/trackpad/keyboard events into Android `MotionEvent`/`KeyEvent` packets.
- **Device & Environment Toolbar:**
  - Live **resize**, **rotate** (portrait/landscape), and **foldable posture** switching (folded phone ↔ unfolded tablet).
  - Live **dark/light theme**, **locale** (e.g., `en-US`, `id-ID`, `ar-EG` RTL), and **font scale** toggles (dispatched as AOSP config changes without restart).
  - **Layout Bounds & Semantics Inspector:** Toggleable node bounding boxes synced with MCP `ui_tree` node IDs.
- **Agent-Aware Overlays:**
  - Translucent **AI Agent Cursor** showing last target coordinate, animated **tap ripple / swipe trail**, highlighted **UI tree target box**, and status toast displaying the most recent MCP command + latency.
- **Control Bar & Human-in-the-Loop:**
  - **Mode Indicator Badge:** `AGENT OWNED` / `PAUSED` / `HUMAN TAKEOVER`.
  - **Pause / Resume** and **Take Over / Hand Back** buttons wired to `InputArbiter`.
  - **Checkpoint Rewind Scrubber:** Timeline strip listing Mode A checkpoints (`cp_0`, `cp_1`, ...) with one-click `<1 ms` rewind and branch creation.
  - **Capture:** Instant screenshot save + `.simrec` flight-recorder export.

### Optional Browser Preview (`bloodsim serve`, Phase 3)
For headless Linux CI runners without a desktop, `bloodsim serve` reads the exact same Shm Ring (promoting the session to `LiveAttached` while a browser client is connected) and streams delta-encoded JPEG/WebP/H.264 frames + forwards pointer/key events over WebSocket using Blood's `pkg/http`. Defaults to `127.0.0.1` with optional ephemeral auth token.

---

## 5. Flutter Graphics & Offscreen Host WebView (Phase 4)

### 5.1 Flutter (`libflutter.so`)
- Exposes Android `SurfaceTexture` / `EGL` / `Vulkan` window hooks to `libflutter.so` backed by **ANGLE** (OpenGL ES 2/3 → Metal on macOS, Vulkan on Linux, D3D11 on Windows) so Flutter renders offscreen into a shared texture composited into the Unified Framebuffer.
- When no hardware GPU is present (standard CI containers), seamlessly falls back to **SwiftShader** (CPU Vulkan/GLES) configured via `BLOODSIM_GPU=auto|hardware|swiftshader`.
- Debug builds preserve Dart VM service port forwarding for Flutter hot reload.

### 5.2 Host WebView (`android.webkit.WebView`)
- Renders real modern browser engines offscreen into framebuffer layers aligned with `WebView` view bounds:
  - **macOS:** `WKWebView`
  - **Linux:** `WebKitGTK`
  - **Windows:** `WebView2`
- **Bridge Parity:** JavaScript execution (`evaluateJavascript`), `@JavascriptInterface` bidirectional JSON messaging, cookie jar sync, navigation history, touch/key forwarding, `shouldInterceptRequest` (routed through `SimNet`/HAR!), and accessibility DOM node export into the unified MCP `ui_tree`.
- **FFI Compliance:** Accessed exclusively via prebuilt C-API wrappers (`webview-c`) in `packages/ffi-external` — subject to the Phase 0 Go/No-Go gate defined in [ADR-0005](adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md).
