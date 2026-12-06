[CmdletBinding()]
param(
    [ValidateRange(1, 65535)] [int] $Port = 8000,
    [ValidateRange(1, 65535)] [int] $TtsPort = 8001
)
. (Join-Path $PSScriptRoot 'Demo.Common.ps1')
Write-Host "Backend ready: $(Test-DemoHttp "http://127.0.0.1:$Port/api/ready")"
Write-Host "TTS ready: $(Test-DemoHttp "http://127.0.0.1:$TtsPort/health")"
Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
    Where-Object { $_.LocalPort -in @($Port, $TtsPort, 3306) } |
    Select-Object LocalAddress, LocalPort, OwningProcess | Format-Table -AutoSize
try {
    $tailscalePath = Get-DemoTailscale
    & $tailscalePath status
    if ($LASTEXITCODE -ne 0) { Write-Warning 'Tailscale is not ready/signed in.' }
    & $tailscalePath funnel status
    if ($LASTEXITCODE -ne 0) { Write-Warning 'Cannot read Funnel status.' }
} catch { Write-Warning $_.Exception.Message }
