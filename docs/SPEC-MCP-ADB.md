# Specification: MCP Server, Semantics Tree, Input Arbiter & ADB Bridge

**Modules:** `packages/mcp-adb`, `packages/gui-shell`  
**Related ADRs:** [ADR-0002](adr/0002-dual-mode-threading-gc-and-cow-snapshots.md), [ADR-0004](adr/0004-unified-offscreen-lazy-render-and-live-attach-gui.md)

---

## 1. MCP-First Control Plane

`bloodsim` exposes a native **Model Context Protocol (MCP) JSON-RPC 2.0** server over:
- `stdio` (default for `bloodsim run app.apk --headless --mcp`),
- Unix Domain Socket (macOS/Linux multi-client attach),
- Windows Named Pipe (Windows multi-client attach).

All incoming JSON payloads are parsed into `std.SecureMap` with strict size/depth bounds.

### 1.1 Complete Tool Surface

| Tool Name | Purpose | Mutates State? | Allowed When `HumanTakeover`? |
| :--- | :--- | :--- | :--- |
| `session_launch` | Launch APK session (`headless` or `window`, device profile, seed, net mode) | Yes | N/A |
| `session_status` | Return VM mode (`ModeA`/`ModeB`), render state, lease state, uptime, RSS | No | Yes |
| `compat_check` | Inspect APK ABIs, page alignment, missing Bionic imports | No | Yes |
| `ui_tree` | Fetch unified Android Views + Jetpack Compose + WebView DOM semantics tree | No | Yes |
| `tap` | Inject tap at `(x, y)` or directly on `node_id` | Yes | Blocked (`paused_by_human`) |
| `swipe` | Inject drag/swipe gesture across waypoints & duration (virtual ms) | Yes | Blocked |
| `type_text` | Enter UTF-8 text into focused or targeted `node_id` | Yes | Blocked |
| `press_key` | Send Android keycode (`BACK`, `HOME`, `ENTER`, `DPAD_*`, etc.) | Yes | Blocked |
| `advance_clock` | Advance `VirtualClock` by `ms` and drain due timers/frames (Mode A) | Yes | Blocked |
| `wait_idle` | Pump `Looper`/`Choreographer`/Compose recomposition up to `timeout_ms` | Yes | Blocked |
| `checkpoint_create` | Take `<1 ms` Mode A CoW snapshot (VM heap + `MemFs` + `bsqlite` + clock) | Yes | Yes (read-equivalent snapshot) |
| `checkpoint_rewind` | Roll back session state to an existing `checkpoint_id` | Yes | Blocked |
| `checkpoint_list` | List checkpoint DAG with IDs, labels, timestamps, dirty-page sizes | No | Yes |
| `screenshot` | Promote temporarily to `OnDemandScreenshot` and return PNG/WebP base64 | No | Yes |
| `network_mode` | Switch `live`, `offline`, `record_har`, `replay_har`, or inject latency/loss | Yes | Yes |
| `config_set` | Live-update dark mode, locale, font scale, rotation, foldable posture | Yes | Yes |
| `recording_export` | Write deterministic `.simrec` flight-recorder bundle | No | Yes |

### 1.2 Representative JSON Schemas & Examples

**`checkpoint_create` Request / Response:**
```json
{
  "jsonrpc": "2.0",
  "id": 42,
  "method": "tools/call",
  "params": {
    "name": "checkpoint_create",
    "arguments": { "label": "before_checkout" }
  }
}
```
```json
{
  "jsonrpc": "2.0",
  "id": 42,
  "result": {
    "checkpoint_id": "cp_0007",
    "parent_id": "cp_0006",
    "label": "before_checkout",
    "uptime_ms": 1420,
    "snapshot_cost_us": 380,
    "dirty_pages_kb": 0,
    "vm_mode": "ModeA_Deterministic"
  }
}
```

**`tap` Response When Blocked by Human Takeover:**
```json
{
  "jsonrpc": "2.0",
  "id": 43,
  "result": {
    "status": "paused_by_human",
    "input_lease": "HumanTakeover",
    "message": "A human observer currently controls this session. Retry or wait for lease_changed notification."
  }
}
```

**`checkpoint_rewind` in Mode B Error:**
```json
{
  "jsonrpc": "2.0",
  "id": 44,
  "error": {
    "code": -32010,
    "message": "unsupported_in_mode_b: native .so called pthread_create; CoW VM-heap checkpoints are disabled for this session."
  }
}
```

---

## 2. Unified Semantic UI Tree Schema (`ui_tree`)

