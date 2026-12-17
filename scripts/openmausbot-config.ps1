#Requires -Version 5.1
# 저장소 위치를 기준으로 만든다. 앱의 기존 설정은 수정하지 않는다.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root 'build\cuda\Scripts\python.exe'
$server = Join-Path $root 'workbench_mcp.py'
foreach ($file in @($python, $server)) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
        throw "실행 파일을 확인하세요. $file"
    }
}
[ordered]@{
    mcpServers = @{
        'geo-workbench' = [ordered]@{
            command = $python
            args = @('-I', '-B', '-X', 'utf8', '-u', $server)
        }
    }
} | ConvertTo-Json -Depth 5
