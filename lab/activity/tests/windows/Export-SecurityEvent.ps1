[CmdletBinding()]
param(
    [Parameter(Mandatory)][datetime]$Since,
    [Parameter(Mandatory)][string]$OutFile,
    [string]$Root = 'C:\LabShares'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3.0

$auditFailure = 0x10000000000000
$entries = Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 4624, 5140, 5145; StartTime = $Since } -Oldest | ForEach-Object {
    $data = @{}
    foreach ($node in ([xml]$_.ToXml()).Event.EventData.Data) { $data[$node.Name] = $node.InnerText }
    $entry = [ordered]@{ id = $_.Id; at = $_.TimeCreated.ToUniversalTime().ToString('o'); success = ($_.Keywords -band $auditFailure) -eq 0 }
    if ($data[$(if ($_.Id -eq 4624) { 'TargetUserName' } else { 'SubjectUserName' })] -eq "$env:COMPUTERNAME$") { return }
    if ($_.Id -eq 4624) {
        $entry.account = $data.TargetUserName
        $entry.logon_type = [int]$data.LogonType
        return $entry
    }
    $entry.account = $data.SubjectUserName
    $entry.share = $data.ShareName.Split('\')[-1]
    if ($_.Id -eq 5145) {
        $target = Join-Path $Root $entry.share $data.RelativeTargetName
        $entry.path = $data.RelativeTargetName
        $entry.access = [Convert]::ToInt64($data.AccessMask, 16)
        $entry.kind = if (Test-Path -LiteralPath $target -PathType Leaf) { 'file' } elseif (Test-Path -LiteralPath $target) { 'folder' } else { 'missing' }
    }
    $entry
}
$entries | ForEach-Object { $_ | ConvertTo-Json -Compress } | Set-Content -LiteralPath $OutFile -Encoding utf8NoBOM
$entries | Group-Object { '{0} {1}' -f $_.id, $_['kind'] } | ForEach-Object { Write-Output "Event $($_.Name): $($_.Count)" }
