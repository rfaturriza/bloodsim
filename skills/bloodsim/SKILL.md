---
name: bloodsim
description: Run, inspect, and deterministically test Android APKs (Android XML, Jetpack Compose, Flutter, React Native, and WebView) with BloodSim via its 17-tool MCP server, <1 ms CoW checkpoint/rewind, parallel flake testing, and BloodSim Web Studio. Use whenever an AI agent or developer wants to boot an APK without QEMU/Android Emulator, inspect UI trees, automate taps/text input, explore UI branches with checkpoint rewind, reproduce bugs with .simrec traces, or launch BloodSim Studio.
---

# BloodSim — Deterministic Android Simulator for AI Agents

Use `bloodsim` to boot and test Android APKs deterministically in user-space (sub-millisecond CoW snapshots, unified Android Views + Jetpack Compose semantics `ui_tree`, parallel flake reproduction, and offline `.simrec` flight recordings) without booting QEMU/KVM.

## 1. Golden AI Agent Workflow (MCP)

When connected to `bloodsim run <app.apk> --headless --mcp`, follow this loop for maximum speed, determinism, and minimal token cost:

1. **Inspect before interacting:** Call `compat_check` (once) and `ui_tree` first. Prefer `ui_tree` over `screenshot` for navigation and assertions — `ui_tree` is exact JSON with `node_id`, `test_tag`, `role`, `text`, and `bounds_px`, and costs far fewer tokens than base64 PNGs.
2. **Checkpoint before branching or destructive actions:** Call `checkpoint_create` (Mode A CoW, `<1 ms`) before submitting forms, toggling destructive settings, or testing alternative user paths. Call `checkpoint_rewind` to jump back atomically instead of rebooting the APK.
3. **Target by `node_id` / `test_tag` first:** Pass `node_id` or `test_tag` to `tap` and `type_text` whenever available; fall back to `(x, y)` coordinates only for custom canvas regions.
4. **Never sleep in real wall-clock time:** Use `wait_idle` to drain `Choreographer`/`Looper` frames and `advance_clock` to test timers, debounce, or expiration deterministically.
5. **Switch device config live:** Use `config_set` (`theme`, `locale`, `orientation`, `posture`, `font_scale`) to verify dark mode, RTL/locales, landscape, and foldable layouts in the same session.
6. **Capture evidence on failure:** Call `screenshot` (on-demand PNG) and `recording_export` (`.simrec` ZIP bundle) whenever an assertion fails so humans can inspect or replay the exact trace in BloodSim Studio.

## 2. Frozen `v1` MCP Tool Reference (17 Tools)

| Category | Tools | Purpose |
| :--- | :--- | :--- |
| **Session & Inspect** | `session_launch`, `session_status`, `compat_check`, `ui_tree`, `screenshot` | Inspect APK compatibility, VM/render state, unified UI semantics tree, and on-demand PNG |
| **Interaction** | `tap`, `swipe`, `type_text`, `press_key` | Drive Android Views, Compose, Flutter, React Native, and WebView controls (`BACK`, `HOME`, `ENTER`) |
| **Determinism & Time** | `wait_idle`, `advance_clock`, `network_mode`, `config_set` | Pump virtual frames/clock, toggle `offline`/`replay` network, switch theme/locale/orientation/posture |
| **Time-Travel (CoW)** | `checkpoint_create`, `checkpoint_rewind`, `checkpoint_list` | `<1 ms` atomic snapshots across VM heap, `bsqlite`, `SimFs`, `SimNet`, and UI state |
| **Flight Recorder** | `recording_export` | Export deterministic `.simrec` archive (`header.json`, `events.jsonl`, `keyframe.png`) |

## 3. Essential CLI Commands

```bash
# Inspect APK manifest, DEX versions, ABIs, and framework detection
bloodsim info path/to/app.apk

# Verify native .so ELF64 symbols & JNI_OnLoad (fails closed on unresolved symbols)
bloodsim elf-verify path/to/app.apk

# Start 17-tool MCP JSON-RPC 2.0 server over stdio
bloodsim run path/to/app.apk --headless --mcp

# Parallel deterministic test / flake-hunting run
bloodsim test path/to/app.apk --parallel auto --repeat 100 --timeout-ms 30000

# Launch BloodSim Web Studio (supports browser drag-and-drop .apk & Human Takeover)
bloodsim serve --port 8765
bloodsim serve path/to/app.apk --port 8765

# Start ADB wire bridge for external tooling
bloodsim adb path/to/app.apk --port 5037

# Replay a .simrec flight recording headlessly
bloodsim replay path/to/session.simrec
```

## 4. When to Switch Modes & Known Boundaries

- **WebView SPAs or visual human debugging:** Headless mode uses a lightweight DOM evaluator rather than full Chromium/V8. Launch `bloodsim serve --port 8765` (you can also drag-and-drop `.apk` files directly onto the browser window) to render live WebViews inside the host browser and use **Take Over** / **Hand Back**.
- **Native `.so` ABI match:** Native libraries must match the host architecture (`x86_64` on Linux/Windows x64, `arm64-v8a` on Apple Silicon macOS). Note that Web Studio drag-and-drop (`POST /apk/upload`) hot-loads DEX/XML/Compose/WebView/RN-HBC APKs; for APKs requiring native `.so` execution (e.g. Flutter AOT `libflutter.so`), pass the APK path via CLI (`bloodsim serve path/to/app.apk`).
- **Fail-closed contract:** If an APK boots with `0` UI nodes or has unresolved non-weak ELF symbols, `bloodsim` intentionally returns a non-zero exit code instead of fabricating UI.
- **Out of scope by design:** Google Play Services (GMS), hardware peripherals (camera, GPS, NFC, Bluetooth), and kernel/SELinux/QEMU emulation require a full Android Emulator or physical device.
