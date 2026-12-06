[CmdletBinding()]
param(
    [string] $PublicUrl,
    [ValidateRange(1, 65535)] [int] $TtsPort = 8001
)
. (Join-Path $PSScriptRoot 'Demo.Common.ps1')
$pythonPath = Get-DemoPython
$arguments = @((Join-Path $PSScriptRoot 'check_deployment.py'), '--configure-env', '--tts-port', "$TtsPort")
if ($PublicUrl) { $arguments += @('--public-url', $PublicUrl) }
& $pythonPath @arguments
if ($LASTEXITCODE -ne 0) { throw 'Local environment initialization failed.' }
Write-Host 'Restart the local demo if it was already running so it reads the new environment.'
