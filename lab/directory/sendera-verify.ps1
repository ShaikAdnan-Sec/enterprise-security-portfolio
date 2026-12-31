[CmdletBinding()]
param([Parameter(Mandatory, Position = 0)] [string] $RemoteForest)

$ErrorActionPreference = 'Stop'
$forest = [System.DirectoryServices.ActiveDirectory.Forest]::GetCurrentForest()
$verified = $false
$last = ''
foreach ($attempt in 1..20) {
    try { $forest.VerifyOutboundTrustRelationship($RemoteForest); $verified = $true; break }
    catch { $last = $_.Exception.Message; Start-Sleep -Seconds 15 }
}
& nltest.exe "/sc_verify:$RemoteForest" | Out-Null
[pscustomobject]@{ remote = $RemoteForest; verified = $verified; secure_channel = ($LASTEXITCODE -eq 0); error = $last } | ConvertTo-Json -Compress
