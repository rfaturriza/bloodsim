# Versioning, Compatibility & Deprecation Policy — `bloodsim`

Starting with **`v1.0.0`**, `bloodsim` follows **Semantic Versioning 2.0.0 (`MAJOR.MINOR.PATCH`)** for its CLI flags, JSON outputs, MCP tool schemas, and `.simrec` trace archive format.

---

## 1. Frozen `v1` Contracts

The following interfaces are covered by backward-compatibility guarantees across all `1.x` releases:

| Surface | Frozen Schema | Compatibility Guarantee |
| :--- | :--- | :--- |
| **MCP JSON-RPC 2.0 Tools (17 tools)** | [docs/schemas/mcp-tools-v1.schema.json](schemas/mcp-tools-v1.schema.json) | Existing tool names, required arguments, and core `ui_tree` fields will not break in `1.x`. New optional fields or new tools may be added in minor releases. |
| **`.simrec` Deterministic Trace Format** | [docs/schemas/simrec-v1.schema.json](schemas/simrec-v1.schema.json) | `format: "simrec-v1"` archives produced by any `1.x` release remain replayable by all later `1.x` releases. |
| **CLI `--json` & Studio `/state` Outputs** | [docs/schemas/cli-json-v1.schema.json](schemas/cli-json-v1.schema.json) | Top-level keys in `compat --json`, `elf-verify --json`, and Studio `/state` remain additive-only in `1.x`. |
| **Fail-Closed Exit Codes** | CLI contract | `0` = pass/success, `1` = runtime/test/drift failure, `2` = invalid CLI usage or `--timeout-ms` argument. |

---

## 2. Deprecation Window

1. Any CLI flag, JSON field, or MCP argument slated for removal is marked **deprecated** in `CHANGELOG.md` and CLI help output for at least **2 minor releases** (or 90 days, whichever is longer).
2. Breaking removals occur **only** on a `MAJOR` version bump (`v2.0.0`).

---

## 3. Supported Host Platforms & Android API Window

| Host Platform | Tier | Distribution |
| :--- | :--- | :--- |
| **Linux `x86_64`** | Tier 1 (Primary CI + Release) | Homebrew, GitHub Release `.tar.gz` + `.sha256` + SLSA provenance |
| **macOS `arm64` (Apple Silicon)** | Tier 1 (CI + Release) | Homebrew, GitHub Release `.tar.gz` + `.sha256` + SLSA provenance |
| **Windows `x86_64` (Native, zero WSL/Docker)** | Tier 1 (CI + Release) | Scoop, Winget, GitHub Release `.zip` + `.sha256` + SLSA provenance |

- **Pinned Android API Level:** API 36 (clean-room signed bundle via `bloodsim setup`, per [ADR-0006](adr/0006-pinned-android-api-and-first-run-artifact-setup.md)).
- **Explicit Boundaries:** See [docs/TESTING-LIMITATIONS.md](TESTING-LIMITATIONS.md) for the exact scope of what is tested vs. intentionally out of scope (no QEMU kernel, no GMS/Play Services, no hardware peripherals).
