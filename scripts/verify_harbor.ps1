param(
    [string]$TasksDir = "runs\click_live\tasks"
)

$ErrorActionPreference = "Stop"
$harbor = ".\.venv_harbor\Scripts\harbor.exe"
if (-not (Test-Path $harbor)) {
    $harbor = "harbor"
}

Write-Host "=== 1. Running official Harbor lint across $TasksDir ===" -ForegroundColor Cyan
$dirs = Get-ChildItem -Path $TasksDir -Directory
if (-not $dirs) {
    Write-Error "No task directories found under $TasksDir"
    exit 1
}

foreach ($d in $dirs) {
    Write-Host "Checking $($d.Name)..."
    & $harbor lint $d.FullName
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}
Write-Host "Harbor lint PASSED (0 findings) on $($dirs.Count) tasks." -ForegroundColor Green

if (Get-Command docker -ErrorAction SilentlyContinue) {
    Write-Host "=== 2. Running harbor run (nop + oracle) ===" -ForegroundColor Cyan
    foreach ($d in $dirs) {
        & $harbor run -p $d.FullName -a nop    -k 1 -o "runs\_harbor_tmp\$($d.Name)_nop"    --no-delete -y
        & $harbor run -p $d.FullName -a oracle -k 1 -o "runs\_harbor_tmp\$($d.Name)_oracle" --no-delete -y
    }
} else {
    Write-Host "=== 2. Docker not detected on Windows: skipped container execution (harbor lint verified 0 findings). ===" -ForegroundColor Yellow
}
