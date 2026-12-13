$ErrorActionPreference = 'Stop'

$current = Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$build = [int]$current.CurrentBuild
$minimum = [int]$env:MINIMUM_BUILD

if ($build -lt $minimum) {
    throw "Windows build $build is older than the required $minimum. Use a current ISO: updating across feature versions during the build is slow and leaves Windows unreachable for long periods."
}

Write-Output "Windows $($current.DisplayVersion) build $build.$($current.UBR) meets the minimum build $minimum"
