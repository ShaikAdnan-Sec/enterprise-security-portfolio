$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

Copy-Item -Path 'A:\sysprep-unattend.xml' -Destination 'C:\Windows\Panther\orvessa-unattend.xml' -Force

Remove-Item -Path 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate' -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -Path 'HKLM:\SOFTWARE\Policies\Microsoft\WindowsStore' -Recurse -Force -ErrorAction SilentlyContinue

$provisioned = (Get-AppxProvisionedPackage -Online).DisplayName
Get-AppxPackage -AllUsers |
    Where-Object { -not $_.NonRemovable -and $_.SignatureKind -ne 'System' -and $provisioned -notcontains $_.Name } |
    ForEach-Object {
        Write-Output "Removing per-user package $($_.PackageFullName), which would block Sysprep"
        Remove-AppxPackage -Package $_.PackageFullName -AllUsers -ErrorAction SilentlyContinue
    }

Stop-Service -Name wuauserv, bits -Force -ErrorAction SilentlyContinue
Get-ChildItem -Path 'C:\Windows\SoftwareDistribution\Download' -Force -ErrorAction SilentlyContinue |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

$dism = Start-Process -FilePath 'C:\Windows\System32\Dism.exe' -ArgumentList '/Online /Cleanup-Image /StartComponentCleanup' -Wait -NoNewWindow -PassThru
if ($dism.ExitCode -ne 0) {
    throw "Component store cleanup failed with exit code $($dism.ExitCode)"
}

Write-Output 'Ready for Sysprep'
