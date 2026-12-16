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

$lab = Join-Path $env:ProgramData 'Orvessa'
$marker = Join-Path $lab 'lab-host.txt'
if (-not (Test-Path -LiteralPath $marker) -or (Get-Content -LiteralPath $marker -TotalCount 1) -ne $env:COMPUTERNAME) {
    throw 'This computer is not marked as a lab host.'
}
foreach ($path in $lab, $marker) {
    $owner = (Get-Acl -LiteralPath $path).GetOwner([System.Security.Principal.SecurityIdentifier]).Value
    if ($owner -notin 'S-1-5-32-544', 'S-1-5-18') { throw "$path must belong to the administrators." }
}

$session = Get-Content -LiteralPath $SessionFile -Raw -Encoding UTF8 | ConvertFrom-Json
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name.Split('\')[-1]
if ($identity -ne $session.account) {
    throw "The session belongs to $($session.account), not $identity."
}

function Add-Result {
    param([string]$File, $Item, [string]$Outcome)
    $line = [ordered]@{
        session = $session.id; share = $Item.share; path = $Item.path; operation = $Item.operation
        scheduled = $Item.at; outcome = $Outcome; at = [DateTimeOffset]::UtcNow.ToString('o')
    } | ConvertTo-Json -Compress
    Add-Content -LiteralPath $File -Value $line -Encoding UTF8
}

$failed = 0
$late = 0
$number = 0
foreach ($item in $session.files) {
    $number++
    if ($Compressed) {
        Start-Sleep -Milliseconds $PaceMilliseconds
    }
    else {
        $wait = [DateTimeOffset]::Parse($item.at, [cultureinfo]::InvariantCulture) - [DateTimeOffset]::Now
        if ($wait.TotalSeconds -lt -300) {
            Add-Result $ResultFile $item 'skipped: late'
            $late++
            continue
        }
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
    Add-Result $ResultFile $item $outcome
}

if ($failed) { exit 1 }
if ($late) { exit 2 }
exit 0
