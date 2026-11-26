<#
.SYNOPSIS
  Set up Skillforge in a project folder on Windows (new or existing).

.DESCRIPTION
  - Creates the folder if needed (-Create) and runs `git init -b main` if it isn't a repo (-GitInit)
  - Runs `skillforge init` with your options (falls back to `uv run` from this clone if the CLI
    isn't installed yet)
  - Adds graphify-out/ to .gitignore, shows `skillforge status`, optionally commits (-Commit)

.EXAMPLE
  .\scripts\init-project.ps1 -Path C:\Users\me\projects\demo -Create -GitInit -Profiles java
.EXAMPLE
  .\scripts\init-project.ps1 -Path . -Tools copilot -SkillsLocation github -Commit
.EXAMPLE
  .\scripts\init-project.ps1 -Path ..\legacy-app -Fitness        # also propose architecture rules + baseline
.EXAMPLE
  .\scripts\init-project.ps1 -Path . -Graphify                    # also install Graphify, connect it, add hooks, build the code graph
#>
[CmdletBinding()]
param(
    [string]$Path = '.',
    [string]$Tools = 'claude,copilot',
    [string]$Profiles = 'auto',                     # auto | none | java,python,angular
    [ValidateSet('auto', 'claude', 'github')]
    [string]$SkillsLocation = 'auto',
    [switch]$Create,                                # create the folder if it doesn't exist
    [switch]$GitInit,                               # git init -b main if not a repo
    [switch]$Commit,                                # commit the Skillforge files
    [switch]$Fitness,                               # fitness.py init + baseline (existing code)
    [switch]$Graphify,                              # skillforge graphify setup + build
    [switch]$Force,                                 # overwrite locally edited Skillforge files
    [switch]$DryRun
)

# 'Continue' on purpose: in Windows PowerShell 5.1, 'Stop' turns redirected stderr of native
# tools (git, uv) into terminating errors. Exit codes are checked explicitly instead.
$ErrorActionPreference = 'Continue'
function Write-Step([string]$m) { Write-Host "`n== $m" -ForegroundColor Cyan }
function Write-Ok([string]$m)   { Write-Host "  OK  $m" -ForegroundColor Green }
function Write-Warn2([string]$m) { Write-Host "  !!  $m" -ForegroundColor Yellow }
function Stop-Init([string]$m)  { Write-Host "  XX  $m" -ForegroundColor Red; exit 1 }
function Test-Cmd([string]$name) { return [bool](Get-Command $name -ErrorAction SilentlyContinue) }

# How to call Skillforge: installed CLI, else `uv run` from the clone this script lives in.
$CloneRoot = $null
if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot '..\pyproject.toml'))) {
    $CloneRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
}
function Get-Python {
    foreach ($c in @(@('python'), @('py', '-3'), @('python3'))) {
        if (Test-Cmd $c[0]) {
            $extra = @(); if ($c.Count -gt 1) { $extra = $c[1..($c.Count - 1)] }
            $v = & $c[0] @extra -c "import sys; print(sys.version_info >= (3, 10))" 2>$null
            if ($LASTEXITCODE -eq 0 -and "$v".Trim() -eq 'True') { return , $c }
        }
    }
    return $null
}
function Invoke-Skillforge([string[]]$ArgList) {
    # 1) installed CLI  2) this clone with plain Python (no build, works offline)  3) uv run from the clone
    if (Test-Cmd 'skillforge') {
        & skillforge @ArgList
    }
    elseif ($CloneRoot -and ($py = Get-Python)) {
        $old = $env:PYTHONPATH
        $env:PYTHONPATH = (Join-Path $CloneRoot 'src')
        $extra = @(); if ($py.Count -gt 1) { $extra = $py[1..($py.Count - 1)] }
        & $py[0] @extra -m skillforge.cli @ArgList
        $env:PYTHONPATH = $old
    }
    elseif ($CloneRoot -and (Test-Cmd 'uv')) {
        & uv run --project $CloneRoot skillforge @ArgList
    }
    else { Stop-Init 'skillforge not found. Run scripts\install.ps1 first.' }
    if ($LASTEXITCODE -ne 0) { Stop-Init "skillforge $($ArgList -join ' ') failed" }
}

