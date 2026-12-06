[CmdletBinding()]
param()
. (Join-Path $PSScriptRoot 'Demo.Common.ps1')
Stop-DemoOwnedProcesses
Write-Host 'Stopped only matching processes created by Start-LocalDemo.ps1. Database service is unchanged.'
Write-Host 'To stop public sharing too, run Stop-Funnel.ps1; Funnel background settings survive reboot.'
