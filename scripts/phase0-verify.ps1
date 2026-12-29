#Requires -Version 5.1
$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
if (-not (Get-Command blood -ErrorAction SilentlyContinue)) {
    foreach ($cand in @(
        (Join-Path $env:LOCALAPPDATA "blood"),
        (Join-Path $env:LOCALAPPDATA "blood\bin")
    )) {
        if (Test-Path (Join-Path $cand "blood.exe")) {
            $env:PATH = "$cand;$env:PATH"
            break
        }
    }
}

Write-Host "==> Blood toolchain: $(blood --version)"

function Invoke-Spike([string]$RelPath) {
    Push-Location (Join-Path $RepoRoot $RelPath)
    try {
        blood check
        if ($LASTEXITCODE -ne 0) { throw "blood check failed in $RelPath" }
        blood test
        if ($LASTEXITCODE -ne 0) { throw "blood test failed in $RelPath" }
        blood run
        if ($LASTEXITCODE -ne 0) { throw "blood run failed in $RelPath" }
    } finally {
        Pop-Location
    }
}

Write-Host ""
Write-Host "==> [1/2] Spike 1: Pure-Blood VirtualAlloc RW->RX MS x64 trampoline"
Invoke-Spike "spikes\phase0\exec-trampoline"

Write-Host ""
Write-Host "==> [2/2] Spike 4: std.SecureMap, Tasks.Deterministic, bsqlite+MemFs, zip, mcp, binfmt"
Invoke-Spike "spikes\phase0\stdlib-bench"

Write-Host ""
Write-Host "ALL WINDOWS x86_64 PHASE 0 SPIKES PASSED (Pure Blood v0.0.26, zero local C/asm source files)."
