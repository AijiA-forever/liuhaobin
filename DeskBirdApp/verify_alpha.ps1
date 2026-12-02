$ErrorActionPreference = "Stop"
$appRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$testRoot = Join-Path $appRoot "tests"
$runRoot = Join-Path $appRoot "data\verify"
$db = Join-Path $runRoot "verify.db"
$memory = Join-Path $runRoot "verify-memory.json"
New-Item -ItemType Directory -Force -Path $runRoot | Out-Null
if (Test-Path -LiteralPath $db) {
  Remove-Item -LiteralPath $db -Force
}
if (Test-Path -LiteralPath $memory) {
  Remove-Item -LiteralPath $memory -Force
}

Write-Host "[1/3] Running automated tests"
python -m unittest discover -s $testRoot -t $appRoot -v

Write-Host "[2/3] Starting the web app"
$process = Start-Process python `
  -ArgumentList @(
    (Join-Path $appRoot "web_server.py"),
    "--port", "8766",
    "--db", $db,
    "--memory", $memory
  ) `
  -WorkingDirectory $appRoot `
  -WindowStyle Hidden `
  -PassThru

try {
  $ready = $false
  for ($attempt = 0; $attempt -lt 30; $attempt++) {
    try {
      $status = Invoke-RestMethod "http://127.0.0.1:8766/api/status" -TimeoutSec 2
      $ready = $true
      break
    } catch {
      Start-Sleep -Milliseconds 300
    }
  }
  if (-not $ready) {
    throw "Web app did not become ready"
  }

  Write-Host "[3/3] Checking the public API"
  if ($status.tools -ne 10) {
    throw "Expected 10 tools, got $($status.tools)"
  }
  $requestBody = [System.Text.Encoding]::UTF8.GetBytes('{"message":"1+1"}')
  $chat = Invoke-RestMethod `
    -Method Post `
    -ContentType "application/json; charset=utf-8" `
    -Body $requestBody `
    "http://127.0.0.1:8766/api/chat"
  if (([string]$chat.reply).Trim() -notmatch "(^|\r?\n)2$") {
    throw "Calculator check failed: $($chat.reply)"
  }

  $pageResponse = Invoke-WebRequest `
    -Uri "http://127.0.0.1:8766/" `
    -UseBasicParsing `
    -TimeoutSec 3
  if ($pageResponse.StatusCode -ne 200 -or $pageResponse.Content -notmatch "DeskBird") {
    throw "Home page check failed"
  }

  $demo = Invoke-RestMethod `
    -Method Post `
    -ContentType "application/json" `
    -Body ([System.Text.Encoding]::UTF8.GetBytes("{}")) `
    "http://127.0.0.1:8766/api/demo"
  $eventReady = $false
  for ($attempt = 0; $attempt -lt 15; $attempt++) {
    $events = Invoke-RestMethod `
      "http://127.0.0.1:8766/api/events?after=0" `
      -TimeoutSec 2
    if (@($events.events).Count -gt 0) {
      $eventReady = $true
      break
    }
    Start-Sleep -Milliseconds 500
  }
  if (-not $eventReady) {
    throw "Due-reminder event check failed"
  }

  $conflictBody = [System.Text.Encoding]::UTF8.GetBytes(
    '{"remind_at":"2026-12-02 09:00"}'
  )
  $conflict = Invoke-RestMethod `
    -Method Post `
    -ContentType "application/json; charset=utf-8" `
    -Body $conflictBody `
    "http://127.0.0.1:8766/api/conflicts"
  if (@($conflict.conflicts).Count -eq 0) {
    throw "Conflict detection check failed"
  }

  $timeData = Invoke-RestMethod `
    "http://127.0.0.1:8766/api/time/overview" `
    -TimeoutSec 3
  $knowledgeData = Invoke-RestMethod `
    "http://127.0.0.1:8766/api/knowledge/overview" `
    -TimeoutSec 3
  $readingData = Invoke-RestMethod `
    "http://127.0.0.1:8766/api/reading/overview" `
    -TimeoutSec 3
  $scheduleData = Invoke-RestMethod `
    "http://127.0.0.1:8766/api/schedule" `
    -TimeoutSec 3
  $conversationData = Invoke-RestMethod `
    "http://127.0.0.1:8766/api/conversation" `
    -TimeoutSec 3
  if (
    $null -eq $timeData.tasks -or
    $null -eq $timeData.focus -or
    $null -eq $timeData.schedule -or
    $null -eq $knowledgeData.cards -or
    $null -eq $knowledgeData.weak_points -or
    $null -eq $readingData.papers -or
    $null -eq $scheduleData.courses -or
    $null -eq $conversationData.messages
  ) {
    throw "Learning feature domain check failed"
  }
  Write-Host "Verification passed"
} finally {
  Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
}