`ui_tree` merges Android `View` accessibility nodes, Jetpack Compose `SemanticsNode` trees, and embedded WebView DOM accessibility subtrees into a single deterministic JSON format:

```json
{
  "revision": 18,
  "uptime_ms": 1420,
  "display": { "width_px": 1080, "height_px": 2400, "density": 2.75, "orientation": "portrait" },
  "config": { "theme": "dark", "locale": "en-US", "font_scale": 1.0, "posture": "flat" },
  "windows": [
    {
      "window_id": 1,
      "type": "activity",
      "package": "com.example.shop",
      "activity": ".CheckoutActivity",
      "focused": true,
      "root": {
        "node_id": "n_104",
        "source": "compose",
        "role": "button",
        "text": "Pay Now",
        "content_desc": null,
        "test_tag": "btn_pay_now",
        "bounds_px": [64, 2100, 1016, 2244],
        "enabled": true,
        "clickable": true,
        "focused": false,
        "checked": null,
        "children": []
      }
    }
  ]
}
```

- Every node receives a stable `node_id` valid until the next tree revision so agents can call `tap({ "node_id": "n_104" })` instead of brittle pixel coordinates.
- When `LiveAttached`, `packages/gui-shell` draws the bounding box of the last `node_id` targeted by an agent directly inside the Shm Overlay Ring.

---

## 3. Input Arbiter State Machine

```text
                +------------------+
    launch ---> |    AgentOwned    | <----------------------------+
                +--------+---------+                              |
                  |              |                                |
     human Pause  |              |  human Take Over               |  human Hand Back /
                  v              v                                |  Resume Agent
         +-------------+   +---------------+                      |
         | HumanPaused |<->| HumanTakeover | ---------------------+
         +-------------+   +---------------+
```

- **State Atomicity:** Transitions execute atomically inside the `SessionController` and mirror immediately into the Shm Header `input_lease` word.
- **`AgentOwned`:** MCP mutating tools execute and stream agent cursor/ripple/node-highlight overlays to any attached GUI viewer. Viewer pointer/key inputs are ignored (or prompt the user to click Take Over).
- **`HumanPaused`:** Scheduler freezes; human can inspect layout bounds, export `.simrec`, or scrub Mode A checkpoints. Both MCP actions and direct app clicks pause.
- **`HumanTakeover`:** Human directly clicks/types/scrolls in the live window (e.g., signing in via OAuth or debugging a gesture). MCP reads (`ui_tree`, `screenshot`, `session_status`) remain allowed; MCP mutating actions return `paused_by_human`. Returning to `AgentOwned` bumps `ui_tree.revision` and broadcasts a `notifications/bloodsim/lease_changed` event.

---

## 4. Deterministic Flight Recording (`.simrec`)

Every Mode A session optionally maintains a lightweight in-memory ring buffer exportable to `.simrec`:
- **Header:** APK SHA-256, pinned AOSP manifest ID, `bloodsim` version, initial device config, `--seed`.
- **Event Log:** Timestamped (`VirtualClock` ns) stream of MCP/human inputs, `advance_clock` steps, `config_set` events, checkpoint IDs, SQLite write summaries (`pkg/bsqlite`), and logcat entries.
- **Embedded Assets:** Compressed HAR network responses + optional keyframe PNG thumbnails.
- **Offline Replay:** `bloodsim replay bug.simrec` reproduces the exact UI state sequence identically on macOS, Linux, or Windows with zero network access.

---

## 5. `adb` Wire-Protocol & Gradle CI Bridge (Phase 3)

To serve as a drop-in replacement for Android Emulator and `aglose/apksim` in existing CI pipelines, `packages/mcp-adb` implements the host/daemon subset of the **`adb` wire protocol**:
- Exposes a local TCP listener advertised to standard `adb` / `ANDROID_SERIAL=bloodsim:<port>` clients.
- Supported commands:
  - `host:version`, `host:devices`, `host:transport`, `get-state`
  - `sync:` (`push`, `pull`, `stat` mapped to sandboxed `SimFs` paths)
  - `install` / `uninstall` (registers APK / test APK in-process)
  - `shell:am instrument ...` (runs **`AndroidJUnitRunner`**, streaming `INSTRUMENTATION_STATUS` / `INSTRUMENTATION_RESULT` lines for `gradle connectedAndroidTest`, Espresso, Compose UI Test, and UiAutomator)
  - `shell:logcat` (streams Blood structured log ring)
  - `shell:input tap/swipe/text/keyevent` & `shell:screencap -p`
  - `forward:` (required for Flutter debug VM service hot reload in Phase 4)
  - Optional JDWP subset hook in Phase 3 for stepping through Kotlin/Java failures in Android Studio.
