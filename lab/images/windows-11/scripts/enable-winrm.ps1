$ErrorActionPreference = 'Stop'

$storePolicy = 'HKLM:\SOFTWARE\Policies\Microsoft\WindowsStore'
New-Item -Path $storePolicy -Force | Out-Null
Set-ItemProperty -Path $storePolicy -Name AutoDownload -Value 2 -Type DWord

$updatePolicy = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU'
New-Item -Path $updatePolicy -Force | Out-Null
Set-ItemProperty -Path $updatePolicy -Name NoAutoUpdate -Value 1 -Type DWord
Set-ItemProperty -Path $updatePolicy -Name NoAutoRebootWithLoggedOnUsers -Value 1 -Type DWord

Get-NetConnectionProfile | Where-Object { $_.NetworkCategory -ne 'DomainAuthenticated' } | Set-NetConnectionProfile -NetworkCategory Private

Enable-PSRemoting -Force -SkipNetworkProfileCheck | Out-Null
Set-Item -Path WSMan:\localhost\Service\AllowUnencrypted -Value $true
Set-Item -Path WSMan:\localhost\Service\Auth\Basic -Value $true
Enable-NetFirewallRule -Name 'WINRM-HTTP-In-TCP'
Set-Service -Name WinRM -StartupType Automatic
Restart-Service -Name WinRM
