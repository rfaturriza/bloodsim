# ADR-0006: Pinned Single Android API Level & First-Run Artifact Setup

- **Status:** Accepted
- **Date:** 2026-12-29
- **Context:** Shipping AOSP `framework.dex`, `core-oj.dex`, `framework-res.apk`, Skia, ANGLE, SwiftShader, and ICU data inside the Git repository or release executable would bloat repository clones and binaries to hundreds of megabytes and complicate third-party license redistribution. Supporting multiple Android API levels simultaneously (e.g., API 28–37) would multiply JNI shim and conformance maintenance for a 1–3 engineer team.

## Decision

1. **Single Pinned Android API Level:** Target one current AOSP release (Android 16/17 — API 36/37, mirroring `aglose/apksim`'s single-version strategy). Upgrade the pin deliberately once per major Android cycle with full conformance runs.
2. **First-Run Fail-Closed Setup (`bloodsim setup`):**
   - Keep the Git repository free of vendored binaries and keep compiled `bloodsim` binaries compact (`≤ 25 MB`).
   - Fetch pinned AOSP DEX bytecode, ICU/font assets, and prebuilt external C-API wrappers (`skia-c`, `angle-c`, `swiftshader`, `webview-c`) into the OS user cache directory (`~/.cache/bloodsim/` or `%LOCALAPPDATA%\bloodsim\`).
   - Enforce Ed25519 manifest signature + SHA-256 verification and zip-slip rejection before unpacking; provide `--offline <tarball>` for air-gapped CI.

## Alternatives Considered

- **Multi-API Matrix (API 30–37):** Better legacy quirk testing, rejected because maintaining divergent JNI signatures across 8 Android releases overwhelms a small team.
- **Extract From User's Local Android SDK:** Avoids hosting manifests, rejected because CI runners and AI agent sandboxes rarely have a full multi-GB Android SDK installed.
- **Bundle Everything in Release Binary:** Single-file download, rejected due to 150–300+ MB release size and mixed upstream license redistribution complexity.

## Consequences

- **Positive:** Fast Git clones, compact `≤ 25 MB` binaries, clean Apache-2.0 source tree licensing, and predictable single-API JNI conformance testing.
- **Negative:** Requires one-time `bloodsim setup` network fetch (mitigated in CI via cache keys or `--offline` tarballs) and does not emulate deprecated API-version-specific quirks.
