$ErrorActionPreference = 'Stop'

$sysprep = 'C:\Windows\System32\Sysprep'
$tools = 'C:\Program Files\VMware\VMware Tools\vmtoolsd.exe'
$process = Start-Process -FilePath "$sysprep\sysprep.exe" -ArgumentList '/generalize /oobe /quit /quiet /mode:vm /unattend:C:\Windows\Panther\orvessa-unattend.xml' -Wait -PassThru

$state = ''
for ($attempt = 0; $attempt -lt 60; $attempt++) {
    $state = (Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Setup\State').ImageState
    if ($state -like 'IMAGE_STATE_GENERALIZE_RESEAL_TO_*') {
        break
    }
    Start-Sleep -Seconds 10
}

if ($state -like 'IMAGE_STATE_GENERALIZE_RESEAL_TO_*') {
    & $tools --cmd "log orvessa-sysprep: completed, image state $state"
    & shutdown.exe /s /t 0 /f
    exit 0
}

& $tools --cmd "log orvessa-sysprep: failed, exit code $($process.ExitCode), image state $state"
$errorLog = "$sysprep\Panther\setuperr.log"
if (Test-Path $errorLog) {
    Get-Content -Path $errorLog -Tail 30 | ForEach-Object {
        & $tools --cmd "log orvessa-sysprep: $_"
    }
}
exit 1
