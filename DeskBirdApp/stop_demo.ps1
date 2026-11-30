$appRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$pidFile = Join-Path $appRoot "data\web_server.pid"

if (-not (Test-Path -LiteralPath $pidFile)) {
  Write-Host "No DeskBird process recorded by start_demo.ps1."
  exit 0
}

$serverPid = [int](Get-Content -LiteralPath $pidFile -Raw)
$process = Get-Process -Id $serverPid -ErrorAction SilentlyContinue
if ($null -ne $process) {
  Stop-Process -Id $serverPid -Force
  Write-Host "DeskBird has stopped."
}
Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
