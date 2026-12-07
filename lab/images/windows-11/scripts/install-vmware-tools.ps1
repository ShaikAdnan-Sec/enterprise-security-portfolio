$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$iso = 'C:\Windows\Temp\vmware-tools.iso'
$image = Mount-DiskImage -ImagePath $iso -PassThru
try {
    $drive = ($image | Get-Volume).DriveLetter
    $setup = @("$($drive):\setup64.exe", "$($drive):\setup.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $setup) {
        throw "VMware Tools setup was not found on $iso"
    }
    $process = Start-Process -FilePath $setup -ArgumentList '/S /v "/qn REBOOT=R"' -Wait -PassThru
    if ($process.ExitCode -notin @(0, 3010)) {
        throw "VMware Tools setup failed with exit code $($process.ExitCode)"
    }
}
finally {
    Dismount-DiskImage -ImagePath $iso | Out-Null
}
Remove-Item -Path $iso -Force

Write-Output "VMware Tools installed from $setup"
