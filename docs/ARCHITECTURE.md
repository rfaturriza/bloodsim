# System Architecture — `bloodsim`

This document defines the macro topology, module dependency graph, Blood capability boundaries, cross-process IPC protocols, and core execution flows of `bloodsim`. Detailed subsystem contracts live in [SPEC-VM.md](SPEC-VM.md), [SPEC-AOSP-GRAPHICS.md](SPEC-AOSP-GRAPHICS.md), [SPEC-CROSSPLATFORM-ABI.md](SPEC-CROSSPLATFORM-ABI.md), and [SPEC-MCP-ADB.md](SPEC-MCP-ADB.md).

---

## 1. Macro Topology

`bloodsim` decouples the **Headless Simulator Core Process** from all **Viewers and Automation Clients**. A session can run purely headless for maximum CI throughput, attach one or more live observers (Blood `pkg/ui` native desktop window or `bloodsim serve` browser stream) at any point, and detach cleanly without restarting the VM.

```text
                       +-------------------------------------+
                       |  AI Agent (MCP JSON-RPC 2.0)        |
                       |  adb / Gradle connectedAndroidTest  |
                       |  bloodsim attach (pkg/ui Window)    |
                       |  bloodsim serve (WebSocket/Browser) |
                       +------------------+------------------+
                                          |
                   Unix Domain Socket / Windows Named Pipe
                         + Shared-Memory Ring (RGBA8888)
                                          |
+-----------------------------------------v--------------------------------------------+
|                          bloodsim-core Process (1 per session)                       |
|                                                                                      |
|  +-----------------------+    +-------------------------+    +--------------------+  |
|  | packages/mcp-adb      |--->| Session Controller &    |<---| packages/gui-shell |  |
|  | - MCP Server          |    | InputArbiter FSM        |    | (IPC Server Side)  |  |
|  | - ADB Wire Bridge     |    | AgentOwned / HumanPaused|    | - Shm Ring Writer  |  |
|  | - .simrec Recorder    |    | / HumanTakeover         |    | - Overlay Emitter  |  |
|  +-----------------------+    +------------+------------+    +---------^----------+  |
|                                            |                           |             |
|                                            v                           |             |
|  +-----------------------------------------+---------------------------+----------+  |
|  | packages/aosp-bridge  (Pinned API 36/37 framework.dex + core-oj.dex)           |  |
|  | - APK/ARSC Resources   - ActivityStack / WindowManager / InputRouter           |  |
|  | - JNI Registry: libcore.io -> MemFs/MockNet | SQLite -> pkg/bsqlite            |  |
|  | - Deterministic Capabilities: VirtualClock | MemFs CoW | MockNet/HAR           |  |
|  +--------------------+-------------------------------------+---------------------+  |
|                       |                                     |                        |
|                       v                                     v                        |
|  +-----------------------------------------+   +----------------------------------+  |
|  | packages/vm-core (`blood-art`)          |   | packages/render-pipeline         |  |
|  | - DEX v35-41 Loader & Verifier          |   | - DisplayList Capture            |  |
|  | - Tier-0 Register-Threaded Interpreter  |   | - 3-State Lazy Pixel Render:     |  |
|  | - Tier-1 AOT (`framework.dex`) Cache    |   |   SemanticOnly / OnDemand / Live |  |
|  | - Tier-2 Hot-Method Native Cache        |   | - Bitmap Backing Store (Rehydr.) |  |
|  | - Dual-Mode Heap/GC: Mode A <-> Mode B  |   | - Host WebView Coordinator       |  |
|  +--------------------+--------------------+   +----------------+-----------------+  |
|                       |                                         |                    |
|                       v                                         |                    |
|  +-----------------------------------------+                    |                    |
|  | packages/elf-abi (Phase 3-4)            |                    |                    |
|  | - ELF64 Loader & Relocator              |                    |                    |
|  | - Bionic Shims (Linux / macOS / Win32)  |                    |                    |
|  | - Pure-Blood Dynamic ABI Trampolines    |                    |                    |
|  | - Binary Rewriters (tpidr_el0, %fs:)    |                    |                    |
|  +--------------------+--------------------+                    |                    |
|                       |                                         |                    |
|                       +--------------------+--------------------+                    |
|                                            v                                         |
|  +--------------------------------------------------------------------------------+  |
|  | packages/ffi-external  (ONLY package with `allow_ffi: true` & `std.Unsafe`)    |  |
|  | - OS VM / Exec Mem (`mmap`, `MAP_JIT`, `VirtualAlloc`, `VirtualProtect`)       |  |
|  | - Prebuilt C-API: Skia, ANGLE + SwiftShader, WKWebView / WebKitGTK / WebView2  |  |
|  | - Shm Ring OS Mapping (`shm_open` / `CreateFileMappingW`) & IPC Primitives     |  |
|  +--------------------------------------------------------------------------------+  |
+--------------------------------------------------------------------------------------+
```

---

## 2. Package Dependency DAG

Dependencies strictly flow downward so that `vm-core`, `aosp-bridge`, and `mcp-adb` remain pure, testable, and free of `std.Unsafe`:

