<#
.SYNOPSIS
  Install or upgrade the Skillforge CLI on Windows (uses uv).

.DESCRIPTION
  Source, in order of precedence:
    -Source   any uv source: a local path, or git+https://github.com/<org>/skillforge[@ref]
    -Repo     GitHub owner/repo (with optional -Ref branch/tag/commit)
    (none)    the Skillforge clone this script lives in

  Steps: check/install uv -> check git -> uv tool install --force --reinstall -> put uv's tool folder on PATH
  -> verify `skillforge --version` -> check python3 (used by skill scripts) and explain fixes.
  Works in Windows PowerShell 5.1 and PowerShell 7.

.EXAMPLE
  # from a clone
  git clone https://github.com/<org>/skillforge; cd skillforge
  powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1

.EXAMPLE
  # straight from GitHub, pinned to a tag
  .\install.ps1 -Repo <org>/skillforge -Ref v0.3.0

.EXAMPLE
  # one-liner without cloning (script block form, so parameters work)
  & ([scriptblock]::Create((irm https://raw.githubusercontent.com/<org>/skillforge/main/scripts/install.ps1))) -Repo <org>/skillforge
#>
[CmdletBinding()]
param(
    [string]$Source,
    [string]$Repo = $env:SKILLFORGE_REPO,
    [string]$Ref = $env:SKILLFORGE_REF,
    [switch]$InstallUv,       # install uv without asking if it's missing
    [switch]$Yes              # answer yes to all prompts
)

# 'Continue' on purpose: in Windows PowerShell 5.1, 'Stop' turns redirected stderr of native
# tools (git, uv) into terminating errors. Exit codes are checked explicitly instead.
$ErrorActionPreference = 'Continue'

function Write-Step([string]$m) { Write-Host "`n== $m" -ForegroundColor Cyan }
function Write-Ok([string]$m)   { Write-Host "  OK  $m" -ForegroundColor Green }
function Write-Warn2([string]$m) { Write-Host "  !!  $m" -ForegroundColor Yellow }
function Stop-Install([string]$m) { Write-Host "  XX  $m" -ForegroundColor Red; exit 1 }
function Test-Cmd([string]$name) { return [bool](Get-Command $name -ErrorAction SilentlyContinue) }
function Confirm-Yes([string]$q) {
    if ($Yes) { return $true }
    $a = Read-Host "$q [y/N]"
    return ($a -match '^(y|yes)$')
}
function Update-SessionPath {
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$user;$machine"
    $local = Join-Path $HOME '.local\bin'
    if ((Test-Path $local) -and ($env:Path -notlike "*$local*")) { $env:Path = "$local;$env:Path" }
}

# ---------------------------------------------------------------- 1. source
Write-Step 'Skillforge source'
if (-not $Source) {
    if ($Repo) {
        $Source = "git+https://github.com/$Repo"
        if ($Ref) { $Source = "$Source@$Ref" }
    }
    elseif ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot '..\pyproject.toml'))) {
        $Source = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
    }
    else {
        Stop-Install 'No source. Use -Repo <org>/skillforge, -Source <path|git+url>, or run this script from a Skillforge clone.'
    }
}
Write-Ok "installing from: $Source"

# ---------------------------------------------------------------- 2. uv
Write-Step 'uv'
if (-not (Test-Cmd 'uv')) {
    Write-Warn2 'uv is not installed (https://docs.astral.sh/uv/).'
    if ($InstallUv -or (Confirm-Yes 'Install uv now?')) {
        if (Test-Cmd 'winget') {
            winget install --id astral-sh.uv -e --accept-source-agreements --accept-package-agreements
        }
        else {
            powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
        }
        Update-SessionPath
        if (-not (Test-Cmd 'uv')) { Stop-Install 'uv installed but not on PATH yet: open a new terminal and run this script again.' }
    }
    else {
        Stop-Install 'uv is required. Install it (winget install astral-sh.uv) and run this script again.'
    }
}
Write-Ok ("uv " + ((uv --version) -replace '^uv\s+', ''))

# ---------------------------------------------------------------- 3. git
Write-Step 'git'
if (Test-Cmd 'git') {
    Write-Ok ((git --version) -replace '^git version\s+', 'git ')
}
elseif ($Source -like 'git+*') {
    Stop-Install 'git is required to install from a git URL (winget install Git.Git).'
}
else {
    Write-Warn2 'git not found: Skillforge installs, but `skillforge add`, impact analysis and spec-verify need git.'
}

# ---------------------------------------------------------------- 4. install
Write-Step 'Install Skillforge (uv tool install --force --reinstall)'
# --reinstall: rebuild even when the version number didn't change (local edits, same branch)
uv tool install --force --reinstall $Source
if ($LASTEXITCODE -ne 0) { Stop-Install 'uv tool install failed (see output above). Behind a proxy? Set HTTPS_PROXY, and UV_SYSTEM_CERTS=1 if your company uses its own certificates.' }

# make sure uv's tool bin folder is on PATH (this session and future ones)
uv tool update-shell | Out-Null
Update-SessionPath
try { $bin = (uv tool dir --bin) 2>$null } catch { $bin = $null }
if ($bin -and ($env:Path -notlike "*$bin*")) { $env:Path = "$bin;$env:Path" }

# ---------------------------------------------------------------- 5. verify
Write-Step 'Verify'
if (-not (Test-Cmd 'skillforge')) { Stop-Install 'skillforge is not on PATH. Open a new terminal and run: skillforge --version' }
$ver = (skillforge --version)
Write-Ok "skillforge $ver"

# ---------------------------------------------------------------- 6. python3 for skill scripts
Write-Step 'python3 (used by skill scripts)'
$py3ok = $false
if (Test-Cmd 'python3') {
    try {
        $out = & python3 -c "import sys; print(sys.version_info[0])" 2>$null
        $py3ok = ($LASTEXITCODE -eq 0 -and "$out".Trim() -eq '3')
    } catch { $py3ok = $false }
}
if ($py3ok) {
    Write-Ok 'python3 works'
}
else {
    Write-Warn2 'python3 does not run a real Python here (often the Microsoft Store alias).'
    Write-Host  '      Skill scripts still work through Skillforge:  skillforge run impact-analysis/changes.py'
    Write-Host  '      Or fix python3: Settings > Apps > Advanced app settings > App execution aliases >'
    Write-Host  '      turn OFF "python3.exe" and "python.exe", then install Python (winget install Python.Python.3.12).'
}

Write-Step 'Done'
Write-Host '  Next, in a project folder:'
Write-Host '    skillforge init                       # or scripts\init-project.ps1 -Path <project> -GitInit'
Write-Host '    skillforge status; skillforge list'
