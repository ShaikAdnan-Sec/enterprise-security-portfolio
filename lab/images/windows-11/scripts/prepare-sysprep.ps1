$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

Copy-Item -Path 'A:\sysprep-unattend.xml' -Destination 'C:\Windows\Panther\orvessa-unattend.xml' -Force

Remove-Item -Path 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate' -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -Path 'HKLM:\SOFTWARE\Policies\Microsoft\WindowsStore' -Recurse -Force -ErrorAction SilentlyContinue

$provisioned = @(Get-AppxProvisionedPackage -Online | ForEach-Object { $_.DisplayName })
$blockers = @(Get-AppxPackage -AllUsers | Where-Object {
        -not $_.IsFramework -and -not $_.IsResourcePackage -and -not $_.NonRemovable -and
        $_.SignatureKind -ne 'System' -and $provisioned -notcontains $_.Name
    })
foreach ($package in $blockers) {
    Write-Output "Removing $($package.PackageFullName), installed for a user but not provisioned, which would block Sysprep"
    try {
        Remove-AppxPackage -Package $package.PackageFullName -AllUsers -ErrorAction Stop
    } catch {
        Write-Output "Could not remove $($package.PackageFullName): $($_.Exception.Message)"
    }
}

Stop-Service -Name wuauserv, bits -Force -ErrorAction SilentlyContinue
Get-ChildItem -Path 'C:\Windows\SoftwareDistribution\Download' -Force -ErrorAction SilentlyContinue |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

if ($env:APPLY_UPDATES -eq 'true') {
    $dism = Start-Process -FilePath 'C:\Windows\System32\Dism.exe' -ArgumentList '/Online /Cleanup-Image /StartComponentCleanup' -Wait -NoNewWindow -PassThru
    if ($dism.ExitCode -notin 0, 3010) {
        throw "Component store cleanup failed with exit code $($dism.ExitCode)"
    }
}

Write-Output 'Ready for Sysprep'
