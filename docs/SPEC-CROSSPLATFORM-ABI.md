# Specification: Cross-Platform ELF64 Loader, Bionic Shims & ABI Trampolines

**Modules:** `packages/elf-abi`, `packages/ffi-external`  
**Related ADRs:** [ADR-0002](adr/0002-dual-mode-threading-gc-and-cow-snapshots.md), [ADR-0005](adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md)

---

## 1. Host Matrix & Native Policy

`bloodsim` runs **natively without Docker or WSL** on all three desktop platforms. Guest Android `.so` libraries must match the host CPU architecture (cross-ISA emulation is an explicit non-goal):

| Host OS & CPU | Required APK `.so` ABI | Native Library Executable Strategy | Target Phase |
| :--- | :--- | :--- | :--- |
| **Linux `x86_64`** (glibc 2.27+) | `x86_64` | ELF64 loader + Bionic-to-glibc shim | Phase 3 |
| **Linux `arm64`** (glibc 2.27+) | `arm64-v8a` | ELF64 loader + Bionic-to-glibc shim + `tpidr_el0` rewrite | Phase 3 |
| **macOS Apple Silicon (`arm64`)** | `arm64-v8a` (16 KB aligned) | ELF64-on-Mach-O loader + Bionic-to-`libSystem` + W^X `MAP_JIT` + variadic trampolines | Phase 3 |
| **Windows 10/11 `x86_64`** | `x86_64` | ELF64-on-PE loader + **Pure-Blood SysV↔MS64 trampolines** + **`%fs:` TLS binary rewriter** + Bionic-to-Win32 shim | Phase 4 |

### Pre-Flight Diagnostics (`bloodsim compat <apk> --json`)
Before launching, `bloodsim compat` inspects all `lib/<abi>/*.so` entries inside the APK and outputs:
- Matched/mismatched ABIs against host CPU,
- ELF page alignment (`4 KB` vs. `16 KB` warning on macOS Apple Silicon),
- Required `DT_NEEDED` dependencies & unresolved Bionic symbols,
- Prediction of Mode A (Pure-DEX / zero-`pthread_create`) vs. Mode B escalation.

---

## 2. Core ELF64 Loader (Shared Pure-Blood Logic)

Written entirely in Blood inside `packages/elf-abi` (delegating page allocation and permission flips to `packages/ffi-external`):
1. **Header & Program Header Validation:** Verifies ELF64 magic, class, endianness, `e_machine` (`EM_X86_64` or `EM_AARCH64`), `PT_LOAD` bounds, and overflow checks before allocating.
2. **Segment Mapping:** Allocates contiguous virtual address reservation matching `min(vaddr)..max(vaddr + memsz)` so PC-relative addressing remains intact; copies `PT_LOAD` file payloads, zeroes `.bss`, applies `PT_GNU_RELRO` after relocation.
3. **Dynamic Linking & Relocations:** Processes `DT_STRTAB`, `DT_SYMTAB`, `DT_GNU_HASH`/`DT_HASH`, `DT_RELA`/`DT_REL`, `DT_JMPREL`, `DT_INIT`, and `DT_INIT_ARRAY`. Supports `R_X86_64_{RELATIVE,GLOB_DAT,JUMP_SLOT,64,IRELATIVE}` and `R_AARCH64_{RELATIVE,GLOB_DAT,JUMP_SLOT,ABS64,IRELATIVE}`.
4. **SONAME Interception:** Intercepts standard Android NDK SONAMEs (`libc.so`, `libm.so`, `libdl.so`, `liblog.so`, `libandroid.so`, `libjnigraphics.so`, `libEGL.so`, `libGLESv2.so`, `libGLESv3.so`, `libvulkan.so`, `libz.so`, `libOpenSLES.so`) and resolves their imports directly to `bloodsim`'s Bionic shim export tables.
5. **Lifecycle:** Tracks `dlopen` / `dlsym` / `dlclose` refcounts and invokes `JNI_OnLoad(JavaVM*, void*)` inside a `JNIEnv` frame bound to `packages/vm-core`.

---

## 3. Linux (`x86_64` & `arm64`) Strategy

- **ABI Match:** Both host and guest use ELF + System V ABI — zero calling-convention translation required.
- **Struct & Constant Shimming:** Bionic and glibc disagree on `errno` codes, `struct stat`/`stat64`, `sigset_t`, `pthread_mutex_t` sizes, `O_*` flags, `mmap` flags, and `fcntl` commands. Shims translate fields bidirectionally and synchronize `__errno` pointers across calls.
- **`__bionic` TLS & `arm64` Thread Pointer Rewrite:** On Linux `arm64`, glibc exclusively owns `tpidr_el0`. When loading `.text` segments of `arm64-v8a` `.so` files, `packages/elf-abi` scans for `mrs xN, tpidr_el0` instructions and patches them to invoke a fast Blood TLS-block lookup stub (or trampoline pointing to a dedicated guest TLS descriptor stored off the host TLS key).
- **W^X Guard:** Intercepts guest `mprotect` requests that would simultaneously set `PROT_WRITE | PROT_EXEC` or strip execute permissions from shim code pages.

