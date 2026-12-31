[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)] [string] $RemoteForest,
    [Parameter(Mandatory, Position = 1)] [string] $KeyFile,
    [Parameter(Mandatory, Position = 2)] [string] $MasterServers,
    [Parameter(Mandatory, Position = 3)] [ValidateSet('yes', 'no')] [string] $SidHistory
)

$ErrorActionPreference = 'Stop'
Import-Module ActiveDirectory
Import-Module DnsServer

$key = (Get-Content -Raw -Path $KeyFile).Trim()
Remove-Item -Path $KeyFile -Force
if ($key.Length -lt 16) { throw 'The trust password is missing' }

if (-not (Get-DnsServerZone -Name $RemoteForest -ErrorAction SilentlyContinue)) {
    Add-DnsServerConditionalForwarderZone -Name $RemoteForest -MasterServers ($MasterServers -split ',') -ReplicationScope Forest
}
$located = $false
foreach ($attempt in 1..30) {
    Clear-DnsServerCache -Force -ErrorAction SilentlyContinue
    if (@(Resolve-DnsName -Name "_ldap._tcp.dc._msdcs.$RemoteForest" -Type SRV -DnsOnly -ErrorAction SilentlyContinue | Where-Object QueryType -eq 'SRV').Count -gt 0) { $located = $true; break }
    Start-Sleep -Seconds 10
}
if (-not $located) { throw "The domain controllers of $RemoteForest cannot be found through DNS" }

$forest = [System.DirectoryServices.ActiveDirectory.Forest]::GetCurrentForest()
if (@($forest.GetAllTrustRelationships() | Where-Object TargetName -eq $RemoteForest).Count) { $forest.DeleteLocalSideOfTrustRelationship($RemoteForest) }
$forest.CreateLocalSideOfTrustRelationship($RemoteForest, [System.DirectoryServices.ActiveDirectory.TrustDirection]::Bidirectional, $key)
if ($SidHistory -eq 'yes') { $forest.SetSidFilteringStatus($RemoteForest, $false) }

$trust = Get-ADTrust -Filter "Name -eq '$RemoteForest'" -Properties trustAttributes
[pscustomobject]@{ remote = $RemoteForest; direction = [string] $trust.Direction; attributes = [int] $trust.trustAttributes; sid_filtering = $forest.GetSidFilteringStatus($RemoteForest) } | ConvertTo-Json -Compress
