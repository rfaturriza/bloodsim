# `scripts/` — Spikes, Benchmarks & Conformance Harnesses

This directory holds automation scripts for **Phase 0+** ([docs/PLAN.md](../docs/PLAN.md)):

| Script | Phase | Status | Purpose |
| :--- | :--- | :--- | :--- |
| [`setup-blood.sh`](setup-blood.sh) | Phase 0 | Ready | Install pinned `anomalyco/blood` v0.0.26 compiler with fail-closed SHA-256 verification |
| [`phase0-verify.sh`](phase0-verify.sh) | Phase 0 | Ready | Run all 4 Pure-Blood Phase 0 spikes (trampoline, Cairo C-API PNG, multi-process Shm live attach/detach, stdlib/crate verification) |
| [`docs-check.py`](docs-check.py) | Phase 0+ | Ready | Mirrors `.github/workflows/docs-check.yml` locally (broken links, ADR index, required docs, no placeholders) |
| `bench.py` | Phase 1+ | Planned | Interleaved cold-start, RSS memory, snapshot/rewind, and CI throughput benchmarks vs. `aglose/apksim` & `droidsim` |
| `conformance.py` | Phase 1+ | Planned | Differential oracle comparing `bloodsim` JNI/opcode/screenshot output against pinned API 36/37 Android Emulator |

All benchmark runs must interleave baseline and candidate executions to eliminate machine-load bias.
