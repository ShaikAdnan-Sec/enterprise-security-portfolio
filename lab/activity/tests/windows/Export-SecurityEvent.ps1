[CmdletBinding()]
param(
    [Parameter(Mandatory)][datetime]$Since,
    [Parameter(Mandatory)][string]$OutFile,
    [string]$Root = 'C:\LabShares'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3.0

$marker = '\{0}\' -f (Split-Path -Leaf $Root)
$other = [System.Collections.Generic.List[string]]::new()
$entries = Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 4624, 4663, 5140; StartTime = $Since } -Oldest | ForEach-Object {
    $data = @{}
    foreach ($node in ([xml]$_.ToXml()).Event.EventData.Data) { $data[$node.Name] = $node.InnerText }
    $entry = [ordered]@{ id = $_.Id; at = $_.TimeCreated.ToUniversalTime().ToString('o') }
    if ($_.Id -eq 4624) {
        $entry.account = $data.TargetUserName
        $entry.logon_type = [int]$data.LogonType
        $entry
    }
    elseif ($_.Id -eq 5140) {
        $entry.account = $data.SubjectUserName
        $entry.share = $data.ShareName.Split('\')[-1]
        $entry
    }
    else {
        $position = $data.ObjectName.IndexOf($marker, [StringComparison]::OrdinalIgnoreCase)
        if ($position -lt 0) {
            $other.Add($data.ObjectName)
            return
        }
        $parts = $data.ObjectName.Substring($position + $marker.Length).Split('\', 2)
        if ($parts.Count -eq 2) {
            $entry.account = $data.SubjectUserName
            $entry.share = $parts[0]
            $entry.path = $parts[1]
            $entry.access = [Convert]::ToInt32($data.AccessMask, 16)
            $entry
        }
    }
}
$entries | ForEach-Object { $_ | ConvertTo-Json -Compress } | Set-Content -LiteralPath $OutFile -Encoding utf8NoBOM
$entries | Group-Object { $_.id } | ForEach-Object { Write-Output "Event $($_.Name): $($_.Count) kept" }
Write-Output "File access events outside ${Root}: $($other.Count)"
$other | Select-Object -First 5