---

## 4. macOS Apple Silicon (`arm64`) Strategy

- **16 KB Page Alignment & W^X:** Apple Silicon enforces 16 KB hardware pages and forbids simultaneous writable + executable memory (`PROT_WRITE | PROT_EXEC`).
  - Code segments are mapped via `MAP_JIT` or staged `RW` → copied/relocated/patched → flipped to `RX`.
  - Any `mprotect` write toggle uses `pthread_jit_write_protect_np` safely around dynamic patching (never allowing guest code to strip host execute flags).
  - APK `.so` libraries compiled for 4 KB segment overlap emit an actionable `bloodsim compat` diagnostic when segments cannot map cleanly on 16 KB pages.
- **Apple ARM64 Variadic ABI Trampolines:** Android AAPCS64 passes variadic arguments in registers (`x0–x7`, `v0–v7`), whereas Apple's ARM64 ABI passes variadic arguments **on the stack**. Every variadic JNI call (`CallObjectMethod`, `NewObject`, `syslog`, `printf`, `fcntl`, `open`, `ioctl`) routes through a **dynamic trampoline table** emitted at runtime by Blood, converting register args to stack layout (or targeting `Call*MethodA(jvalue*)` internally).
- **`pthread_cond_timedwait` Monotonic Clock Fix:** macOS interprets `CLOCK_MONOTONIC` deadlines as wall clock in certain pthread paths, causing immediate wake-ups and 100% CPU spin loops (observed in WebRTC/Hermes). The Bionic shim converts monotonic deadlines into relative timed waits using `pthread_cond_timedwait_relative_np`.
- **Locale Safety:** Never invoke host `setlocale()` on running simulator threads; isolate locale state inside Blood's `SimLocale` table.

---

## 5. Windows Native (`x86_64`) Strategy — Phase 4

Running Linux Android `x86_64` `.so` libraries natively inside a Windows PE process without WSL or Docker requires solving **four hard systems boundaries**. All machine-code trampolines and rewriters are emitted directly by pure Blood bytes into `VirtualAlloc(PAGE_READWRITE)` → `VirtualProtect(PAGE_EXECUTE_READ)` memory via `packages/ffi-external` ([ADR-0005](adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md)).

### 5.1 Dynamic System V ↔ Microsoft x64 ABI Trampoline Emitter
Linux `.so` code uses the **System V AMD64 ABI**; Blood/Win32 host code uses the **Microsoft x64 ABI**.

| Property | System V AMD64 (Guest `.so`) | Microsoft x64 (Host Blood/Win32) |
| :--- | :--- | :--- |
| Integer arg regs | `rdi`, `rsi`, `rdx`, `rcx`, `r8`, `r9` | `rcx`, `rdx`, `r8`, `r9` |
| Float/SIMD arg regs | `xmm0`–`xmm7` | `xmm0`–`xmm3` (positional with int) |
| Shadow space (home space) | None (0 bytes) | **32 bytes mandatory** before `call` |
| Extra callee-saved regs | `rbx`, `rbp`, `r12`–`r15` | `rbx`, `rbp`, `r12`–`r15` + **`rsi`, `rdi`, `xmm6`–`xmm15`** |
| Stack alignment at `call` | 16-byte before `call` | 16-byte before `call` |
| Red zone | **128 bytes below `rsp`** | None (interrupts/Win32 may clobber) |

**Emitter Design:**
- For every **Host→Guest** boundary (`JNI_OnLoad`, `Java_*` native methods, `.init_array`, pthread start routine), emit a typed `MS64 → SysV` thunk: save `rsi`, `rdi`, `xmm6–xmm15`, shuffle args `rcx..r9` → `rdi..rcx` (plus stack overflow args), align `rsp` to 16 bytes, `call` guest, restore callee-saved registers.
- For every **Guest→Host** boundary (Bionic shim exports, `JNIEnv` function table entries, `JavaVM` vtable), emit a typed `SysV → MS64` thunk: map `rdi..r9` → `rcx..r9`, reserve **32-byte shadow space** + 16-byte stack alignment (also avoiding guest red-zone corruption), `call` Blood/Win32 shim, return `rax`/`xmm0`.
- **Variadic calls (`va_list`):** Handled via dedicated per-signature stubs converting SysV `va_list` struct (24-byte register-save area) to flat Win64 `jvalue[]` / `va_list` before entering Blood.

