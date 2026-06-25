param(
    [string]$BaseTemp = ".tmp\qa-final"
)

$ErrorActionPreference = "Stop"

$python = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

$mojibakePattern = @(
    [char]0x93C2,
    [char]0x701B,
    [char]0x7EE0,
    [char]0x6D93,
    [char]0x7F02,
    [char]0x52D7
) -join "|"
$mojibake = Select-String -Path app\**\*.py,frontend\**\*.js -Pattern $mojibakePattern
if ($mojibake) {
    $mojibake
    throw "Possible mojibake found in application source."
}

& $python -m pytest tests -q --basetemp $BaseTemp
node --check frontend\src\app.js
git status --short
