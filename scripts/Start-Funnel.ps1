[CmdletBinding()]
param([switch] $Publish)
. (Join-Path $PSScriptRoot 'Demo.Common.ps1')
if (-not $Publish) {
    throw 'Public sharing is disabled by default. Only after authorizing Internet publication, explicitly run .\scripts\Start-Funnel.ps1 -Publish.'
}
$tailscalePath = Get-DemoTailscale
$pythonPath = Get-DemoPython
Assert-DemoManagedListeners
& $pythonPath (Join-Path $PSScriptRoot 'check_deployment.py') --publish
if ($LASTEXITCODE -ne 0) { throw 'Publication blocked by local readiness/security checks.' }
if (-not (Test-DemoHttp 'http://127.0.0.1:8000/api/ready')) { throw 'Backend/frontend/database is not ready on 127.0.0.1:8000. Start-LocalDemo.ps1 first.' }
if (-not (Test-DemoHttp 'http://127.0.0.1:8001/health')) { throw 'TTS service is not ready on 127.0.0.1:8001.' }
$statusText = & $tailscalePath status --json
if ($LASTEXITCODE -ne 0) { throw 'Cannot read Tailscale status. Start Tailscale and sign in using tailscale up.' }
$status = ($statusText -join "`n") | ConvertFrom-Json
if ($status.BackendState -ne 'Running' -or -not $status.Self.DNSName) { throw 'Tailscale is not signed in/running. Run tailscale up and finish browser sign-in.' }
$dnsName = $status.Self.DNSName.TrimEnd('.')
if ($dnsName -notmatch '^[a-z0-9.-]+\.ts\.net$') { throw 'Tailscale did not return a valid .ts.net hostname.' }
try {
    $hostCheck = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/api/ready' -Headers @{ Host = $dnsName } -UseBasicParsing -TimeoutSec 5
    if ($hostCheck.StatusCode -ne 200) { throw 'Host check failed' }
} catch {
    throw "Public hostname not accepted. Run .\scripts\Initialize-LocalDemo.ps1 -PublicUrl https://$dnsName then stop/restart the local demo before retrying."
}
$configurationText = & $tailscalePath serve status --json
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect existing Tailscale Serve/Funnel settings.' }
$configuration = ($configurationText -join "`n") | ConvertFrom-Json
$null = Assert-DemoFunnelMapping $configuration
& $tailscalePath funnel --bg --https=443 --set-path=/ http://127.0.0.1:8000
if ($LASTEXITCODE -ne 0) { throw 'Funnel did not start. Complete the approval URL shown by Tailscale if requested, then retry.' }
& $tailscalePath funnel status
if ($LASTEXITCODE -ne 0) { throw 'Funnel command completed but status could not be read; inspect tailscale funnel status.' }
Write-Host "Shared HTTPS URL: https://$dnsName"
Write-Host 'Visitors open this URL directly; no Tailscale/VPN is needed on their devices.'
