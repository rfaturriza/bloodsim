# Specification: Zero-JVM DEX Virtual Machine (`blood-art`)

**Module:** `packages/vm-core`  
**Related ADRs:** [ADR-0001](adr/0001-zero-jvm-blood-dex-vm.md), [ADR-0002](adr/0002-dual-mode-threading-gc-and-cow-snapshots.md), [ADR-0005](adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md)

---

## 1. Goals & Design Constraints

`blood-art` replaces HotSpot/ART completely with a custom Dalvik bytecode runtime written in Blood. It is optimized for:
1. **Cold start `< 50 ms`** without a pre-booted standby daemon.
2. **Heap footprint `< 35 MB`** for headless semantic workloads.
3. **Sub-millisecond CoW VM-heap snapshots** in Mode A.
4. **Competitive sustained throughput** for Compose/Espresso CI suites via Tier-1 AOT and Tier-2 hot-method native compilation.
5. **Exact Dalvik semantics** (register typing, exceptions, monitor locks, class initialization `<clinit>`, reflection, `MethodHandles`, and `sun.misc.Unsafe` subsets required by AndroidX/Kotlin coroutines).

---

## 2. APK, Multi-DEX & Resource Loading

- **Archive Parsing:** Uses Blood's pure-Blood `pkg/zip` with fail-closed limits (capped entry count, per-entry uncompressed size, aggregate inflated size, duplicate/overlap rejection). Supports base APK and split archives (`.apks`, `.xapk`, `.apkm`, or directory of split APKs).
- **DEX Versions:** Supports DEX format versions `035`, `037`, `038`, `039`, `040`, and `041` (covering modern D8/R8 outputs targeting Android 16/17).
- **Lazy Class Parsing:** Memory-maps/reads DEX section tables on load (`string_ids`, `type_ids`, `proto_ids`, `field_ids`, `method_ids`, `class_defs`). Individual method `code_item` streams are decoded and verified on first invocation or Tier-1/2 compilation.
- **Deterministic Classloader Hierarchy:**
  1. `BootClassLoader` — Pinned AOSP `core-oj.dex`, `core-libart.dex`, `framework.dex` (API 36/37).
  2. `PathClassLoader` — App base + split DEX files (`classes.dex`, `classes2.dex`, ...).
  3. `InstrumentationClassLoader` — Test APK (`androidTest.apk`) injected alongside app classes for Espresso/Compose/UiAutomator runs.
  4. `DexClassLoader` / `InMemoryDexClassLoader` — Supported for dynamic plugin/test fixtures.

---

## 3. Verifier & Register Typing

Unlike JVM bytecode (stack machine where `apksim` must run union-find type inference to translate untyped Dalvik registers to typed JVM locals), `blood-art` executes **Dalvik's native register model directly**:
- Each virtual register (`v0..vN`) occupies a 64-bit tagged slot inside the Mode A/B frame stack paired with a parallel **reference bit-vector** (`ref_mask`) computed once during bytecode verification.
- Because the verifier produces exact per-PC `ref_mask` maps (stored as compact bitsets at call sites, backward branches, and `try`/`catch` entry points), the garbage collector achieves **100% precise root scanning** — zero conservative pointer guessing, so `0` (int `0`, float `0.0f`, or `null`) never causes ambiguity or retained garbage.
- **Exception Handler Liveness Rule:** Return instructions (`return*`) are never counted as throwing edges; handler live-register merges distinguish reference vs. primitive registers strictly along actual throwing instructions (avoiding the classic Dalvik-to-JVM miscompilation bug seen in Compose animations).

---

## 4. Object, Class & Vtable Memory Layout

All managed DEX objects reside in the **VM Heap Arena** (64 KiB page-granular on all OSes so macOS 16 KiB, Linux 4 KiB/16 KiB, and Windows 4 KiB/64 KiB pages align cleanly).

```text
Standard Object Header (16 bytes, 8-byte aligned):
  +0x00  class_id: u32         (index into compact ClassTable; supports fast vtable lookup)
  +0x04  mark_and_flags: u32   (GC color bits, hash-computed flag, pinned/array/finalizer flags)
  +0x08  monitor_word: u64     (thin lock / thread_id / recursion count OR fat monitor ptr)
  +0x10  payload...            (primitive fields packed, reference fields grouped contiguously)

Array Header (24 bytes):
  +0x00..0x0F  Object Header
  +0x10        length: u32
  +0x14        elem_kind: u32
  +0x18        elements...
```

