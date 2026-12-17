#Requires -Version 7.2
# 운영 앱의 설정을 읽거나 쓰지 않고 등록에 쓰는 명령을 그대로 실행한다.
param([switch]$Gpu)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if ($Gpu) { & (Join-Path $root 'scripts/init-data.ps1') | Out-Null }
$spec = (& (Join-Path $root 'scripts/openmausbot-config.ps1') | ConvertFrom-Json).mcpServers.'geo-workbench'
$child = [Diagnostics.Process]::new()
$child.StartInfo.FileName = $spec.command
foreach ($value in $spec.args) { $child.StartInfo.ArgumentList.Add($value) }
$child.StartInfo.UseShellExecute = $false
$child.StartInfo.CreateNoWindow = $true
$child.StartInfo.WindowStyle = 'Hidden'
$child.StartInfo.WorkingDirectory = $PSScriptRoot
$child.StartInfo.RedirectStandardInput = $true
$child.StartInfo.RedirectStandardOutput = $true
$child.StartInfo.StandardInputEncoding = [Text.UTF8Encoding]::new($false)
$child.StartInfo.StandardOutputEncoding = [Text.Encoding]::UTF8

function Send-WorkbenchRequest([int]$Number, [string]$Method, [hashtable]$Payload) {
    $message = @{jsonrpc='2.0';method=$Method;params=$Payload}
    if ($Number) { $message.id = $Number }
    $child.StandardInput.WriteLine(($message | ConvertTo-Json -Depth 6 -Compress))
    $child.StandardInput.Flush()
    if (!$Number) { return }
    $read = $child.StandardOutput.ReadLineAsync()
    $limit = if ($Method -eq 'tools/call') {600000} else {8000}
    if (!$read.Wait($limit)) { throw "응답 대기 시간 초과 ($Method)" }
    $response = $read.Result | ConvertFrom-Json
    if ($response.id -ne $Number -or $response.error -or $response.result.isError) {
        throw "응답 확인 실패 ($Method)"
    }
    return $response.result
}

$started = $false
try {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $started = $child.Start()
    if (!$started) { throw '연결 프로그램을 시작하지 못했습니다.' }
    $hello = Send-WorkbenchRequest 1 'initialize' @{
        clientInfo=@{name='openmausbot-chat';version='1'};protocolVersion='2024-11-05';capabilities=@{}
    }
    if ($hello.protocolVersion -ne '2024-11-05') { throw '채팅 프로토콜 버전 확인 실패' }
    Send-WorkbenchRequest 0 'notifications/initialized' @{}
    $tools = (Send-WorkbenchRequest 2 'tools/list' @{}).tools
    if ($tools.Count -ne 2 -or $tools.name -notcontains 'gis_route_conditions' -or
        $tools.name -notcontains 'gis_parcel_conditions' -or $clock.ElapsedMilliseconds -gt 8000) {
        throw '도구 등록 확인 실패'
    }
    '두 도구 등록 확인 완료'
    if ($Gpu) {
        $cases = @(
            @('route','서울역에서 용산역까지 최단거리 알려줘','v0.4.1','{"origin_span":[0,3],"destination_span":[6,9]}'),
            @('parcel','현재 화면 안에 있는 필지 개수 알려줘','v0.5.0','{"scope":"screen","metric":"count"}'),
            @('parcel','지도 중심 반경 500m에 걸치는 필지 면적 합계 알려줘','v0.5.0','{"scope":"center","metric":"sum","radius":500,"relation":"intersect"}'),
            @('route','부산역에서 해운대역까지 최단거리','v0.4.1','{"origin_span":[0,3],"destination_span":[6,10]}')
        )
        $id = 3
        foreach ($case in $cases) {
            $reply = Send-WorkbenchRequest $id 'tools/call' @{
                name=('gis_' + $case[0] + '_conditions');arguments=@{question=$case[1]}
            }
            $parsed = $reply.content[0].text | ConvertFrom-Json
            $expected = $case[3] | ConvertFrom-Json -AsHashtable
            if ($parsed.adapter -ne $case[2] -or $parsed.calculated -ne $false -or
                $parsed.requires_confirmation -ne $true -or $parsed.arguments.PSObject.Properties.Name.Count -ne $expected.Count) {
                throw "모델 응답 형식 불일치 ($id)"
            }
            foreach ($key in $expected.Keys) {
                if (($parsed.arguments.$key | ConvertTo-Json -Compress) -cne ($expected[$key] | ConvertTo-Json -Compress)) {
                    throw "분석 조건 불일치 ($id)"
                }
            }
            $id++
        }
        '경로와 필지 조건 4건 확인 완료'
    }
} finally {
    if ($started -and !$child.HasExited) {
        $child.StandardInput.Close()
        if (!$child.WaitForExit(8000)) { $child.Kill($true) }
    }
    $child.Dispose()
}
