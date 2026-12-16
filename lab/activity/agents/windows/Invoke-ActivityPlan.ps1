[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$PlanFile,
    [Parameter(Mandatory)][string]$LogonStore,
    [Parameter(Mandatory)][string]$FileServer,
    [string]$WorkFolder = (Join-Path $env:ProgramData 'Orvessa\activity')
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3.0

$marker = Join-Path $env:ProgramData 'Orvessa\lab-host.txt'
if (-not (Test-Path -LiteralPath $marker) -or (Get-Content -LiteralPath $marker -TotalCount 1) -ne $env:COMPUTERNAME) {
    throw 'This computer is not marked as a lab host.'
}

$results = Join-Path $WorkFolder 'results'
$null = New-Item -ItemType Directory -Force -Path $WorkFolder, $results
$agent = Join-Path $WorkFolder 'Start-PlannedSession.ps1'
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Start-PlannedSession.ps1') -Destination $agent -Force
$credentials = Import-Clixml -LiteralPath $LogonStore
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$failures = 0

foreach ($line in Get-Content -LiteralPath $PlanFile -Encoding UTF8) {
    $session = $line | ConvertFrom-Json
    $sessionFile = Join-Path $WorkFolder "$($session.id).json"
    $resultFile = Join-Path $results "$($session.id).jsonl"
    $errorFile = Join-Path $results "$($session.id).err"
    Set-Content -LiteralPath $sessionFile -Value $line -Encoding UTF8
    $null = New-Item -ItemType File -Force -Path $resultFile
    $null = & "$env:SystemRoot\System32\icacls.exe" $resultFile /grant "$($session.account):(M)"
    if ($LASTEXITCODE -ne 0) { throw "Could not give $($session.account) its result file." }
    $arguments = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{0}" -SessionFile "{1}" -FileServer {2} -ResultFile "{3}" -Compressed' -f $agent, $sessionFile, $FileServer, $resultFile
    $start = @{
        FilePath              = $powershell
        ArgumentList          = $arguments
        Credential            = $credentials[$session.account]
        WorkingDirectory      = $env:SystemRoot
        RedirectStandardError = $errorFile
        UseNewEnvironment     = $true
        PassThru              = $true
        Wait                  = $true
    }
    $process = Start-Process @start
    Write-Output "$($session.id) $($session.account): $($session.files.Count) file operations, exit code $($process.ExitCode)"
    if ($process.ExitCode -ne 0) {
        $failures++
        Get-Content -LiteralPath $errorFile | Select-Object -First 8
    }
}

exit ([int]($failures -gt 0))