# ---------------------------------------------------------------- folder + git
Write-Step 'Project folder'
if (-not (Test-Path $Path)) {
    if ($Create) { New-Item -ItemType Directory -Path $Path | Out-Null }
    else { Stop-Init "$Path does not exist (add -Create to create it)" }
}
$Project = (Resolve-Path $Path).Path
Set-Location $Project
Write-Ok $Project

$isRepo = $false
if (Test-Cmd 'git') {
    git rev-parse --is-inside-work-tree 2>$null | Out-Null
    $isRepo = ($LASTEXITCODE -eq 0)
}
if (-not $isRepo) {
    if ($GitInit -and (Test-Cmd 'git')) {
        git init -b main 2>$null | Out-Null
        if ($LASTEXITCODE -ne 0) { git init | Out-Null; git checkout -b main 2>$null | Out-Null }
        Write-Ok 'git repository created (branch main)'
        $isRepo = $true
    }
    else {
        Write-Warn2 'not a git repository (add -GitInit). Impact analysis and spec-verify need git.'
    }
}

# ---------------------------------------------------------------- skillforge init
Write-Step 'skillforge init'
$initArgs = @('init', '--tools', $Tools, '--profiles', $Profiles, '--skills-location', $SkillsLocation)
if ($Force) { $initArgs += '--force' }
if ($DryRun) { $initArgs += '--dry-run' }
Invoke-Skillforge $initArgs
if ($DryRun) { Write-Ok 'dry run only: nothing written'; exit 0 }

# ---------------------------------------------------------------- .gitignore
$gi = Join-Path $Project '.gitignore'
$want = @('graphify-out/')
$have = @()
if (Test-Path $gi) { $have = Get-Content $gi }
$add = $want | Where-Object { $have -notcontains $_ }
if ($add) {
    Add-Content -Path $gi -Value (@('', '# Skillforge / Graphify local cache') + $add)
    Write-Ok ".gitignore: added $($add -join ', ')"
}

# ---------------------------------------------------------------- fitness (existing code)
if ($Fitness) {
    Write-Step 'Architecture fitness rules'
    $hasCode = Get-ChildItem -Recurse -File -Include *.java, *.kt, *.py, *.ts -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -notmatch '\\(node_modules|target|build|dist|\.venv|\.git)\\' } |
        Select-Object -First 3
    if ($hasCode) {
        Invoke-Skillforge @('run', 'architecture-fit/fitness.py', 'init')
        Invoke-Skillforge @('run', 'architecture-fit/fitness.py', 'baseline')
        Write-Ok 'review .skillforge\architecture.json: it should describe the architecture you WANT'
    }
    else {
        Write-Warn2 'no source code yet: run this again with -Fitness after the first feature'
    }
}

# ---------------------------------------------------------------- graphify
if ($Graphify) {
    Write-Step 'Graphify (code knowledge graph)'
    if ($isRepo) { Invoke-Skillforge @('graphify', 'setup') }
    else { Invoke-Skillforge @('graphify', 'setup', '--no-hooks'); Write-Warn2 'not a git repo: no refresh hooks' }
    Invoke-Skillforge @('graphify', 'build')
}

# ---------------------------------------------------------------- status + commit
Write-Step 'Status'
Invoke-Skillforge @('status')

if ($Commit -and $isRepo) {
    Write-Step 'Commit'
    $paths = @('AGENTS.md', 'CLAUDE.md', '.github', '.claude', '.skillforge', '.mcp.json', '.vscode/mcp.json', '.gitignore') |
        Where-Object { Test-Path $_ }
    git add -- $paths
    git commit -m 'chore: add Skillforge AI setup' 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Ok 'committed' } else { Write-Warn2 'nothing to commit (or git user.name/user.email not set)' }
}

Write-Step 'Next'
Write-Host '  Open the folder in VS Code (Copilot) or run `claude` here.'
Write-Host '  Start a feature:  skillforge new-feature "My feature" --source <issue URL>   then  /spec  /plan  /tasks  /implement-task  /spec-verify'
