# `scripts/` — Spikes, Benchmarks & Conformance Harnesses

This directory will hold automation scripts added progressively starting in **Phase 0** ([docs/PLAN.md](../docs/PLAN.md)):

| Planned Script | Phase | Purpose |
| :--- | :--- | :--- |
| `setup-blood.*` | Phase 0 | Install pinned `anomalyco/blood` release compiler with SHA-256 verification |
| `phase0-verify.*` | Phase 0 | Run FFI trampoline, Skia C-API PNG, and `pkg/ui` Shm live-attach spikes across macOS/Linux/Windows |
| `bench.py` | Phase 1+ | Interleaved cold-start, RSS memory, snapshot/rewind, and CI throughput benchmarks vs. `aglose/apksim` & `droidsim` |
| `conformance.py` | Phase 1+ | Differential oracle comparing `bloodsim` JNI/opcode/screenshot output against pinned API 36/37 Android Emulator |
| `docs-check.py` | Phase 0+ | Mirrors `.github/workflows/docs-check.yml` locally (broken links, ADR index, required docs, no placeholders) |

All benchmark runs must interleave baseline and candidate executions to eliminate machine-load bias.
