$ErrorActionPreference = 'Stop'
$script:DemoRoot = Split-Path -Parent $PSScriptRoot
$script:DemoRuntime = Join-Path $script:DemoRoot '.runtime'
$script:DemoState = Join-Path $script:DemoRuntime 'processes.json'

function Get-DemoPython {
    $pythonPath = Join-Path $script:DemoRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf)) {
        throw 'Missing .venv\Scripts\python.exe. Create the project venv and install both requirements files first.'
    }
    return $pythonPath
}

function Get-DemoTailscale {
    $command = Get-Command tailscale.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $installedPath = Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe'
    if (Test-Path -LiteralPath $installedPath -PathType Leaf) { return $installedPath }
    throw 'Tailscale is not installed. See docs\TAILSCALE-FUNNEL.md; installation/login must be completed first.'
}

function Assert-DemoPortFree([int] $Port) {
    $listeners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    if ($listeners.Count -gt 0) {
        $owners = ($listeners | Select-Object -ExpandProperty OwningProcess -Unique) -join ', '
        throw "Port $Port is already used by PID $owners. Stop that server in its original terminal, or choose free -Port/-TtsPort values. No existing process was stopped."
    }
    # Get-NetTCPConnection may be unavailable in a restricted console. Binding the
    # exact loopback endpoint is a reliable second check without process inspection.
    $probe = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
    try {
        $probe.Server.ExclusiveAddressUse = $true
        $probe.Start()
    } catch {
        throw "Cannot bind 127.0.0.1:$Port; the port is in use or reserved. Stop its existing server in the original terminal, or choose another port. Nothing was stopped."
    } finally { $probe.Stop() }
}

function Get-DemoProcessRecord([int] $ProcessId) {
    try {
        $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId" -ErrorAction Stop
    } catch {
        throw 'Windows process inspection is unavailable. Run these scripts from an Administrator PowerShell console; no unverified process will be stopped.'
    }
    if (-not $processInfo) { return $null }
    if (-not $processInfo.ExecutablePath -or -not $processInfo.CommandLine) {
        throw 'Cannot verify process executable/command line. Use an Administrator PowerShell console.'
    }
    return [pscustomobject]@{
        Id = $ProcessId
        Created = $processInfo.CreationDate.ToUniversalTime().ToString('o')
        Executable = $processInfo.ExecutablePath
        Command = $processInfo.CommandLine
    }
}

function Test-DemoProcessRecord($Record) {
    $current = Get-DemoProcessRecord ([int] $Record.Id)
    return ($null -ne $current -and $current.Created -eq $Record.Created -and
        $current.Executable -eq $Record.Executable -and $current.Command -eq $Record.Command -and
        -not [string]::IsNullOrWhiteSpace($Record.Command))
}

function Get-DemoProcessFamily($Record) {
    if (-not (Test-DemoProcessRecord $Record)) { return }
    $Record
    $children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($Record.Id)" -ErrorAction SilentlyContinue)
    foreach ($child in $children) {
        if ($child.CreationDate.ToUniversalTime() -ge [datetime]::Parse($Record.Created).ToUniversalTime()) {
            $childRecord = Get-DemoProcessRecord ([int] $child.ProcessId)
            if ($childRecord) { Get-DemoProcessFamily $childRecord }
        }
    }
}

function Save-DemoState($Records, [int] $Port, [int] $TtsPort, [string] $InstanceId) {
    $allRecords = @($Records)
    foreach ($record in @($Records)) { $allRecords += @(Get-DemoProcessFamily $record) }
    $allRecords = @($allRecords | Sort-Object Id -Unique)
    @{ Port = $Port; TtsPort = $TtsPort; InstanceId = $InstanceId; Processes = $allRecords } |
        ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $script:DemoState -Encoding UTF8
    return $allRecords
}

function Stop-DemoOwnedProcesses {
    if (-not (Test-Path -LiteralPath $script:DemoState)) { return }
    $state = Get-Content -LiteralPath $script:DemoState -Raw | ConvertFrom-Json
    $records = @($state.Processes)
    foreach ($record in @($records)) { $records += @(Get-DemoProcessFamily $record) }
    # Descendants are newer; stop them before their launchers. Validate again before each stop.
    foreach ($record in @($records | Sort-Object Id -Unique | Sort-Object Created -Descending)) {
        if (Test-DemoProcessRecord $record) {
            Stop-Process -Id ([int] $record.Id) -ErrorAction Stop
        }
    }
    Remove-Item -LiteralPath $script:DemoState -Force
}

