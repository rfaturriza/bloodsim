#Requires -Version 5.1
[CmdletBinding()]
param(
    [string]$InstallDir = ""
)

$ErrorActionPreference = "Stop"
$BloodVersion = "0.0.26"
$ExpectedSha256 = "99ce754484151e748bb0a02d67c5e2889c25ba56f1b1a805a28bc4d96d3f3cbb"
$Archive = "blood-$BloodVersion-windows-x86_64.zip"
$Url = "https://github.com/anomalyco/blood/releases/download/v$BloodVersion/$Archive"

if ([string]::IsNullOrWhiteSpace($InstallDir)) {
    $InstallDir = Join-Path $env:LOCALAPPDATA "blood"
}

function Find-BloodExe([string]$Root) {
    $candidates = @(
        (Join-Path $Root "blood.exe"),
        (Join-Path $Root "bin\blood.exe")
    )
    foreach ($c in $candidates) {
        if (Test-Path -LiteralPath $c) { return $c }
    }
    return $null
}

$existing = Find-BloodExe $InstallDir
if ($existing) {
    $ver = & $existing --version
    if ($ver -match [regex]::Escape($BloodVersion)) {
        Write-Host "ok: blood v$BloodVersion already installed at $existing ($ver)"
        $bloodDir = Split-Path -Parent $existing
        if ($env:GITHUB_PATH) { $bloodDir | Out-File -FilePath $env:GITHUB_PATH -Encoding utf8 -Append }
        exit 0
    }
    throw "Existing blood at $existing does not match v$BloodVersion ('$ver')."
}

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("blood-install-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    $zipPath = Join-Path $tmp $Archive
    Write-Host "Downloading $Archive from anomalyco/blood v$BloodVersion..."
    Invoke-WebRequest -Uri $Url -OutFile $zipPath -UseBasicParsing

    Write-Host "Verifying SHA-256 digest (fail-closed)..."
    $actual = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $ExpectedSha256) {
        throw "SHA-256 mismatch for $Archive. Expected $ExpectedSha256, got $actual"
    }
    Write-Host "SHA-256 OK: $actual"

    $stage = Join-Path $tmp "stage"
    Expand-Archive -LiteralPath $zipPath -DestinationPath $stage -Force

    $stagedExe = Find-BloodExe $stage
    if (-not $stagedExe) {
        throw "Expected blood.exe at archive root or bin\blood.exe"
    }

    if (Test-Path -LiteralPath $InstallDir) {
        Remove-Item -LiteralPath $InstallDir -Recurse -Force
    }
    $parent = Split-Path -Parent $InstallDir
    if (-not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    Move-Item -LiteralPath $stage -Destination $InstallDir

    $bloodExe = Find-BloodExe $InstallDir
    $bloodDir = Split-Path -Parent $bloodExe
    if ($env:GITHUB_PATH) {
        $bloodDir | Out-File -FilePath $env:GITHUB_PATH -Encoding utf8 -Append
    }
    $env:PATH = "$bloodDir;$env:PATH"
    Write-Host "Installed blood v$BloodVersion to $bloodDir"
    & $bloodExe --version
} finally {
    if (Test-Path -LiteralPath $tmp) {
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
}