```text
packages/cli
   ├── packages/gui-shell  (client viewer binary or embedded launcher)
   ├── packages/mcp-adb
   ├── packages/aosp-bridge
   │      ├── packages/vm-core
   │      ├── packages/render-pipeline
   │      └── packages/elf-abi
   ├── packages/render-pipeline ──> packages/ffi-external
   ├── packages/elf-abi         ──> packages/ffi-external
   └── packages/vm-core         ──> packages/ffi-external (exec-mem & page-protect traits ONLY)
```

- **Cycle Ban:** No upward imports are allowed. `packages/vm-core` never imports `aosp-bridge` or `mcp-adb`; callbacks cross through typed traits/services provided via Blood `provide { ... }`.
- **Single Unsafe Choke Point:** `packages/ffi-external` is the **sole** workspace member declaring `allow_ffi: true` and importing `std.Unsafe` ([ADR-0005](adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md)). All other packages declare minimal explicit `caps`.

---

## 3. Blood Capability Architecture (`needs` / `provide`)

`bloodsim` turns Blood's static effect/capability system into the enforcement mechanism for **Mode A determinism** and **<1 ms checkpoint/rewind**:

| Capability Interface | Production / Live Mode (`--window`, real net) | Deterministic Mode A (CI / MCP Default) | Participates in CoW Snapshot? |
| :--- | :--- | :--- | :--- |
| `SimClock` | `RealTimeClock` (host monotonic + vsync) | `VirtualClock` (`advance_clock`, deterministic idle jump) | Yes (64-bit uptime + wall ns + pending timer heap) |
| `SimFs` | `HostOverlayFs` (sandboxed app data dir) | `MemFs` (in-memory CoW radix tree) | Yes (O(1) immutable root pointer clone) |
| `SimSql` | `pkg/bsqlite` backed by app data file | `pkg/bsqlite` (`Memory` / WAL page snapshot) | Yes (page-delta log rollback) |
| `SimNet` | Host sockets via `std.net` + optional HAR tap | `MockNet` (HAR replay / scripted faults / offline fail-closed) | Yes (cursor index + seeded latency RNG) |
| `SimTasks` | OS thread pool (Mode B only) | `std.tasks.Tasks.Deterministic` (single cooperative scheduler) | Yes (task queue + coroutine frame arena) |
| `SimRng` | CSPRNG seeded from OS entropy | Deterministic PRNG seeded by `--seed` | Yes (PRNG state word) |
| `SimHostAbi` | `packages/ffi-external` (`std.Unsafe`) | `packages/ffi-external` (restricted to exec-mem & Skia on demand) | Heap pages only |

Because `libcore.io.Linux` and `SQLiteConnection` delegate exclusively through `SimFs`, `SimNet`, `SimClock`, and `SimSql`, **even R8-minified APKs** get deterministic networking, HAR replay, and atomic DB rewind without bytecode class-name hooking.

---

## 4. IPC & Shared-Memory Framebuffer Ring

Every running `bloodsim-core` session binds a deterministic endpoint:
- **macOS / Linux:** `$XDG_RUNTIME_DIR/bloodsim/<session-id>.sock` (Unix Domain Socket, `0600`) + POSIX `shm_open` region.
- **Windows:** `\\.\pipe\bloodsim-<session-id>` (Named Pipe, current-user DACL) + `CreateFileMappingW` section.

### Shm Region Layout
```text
+-------------------------------------------------------------------+
| Header (4 KiB, cache-line padded atomics)                         |
|  - magic = "BSIMFB01", version = 1                                |
|  - width, height, stride, pixel_format (RGBA8888 / BGRA8888)      |
|  - write_seq (u64 atomic), read_seq (u64 atomic)                  |
|  - render_state (0=SemanticOnly, 1=OnDemand, 2=LiveAttached)      |
|  - input_lease (0=AgentOwned, 1=HumanPaused, 2=HumanTakeover)     |
|  - checkpoint_epoch (u64), current_uptime_ns (u64)                |
|  - overlay_offset, overlay_len (serialized agent cursor/bounds)   |
+-------------------------------------------------------------------+
| Triple-Buffered Pixel Slots [Slot 0 | Slot 1 | Slot 2]            |
|  - Each slot sized for max active display profile (e.g. 1440x3200)|
|  - Producer writes inactive slot, releases write_seq              |
|  - Consumer reads latest committed slot with acquire ordering     |
+-------------------------------------------------------------------+
| Agent Overlay Ring (256 KiB)                                      |
|  - Virtual pointer pos, ripple TTL, active Compose/View node rect |
|  - Last MCP command label & timestamp for human inspection        |
+-------------------------------------------------------------------+
```

This layout allows `bloodsim attach` and `bloodsim serve` to display 60–120 fps video with **zero pixel copying over sockets** while keeping the core simulator free of GUI toolkit event loops.

---

## 5. Key Runtime Sequence Flows

