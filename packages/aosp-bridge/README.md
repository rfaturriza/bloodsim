# `packages/aosp-bridge`

- **Specification:** [docs/SPEC-AOSP-GRAPHICS.md](../../docs/SPEC-AOSP-GRAPHICS.md)
- **ADRs:** [ADR-0003](../../docs/adr/0003-hybrid-blood-aosp-jni-and-skia-ffi.md), [ADR-0006](../../docs/adr/0006-pinned-android-api-and-first-run-artifact-setup.md)
- **Target Phase:** Phase 1 (Views/Core JNI), Phase 2 (Jetpack Compose & System Server)

## Responsibilities
- Single-process AOSP System Server: `ActivityStack`, `WindowManager`, `InputRouter`, `PackageManager`, `AssetManager` / binary XML / `resources.arsc`, `Looper`, `Choreographer`, and realistic mock defaults (`WifiManager`, `ConnectivityManager`, `SensorManager`, `Camera`, `BLE`).
- Pure-Blood JNI implementations for pinned API 36/37 `framework.dex` & `core-oj.dex`:
  - `libcore.io.Linux` / `java.io.*` → `SimFs` (`MemFs` CoW radix tree or sandboxed overlay).
  - `java.net.Socket` / `SSLSocket` → `SimNet` (`MockNet` + R8-proof HAR record/replay).
  - `SystemClock` / `System.nanoTime` → `SimClock` (`VirtualClock`).
  - `SQLiteConnection` → **`pkg/bsqlite`** (pure Blood, participates in `<1 ms` snapshots).
  - `Binder` / `Parcel` synchronous in-process bridge and structured `Log` ring buffer.
- Compose/Espresso test-thread looper pumping and bounded animation idle handling.

## Strict Boundaries
- **Zero `std.Unsafe`** and **zero `allow_ffi: true`**. All host graphics/ABI operations go through `render-pipeline` and `elf-abi`.
