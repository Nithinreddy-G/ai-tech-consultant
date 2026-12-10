$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv")) {
    python -m venv .venv
    & ".\.venv\Scripts\python.exe" -m pip install -e .
}

if (-not (Test-Path "node_modules")) {
    npm install
}

$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
    Get-Content $envFile | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $parts = $line.Split("=", 2)
            [Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), "Process")
        }
    }
}

$python = Join-Path $root ".venv\Scripts\python.exe"
$node = (Get-Command node.exe).Source
$tsx = Join-Path $root "node_modules\tsx\dist\cli.mjs"
$task1 = Start-Process -FilePath $python -ArgumentList "-m uvicorn task1-knowledge-brain.app.main:app --host 0.0.0.0 --port 8001" -WorkingDirectory $root -PassThru
$task2 = Start-Process -FilePath $node -ArgumentList "`"$tsx`" task2-inbox-agent/src/server.ts" -WorkingDirectory $root -PassThru
$task3 = Start-Process -FilePath $python -ArgumentList "-m uvicorn task3-meeting-to-scope.app.main:app --host 0.0.0.0 --port 8003" -WorkingDirectory $root -PassThru
$web = Start-Process -FilePath $python -ArgumentList "-m http.server 8080 --directory apps/web" -WorkingDirectory $root -PassThru

Write-Host "Task 1: http://127.0.0.1:8001/docs"
Write-Host "Task 2: http://127.0.0.1:8002"
Write-Host "Task 3: http://127.0.0.1:8003/docs"
Write-Host "Web:    http://127.0.0.1:8080"
Write-Host "Service process IDs: Task1=$($task1.Id), Task2=$($task2.Id), Task3=$($task3.Id), Web=$($web.Id)"
