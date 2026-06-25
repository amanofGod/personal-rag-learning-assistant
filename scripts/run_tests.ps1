param(
    [string]$BaseTemp = ".tmp\qa-local"
)

$ErrorActionPreference = "Stop"

$python = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

& $python -m pytest tests -q --basetemp $BaseTemp
