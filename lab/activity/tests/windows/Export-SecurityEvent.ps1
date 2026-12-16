[CmdletBinding()]
param(
    [Parameter(Mandatory)][datetime]$Since,
    [Parameter(Mandatory)][string]$OutFile,
    [string]$Root = 'C:\LabShares'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3.0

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
    elseif ($data.ObjectName.StartsWith("$Root\", [StringComparison]::OrdinalIgnoreCase)) {
        $parts = $data.ObjectName.Substring($Root.Length + 1).Split('\', 2)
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
