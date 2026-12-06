[CmdletBinding()]
param(
    [switch] $SkipBuild,
    [ValidateRange(1, 65535)] [int] $Port = 8000,
    [ValidateRange(1, 65535)] [int] $TtsPort = 8001,
    [ValidateRange(10, 300)] [int] $WaitSeconds = 60
)
. (Join-Path $PSScriptRoot 'Demo.Common.ps1')
if ($Port -eq $TtsPort) { throw 'Port and TtsPort must be different.' }
$pythonPath = Get-DemoPython
Assert-DemoPortFree $Port
Assert-DemoPortFree $TtsPort
$null = Get-DemoProcessRecord $PID
if (Test-Path -LiteralPath $script:DemoState) {
    $oldState = Get-Content -LiteralPath $script:DemoState -Raw | ConvertFrom-Json
    if (@($oldState.Processes | Where-Object { Test-DemoProcessRecord $_ }).Count -gt 0) {
        throw 'A managed demo is already running. Run Stop-LocalDemo.ps1 first.'
    }
}
& (Join-Path $PSScriptRoot 'Initialize-LocalDemo.ps1') -TtsPort $TtsPort
if (-not $SkipBuild) {
    Push-Location -LiteralPath $script:DemoRoot
    try {
        & npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
    } finally { Pop-Location }
}
& $pythonPath (Join-Path $PSScriptRoot 'check_deployment.py')
if ($LASTEXITCODE -ne 0) { throw 'Local deployment checks failed; no process was started.' }
New-Item -ItemType Directory -Path $script:DemoRuntime -Force | Out-Null
$ownedRecords = @()
$instanceId = [guid]::NewGuid().ToString('N')
try {
    $services = @(
        @{ Name = 'tts'; Directory = 'src\tts-service'; Module = 'app.main:app'; ServicePort = $TtsPort },
        @{ Name = 'backend'; Directory = 'backend-thuyet-minh'; Module = 'main:app'; ServicePort = $Port }
    )
    foreach ($service in $services) {
        $processArguments = @('-m', 'uvicorn', $service.Module, '--host', '127.0.0.1', '--port', "$($service.ServicePort)", '--proxy-headers', '--forwarded-allow-ips=127.0.0.1,::1')
        $previousEnv = $env:ENV
        $previousCors = $env:CORS_ORIGINS
        $previousInstance = $env:DEMO_INSTANCE_ID
        try {
            $env:DEMO_INSTANCE_ID = $instanceId
            if ($service.Name -eq 'tts') { $env:ENV = 'production'; $env:CORS_ORIGINS = '' }
            $launched = Start-Process -FilePath $pythonPath -ArgumentList $processArguments -WorkingDirectory (Join-Path $script:DemoRoot $service.Directory) -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $script:DemoRuntime "$($service.Name).stdout.log") -RedirectStandardError (Join-Path $script:DemoRuntime "$($service.Name).stderr.log")
        } finally { $env:ENV = $previousEnv; $env:CORS_ORIGINS = $previousCors; $env:DEMO_INSTANCE_ID = $previousInstance }
        $record = Get-DemoProcessRecord $launched.Id
        if (-not $record) { throw "$($service.Name) exited before startup. See .runtime logs." }
        $ownedRecords += $record
        $ownedRecords = @(Save-DemoState $ownedRecords $Port $TtsPort $instanceId)
    }
    $deadline = (Get-Date).AddSeconds($WaitSeconds)
    do {
        $ownedRecords = @(Save-DemoState $ownedRecords $Port $TtsPort $instanceId)
        if ((Test-DemoHttp "http://127.0.0.1:$Port/api/ready") -and (Test-DemoHttp "http://127.0.0.1:$TtsPort/health")) {
            Write-Host "Demo ready: http://127.0.0.1:$Port"
            Write-Host 'Only loopback listeners were started. Funnel was not enabled. Logs: .runtime'
            return
        }
        Start-Sleep -Seconds 1
    } while ((Get-Date) -lt $deadline)
    throw 'Startup timed out. Check .runtime\backend.stderr.log and tts.stderr.log.'
} catch {
    Stop-DemoOwnedProcesses
    throw
}
