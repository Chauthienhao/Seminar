[CmdletBinding()]
param()
. (Join-Path $PSScriptRoot 'Demo.Common.ps1')
$tailscalePath = Get-DemoTailscale
$configurationText = & $tailscalePath serve status --json
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect current Tailscale configuration; nothing was changed.' }
$configuration = ($configurationText -join "`n") | ConvertFrom-Json
if (-not (Assert-DemoFunnelMapping $configuration)) {
    Write-Host 'No matching demo mapping on HTTPS 443; nothing was changed.'
    return
}
& $tailscalePath funnel --https=443 --set-path=/ http://127.0.0.1:8000 off
if ($LASTEXITCODE -ne 0) { throw 'Could not disable the demo Funnel; inspect tailscale funnel status.' }
& $tailscalePath funnel status
if ($LASTEXITCODE -ne 0) { throw 'Could not read final Funnel status.' }
Write-Host 'Removed only the matching demo HTTPS 443 mapping.'
