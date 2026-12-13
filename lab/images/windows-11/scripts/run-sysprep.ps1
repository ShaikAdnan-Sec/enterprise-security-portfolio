$ErrorActionPreference = 'Stop'

$sysprep = 'C:\Windows\System32\Sysprep'
$process = Start-Process -FilePath "$sysprep\sysprep.exe" -ArgumentList '/generalize /oobe /quit /quiet /mode:vm /unattend:C:\Windows\Panther\orvessa-unattend.xml' -Wait -PassThru

$state = ''
for ($attempt = 0; $attempt -lt 60; $attempt++) {
    $state = (Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Setup\State').ImageState
    if ($state -like 'IMAGE_STATE_GENERALIZE_RESEAL_TO_*') {
        break
    }
    Start-Sleep -Seconds 10
}

if ($state -notlike 'IMAGE_STATE_GENERALIZE_RESEAL_TO_*') {
    $errorLog = "$sysprep\Panther\setuperr.log"
    if (Test-Path $errorLog) {
        Write-Output 'Sysprep error log:'
        Get-Content -Path $errorLog -Tail 40
    }
    throw "Sysprep did not generalize the image (exit code $($process.ExitCode), image state $state)"
}

Write-Output "Sysprep completed; image state $state"
