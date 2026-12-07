$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

Get-ScheduledTask -TaskName 'ServerManager' -ErrorAction SilentlyContinue | Disable-ScheduledTask | Out-Null
Set-Service -Name AmazonSSMAgent -StartupType Automatic
Set-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name LongPathsEnabled -Value 1 -Type DWord

$os = Get-CimInstance -ClassName Win32_OperatingSystem
$current = Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$manifestDir = Join-Path $env:ProgramData 'Orvessa'
New-Item -ItemType Directory -Path $manifestDir -Force | Out-Null

[ordered]@{
    image           = $env:IMAGE_NAME
    version         = $env:IMAGE_VERSION
    source_ami      = $env:SOURCE_AMI
    source_ami_name = $env:SOURCE_AMI_NAME
    os              = $os.Caption
    os_build        = "$($current.CurrentBuild).$($current.UBR)"
    built_utc       = (Get-Date).ToUniversalTime().ToString('o')
} | ConvertTo-Json | Set-Content -Path (Join-Path $manifestDir 'image.json') -Encoding utf8

Write-Output "Baseline applied to $($os.Caption) build $($current.CurrentBuild).$($current.UBR)"
