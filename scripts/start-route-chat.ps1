$ErrorActionPreference = 'Stop'
$oldItsKey = $env:GEO_ITS_KEY
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    .\scripts\init-data.ps1
    $env:PYTHONUTF8 = '1'
    $env:HF_HUB_OFFLINE = '1'
    $env:HF_HUB_DISABLE_TELEMETRY = '1'
    $env:TOKENIZERS_PARALLELISM = 'false'
    $keyFile = Join-Path $HOME '.geo-workbench\its.dpapi'
    if (Test-Path -LiteralPath $keyFile -PathType Leaf) {
        $secure = Get-Content -LiteralPath $keyFile -Raw | ConvertTo-SecureString
        $env:GEO_ITS_KEY = [Net.NetworkCredential]::new('', $secure).Password
    }
    & .\build\cuda\Scripts\python.exe -X utf8 route_chat.py
    if ($LASTEXITCODE -ne 0) { throw '로컬 모델을 시작하지 못했습니다.' }
} finally {
    $env:GEO_ITS_KEY = $oldItsKey
    Pop-Location
}
