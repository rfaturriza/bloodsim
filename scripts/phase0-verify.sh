#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if ! command -v blood >/dev/null 2>&1; then
  if [ -x "$HOME/.local/blood/blood" ]; then
    export PATH="$HOME/.local/blood:$PATH"
  else
    echo "error: blood compiler not found. Run scripts/setup-blood.sh first." >&2
    exit 1
  fi
fi

echo "==> Blood toolchain: $(blood --version)"

tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/bloodsim-phase0.XXXXXX")"
prod_pid=""
cleanup() {
  rc=$?
  if [ -n "$prod_pid" ] && kill -0 "$prod_pid" 2>/dev/null; then
    kill "$prod_pid" 2>/dev/null || true
    wait "$prod_pid" 2>/dev/null || true
  fi
  rm -rf "$tmp_dir" || true
  return "$rc"
}
trap cleanup EXIT

echo ""
echo "==> [1/4] Spike 1: Pure-Blood W^X executable memory trampoline"
(
  cd "$REPO_ROOT/spikes/phase0/exec-trampoline"
  blood check
  blood test
  blood run
)

echo ""
echo "==> [2/4] Spike 2: Pure-Blood dynamic C-API canvas -> PNG (libcairo.so.2)"
(
  cd "$REPO_ROOT/spikes/phase0/c-api-canvas"
  blood check
  blood test
  blood run
  test -s /tmp/bloodsim_phase0_canvas.png
)

echo ""
echo "==> [3/4] Spike 3: BSIMFB01 Shm triple-buffer ring + live attach/detach/re-attach"
shm_bin="$tmp_dir/bloodsim_shm_ipc"
(
  cd "$REPO_ROOT/spikes/phase0/shm-ipc"
  blood check
  blood test
  blood build shm_ipc.main -o "$shm_bin"
)
"$shm_bin" selftest
port="${BLOODSIM_PHASE0_PORT:-19879}"
prod_log="$tmp_dir/prod.log"
"$shm_bin" producer "$port" >"$prod_log" 2>&1 &
prod_pid=$!
ready=0
for _ in $(seq 1 100); do
  if grep -q "READY $port" "$prod_log" 2>/dev/null; then
    ready=1
    break
  fi
  sleep 0.05
done
if [ "$ready" -ne 1 ]; then
  echo "error: shm_ipc producer failed to become READY on port $port" >&2
  cat "$prod_log" >&2 || true
  exit 1
fi
"$shm_bin" viewer1 "$port"
"$shm_bin" viewer2 "$port"
wait "$prod_pid"
prod_pid=""
cat "$prod_log"

echo ""
echo "==> [4/4] Spike 4: std.SecureMap, Tasks.Deterministic, bsqlite+MemFs, zip, mcp, binfmt"
(
  cd "$REPO_ROOT/spikes/phase0/stdlib-bench"
  blood check
  blood test
  blood run
)

echo ""
echo "ALL PHASE 0 SPIKES PASSED (Pure Blood v0.0.26, zero local C/asm source files)."