### 5.2 `%fs:` TLS & Stack Canary (`%fs:0x28`) Binary Rewriter
On Linux `x86_64`, compiled `.so` functions constantly emit segment-prefix `0x64` (`%fs:`) instructions for:
- Stack-protector canary checks (`mov rax, fs:0x28`), and
- Thread-local storage (`mov rdi, fs:0x0` + negative offsets for `errno`, bionic `pthread_internal_t`, C++ `thread_local`).

Windows `x64` **does not permit user-mode modification of `FS` base** (Windows reserves `GS` for the TEB). Therefore, at ELF load time, `packages/elf-abi` runs a **linear/CFG-validated x86-64 disassembler & binary rewriter** over `.text` segments:
1. Locate all instructions carrying the `0x64` (`FS`) segment override prefix.
2. Allocate a per-thread **Guest TLS Block** (containing stack canary at `+0x28`, self-pointer at `+0x00`, guest `errno`, and ELF `PT_TLS` slots) anchored in a reserved Windows `TlsAlloc()` slot (accessible via `gs:[0x1480 + slot*8]` or `TlsGetValue`).
3. **In-place / Trampoline Rewrite:**
   - Replace `mov reg, fs:0x28` (9 bytes) directly or patch via a 5-byte relative `jmp` into an adjacent RX rewrite cave allocated right next to `.text` (within ±2 GiB for `rel32` jumps!) that loads the thread's Guest TLS Block pointer from `gs:[TEB_TLS_OFFSET]`, performs the original load/store safely with all flags & registers preserved, and jumps back.
   - Any unrecognized/self-modifying `%fs:` pattern fails closed in `bloodsim compat` with exact offset diagnostics.

### 5.3 Bionic-to-Win32 Shim Mapping
| Bionic / Linux API | Windows Native Backing |
| :--- | :--- |
| `mmap` / `munmap` / `mprotect` | `VirtualAlloc` / `VirtualFree` / `VirtualProtect` / `CreateFileMappingW` |
| `futex` (`FUTEX_WAIT`/`WAKE`) | `WaitOnAddress` / `WakeByAddressSingle` / `WakeByAddressAll` |
| `pthread_mutex_t` / `cond_t` / `rwlock_t` | `SRWLOCK` / `CONDITION_VARIABLE` |
| `pthread_create` / `join` / TLS | `CreateThread` (wrapped in `MS64 → SysV` entry thunk) + Guest TLS Block init |
| `epoll` / `poll` / `eventfd` | `wepoll`-style IOCP reactor / `WSAPoll` + loopback pipe/event |
| `clock_gettime` | `QueryPerformanceCounter` (monotonic) / `GetSystemTimePreciseAsFileTime` (realtime) |
| `open`/`read`/`write`/`stat` | Routed through `SimFs` / Win32 wide-path APIs |
| `dlopen` / `dlsym` / `dladdr` | Internal `elf-abi` module registry (falls back to host DLL only for allow-listed ANGLE/Skia/WebView) |

### 5.4 Strict DWARF vs. Windows SEH Exception Boundary
Linux `.so` binaries unwind C++ exceptions using **DWARF `.eh_frame` (`libc++abi`/`libunwind`)**, which is incompatible with Windows **SEH (`.pdata`/`.xdata`)**.
- **Invariant:** C++ exceptions inside the ELF guest world remain **100% inside the ELF world** (resolved by guest `libc++abi`).
- Every `MS64 → SysV` JNI boundary installs a trap/catch guard so **no DWARF exception may ever unwind across a trampoline into host Blood/Win64 frames**; uncaught guest aborts translate cleanly into VM Java exceptions (`UnsatisfiedLinkError` / `RuntimeException`) or controlled session termination.
- Likewise, Blood traps never unwind directly into guest `.so` frames.

---

## 6. Third-Party Engine Bring-Up Checklists

### React Native (`libhermes.so`, Phase 3 Linux/macOS → Phase 4 Windows)
- Verify bundled `index.android.bundle` loads from `assets/` without requiring Metro.
- Confirm `pthread_create` triggers clean Mode A → Mode B escalation.
- Verify `libhermes.so`, `libfbjni.so`, `libreactnativejni.so`, `libfolly_runtime.so` `DT_NEEDED` graph and `JNI_OnLoad` registration.
- Validate `Choreographer` frame ticks drive RN animations smoothly in both `LiveAttached` and `SemanticOnly`.

### Flutter (`libflutter.so`, Phase 4)
- Confirm Dart UI, Raster, and IO OS threads start cleanly via Bionic `pthread` shims and register `SurfaceTexture` with ANGLE/SwiftShader.
- Validate `Skia`/`Impeller` GLES3 context creation, swap-buffer delivery to Unified Offscreen Framebuffer, and headless SwiftShader PNG parity.
- Preserve debug VM service forwarding for hot reload in `LiveAttached` desktop mode.
