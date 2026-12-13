[CmdletBinding()]
param(
    [string]$IsoPath = 'C:\ISO\windows-11-enterprise-eval.iso',
    [string]$OutputDirectory = 'C:\VMs\orvessa',
    [int]$MinimumBuild = 26300,
    [int]$MinimumFreeDiskGB = 60,
    [int]$MinimumFreeMemoryGB = 7,
    [switch]$SkipUpdates,
    [switch]$IgnoreHostUpdates
)

$ErrorActionPreference = 'Stop'
$templateDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$vmDirectory = Join-Path $OutputDirectory 'win11-base'
$problems = New-Object System.Collections.Generic.List[string]

Write-Output 'Preflight checks'

$packer = Get-Command packer -ErrorAction SilentlyContinue
if ($packer) {
    Write-Output "  Packer:      $((& packer version | Select-Object -First 1))"
} else {
    $problems.Add('Packer is not installed. Run: winget install --id Hashicorp.Packer --exact')
}

$vmwareExe = Join-Path ${env:ProgramFiles(x86)} 'VMware\VMware Workstation\vmware.exe'
if (Test-Path $vmwareExe) {
    $vmwareVersion = (Get-Item $vmwareExe).VersionInfo.ProductVersion
    Write-Output "  VMware:      $vmwareVersion"
    if ([version](($vmwareVersion -split ' ')[0]) -lt [version]'17.5') {
        $problems.Add("VMware Workstation $vmwareVersion is older than 17.5, which the template's virtual hardware and TPM settings need.")
    }
} else {
    $problems.Add('VMware Workstation Pro is not installed.')
}

$isoBuild = 0
if (Test-Path $IsoPath) {
    $image = Mount-DiskImage -ImagePath $IsoPath -PassThru
    try {
        $drive = ($image | Get-Volume).DriveLetter
        $setupVersion = [version](Get-Item "$($drive):\setup.exe").VersionInfo.ProductVersion
        $isoBuild = $setupVersion.Build
    } finally {
        Dismount-DiskImage -ImagePath $IsoPath | Out-Null
    }
    Write-Output "  ISO:         $IsoPath (Windows build $isoBuild)"
    if ($isoBuild -lt $MinimumBuild) {
        $problems.Add("The ISO contains Windows build $isoBuild; build $MinimumBuild or later is required. Download the current Windows 11 Enterprise evaluation ISO.")
    }
} else {
    $problems.Add("The ISO was not found at $IsoPath.")
}

$outputDrive = (Split-Path -Qualifier $OutputDirectory).TrimEnd(':')
$freeDiskGB = [math]::Round((Get-PSDrive $outputDrive).Free / 1GB)
Write-Output "  Free disk:   $freeDiskGB GB on $($outputDrive):"
if ($freeDiskGB -lt $MinimumFreeDiskGB) {
    $problems.Add("Only $freeDiskGB GB is free on $($outputDrive):; at least $MinimumFreeDiskGB GB is needed.")
}

$freeMemoryGB = [math]::Round((Get-CimInstance -ClassName Win32_OperatingSystem).FreePhysicalMemory / 1MB, 1)
Write-Output "  Free memory: $freeMemoryGB GB"
if ($freeMemoryGB -lt $MinimumFreeMemoryGB) {
    $problems.Add("Only $freeMemoryGB GB of memory is free; the build uses 6 GB. Close other applications and run again.")
}

$pauseUntil = (Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings' -Name PauseUpdatesExpiryTime -ErrorAction SilentlyContinue).PauseUpdatesExpiryTime
$paused = $false
if ($pauseUntil) {
    $paused = [datetime]::Parse($pauseUntil).ToUniversalTime() -gt (Get-Date).ToUniversalTime().AddHours(4)
}
Write-Output "  Host updates paused: $paused"
if (-not $paused -and -not $IgnoreHostUpdates) {
    $problems.Add('Windows Update on this computer is not paused, so it may restart the computer during the build. Open Settings, Windows Update, and choose Pause for 1 week.')
}

if (Test-Path $vmDirectory) {
    $problems.Add("A previous build is still at $vmDirectory. Remove it with: Remove-Item '$vmDirectory' -Recurse -Force")
}

if ($problems.Count -gt 0) {
    Write-Output ''
    Write-Output 'Fix these before building:'
    foreach ($problem in $problems) {
        Write-Output "  - $problem"
    }
    exit 1
}

Write-Output ''
Write-Output 'All checks passed.'
Write-Output 'Calculating the ISO checksum (about a minute)'
$hash = (Get-FileHash -Path $IsoPath -Algorithm SHA256).Hash.ToLowerInvariant()

$first = Read-Host -AsSecureString 'Local administrator password (at least 14 characters, none of < > & " '')'
$second = Read-Host -AsSecureString 'Type it again'
$password = [System.Net.NetworkCredential]::new('', $first).Password
if ($password -ne [System.Net.NetworkCredential]::new('', $second).Password) {
    Write-Output 'The passwords do not match.'
    exit 1
}
if ($password.Length -lt 14 -or $password -match '[<>&"'']') {
    Write-Output 'The password must be at least 14 characters and must not contain < > & " or ''.'
    exit 1
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmm'
$env:PKR_VAR_admin_password = $password
$env:PACKER_LOG = '1'
$env:PACKER_LOG_PATH = Join-Path $HOME "packer-windows-11-$stamp.log"
Write-Output "Full log: $env:PACKER_LOG_PATH"

$arguments = @(
    'build',
    '-var', "iso_url=$($IsoPath -replace '\\', '/')",
    '-var', "iso_checksum=sha256:$hash",
    '-var', "output_directory=$($OutputDirectory -replace '\\', '/')",
    '-var', "minimum_build=$MinimumBuild"
)
if ($SkipUpdates) {
    $arguments += @('-var', 'apply_updates=false')
}
$arguments += $templateDir

try {
    & packer init $templateDir
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
    & packer @arguments
    $result = $LASTEXITCODE
} finally {
    Remove-Item Env:\PKR_VAR_admin_password -ErrorAction SilentlyContinue
    Remove-Item Env:\PACKER_LOG -ErrorAction SilentlyContinue
    Remove-Item Env:\PACKER_LOG_PATH -ErrorAction SilentlyContinue
}

if ($result -eq 0) {
    Write-Output "Image built: $vmDirectory (snapshot 'base')"
}
exit $result
