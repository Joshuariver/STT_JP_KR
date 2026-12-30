# Gemini API 키를 입력받아 사용자 환경 변수 GEMINI_API_KEY 로 저장한다.
# 실행: powershell -ExecutionPolicy Bypass -File .\set_gemini_key.ps1

$secure = Read-Host 'Gemini API 키를 입력하세요 (화면에 표시되지 않음)' -AsSecureString
$key = (New-Object System.Net.NetworkCredential('', $secure)).Password.Trim()

if (-not $key) {
    Write-Host '입력이 없어 아무것도 바꾸지 않았습니다.'
    exit 1
}

[Environment]::SetEnvironmentVariable('GEMINI_API_KEY', $key, 'User')
$env:GEMINI_API_KEY = $key
Write-Host 'GEMINI_API_KEY를 저장했습니다. 터미널(VS Code 포함)을 새로 열면 적용됩니다.'
