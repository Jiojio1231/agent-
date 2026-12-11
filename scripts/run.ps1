$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    throw "未找到 .venv，请先执行: python -m venv .venv"
}
& .\.venv\Scripts\python.exe -m uvicorn enterprise_agent.main:app --reload --host 127.0.0.1 --port 8000