function Assert-DemoManagedListeners {
    if (-not (Test-Path -LiteralPath $script:DemoState)) {
        throw 'Publication requires the managed production demo. Stop any old server in its original terminal, then use Start-LocalDemo.ps1.'
    }
    $state = Get-Content -LiteralPath $script:DemoState -Raw | ConvertFrom-Json
    if ($state.Port -ne 8000 -or $state.TtsPort -ne 8001) {
        throw 'Publication requires the standard demo ports 8000/8001. Stop the test demo and start again with default ports.'
    }
    $verifiedRecords = @($state.Processes | Where-Object { Test-DemoProcessRecord $_ })
    $verifiedIds = @($verifiedRecords | ForEach-Object { [int] $_.Id })
    if ($verifiedRecords.Count -ne @($state.Processes).Count -or $state.InstanceId -notmatch '^[a-f0-9]{32}$') {
        throw 'The managed demo state is stale or incomplete. Stop/restart the local demo before publishing.'
    }
    foreach ($servicePort in @(8000, 8001)) {
        $expectedModule = if ($servicePort -eq 8000) { 'main:app' } else { 'app.main:app' }
        $expectedArguments = "-m uvicorn $expectedModule --host 127.0.0.1 --port $servicePort "
        $moduleProcesses = @($verifiedRecords | Where-Object { $_.Command.Contains($expectedArguments) -and $_.Command -notmatch '(?:^|\s)--reload(?:\s|$)' })
        if ($moduleProcesses.Count -eq 0) {
            throw "No verified production uvicorn process for loopback port $servicePort. Restart using Start-LocalDemo.ps1."
        }
        $healthPath = if ($servicePort -eq 8000) { '/api/ready' } else { '/health' }
        try {
            $response = Invoke-WebRequest -Uri "http://127.0.0.1:$servicePort$healthPath" -UseBasicParsing -TimeoutSec 5
        } catch {
            throw "Managed service on port $servicePort is not ready."
        }
        if ($response.StatusCode -ne 200 -or $response.Headers['X-Demo-Instance'] -ne $state.InstanceId) {
            throw "Service on port $servicePort does not match this managed deployment instance. Restart using Start-LocalDemo.ps1."
        }
        # Some Windows/virtualized environments omit loopback sockets from the
        # TCP provider. The per-run non-secret response marker proves that the
        # responding server is the one launched with these verified records.
        $listeners = @(Get-NetTCPConnection -LocalPort $servicePort -State Listen -ErrorAction SilentlyContinue)
        if (@($listeners | Where-Object {
            $_.OwningProcess -notin $verifiedIds -or $_.LocalAddress -ne '127.0.0.1'
        }).Count -gt 0) {
            throw "Port $servicePort is not owned exclusively by the managed loopback demo. Stop the old server and restart using Start-LocalDemo.ps1."
        }
    }
    $envFile = Get-Item -LiteralPath (Join-Path $script:DemoRoot 'backend-thuyet-minh\.env')
    if (@($verifiedRecords | Where-Object { [datetime]::Parse($_.Created).ToUniversalTime() -lt $envFile.LastWriteTimeUtc }).Count -gt 0) {
        throw 'The private environment changed after startup. Stop/restart the local demo before publishing.'
    }
}

function Test-DemoHttp([string] $Url) {
    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5
        return $response.StatusCode -eq 200
    } catch { return $false }
}

function Assert-DemoFunnelMapping($Configuration) {
    # Funnel makes the whole HTTPS port public: refuse all other mappings on port 443.
    $web443 = @($Configuration.Web.PSObject.Properties | Where-Object { $_.Name -match ':443$' })
    foreach ($entry in $web443) {
        $handlers = @($entry.Value.Handlers.PSObject.Properties)
        if ($handlers.Count -ne 1 -or $handlers[0].Name -ne '/' -or
            $handlers[0].Value.Proxy -ne 'http://127.0.0.1:8000') {
            throw 'HTTPS 443 already has another Tailscale mapping. Review tailscale serve status --json; this script will not expose, replace or remove other routes.'
        }
    }
    $tcp443 = @($Configuration.TCP.PSObject.Properties | Where-Object { $_.Name -eq '443' })
    if ($tcp443.Count -gt 0 -and -not $tcp443[0].Value.HTTPS) {
        throw 'TCP 443 already has another Tailscale mapping; resolve it manually first.'
    }
    return $web443.Count -gt 0
}
