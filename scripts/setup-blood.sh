#!/usr/bin/env bash
set -euo pipefail

BLOOD_VERSION="0.0.26"
INSTALL_DIR="${BLOOD_INSTALL_DIR:-$HOME/.local/blood}"

platform="$(uname -sm)"
case "$platform" in
  "Linux x86_64")
    host="linux-x86_64"
    ext="tar.gz"
    expected_sha256="48d8559540831112ae35d5699db990eec5176566eee8e3ac29505fd34e62c1e6"
    ;;
  "Linux aarch64")
    host="linux-arm64"
    ext="tar.gz"
    expected_sha256="5dfb7513c951b806aa32caf6c2bfedefd07e509571634624f5f27062ad219870"
    ;;
  "Darwin arm64")
    host="macos-arm64"
    ext="tar.gz"
    expected_sha256="d057a989731a975d68da322a5cee546b72dff5a0553ae9a7df0bf3cdbe2bf028"
    ;;
  MINGW*|MSYS*|CYGWIN*)
    host="windows-x86_64"
    ext="zip"
    expected_sha256="99ce754484151e748bb0a02d67c5e2889c25ba56f1b1a805a28bc4d96d3f3cbb"
    ;;
  *)
    echo "error: unsupported platform '$platform' for pinned blood v${BLOOD_VERSION}" >&2
    exit 1
    ;;
esac

if [ -x "$INSTALL_DIR/blood" ] && [ -s "$INSTALL_DIR/std-store/sysroot.k2" ]; then
  current="$("$INSTALL_DIR/blood" --version 2>/dev/null || true)"
  if echo "$current" | grep -q "$BLOOD_VERSION"; then
    echo "ok: blood v${BLOOD_VERSION} already installed at $INSTALL_DIR ($current)"
    exit 0
  fi
  echo "error: existing blood at $INSTALL_DIR does not match v${BLOOD_VERSION} ('$current'). Remove it or set BLOOD_INSTALL_DIR." >&2
  exit 1
fi

if [ -e "$INSTALL_DIR" ] || [ -L "$INSTALL_DIR" ]; then
  echo "error: $INSTALL_DIR exists but is incomplete; remove it before reinstalling." >&2
  exit 1
fi

parent_dir="$(dirname "$INSTALL_DIR")"
mkdir -p "$parent_dir"
tmp="$(mktemp -d "${parent_dir}/.blood-install.XXXXXX")"

cleanup() {
  rc=$?
  if [ -d "$tmp" ] && [ ! -L "$tmp" ]; then
    chmod -R u+w "$tmp" 2>/dev/null || true
    rm -rf "$tmp" || true
  fi
  return "$rc"
}
trap cleanup EXIT

archive="blood-${BLOOD_VERSION}-${host}.${ext}"
url="https://github.com/anomalyco/blood/releases/download/v${BLOOD_VERSION}/${archive}"

echo "Downloading ${archive} from anomalyco/blood v${BLOOD_VERSION}..."
if ! curl -fsSL "$url" -o "$tmp/$archive"; then
  if command -v gh >/dev/null 2>&1; then
    echo "curl failed, retrying via gh release download..."
    gh release download "v${BLOOD_VERSION}" -R anomalyco/blood --pattern "$archive" --dir "$tmp"
  else
    echo "error: failed to download $url" >&2
    exit 1
  fi
fi

echo "Verifying SHA-256 digest (fail-closed)..."
if command -v sha256sum >/dev/null 2>&1; then
  actual_sha256="$(sha256sum "$tmp/$archive" | awk '{print $1}')"
elif command -v shasum >/dev/null 2>&1; then
  actual_sha256="$(shasum -a 256 "$tmp/$archive" | awk '{print $1}')"
else
  echo "error: neither sha256sum nor shasum found" >&2
  exit 1
fi

if [ "$actual_sha256" != "$expected_sha256" ]; then
  echo "error: SHA-256 mismatch for ${archive}" >&2
  echo "  expected: ${expected_sha256}" >&2
  echo "  actual:   ${actual_sha256}" >&2
  exit 1
fi
echo "SHA-256 OK: ${actual_sha256}"

mkdir -m 0755 "$tmp/install"
if [ "$ext" = "tar.gz" ]; then
  tar -tzf "$tmp/$archive" | while IFS= read -r entry; do
    case "$entry" in
      /*|*../*|../*|*/..)
        echo "error: unsafe tar entry '$entry'" >&2
        exit 1
        ;;
    esac
  done
  tar -xzf "$tmp/$archive" -C "$tmp/install"
  if [ ! -x "$tmp/install/blood" ] || [ ! -s "$tmp/install/std-store/sysroot.k2" ]; then
    echo "error: expected blood binary and std-store/sysroot.k2 at archive root" >&2
    exit 1
  fi
else
  unzip -q "$tmp/$archive" -d "$tmp/install"
  if [ ! -f "$tmp/install/blood.exe" ] || [ ! -s "$tmp/install/std-store/sysroot.k2" ]; then
    echo "error: expected blood.exe and std-store/sysroot.k2 at archive root" >&2
    exit 1
  fi
fi

mv "$tmp/install" "$INSTALL_DIR"
echo "Installed blood v${BLOOD_VERSION} to ${INSTALL_DIR}"
"$INSTALL_DIR/blood" --version
