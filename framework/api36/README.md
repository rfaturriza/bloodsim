# Clean-Room API 36 Compose Framework Bundle (`framework/api36`)

This directory contains `bloodsim`'s clean-room Apache-2.0 Java stubs for Android API 36 and Jetpack Compose UI testing. It is **not** copied from upstream AOSP `framework.jar` or `framework-res.apk`; it provides minimal, deterministic DEX bytecode that exercises the real `core-oj.dex` + `framework.dex` boot loading and Tier-1 AOT verification cache defined in [ADR-0006](../../docs/adr/0006-pinned-android-api-and-first-run-artifact-setup.md).

## Directory Layout

- `core/` — Compiled into `core-oj.dex` (boot tier `0`):
  - `bloodsim/core/CoreRuntime.java`
- `android/` — Compiled into `framework.dex` (boot tier `0`):
  - `android/app/`: `ActivityTaskManager.java`, `Dialog.java`
  - `android/database/sqlite/`: `SQLiteConnection.java`
  - `android/graphics/`: `Canvas.java`, `Paint.java`, `Path.java`, `Typeface.java`
  - `android/hardware/`: `SensorManager.java`
  - `android/net/`: `ConnectivityManager.java`, `wifi/WifiManager.java`
  - `android/os/`: `SystemClock.java`
  - `android/util/`: `Log.java`
  - `android/view/`: `Choreographer.java`, `ViewHost.java`, `WindowManager.java`
  - `androidx/compose/runtime/`: `MutableState.java`, `SnapshotState.java`
  - `androidx/compose/ui/test/`: `ComposeAssertions.java`

## Building and Installing the Signed Bundle

[`scripts/build-api36-bundle.py`](../../scripts/build-api36-bundle.py) compiles `core/` and `android/` with `javac --release 17` and `d8 --min-api 34`, generates a minimal UTF-8 `resources.arsc`, and invokes `bloodsim setup --pack-dir <stage> --out <bundle.zip>` to produce an Ed25519-signed ADR-0006 bundle:

```bash
python3 scripts/build-api36-bundle.py \
  --bloodsim /tmp/bloodsim \
  --out /tmp/api36-phase2-bundle.zip \
  --require-d8
```

When installed with `bloodsim setup --offline --bundle /tmp/api36-phase2-bundle.zip --pubkey <hex> --cache-dir <dir>`, `bloodsim` verifies the Ed25519 signature and SHA-256 digests, writes `aot-v1.json` (Tier-1 AOT verification cache), and loads `core-oj.dex` + `framework.dex` directly from `--cache-dir` on subsequent boots (`aot_cache_hit=true`).

[`scripts/compose-conformance.py`](../../scripts/compose-conformance.py) runs this end-to-end against [`conformance/ComposeUiTestSuite.java`](../../conformance/ComposeUiTestSuite.java).

> **Note:** Replacing this clean-room bundle with an upstream pinned AOSP `framework-res.apk` / `framework.dex` artifact archive remains an external host/CDN deliverable outside the git repository.
