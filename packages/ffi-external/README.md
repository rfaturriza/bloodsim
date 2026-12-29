# `packages/ffi-external`

> **Single Unsafe Choke Point:** This is the **ONLY** package in the `bloodsim` workspace permitted to declare `allow_ffi: true` and import `std.Unsafe` ([ADR-0005](../../docs/adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md)).

- **ADRs:** [ADR-0003](../../docs/adr/0003-hybrid-blood-aosp-jni-and-skia-ffi.md), [ADR-0005](../../docs/adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md)
- **Target Phase:** Phase 0 (toolchain verification spike)

## Responsibilities
- Expose narrow, memory-safe, explicitly audited Blood traits wrapping:
  1. **OS Virtual & Executable Memory:** `mmap`/`munmap`/`mprotect`/`MAP_JIT`/`pthread_jit_write_protect_np` (POSIX/macOS) and `VirtualAlloc`/`VirtualProtect`/`VirtualFree`/`TlsAlloc` (Windows).
  2. **OS Shared Memory & IPC:** `shm_open` + Unix Domain Sockets (POSIX) and `CreateFileMappingW` + Named Pipes with current-user SID DACL (Windows).
  3. **CoW Fault Handler Hooks (if selected over software card table in Phase 1):** POSIX `sigaction` / Windows Vectored Exception Handler.
  4. **Prebuilt External C-API Wrappers (`@indirect`, zero new static symbols in `package.blood`):**
     - `skia-c` / `libSkiaSharp.so` (`c_rasterizer.blood`, 2D Canvas & text shaping)
     - Host EGL 1.5 + GLESv2 (`gles_backend.blood`, verified with Mesa `llvmpipe` on Linux; ANGLE/SwiftShader paths supported when installed)
     - Host `webview-c` dynamic probe (`webview_host.blood` for `WKWebView` / `WebKitGTK` / `WebView2`, falling back to `blood-dom-headless`)

## Hard Rules
- **No wildcard FFI symbol globs:** Every imported C symbol must be explicitly listed in the package manifest.
- **No local `.c`/`.cpp`/`.m`/`.S` source files** unless [ADR-0005](../../docs/adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md) is formally amended after a documented Phase 0 blocker.
- Every raw pointer crossing stays private inside this package; external callers see only safe Blood structs, handles, and borrowed slices.
