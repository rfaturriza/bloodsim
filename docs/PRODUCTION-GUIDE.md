# Production Adoption Guide — `bloodsim`

This guide covers installing `bloodsim`, running all 5 supported Android frameworks, wiring headless CI pipelines, connecting AI coding agents via MCP, and enabling code signing/notarization on macOS and Windows.

---

## 1. Installation

### macOS & Linux (Homebrew)
```bash
brew install rfaturriza/tap/bloodsim
bloodsim --version
```

### Windows `x86_64` (Scoop or Winget)
```powershell
# Scoop
scoop bucket add rfaturriza https://github.com/rfaturriza/scoop-bucket
scoop install bloodsim

# Winget
winget install rfaturriza.bloodsim
```

### Direct Release Archive (SHA-256 Verified)
Download the matching archive and `.sha256` file from [GitHub Releases](https://github.com/rfaturriza/bloodsim/releases):
```bash
# Linux x86_64 / macOS arm64
shasum -a 256 -c bloodsim-v1.0.0-macos-arm64.tar.gz.sha256
tar -xzf bloodsim-v1.0.0-macos-arm64.tar.gz
./bloodsim --version
```

---

## 2. Framework Quickstarts

| Framework | Headless Test Command | Interactive Studio / Human Takeover |
| :--- | :--- | :--- |
| **Android XML / Views** | `bloodsim test app-debug.apk --parallel auto` | `bloodsim serve app-debug.apk --port 8080` |
| **Jetpack Compose + Material3** | `bloodsim test compose-app.apk --timeout-ms 15000` | `bloodsim serve compose-app.apk --port 8080` |
| **Flutter (3.24.x–3.29.x AOT)** | `bloodsim test app-x86_64-release.apk` | `bloodsim serve app-x86_64-release.apk --port 8080` |
| **React Native (Metro / HBC v84–v96)** | `bloodsim test rn-release.apk` | `bloodsim serve rn-release.apk --port 8080` |
| **Android WebView (`@JavascriptInterface`)** | `bloodsim test webview-app.apk` | `bloodsim serve webview-app.apk --port 8080` *(opens live browser iframe)* |

### Recording & Replaying Deterministic `.simrec` Traces
```bash
# 1. Record a trace interactively in BloodSim Studio and click Export (.simrec),
#    or export via MCP `recording_export`.
# 2. Replay deterministically in CI (0-drift check):
bloodsim replay journey.simrec --apk app-debug.apk

# 3. Optional: diff the identical trace against a live Android Emulator:
python3 scripts/ui-trace-diff.py --bloodsim bloodsim --apk app-debug.apk --simrec journey.simrec --emulator emulator-5554
```

---

## 3. CI Integration Recipes

### GitHub Actions
```yaml
name: android-ui-tests
on: [push, pull_request]
jobs:
  bloodsim-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Build APK
        run: ./gradlew assembleDebug
      - name: Install bloodsim
        run: |
          curl -fsSLO https://github.com/rfaturriza/bloodsim/releases/download/v1.0.0/bloodsim-v1.0.0-linux-x86_64.tar.gz
          tar -xzf bloodsim-v1.0.0-linux-x86_64.tar.gz
          chmod +x bloodsim
      - name: Run deterministic UI & compatibility checks
        run: |
          ./bloodsim compat app/build/outputs/apk/debug/app-debug.apk --json
          ./bloodsim test app/build/outputs/apk/debug/app-debug.apk --parallel auto --timeout-ms 30000
```

### GitLab CI
```yaml
bloodsim_ui_test:
  image: ubuntu:24.04
  script:
    - curl -fsSLO https://github.com/rfaturriza/bloodsim/releases/download/v1.0.0/bloodsim-v1.0.0-linux-x86_64.tar.gz
    - tar -xzf bloodsim-v1.0.0-linux-x86_64.tar.gz
    - ./bloodsim test app/build/outputs/apk/debug/app-debug.apk --parallel auto --timeout-ms 30000
```

---

## 4. AI Coding Agent MCP Setup

`bloodsim` speaks MCP JSON-RPC 2.0 over `stdio` (`bloodsim run <app.apk> --headless --mcp`) exposing all 17 frozen `v1` tools (`ui_tree`, `tap`, `swipe`, `type_text`, `press_key`, `checkpoint_create`, `checkpoint_rewind`, `screenshot`, `recording_export`, etc.).

### Portable Agent Skill & Thin Plugin Manifests
The repository ships a zero-runtime-overhead Agent Skill and thin plugin manifests that bundle the MCP server with BloodSim's deterministic testing workflow (`ui_tree`-first inspection, `<1 ms` CoW `checkpoint_create`/`checkpoint_rewind`, `wait_idle`/`advance_clock`, and `.simrec` exports):

- **Portable Skill:** [`skills/bloodsim/SKILL.md`](../skills/bloodsim/SKILL.md) (works with Claude Code, Gemini CLI, Cursor, Codex, and Windsurf)
- **Standard MCP Manifest:** [`.mcp.json`](../.mcp.json)
- **Claude Code Plugin Manifest:** [`.claude-plugin/plugin.json`](../.claude-plugin/plugin.json)
- **Gemini CLI Extension Manifest:** [`gemini-extension.json`](../gemini-extension.json)

### Claude Desktop / Cursor (`mcp.json`)
```json
{
  "mcpServers": {
    "bloodsim": {
      "command": "bloodsim",
      "args": ["run", "/path/to/app-debug.apk", "--headless", "--mcp"]
    }
  }
}
```

### Gemini CLI (`settings.json`)
```json
{
  "mcpServers": {
    "bloodsim": {
      "command": "bloodsim",
      "args": ["run", "/path/to/app-debug.apk", "--headless", "--mcp"],
      "timeout": 30000
    }
  }
}
```

---

## 5. Code Signing & Notarization (Official Maintainer Releases)

`.github/workflows/release.yml` automatically attaches **GitHub SLSA Build Provenance Attestations** to every release archive and supports opt-in native signing when the following repository secrets are configured:

- **macOS (`macos-arm64`)**:
  - `APPLE_CERT_P12_BASE64`: Base64-encoded Developer ID Application `.p12` certificate
  - `APPLE_CERT_PASSWORD`: Export password for the `.p12` certificate
  - `APPLE_DEVELOPER_ID`: Signing identity (e.g., `Developer ID Application: Name (TEAMID)`)
  - When set, `release.yml` imports the certificate into a temporary keychain, runs `codesign --force --options runtime --timestamp`, and verifies with `codesign --verify --strict`.
- **Windows (`windows-x86_64`)**:
  - `WINDOWS_CERT_PFX_BASE64`: Base64-encoded Authenticode `.pfx` certificate
  - `WINDOWS_CERT_PASSWORD`: Password for the `.pfx` certificate
  - When set, `release.yml` signs `bloodsim.exe` via `signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256` before zipping.
