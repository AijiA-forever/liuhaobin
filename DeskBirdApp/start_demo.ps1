param(
  [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$appRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$url = "http://127.0.0.1:8765/"
$pidFile = Join-Path $appRoot "data\web_server.pid"

function Test-AppReady {
  try {
    $status = Invoke-RestMethod "http://127.0.0.1:8765/api/status" -TimeoutSec 2
    return $status.version -eq "0.1.0-alpha.5"
  } catch {
    return $false
  }
}

if (-not (Test-AppReady)) {
  $process = Start-Process python `
    -ArgumentList @(
      (Join-Path $appRoot "web_server.py"),
      "--host", "127.0.0.1",
      "--port", "8765"
    ) `
    -WorkingDirectory $appRoot `
    -WindowStyle Hidden `
    -PassThru
  Set-Content -LiteralPath $pidFile -Value $process.Id -Encoding ASCII

  $ready = $false
  for ($attempt = 0; $attempt -lt 30; $attempt++) {
    if (Test-AppReady) {
      $ready = $true
      break
    }
    Start-Sleep -Milliseconds 300
  }
  if (-not $ready) {
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
    throw "DeskBird failed to start. Run verify_alpha.ps1 for diagnostics."
  }
}

if (-not $NoBrowser) {
  Start-Process $url
}
Write-Host "DeskBird is ready: $url"
