#Requires -Version 5.1
# 저장소에서 실행한다. 환경변수 변경은 현재 PowerShell 세션과 자식 프로세스에만 적용된다.
$ErrorActionPreference = 'Stop'
$root = 'E:\geo_ai_data'
if (-not (Test-Path -LiteralPath 'E:\' -PathType Container)) {
    throw 'E: 드라이브를 연결한 뒤 다시 실행하세요.'
}

# 기존 파일과 데이터는 덮어쓰지 않으며 다른 위치로 연결된 폴더는 거부한다.
foreach ($path in $root, "$root\datasets", "$root\cache", "$root\outputs", "$root\geocoder_db") {
    if (-not (Test-Path -LiteralPath $path)) {
        New-Item -ItemType Directory -Path $path | Out-Null
    }
    $item = Get-Item -LiteralPath $path -Force
    if (-not $item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "일반 데이터 폴더가 아닙니다. 경로를 확인하세요. $path"
    }
    if (Test-Path -LiteralPath "$path\.git") {
        throw "데이터 전용 경로에 Git 저장소가 있습니다. $path"
    }
}

$env:GEO_AI_DATA_ROOT = $root
$env:GEO_DATASETS_DIR = "$root\datasets"
$env:GEO_OUTPUTS_DIR = "$root\outputs"
$env:GEOCODER_DB_PATH = "$root\geocoder_db"
$env:HF_HOME = "$root\cache"
$env:HF_HUB_CACHE = "$env:HF_HOME\hub"

# 인증 정보와 동적 모듈은 모델 캐시와 분리한다.
$env:HF_TOKEN_PATH = Join-Path $HOME '.cache\huggingface\token'
$env:HF_MODULES_CACHE = Join-Path $HOME '.cache\huggingface\modules'
"데이터 저장 경로 준비 완료 ($root)"
