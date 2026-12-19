param([string]$PythonExe)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not $PythonExe) {
    $xttsPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $xttsPython) {
        $PythonExe = & $xttsPython -c 'import sys; print(sys._base_executable)'
    } else {
        throw 'Pass -PythonExe with the absolute path to CPython 3.11 or 3.12.'
    }
}
& $PythonExe -c 'import sys; assert sys.version_info[:2] in [(3,11),(3,12)], "Use Python 3.11 or 3.12"'
if ($LASTEXITCODE -ne 0) { throw 'Unsupported Python version.' }
if (Test-Path -LiteralPath '.git') {
    & $PythonExe -I tools/voice_guard.py install
    if ($LASTEXITCODE -ne 0) { throw 'Could not install Formant Git protections. See docs/PRIVACY.md.' }
}
if (-not (Test-Path -LiteralPath '.venv-qwen\Scripts\python.exe')) {
    & $PythonExe -m venv .venv-qwen
    if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
}
$qwenPython = Join-Path $PSScriptRoot '.venv-qwen\Scripts\python.exe'
# This CUDA build was verified on this project's RTX 4060.
& $qwenPython -m pip install torch==2.7.1 torchaudio==2.7.1 --index-url https://download.pytorch.org/whl/cu118
if ($LASTEXITCODE -ne 0) { throw 'PyTorch install failed.' }
& $qwenPython -m pip install -r requirements_qwen.txt
if ($LASTEXITCODE -ne 0) { throw 'Qwen dependencies install failed.' }
& $qwenPython -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependency check failed.' }
& $qwenPython -c 'import torch; print(torch.__version__); print("CUDA:", torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU only")'
if ($LASTEXITCODE -ne 0) { throw 'GPU check failed.' }
Write-Host 'Environment ready. See INSTALL.md for model downloads and startup.'