### 5.1 Cold Boot (Headless Mode A, Default)
```text
CLI / MCP            bloodsim-core             vm-core (blood-art)      render-pipeline
   |-- launch(apk) ---->|                             |                        |
   |                    |-- parse APK/ARSC ---------->|                        |
   |                    |-- map Tier-1 AOT cache ---->| (framework/core-oj)    |
   |                    |-- boot ActivityThread ----->| (Mode A, VirtualClock) |
   |                    |-- measure/layout + tree --->|----------------------->| (SemanticOnly:
   |                    |<-- DisplayList + UI tree ---|<-----------------------|  0 Skia draw)
   |<-- ready (<50 ms) -|                             |                        |
```

### 5.2 Live Attach / Detach (Zero Restart)
```text
Human (pkg/ui)       Shm / IPC               bloodsim-core            render-pipeline
   |-- bloodsim attach ->|                          |                        |
   |                     |-- HELLO(attach,vsync) -->|                        |
   |                     |                          |-- promote LiveAttached>|
   |                     |                          |   (lazy Skia ctx init, |
   |                     |                          |    rehydrate bitmaps,  |
   |                     |                          |    full repaint)       |
   |<-- map Shm Ring ----|<-- ACK(shm_name,w,h) ----|<-- Slot 0 committed ---|
   |<== 60/120fps frames ===========================|========================|
   |-- close window ---->|                          |                        |
   |                     |-- DETACH --------------->|-- drop to SemanticOnly>|
   |                     |                          |   (VM & agent continue)|
```

### 5.3 Human-in-the-Loop Takeover & Resume
1. Session begins in `AgentOwned`. AI agent calls `tap`/`swipe`/`type_text`; `InputArbiter` executes them and emits overlay telemetry (cursor dot, ripple, target node box) into the Shm Overlay Ring.
2. Human clicks **Take Over** (or clicks directly on the live window after toggling takeover) → `InputArbiter` transitions to `HumanTakeover`. Pending MCP mutating calls return/block cleanly with `status: "paused_by_human"` until released.
3. Human signs in, completes a complex gesture, or scrubs backward to an earlier checkpoint.
4. Human clicks **Hand Back to Agent** → `InputArbiter` transitions to `AgentOwned` and notifies the MCP stream with a fresh `ui_tree` revision so the agent observes the post-takeover state before issuing its next action.

### 5.4 Atomic CoW Checkpoint & Rewind (Mode A)
1. `checkpoint_create("after_login")`:
   - Freezes Mode A cooperative task scheduler at the next instruction safepoint.
   - Marks VM heap arena pages read-only (`mprotect`/`VirtualProtect`) and snapshots page generation counters (CoW delta list), **or** captures dirty-page bitmap since parent checkpoint.
   - Clones `MemFs` root handle (O(1)), snapshots `pkg/bsqlite` WAL frame offset, copies `VirtualClock` + `SimRng` + `MockNet` cursor + task queue frame.
   - Returns immutable `checkpoint_id` in **`< 1 ms`**.
2. `checkpoint_rewind(checkpoint_id)`:
   - Restores only modified VM heap pages from the snapshot delta, resets `MemFs` root, truncates/rolls back `bsqlite`, restores `VirtualClock`/`SimRng`/`MockNet`/DisplayList, and invalidates any cached `LiveAttached` frame so the next frame repaints the rewound screen immediately.

### 5.5 Mode A → Mode B Auto-Escalation (Native Multi-Threading)
When a loaded `.so` library (e.g., `libflutter.so`, `libhermes.so`) calls `pthread_create`:
1. `packages/elf-abi` intercepts `pthread_create` before spawning the host OS thread.
2. `bloodsim-core` pauses at a safepoint, disables Mode A CoW heap snapshots permanently for that session, initializes the **Safepoint STW GC** & thread-safe `JNIEnv` `HandleTable`, promotes `SimTasks` to OS-thread mapping, and emits a diagnostic event (`vm_mode: "ModeB_NativeThreads"`).
3. Mode B sessions remain debuggable via MCP and Live-Attach GUI, but subsequent `checkpoint_create` calls report `unsupported_in_mode_b` (with process-level `fork()` CoW fallback available on Linux/macOS CI in Phase 3).

---

## 6. Security & Trust Boundary

- **Trusted-APK Dev/CI Model:** Matching `aglose/apksim`, `bloodsim` is NOT a malware sandbox.
  - **DEX / AOSP Layer:** Strictly constrained by Blood capabilities (`MemFs`, `MockNet`, `VirtualClock`). Accidental writes outside app data or unintended outbound network calls during CI fail closed.
  - **Native `.so` / FFI Layer:** Executes in-process with the host OS user's privileges. Only run APKs you built or trust.
  - **IPC Hardening:** Unix sockets use `0600` permissions in per-user runtime directories; Windows Named Pipes apply a current-user SID DACL; `bloodsim serve` binds `127.0.0.1` by default and requires explicit opt-in + ephemeral auth token to expose on a LAN interface.
  - **Untrusted Input Parsing:** All MCP JSON-RPC, ADB packets, APK ZIP headers, and HAR fixtures use `std.SecureMap` (SipHash) rather than Blood's default deterministic `std.Map`, plus fail-closed bounds caps matching `pkg/zip` conventions.
