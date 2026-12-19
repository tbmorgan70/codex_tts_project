# Forward CLI options directly, without activating or changing the XTTS venv.
$ErrorActionPreference = 'Stop'
$qwenPython = Join-Path $PSScriptRoot '.venv-qwen\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $qwenPython)) {
    throw 'Run .\setup_qwen.ps1 first.'
}
& $qwenPython -u (Join-Path $PSScriptRoot 'run_qwen.py') @args
exit $LASTEXITCODE
