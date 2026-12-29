# ADR-0003: Hybrid Blood-First AOSP JNI Bridge and Skia FFI

- **Status:** Accepted
- **Date:** 2026-12-29
- **Context:** Real AOSP `framework.dex` calls hundreds of native JNI methods spanning `libcore.io`, `SQLiteConnection`, `AssetManager`, `Binder`, `SystemClock`, and `android.graphics.*` (Skia/HWUI/HarfBuzz). Linking the entire AOSP C++ native runtime creates massive cross-platform build weight and hides mutable state outside Blood's capability/snapshot system. Conversely, writing a custom 2D text/path rasterizer in Blood would diverge pixel-wise from Android Skia screenshots.

## Decision

Adopt a **Hybrid Blood-First + Skia FFI** backing layer:
1. **Pure Blood JNI Implementations (`packages/aosp-bridge`):** Implement `libcore.io.Linux`, `java.net.Socket`/`SSLSocket` (R8-proof HAR record/replay), `SystemClock`, `AssetManager`/ARSC, `Binder`/`Parcel`, single-process `ActivityStack`/`WindowManager`/`InputRouter`, and `SQLiteConnection` (backed directly by **`pkg/bsqlite`**) in pure Blood behind `needs`/`provide` capability traits.
2. **External Skia C-API (`packages/ffi-external`):** Link a prebuilt **Skia C-API** wrapper solely for pixel-accurate 2D Canvas rasterization, vector paths, and text shaping when screenshots or live GUI frames are requested.

## Alternatives Considered

- **Full AOSP/Robolectric Native C++ Runtime:** Maximum initial fidelity, rejected because cross-platform Windows compilation is heavy and native C++ static state breaks Mode A CoW snapshotting and determinism.
- **100% Pure-Blood 2D Rasterizer (no Skia):** Smallest external dependencies, rejected because visual regression / screenshot tests must match real Android Skia rendering.

## Consequences

- **Positive:** File I/O, networking, clocks, and SQLite databases are 100% deterministic and snapshotable in `<1 ms` across all 3 OSes, while screenshots remain pixel-accurate with Skia.
- **Negative:** Requires implementing JNI surface driven by real AOSP boot traces (`R-03` in [RISK-REGISTER.md](../RISK-REGISTER.md)) and maintaining a differential conformance harness against Android Emulator.
