$ErrorActionPreference = 'Stop'

$storePolicy = 'HKLM:\SOFTWARE\Policies\Microsoft\WindowsStore'
New-Item -Path $storePolicy -Force | Out-Null
Set-ItemProperty -Path $storePolicy -Name AutoDownload -Value 2 -Type DWord

Get-NetConnectionProfile | Where-Object { $_.NetworkCategory -ne 'DomainAuthenticated' } | Set-NetConnectionProfile -NetworkCategory Private

Enable-PSRemoting -Force -SkipNetworkProfileCheck | Out-Null
Set-Item -Path WSMan:\localhost\Service\AllowUnencrypted -Value $true
Set-Item -Path WSMan:\localhost\Service\Auth\Basic -Value $true
Enable-NetFirewallRule -Name 'WINRM-HTTP-In-TCP'
Set-Service -Name WinRM -StartupType Automatic
Restart-Service -Name WinRM