- **Why Group Reference Fields Contiguously?** GC tracing and CoW compaction read a single `(ref_offset, ref_count)` pair per class without walking sparse field descriptors.
- **Virtual & Interface Dispatch:**
  - Each `ClassMeta` owns a flat `vtable` array for single-inheritance `invoke-virtual` (`O(1)`).
  - `invoke-interface` uses a compact **Interface Method Table (IMT)** indexed by hashed method ID with inline cache fallback at the call site.
- **Object Identity Hashing:** Computed lazily on first `System.identityHashCode()` from a deterministic sequence counter in Mode A (never raw host pointers!), ensuring 100% reproducible `HashMap` ordering across runs.

---

## 5. 2-Tier Execution Engine

### Tier 0 — Register-Threaded Interpreter (Cold Boot `< 50 ms`)
- **Dispatch:** Direct-threaded or compact switch-loop over **decoded 32-bit internal micro-ops** (pre-resolved constant pool indices, branch offsets, and inline cache slot pointers generated lazily on first method call).
- **Superinstructions:** Fuses the highest-frequency Compose/Kotlin patterns detected in profiling:
  - `iget-object + check-cast`
  - `invoke-virtual + move-result-object`
  - `const/4 + if-eq` / `if-ne`
  - `add-int/lit8 + goto` loop back-edges
- **Inline Caches (ICs):** Per-call-site monomorphic IC storing `(expected_class_id, resolved_method_or_field_offset)`.
- **Safepoint & Step Budget:** Every backward branch and method entry checks a single cooperative poll flag (`gc_requested | clock_budget_expired | checkpoint_requested`).

### Tier 1 — Install-Time AOT Cache (`framework.dex` & `core-oj.dex`)
- Executed **once during `bloodsim setup`** (after downloading pinned AOSP API 36/37 DEX archives).
- Ahead-of-time compiles hot AOSP & standard library namespaces (`java.lang.*`, `java.util.*`, `java.io.*`, `android.view.*`, `android.graphics.*`, `android.os.*`, `android.content.res.*`, `androidx.compose.runtime.*` when present) into a signed, host-ABI native artifact cached in `~/.cache/bloodsim/aot-v<ver>/`.
- Eliminates 70–80% of interpreted bytecode traffic during Compose layout, measure, and recomposition loops from the very first millisecond of cold boot.
- **ABI Contract:** Compiled methods obey a uniform internal Blood-VM calling convention `(vm_ctx, args_ptr, ret_ptr) -> trap_code`, enabling zero-cost transitions between Tier-0 interpreted frames and Tier-1 native frames.

### Tier 2 — Content-Addressed Hot-Method Native Cache (Phase 3)
- Keyed by `(dex_sha256, method_idx, compiler_version, cpu_features)`.
- When an APK method exceeds the invocation threshold (default: `750` calls or `50` loop back-edges), a background worker emits native machine code via the configured backend:
  - **Preferred Pure-Blood path:** Direct x86_64 / arm64 machine-code emission into `mmap`/`VirtualAlloc` (`RW -> RX` / `MAP_JIT`) pages via `packages/ffi-external`, OR linking a prebuilt LLVM-C backend if approved by Phase 0/3 benchmarks.
- Subsequent CI runs with the same or minimally changed DEX shards hit the content-addressed cache immediately at native speed.
- **Deoptimization Fallback:** Unhandled rare opcodes, unresolved classes, or debug breakpoints fall back cleanly to Tier-0 execution at the bytecode PC boundary.

---

## 6. Dual-Mode GC, Threading & CoW Snapshots

