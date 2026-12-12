#Requires -Version 5.1
# 실제 데이터 폴더에서 두 번 실행한다. 기존 수집 파일은 건드리지 않는다.
$ErrorActionPreference = 'Stop'
$init = Join-Path $PSScriptRoot '..\scripts\init-data.ps1'
$root = 'E:\geo_ai_data'
$expected = @{
    GEO_AI_DATA_ROOT = $root
    GEO_DATASETS_DIR = "$root\datasets"
    HF_HOME = "$root\cache"
    HF_HUB_CACHE = "$root\cache\hub"
    GEO_OUTPUTS_DIR = "$root\outputs"
    GEOCODER_DB_PATH = "$root\geocoder_db"
}

foreach ($run in 1, 2) {
    & $init | Out-Null
    foreach ($name in $expected.Keys) {
        if ([Environment]::GetEnvironmentVariable($name) -ne $expected[$name]) {
            throw "환경변수 경로 불일치 ($name)"
        }
    }
    foreach ($name in 'datasets', 'cache', 'outputs', 'geocoder_db') {
        if (-not (Test-Path -LiteralPath "$root\$name" -PathType Container)) {
            throw "데이터 폴더 누락 ($name)"
        }
    }
    foreach ($path in $env:HF_TOKEN_PATH, $env:HF_MODULES_CACHE) {
        if (-not $path -or $path -like "$root\*") { throw '인증 정보 또는 코드의 경로가 잘못되었습니다.' }
    }
}
'데이터 초기화 재실행 및 환경변수 검사 통과'
