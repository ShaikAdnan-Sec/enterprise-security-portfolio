[CmdletBinding()]
param(
    [string]$IsoPath = 'C:\ISO\windows-11-enterprise-eval.iso',
    [string]$OutputDirectory = 'C:\VMs\orvessa',
    [int]$MinimumBuild = 26300,
    [int]$MinimumFreeDiskGB = 60,
    [int]$MaximumBuildMemoryMB = 6144,
    [int]$MinimumBuildMemoryMB = 4096,
    [int]$HostReserveMB = 1536,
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
        $wimFile = Get-ChildItem -Path "$($drive):\sources\install.*" -File | Where-Object { $_.Extension -in '.wim', '.esd' } | Select-Object -First 1
        if (-not $wimFile) {
            throw "No install.wim or install.esd was found in $IsoPath."
        }
        $stream = [System.IO.File]::OpenRead($wimFile.FullName)
        try {
            $reader = New-Object System.IO.BinaryReader($stream)
            $null = $stream.Seek(72, [System.IO.SeekOrigin]::Begin)
            $sizeBytes = $reader.ReadBytes(8)
            $sizeBytes[7] = 0
            $xmlSize = [System.BitConverter]::ToInt64($sizeBytes, 0)
            $xmlOffset = $reader.ReadInt64()
            $null = $stream.Seek($xmlOffset, [System.IO.SeekOrigin]::Begin)
            $xmlBytes = $reader.ReadBytes([int]$xmlSize)
        } finally {
            $stream.Dispose()
        }
        [xml]$imageInfo = [System.Text.Encoding]::Unicode.GetString($xmlBytes).TrimStart([char]0xFEFF)
        $editions = @($imageInfo.WIM.IMAGE | ForEach-Object {
            [pscustomobject]@{
                Edition = $_.WINDOWS.EDITIONID
                Build   = [int]$_.WINDOWS.VERSION.BUILD
                Update  = [int]$_.WINDOWS.VERSION.SPBUILD
            }
        })
        $isoBuild = ($editions | Measure-Object -Property Build -Maximum).Maximum
    } finally {
        Dismount-DiskImage -ImagePath $IsoPath | Out-Null
    }
    foreach ($edition in $editions) {
        Write-Output "  ISO image:   $($edition.Edition) build $($edition.Build).$($edition.Update)"
    }
    if ($isoBuild -lt $MinimumBuild) {
        $problems.Add("The ISO's Windows image is build $isoBuild; build $MinimumBuild or later is required. Download the current Windows 11 Enterprise evaluation ISO.")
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

$availableMemoryMB = [int](Get-CimInstance -ClassName Win32_PerfFormattedData_PerfOS_Memory).AvailableMBytes
$buildMemoryMB = [math]::Min($MaximumBuildMemoryMB, [math]::Floor(($availableMemoryMB - $HostReserveMB) / 512) * 512)
Write-Output "  Available memory: $([math]::Round($availableMemoryMB / 1024, 1)) GB"
if ($buildMemoryMB -lt $MinimumBuildMemoryMB) {
    $neededGB = [math]::Round(($MinimumBuildMemoryMB + $HostReserveMB) / 1024, 1)
    $problems.Add("Only $([math]::Round($availableMemoryMB / 1024, 1)) GB of memory is available; the build needs $neededGB GB (a 4 GB build VM plus headroom for this computer). Close other applications and run again.")
} else {
    Write-Output "  Build memory: $([math]::Round($buildMemoryMB / 1024, 1)) GB, leaving at least $([math]::Round($HostReserveMB / 1024, 1)) GB for this computer"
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
$buildStart = Get-Date
$diagnostics = Join-Path $HOME "packer-windows-11-$stamp"
New-Item -ItemType Directory -Force -Path $diagnostics | Out-Null
$env:PKR_VAR_admin_password = $password
$env:PACKER_LOG = '1'
$env:PACKER_LOG_PATH = Join-Path $diagnostics 'packer.log'
Write-Output "Build log and diagnostics: $diagnostics"

$monitorPath = Join-Path $diagnostics 'host-monitor.csv'
$monitor = Start-Job -ScriptBlock {
    'Time,AvailableMB,VmRunning' | Set-Content -Path $using:monitorPath
    while ($true) {
        '{0},{1},{2}' -f (Get-Date -Format s), [int](Get-CimInstance -ClassName Win32_PerfFormattedData_PerfOS_Memory).AvailableMBytes, [bool](Get-Process -Name vmware-vmx -ErrorAction SilentlyContinue) | Add-Content -Path $using:monitorPath
        Start-Sleep -Seconds 30
    }
}

$arguments = @(
    'build',
    '-on-error=abort',
    '-var', "iso_url=$($IsoPath -replace '\\', '/')",
    '-var', "iso_checksum=sha256:$hash",
    '-var', "output_directory=$($OutputDirectory -replace '\\', '/')",
    '-var', "minimum_build=$MinimumBuild",
    '-var', "build_memory_mb=$buildMemoryMB"
)
if ($SkipUpdates) {
    $arguments += @('-var', 'apply_updates=false')
}
$arguments += $templateDir

$result = 1
try {
    & packer init $templateDir
    if ($LASTEXITCODE -eq 0) {
        & packer @arguments
    }
    $result = $LASTEXITCODE
} finally {
    Remove-Item Env:\PKR_VAR_admin_password -ErrorAction SilentlyContinue
    Remove-Item Env:\PACKER_LOG -ErrorAction SilentlyContinue
    Remove-Item Env:\PACKER_LOG_PATH -ErrorAction SilentlyContinue
    Stop-Job -Job $monitor
    Remove-Job -Job $monitor
}

if ($result -eq 0) {
    Write-Output "Image built: $vmDirectory (snapshot 'base')"
    exit 0
}

Write-Output ''
Write-Output 'The build failed. Saving the evidence before removing the failed machine.'
if (Test-Path $vmDirectory) {
    Get-ChildItem -Path $vmDirectory -File | Where-Object { $_.Extension -in '.log', '.dmp', '.vmx' } | Copy-Item -Destination $diagnostics
    $vmrun = Join-Path ${env:ProgramFiles(x86)} 'VMware\VMware Workstation\vmrun.exe'
    $vmx = Get-ChildItem -Path $vmDirectory -Filter *.vmx | Select-Object -First 1
    if ($vmx -and ((& $vmrun -T ws list) -contains $vmx.FullName)) {
        & $vmrun -T ws stop $vmx.FullName hard
    }
    Remove-Item -Path $vmDirectory -Recurse -Force
}
Get-WinEvent -FilterHashtable @{ LogName = 'System', 'Application'; StartTime = $buildStart; Level = 1, 2, 3 } -ErrorAction SilentlyContinue |
    Select-Object TimeCreated, ProviderName, Id, LevelDisplayName, Message |
    Format-List | Out-File -FilePath (Join-Path $diagnostics 'host-events.txt') -Width 200
$vmwareLog = Join-Path $diagnostics 'vmware.log'
if (Test-Path $vmwareLog) {
    Select-String -Path $vmwareLog -Pattern 'orvessa-sysprep: (.*)' | ForEach-Object { "  Sysprep: $($_.Matches[0].Groups[1].Value)" }
}
Write-Output "Evidence saved to $diagnostics"
exit $result