### Mode A — Deterministic Cooperative Mode (Default)
- **Scheduler:** All Dalvik `java.lang.Thread` instances, Kotlin coroutine dispatchers, and `Looper`/`Handler` queues execute cooperatively on **one host OS thread** via Blood's `std.tasks.Tasks.Deterministic`.
- **Virtual Time:** Only the scheduler loop advances `VirtualClock` when all runnable tasks block on timers or `wait_idle`. Background threads calling `Thread.sleep` or `SystemClock.sleep` **never** push uptime ahead prematurely.
- **Garbage Collector:** Precise mark-sweep over page-aligned arenas (young generation bump-pointer nursery + tenured freelist), triggered deterministically by allocation byte counter — never by wall-clock timers.
- **Copy-on-Write (CoW) Snapshot (`< 1 ms`):**
  - `VMHeapArena` is backed by a single contiguous anonymous mapping divided into 64 KiB logical snapshot pages (mapped at host page alignment).
  - `checkpoint_create(label)` performs:
    1. Park scheduler at deterministic safepoint.
    2. Record lightweight metadata header (PC/stack frames of cooperative tasks, intern table high-water mark, class-init table delta, deterministic identity-hash counter, GC allocation counter).
    3. Write-protect modified heap pages (POSIX `mprotect(PROT_READ)` / Windows `VirtualProtect(PAGE_READONLY)`) and attach a dirty-page handler (POSIX `SIGSEGV`/userfaultfd or Windows Vectored Exception Handler routed through `packages/ffi-external`).
    4. Copy dirty pages lazily **only when written after the checkpoint** into a delta slab (`Vec<PageDelta>`).
    5. Snapshot `MemFs` (O(1) persistent root clone), `pkg/bsqlite` WAL frame watermark, `VirtualClock`, `SimRng`, and `MockNet` cursor.
  - `checkpoint_rewind(id)` copies back only the pages recorded in the delta slab between `id` and current state, truncates any allocations above the snapshot high-water mark, and restores the scheduler/FS/DB/clock metadata. **No process fork, no disk I/O, `< 1 ms` typical reset.**
  - **Fallback Strategy (if platform fault handler is slow):** Maintain a software write-barrier card table (1 byte per 4 KiB page) updated on heap writes inside Mode A VM stores — deterministic, zero signal handlers, works identically across macOS/Linux/Windows. Phase 1 benchmarks select between OS page-fault CoW vs. software card-table CoW.

### Mode B — Native Multi-Thread Mode (Auto-Escalate)
- **Trigger:** Strictly one-way transition when `packages/elf-abi` intercepts `pthread_create` from a loaded native `.so` library (e.g., `libflutter.so` Dart/Raster/IO threads, `libhermes.so` JS thread).
- **Execution Changes:**
  - Cooperative task queue drains at a safepoint and maps each active Dalvik `Thread` to a host OS thread.
  - `SimClock` switches to host monotonic time (or coordinated virtual lockstep where safe).
  - GC switches to a **Safepoint Stop-the-World (STW)** parallel mark-sweep collector using atomic safepoint polls.
  - `JNIEnv` wraps all exposed VM object pointers in an indirect **`HandleTable`** (`LocalRef` frames per JNI call, `GlobalRef`, `WeakGlobalRef`) so moving/reclaiming GC never invalidates native pointers.
  - CoW VM-heap checkpoints are disabled for the session; Linux/macOS CI workers may optionally use OS `fork()`-based CoW snapshots prior to `pthread_create` if needed (Phase 3).

---

## 7. Critical Java/Kotlin Runtime Primitives

| Primitive | Implementation Notes |
| :--- | :--- |
| **`java.lang.Class` / Reflection** | Complete metadata for methods, constructors, fields, annotations, generic signatures, and `isAssignableFrom` |
| **`MethodHandle` / `VarHandle` / `CallSite`** | Native support for `invoke-polymorphic`, `invoke-custom` (Kotlin lambdas, string concat, Jetpack Compose compiler intrinsics) |
| **`sun.misc.Unsafe` / `jdk.internal.misc.Unsafe`** | Implemented purely over safe bounds-checked VM heap offsets for `kotlinx.coroutines`, `Atomic*`, and `ConcurrentHashMap` |
| **Monitors & `wait`/`notify`** | Cooperative park/unpark in Mode A (deterministic FIFO waiter queue); OS mutex/condvar in Mode B |
| **`Thread.sleep` / `CountDownLatch.await` on Test Thread** | Cooperates with `Looper` message pumping in instrumentation mode so Espresso/Compose tests do not deadlock |
| **Exceptions & Uncaught Crash Handler** | Full stack trace generation with DEX line-number tables (`debug_info_item`); uncaught fatal exceptions cleanly fail the test/session instead of silently hanging |
| **DEX String Interning & `CharSequence`** | UTF-16 backing compatible with `java.lang.String`, zero-copy view slicing for `subSequence` where safe, deterministic hash cache |
