$ErrorActionPreference = 'Stop'

Get-NetConnectionProfile | Where-Object { $_.NetworkCategory -ne 'DomainAuthenticated' } | Set-NetConnectionProfile -NetworkCategory Private

Enable-PSRemoting -Force -SkipNetworkProfileCheck | Out-Null
Set-Item -Path WSMan:\localhost\Service\AllowUnencrypted -Value $true
Set-Item -Path WSMan:\localhost\Service\Auth\Basic -Value $true
Enable-NetFirewallRule -Name 'WINRM-HTTP-In-TCP'
Set-Service -Name WinRM -StartupType Automatic
Restart-Service -Name WinRM
