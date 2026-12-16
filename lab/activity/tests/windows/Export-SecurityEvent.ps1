[CmdletBinding()]
param(
    [Parameter(Mandatory)][datetime]$Since,
    [Parameter(Mandatory)][string]$OutFile,
    [string]$Root = 'C:\LabShares'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3.0

$entries = Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 4624, 5140, 5145; StartTime = $Since } -Oldest | ForEach-Object {
    $data = @{}
    foreach ($node in ([xml]$_.ToXml()).Event.EventData.Data) { $data[$node.Name] = $node.InnerText }
    $entry = [ordered]@{ id = $_.Id; at = $_.TimeCreated.ToUniversalTime().ToString('o') }
    if ($_.Id -eq 4624) {
        $entry.account = $data.TargetUserName
        $entry.logon_type = [int]$data.LogonType
        return $entry
    }
    $entry.account = $data.SubjectUserName
    $entry.share = $data.ShareName.Split('\')[-1]
    if (-not (Test-Path -LiteralPath (Join-Path $Root $entry.share))) { return }
    if ($_.Id -eq 5145) {
        $file = Join-Path $Root $entry.share $data.RelativeTargetName
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { return }
        $entry.path = $data.RelativeTargetName
        $entry.access = [Convert]::ToInt32($data.AccessMask, 16)
    }
    $entry
}
$entries | ForEach-Object { $_ | ConvertTo-Json -Compress } | Set-Content -LiteralPath $OutFile -Encoding utf8NoBOM
$entries | Group-Object { $_.id } | ForEach-Object { Write-Output "Event $($_.Name): $($_.Count) kept" }
