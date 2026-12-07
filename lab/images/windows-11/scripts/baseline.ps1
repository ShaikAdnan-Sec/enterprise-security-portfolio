$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

Set-LocalUser -Name $env:USERNAME -PasswordNeverExpires $true
powercfg.exe /change standby-timeout-ac 0
powercfg.exe /change hibernate-timeout-ac 0
powercfg.exe /hibernate off
Set-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name LongPathsEnabled -Value 1 -Type DWord

$os = Get-CimInstance -ClassName Win32_OperatingSystem
$current = Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$manifestDir = Join-Path $env:ProgramData 'Orvessa'
New-Item -ItemType Directory -Path $manifestDir -Force | Out-Null

[ordered]@{
    image         = $env:IMAGE_NAME
    version       = $env:IMAGE_VERSION
    os            = $os.Caption
    display       = $current.DisplayVersion
    os_build      = "$($current.CurrentBuild).$($current.UBR)"
    updates_added = [System.Convert]::ToBoolean($env:APPLY_UPDATES)
    built_utc     = (Get-Date).ToUniversalTime().ToString('o')
} | ConvertTo-Json | Set-Content -Path (Join-Path $manifestDir 'image.json') -Encoding utf8

Write-Output "Baseline applied to $($os.Caption) $($current.DisplayVersion) build $($current.CurrentBuild).$($current.UBR)"
