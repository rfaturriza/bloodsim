# `packages/elf-abi`

- **Specification:** [docs/SPEC-CROSSPLATFORM-ABI.md](../../docs/SPEC-CROSSPLATFORM-ABI.md)
- **ADR:** [ADR-0005](../../docs/adr/0005-pure-blood-policy-and-phase-0-escape-hatch.md)
- **Target Phase:** Phase 3 (Linux `x86_64`/`arm64`, macOS `arm64`), Phase 4 (Windows `x86_64`)

## Responsibilities
- Pure-Blood ELF64 parser, segment mapper, relocator (`DT_RELA`/`DT_JMPREL`/`IRELATIVE`), and Android NDK SONAME interceptor.
- Host-ABI compatibility scanner powering `bloodsim compat --json` (including 16 KB alignment warnings on macOS Apple Silicon).
- Bionic shims translating structs, `errno`, and POSIX semantics for Linux (glibc), macOS (`libSystem` + monotonic `pthread_cond_timedwait` fix), and Windows (Win32 `VirtualAlloc`, `WaitOnAddress`, `SRWLOCK`, IOCP/`WSAPoll`).
- Pure-Blood runtime machine-code emitters for macOS `arm64` variadic trampolines and Windows `x86_64` System V ↔ MS x64 trampolines (32-byte shadow space, `xmm6–15` preservation).
- Binary rewriters for Linux `arm64` `tpidr_el0` reads and Windows `x86_64` `%fs:` TLS / `fs:0x28` stack-canary instructions.
- Intercepting guest `pthread_create` to trigger clean Mode A → Mode B escalation inside `vm-core`.

- **Status:** **Phase 3–4 Implemented** (pure Blood, zero `ffi` section, zero `extern service`, zero raw pointers; delegates executable pages & Win64 MS64↔SysV call gates to `packages/ffi-external`)
- **Modules:** `elf64_parser.blood`, `elf64_loader.blood`, `bionic_shim.blood`, `arm64_rewriter.blood`, `win64_abi.blood`, `compat.blood`, `elf_tests.blood`

## Strict Boundaries
- Enforces the strict DWARF-vs-SEH exception boundary at every JNI trampoline (including Windows `x86_64` SysV↔MS64 guard frame & `%fs:` TLS rewriter).
- Delegates OS executable page mapping and `mprotect`/`VirtualProtect` calls strictly to [`packages/ffi-external`](../ffi-external/README.md).
