---
name: Bug Report / Conformance Divergence
about: Report a crash, Blood compiler blocker, or divergence vs. Android Emulator / apksim
title: "[Bug] "
labels: bug
---

## Summary
Concise description of the failure or divergence.

## Environment
- **Host OS & CPU Arch:** (e.g., macOS arm64, Linux x86_64, Linux arm64, Windows x86_64)
- **Pinned `anomalyco/blood` version:**
- **VM Mode & Render State:** (`ModeA` / `ModeB`, `SemanticOnly` / `OnDemandScreenshot` / `LiveAttached`)

## Minimal Reproducer
- Steps / CLI command / `.simrec` or fixture reference:
- Expected behavior (verified on API 36/37 Android Emulator or `apksim`):
- Actual behavior (`bloodsim`):

## Logs / Diagnostics
Output from `bloodsim compat <apk> --json` or relevant stack trace.
