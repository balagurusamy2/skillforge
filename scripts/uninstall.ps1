<#
.SYNOPSIS
  Uninstall the Skillforge CLI (Windows). Project files (AGENTS.md, .github/, .claude/, .skillforge/)
  are left untouched: they belong to each repository and are committed there.
#>
[CmdletBinding()]
param()
# 'Continue' on purpose: in Windows PowerShell 5.1, 'Stop' turns redirected stderr of native
# tools (git, uv) into terminating errors. Exit codes are checked explicitly instead.
$ErrorActionPreference = 'Continue'
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { Write-Host 'uv not found; nothing to do.'; exit 0 }
uv tool uninstall skillforge
if ($LASTEXITCODE -eq 0) { Write-Host 'Skillforge CLI removed. Project files were not changed.' -ForegroundColor Green }
