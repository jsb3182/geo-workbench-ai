$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    .\scripts\init-data.ps1
    $env:PYTHONUTF8 = '1'
    $env:HF_HUB_OFFLINE = '1'
    $env:HF_HUB_DISABLE_TELEMETRY = '1'
    $env:TOKENIZERS_PARALLELISM = 'false'
    & .\build\cuda\Scripts\python.exe -X utf8 route_chat.py
    if ($LASTEXITCODE -ne 0) { throw '로컬 모델을 시작하지 못했습니다.' }
} finally {
    Pop-Location
}
