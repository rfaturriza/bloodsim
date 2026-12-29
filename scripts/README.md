# `scripts/` — Spikes, Benchmarks & Conformance Harnesses

This directory holds automation scripts for **Phase 0+** ([docs/PLAN.md](../docs/PLAN.md)):

| Script | Phase | Status | Purpose |
| :--- | :--- | :--- | :--- |
| [`setup-blood.sh`](setup-blood.sh) | Phase 0 | Ready | Install pinned `anomalyco/blood` v0.0.26 compiler with fail-closed SHA-256 verification (Linux/macOS) |
| [`setup-blood.ps1`](setup-blood.ps1) | Phase 0 | Ready | Install pinned `anomalyco/blood` v0.0.26 compiler with fail-closed SHA-256 verification (Windows) |
| [`phase0-verify.sh`](phase0-verify.sh) | Phase 0 | Ready | Run all 4 Pure-Blood Phase 0 spikes (Linux/macOS) |
| [`phase0-verify.ps1`](phase0-verify.ps1) | Phase 0 | Ready | Run Windows `x86_64` Phase 0 spikes (`exec-trampoline`, `stdlib-bench`) |
| [`docs-check.py`](docs-check.py) | Phase 0+ | Ready | Mirrors `.github/workflows/docs-check.yml` locally (broken links, ADR index, required docs, no placeholders) |
| [`conformance-diff.py`](conformance-diff.py) | Phase 1+ | Ready | Runs built-in conformance, compiles [`conformance/ConformanceSuite.java`](../conformance/ConformanceSuite.java) via `javac` + `d8`, compares `bloodsim exec-dex` against OpenJDK 21 (12/12) and optional `--emulator` (`adb shell dalvikvm`) |
| [`phase2-verify.py`](phase2-verify.py) | Phase 2+ | Ready | Compiles [`conformance/ComposeShopApp.java`](../conformance/ComposeShopApp.java) via `javac` + `d8` (with `--demo` fallback), verifies 17-tool MCP, PNG screenshots, `.simrec` replay, `BSIMFB01` live-attach takeover/handback/rewind/re-attach, and R-09 zero visual drift |
| `bench.py` | Phase 2+ | Planned | Interleaved cold-start, RSS memory, snapshot/rewind, and CI throughput benchmarks vs. `aglose/apksim` & `droidsim` |

All benchmark runs must interleave baseline and candidate executions to eliminate machine-load bias.
