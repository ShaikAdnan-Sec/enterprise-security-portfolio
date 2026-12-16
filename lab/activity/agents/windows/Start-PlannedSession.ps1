[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$SessionFile,
    [Parameter(Mandatory)][string]$FileServer,
    [Parameter(Mandatory)][string]$ResultFile,
    [switch]$Compressed,
    [int]$PaceMilliseconds = 200
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3.0

$marker = Join-Path $env:ProgramData 'Orvessa\lab-host.txt'
if (-not (Test-Path -LiteralPath $marker) -or (Get-Content -LiteralPath $marker -TotalCount 1) -ne $env:COMPUTERNAME) {
    throw 'This computer is not marked as a lab host.'
}

$session = Get-Content -LiteralPath $SessionFile -Raw -Encoding UTF8 | ConvertFrom-Json
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name.Split('\')[-1]
if ($identity -ne $session.account) {
    throw "The session belongs to $($session.account), not $identity."
}

$failed = 0
$number = 0
foreach ($item in $session.files) {
    $number++
    if ($Compressed) {
        Start-Sleep -Milliseconds $PaceMilliseconds
    }
    else {
        $wait = [DateTimeOffset]::Parse($item.at, [cultureinfo]::InvariantCulture) - [DateTimeOffset]::Now
        if ($wait.TotalSeconds -lt -300) { continue }
        if ($wait.TotalMilliseconds -gt 0) { Start-Sleep -Milliseconds ([int]$wait.TotalMilliseconds) }
    }
    $path = '\\{0}\{1}\{2}' -f $FileServer, $item.share, $item.path.Replace('/', '\')
    $outcome = 'done'
    try {
        if ($item.operation -eq 'write') {
            Add-Content -LiteralPath $path -Value ('{0},{1},{2}' -f (Get-Date -Format s), $session.account, $number) -Encoding UTF8
        }
        else {
            $null = Get-Content -LiteralPath $path -Raw
        }
    }
    catch {
        $outcome = 'failed: ' + $_.Exception.Message
        $failed++
    }
    $line = [ordered]@{
        session = $session.id; share = $item.share; path = $item.path; operation = $item.operation
        outcome = $outcome; at = [DateTimeOffset]::UtcNow.ToString('o')
    } | ConvertTo-Json -Compress
    Add-Content -LiteralPath $ResultFile -Value $line -Encoding UTF8
}

exit ([int]($failed -gt 0))
