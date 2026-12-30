# 커밋해 둔 것을 origin 에 푸시한다.
# 실행: powershell -ExecutionPolicy Bypass -File .\push.ps1

Set-Location $PSScriptRoot
git status --short          # 커밋되지 않은 변경은 푸시되지 않는다
git log --oneline '@{u}..'  # 푸시할 커밋
git push
exit $LASTEXITCODE
