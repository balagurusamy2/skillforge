<#
.SYNOPSIS
  Upgrade the Skillforge CLI and re-sync many projects in one go (Windows).

.DESCRIPTION
  Finds projects that use Skillforge (folders with .skillforge\config.json) under -Root, or uses
  -Paths, then runs `skillforge update` in each. Locally edited files are kept; the new version is
  written beside them as *.skillforge-new. Prints a summary table.

.EXAMPLE
  .\scripts\update-projects.ps1 -Root C:\Users\me\projects -Upgrade
.EXAMPLE
  .\scripts\update-projects.ps1 -Paths C:\work\app1, C:\work\app2 -DryRun
#>
[CmdletBinding()]
param(
    [string]$Root,
    [string[]]$Paths,
    [switch]$Upgrade,          # reinstall the CLI first (from -Source / clone, or `uv tool upgrade`)
    [string]$Source,
    [int]$Depth = 3,
    [switch]$DryRun
)

# 'Continue' on purpose: in Windows PowerShell 5.1, 'Stop' turns redirected stderr of native
# tools (git, uv) into terminating errors. Exit codes are checked explicitly instead.
$ErrorActionPreference = 'Continue'
function Test-Cmd([string]$name) { return [bool](Get-Command $name -ErrorAction SilentlyContinue) }

if ($Upgrade) {
    Write-Host '== Upgrade Skillforge CLI' -ForegroundColor Cyan
    if (-not $Source -and $PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot '..\pyproject.toml'))) {
        $Source = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
    }
    if ($Source) { uv tool install --force --reinstall $Source } else { uv tool upgrade skillforge }
    if ($LASTEXITCODE -ne 0) { Write-Host 'upgrade failed' -ForegroundColor Red; exit 1 }
}
if (-not (Test-Cmd 'skillforge')) { Write-Host 'skillforge not found: run scripts\install.ps1' -ForegroundColor Red; exit 1 }
Write-Host ("skillforge " + (skillforge --version))

$targets = @()
if ($Paths) { $targets += $Paths | ForEach-Object { (Resolve-Path $_).Path } }
if ($Root) {
    $targets += Get-ChildItem -Path $Root -Directory -Recurse -Depth $Depth -Force -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -eq '.skillforge' -and (Test-Path (Join-Path $_.FullName 'config.json')) } |
        ForEach-Object { $_.Parent.FullName }
}
$targets = $targets | Sort-Object -Unique
if (-not $targets) { Write-Host 'no Skillforge projects found (use -Root or -Paths)' -ForegroundColor Yellow; exit 0 }

$rows = @()
foreach ($t in $targets) {
    Write-Host "`n== $t" -ForegroundColor Cyan
    Push-Location $t
    try {
        $updArgs = @('update')
        if ($DryRun) { $updArgs += '--dry-run' }
        $out = & skillforge @updArgs 2>&1 | Out-String
        $ok = ($LASTEXITCODE -eq 0)
        Write-Host $out
        $kept = ([regex]::Matches($out, '(?m)^\s+keep\s')).Count
        $written = if ($out -match '(\d+) written') { $Matches[1] } else { '?' }
        $rows += [pscustomobject]@{ Project = $t; Result = $(if ($ok) { 'ok' } else { 'FAILED' }); Written = $written; KeptLocalEdits = $kept }
    }
    finally { Pop-Location }
}
Write-Host "`n== Summary" -ForegroundColor Cyan
$rows | Format-Table -AutoSize
if ($rows | Where-Object { $_.KeptLocalEdits -gt 0 }) {
    Write-Host 'Review *.skillforge-new files next to locally edited files and merge what you want.' -ForegroundColor Yellow
}
